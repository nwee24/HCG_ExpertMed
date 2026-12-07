"""Trích xuất triệu chứng từ văn bản tiếng Việt theo mệnh đề, dữ liệu quy tắc nạp từ JSON.

Quy ước xử lý chính:
- Chỉ dùng khớp không dấu khi văn bản đầu vào hoàn toàn không chứa dấu tiếng Việt;
  nếu văn bản có ít nhất một ký tự tiếng Việt có dấu thì chỉ khớp trên bản có dấu
  (ví dụ: "họ nói chuyện" không khớp nhầm thành "ho").
- Chuẩn hóa từ viết tắt/teencode theo bảng JSON (tách riêng bản có dấu và không dấu
  để giữ nguyên chế độ dấu của câu gốc).
- Tách mệnh đề tại dấu câu (`.`, `,`, `;`, `!`, `?`, `:`, xuống dòng) và liên từ
  chuyển ý (`nhưng`, `mà`, `tuy nhiên`, `song`). Từ nối `và` KHÔNG phải ranh giới
  mệnh đề, nên trong `"không sốt và ho"` phủ định ở đầu mệnh đề áp dụng cho cả
  hai triệu chứng (`sot = -1.0`, `ho = -1.0`).
- Hỗ trợ mức độ chắc chắn (`uncertainty_cues` -> CF 0.5, trạng thái `uncertain`,
  nhưng phủ định rõ ràng vẫn -1.0), quá khứ/giả định (`ignored`, CF 0.0),
  cụm loại trừ theo từ đồng nghĩa (`exclude_phrases`), regex thời gian/nhiệt độ,
  ngoài phạm vi (`out_of_scope.json`) và gợi ý lỗi chính tả (`suggested`, CF 0.0).
"""

from collections import deque
from difflib import SequenceMatcher
import re
import unicodedata
from typing import Iterable, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas import NlpConfig, OutOfScopeFile, Symptom

VIETNAMESE_DIACRITICS = set(
    "àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợ"
    "ùúủũụưừứửữựỳýỷỹỵđ"
)

CLAUSE_SPLIT_ACCENTED_RE = re.compile(
    r"(?:(?<!\d)[.,](?!\d)|[;!?\n:])+\s*|(?<!\w)(?:nhưng|mà|tuy\s+nhiên|song)(?!\w)",
    flags=re.IGNORECASE,
)
CLAUSE_SPLIT_ASCII_RE = re.compile(
    r"(?:(?<!\d)[.,](?!\d)|[;!?\n:])+\s*|(?<!\w)(?:nhung|ma|tuy\s+nhien|song)(?!\w)",
    flags=re.IGNORECASE,
)

NEGATION_CUES_ACCENTED_RE = re.compile(
    r"(?<!\w)(?:"
    r"không\s+bị|không\s+có|không\s+thấy|không\s+còn|không\s+hề|"
    r"chưa\s+bị|chưa\s+có|chưa\s+thấy|chẳng\s+bị|chẳng\s+có|"
    r"chả\s+bị|chả\s+có|hết\s+bị|hết\s+thấy|hết\s+còn|"
    r"không|chưa|chả|chẳng|hết"
    r")(?!\w)"
)
NEGATION_CUES_ASCII_RE = re.compile(
    r"(?<!\w)(?:"
    r"khong\s+bi|khong\s+co|khong\s+thay|khong\s+con|khong\s+he|"
    r"chua\s+bi|chua\s+co|chua\s+thay|chang\s+bi|chang\s+co|"
    r"cha\s+bi|cha\s+co|het\s+bi|het\s+thay|het\s+con|"
    r"khong|chua|cha|chang|het"
    r")(?!\w)"
)

DEFAULT_IGNORED_PHRASES: tuple[str, ...] = (
    "sốt ruột",
    "sốt sắng",
    "giật mình",
)

POSITIVE_EXCEPTION_PHRASES: dict[str, str] = {
    "không ngủ được": "mat_ngu",
    "không thể ngủ": "mat_ngu",
    "ngủ không được": "mat_ngu",
    "chẳng ngủ được": "mat_ngu",
    "khó ngủ": "mat_ngu",
}


class ExtractedSymptom(BaseModel):
    """Thông tin chi tiết một triệu chứng được trích xuất hoặc gợi ý từ câu nhập."""

    symptom_id: str
    symptom_name: str = ""
    status: Literal["certain", "uncertain", "ignored", "suggested"] = "certain"
    cf: float
    matched_phrase: str
    clause: str
    reason: Optional[str] = None


class NlpAnalysisResult(BaseModel):
    """Kết quả phân tích đầy đủ cho bước xác nhận triệu chứng (pha 1)."""

    items: list[ExtractedSymptom] = Field(default_factory=list)
    confirmed_symptoms: dict[str, float] = Field(default_factory=dict)
    unrecognized_phrases: list[str] = Field(default_factory=list)
    out_of_scope_notice: Optional[str] = None
    out_of_scope_topics: list[str] = Field(default_factory=list)


def strip_vietnamese_accents(text: str) -> str:
    """Chuyển chuỗi tiếng Việt sang bản không dấu, giữ nguyên cấu trúc từ."""
    normalized = unicodedata.normalize("NFC", text).lower()
    normalized = normalized.replace("đ", "d")
    decomposed = unicodedata.normalize("NFD", normalized)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def has_vietnamese_diacritics(text: str) -> bool:
    """Kiểm tra văn bản có chứa ít nhất một ký tự tiếng Việt có dấu hay không."""
    lowered = unicodedata.normalize("NFC", text).lower()
    return any(ch in VIETNAMESE_DIACRITICS for ch in lowered)


def _normalize_whitespace(text: str) -> str:
    """Chuẩn hóa chữ thường và thu gọn khoảng trắng thừa."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text).lower()).strip()


def _spans_overlap(start: int, end: int, occupied: list[tuple[int, int]]) -> bool:
    """Kiểm tra đoạn [start, end) có giao với các đoạn đã khớp hay chưa."""
    return any(not (end <= occ_start or start >= occ_end) for occ_start, occ_end in occupied)


def _compile_cue_patterns(cues: Iterable[str], ascii_mode: bool = False) -> list[re.Pattern[str]]:
    items = []
    for c in cues:
        norm = _normalize_whitespace(strip_vietnamese_accents(c) if ascii_mode else c)
        if norm:
            items.append(norm)
    items = sorted(set(items), key=len, reverse=True)
    return [re.compile(rf"(?<!\w){re.escape(p)}(?!\w)") for p in items]


class SymptomExtractor:
    """Bộ trích xuất triệu chứng tự nhiên theo mệnh đề và cấu hình JSON."""

    def __init__(
        self,
        symptoms: Iterable[Symptom],
        ignored_phrases: Iterable[str] = DEFAULT_IGNORED_PHRASES,
        nlp_config: Optional[NlpConfig] = None,
        out_of_scope: Optional[OutOfScopeFile] = None,
    ) -> None:
        self.symptoms_by_id: dict[str, Symptom] = {s.id: s for s in symptoms}
        self.nlp_config = nlp_config or NlpConfig()
        self.out_of_scope = out_of_scope or OutOfScopeFile()

        raw_global_ignores = list(ignored_phrases)
        if nlp_config and nlp_config.global_exclude_phrases:
            raw_global_ignores.extend(nlp_config.global_exclude_phrases)

        self._positive_exceptions: dict[str, str] = dict(POSITIVE_EXCEPTION_PHRASES)
        if nlp_config and nlp_config.positive_exception_phrases:
            self._positive_exceptions.update(
                {_normalize_whitespace(k): v for k, v in nlp_config.positive_exception_phrases.items()}
            )

        self._teencode_acc_re = self._compile_teencode(self.nlp_config.teencode_accented)
        self._teencode_asc_re = self._compile_teencode(self.nlp_config.teencode_ascii)

        accented_entries: list[tuple[str, str, bool, re.Pattern[str], list[re.Pattern[str]]]] = []
        ascii_entries: list[tuple[str, str, bool, re.Pattern[str], list[re.Pattern[str]]]] = []

        self._build_phrase_tables(
            ignored_phrases=raw_global_ignores,
            accented_entries=accented_entries,
            ascii_entries=ascii_entries,
        )

        accented_entries.sort(key=lambda item: (-len(item[0]), item[1]))
        ascii_entries.sort(key=lambda item: (-len(item[0]), item[1]))
        self._accented_patterns = accented_entries
        self._ascii_patterns = ascii_entries

        self._ignored_accented = self._compile_phrase_list(
            [_normalize_whitespace(p) for p in raw_global_ignores]
        )
        self._ignored_ascii = self._compile_phrase_list(
            [_normalize_whitespace(strip_vietnamese_accents(p)) for p in raw_global_ignores]
        )

        self._uncertainty_acc = _compile_cue_patterns(self.nlp_config.uncertainty_cues, False)
        self._uncertainty_asc = _compile_cue_patterns(self.nlp_config.uncertainty_cues, True)
        self._past_acc = _compile_cue_patterns(self.nlp_config.past_cues, False)
        self._past_asc = _compile_cue_patterns(self.nlp_config.past_cues, True)
        self._hypo_acc = _compile_cue_patterns(self.nlp_config.hypothetical_cues, False)
        self._hypo_asc = _compile_cue_patterns(self.nlp_config.hypothetical_cues, True)

        self._temporal_acc: list[tuple[str, float, re.Pattern[str]]] = []
        self._temporal_asc: list[tuple[str, float, re.Pattern[str]]] = []
        for rule in self.nlp_config.temporal_numeric_patterns:
            if rule.symptom_id not in self.symptoms_by_id:
                continue
            self._temporal_acc.append(
                (rule.symptom_id, rule.cf, re.compile(rule.pattern, flags=re.IGNORECASE))
            )
            asc_pat = strip_vietnamese_accents(rule.pattern)
            self._temporal_asc.append(
                (rule.symptom_id, rule.cf, re.compile(asc_pat, flags=re.IGNORECASE))
            )

        self._oos_acc: list[tuple[str, str, list[re.Pattern[str]]]] = []
        self._oos_asc: list[tuple[str, str, list[re.Pattern[str]]]] = []
        for topic in self.out_of_scope.topics:
            self._oos_acc.append((topic.id, topic.notice, _compile_cue_patterns(topic.keywords, False)))
            self._oos_asc.append((topic.id, topic.notice, _compile_cue_patterns(topic.keywords, True)))

        self._stopwords_acc = {_normalize_whitespace(w) for w in self.nlp_config.stopwords}
        self._stopwords_asc = {
            _normalize_whitespace(strip_vietnamese_accents(w)) for w in self.nlp_config.stopwords
        }

        # Bảng từ khóa chuẩn bị cho gợi ý lỗi chính tả difflib
        self._typo_vocab_acc: list[tuple[str, str]] = []
        self._typo_vocab_asc: list[tuple[str, str]] = []
        min_len = self.nlp_config.typo_config.min_length
        for sym in self.symptoms_by_id.values():
            for phr in sym.synonyms:
                acc = _normalize_whitespace(phr)
                if len(acc) >= min_len:
                    self._typo_vocab_acc.append((acc, sym.id))
                asc = _normalize_whitespace(strip_vietnamese_accents(acc))
                if len(asc) >= min_len:
                    self._typo_vocab_asc.append((asc, sym.id))

    @staticmethod
    def _compile_teencode(mapping: dict[str, str]) -> list[tuple[re.Pattern[str], str]]:
        compiled: list[tuple[re.Pattern[str], str]] = []
        for src, dst in sorted(mapping.items(), key=lambda kv: -len(kv[0])):
            norm_src = _normalize_whitespace(src)
            if norm_src:
                compiled.append((re.compile(rf"(?<!\w){re.escape(norm_src)}(?!\w)"), dst))
        return compiled

    def _build_phrase_tables(
        self,
        ignored_phrases: Iterable[str],
        accented_entries: list[tuple[str, str, bool, re.Pattern[str], list[re.Pattern[str]]]],
        ascii_entries: list[tuple[str, str, bool, re.Pattern[str], list[re.Pattern[str]]]],
    ) -> None:
        """Lập bảng mẫu khớp có dấu và không dấu kèm exclude_phrases từng từ đồng nghĩa."""
        ignored_norm = {_normalize_whitespace(p) for p in ignored_phrases}
        seen_acc: set[tuple[str, str]] = set()
        seen_asc: set[tuple[str, str]] = set()

        def add_phrase(
            raw_phrase: str,
            sym_id: str,
            self_positive: bool,
            excl_map: dict[str, list[str]],
        ) -> None:
            acc = _normalize_whitespace(raw_phrase)
            if not acc or acc in ignored_norm:
                return
            excl_list = excl_map.get(raw_phrase) or excl_map.get(acc) or []
            excl_acc = _compile_cue_patterns(excl_list, False)
            excl_asc = _compile_cue_patterns(excl_list, True)

            if (acc, sym_id) not in seen_acc:
                seen_acc.add((acc, sym_id))
                pat = re.compile(rf"(?<!\w){re.escape(acc)}(?!\w)")
                accented_entries.append((acc, sym_id, self_positive, pat, excl_acc))

            asc = _normalize_whitespace(strip_vietnamese_accents(acc))
            if asc and (asc, sym_id) not in seen_asc:
                seen_asc.add((asc, sym_id))
                pat_asc = re.compile(rf"(?<!\w){re.escape(asc)}(?!\w)")
                ascii_entries.append((asc, sym_id, self_positive, pat_asc, excl_asc))

        for exc_phrase, sym_id in self._positive_exceptions.items():
            if sym_id in self.symptoms_by_id:
                is_self_pos = exc_phrase.startswith("không") or exc_phrase.startswith("chẳng")
                add_phrase(exc_phrase, sym_id, is_self_pos, {})

        for sym in self.symptoms_by_id.values():
            candidates = list(sym.synonyms) + [sym.name]
            for phrase in candidates:
                norm_p = _normalize_whitespace(phrase)
                is_self_pos = norm_p in self._positive_exceptions and (
                    norm_p.startswith("không") or norm_p.startswith("chẳng")
                )
                add_phrase(phrase, sym.id, is_self_pos, sym.exclude_phrases)

    @staticmethod
    def _compile_phrase_list(phrases: list[str]) -> list[re.Pattern[str]]:
        unique = sorted({p for p in phrases if p}, key=len, reverse=True)
        return [re.compile(rf"(?<!\w){re.escape(p)}(?!\w)") for p in unique]

    def extract(self, text: str) -> dict[str, float]:
        """Trả về từ điển {symptom_id: cf} cho các triệu chứng đã xác nhận (certain/uncertain)."""
        return self.analyze(text).confirmed_symptoms

    def extract_details(self, text: str) -> list[ExtractedSymptom]:
        """Trả về danh sách chi tiết toàn bộ triệu chứng trích xuất được (certain/uncertain)."""
        analysis = self.analyze(text)
        return [
            item for item in analysis.items if item.status in ("certain", "uncertain")
        ]

    def analyze(self, text: str) -> NlpAnalysisResult:
        """Phân tích toàn diện: trích xuất, độ chắc chắn, quá khứ/giả định, ngoài phạm vi và gợi ý chính tả."""
        if not text or not text.strip():
            return NlpAnalysisResult()

        # Kiểm tra có dấu TRƯỚC khi chuẩn hóa teencode để giữ đúng chế độ không dấu.
        use_accented = has_vietnamese_diacritics(text)
        working_text = _normalize_whitespace(text)
        if use_accented:
            for pat, rep in self._teencode_acc_re:
                working_text = pat.sub(rep, working_text)
            clauses = CLAUSE_SPLIT_ACCENTED_RE.split(working_text)
            patterns = self._accented_patterns
            ignored_patterns = self._ignored_accented
            neg_re = NEGATION_CUES_ACCENTED_RE
            uncert_res = self._uncertainty_acc
            past_res = self._past_acc
            hypo_res = self._hypo_acc
            temporal_res = self._temporal_acc
            oos_specs = self._oos_acc
            stopwords = self._stopwords_acc
            typo_vocab = self._typo_vocab_acc
            full_for_oos = working_text
        else:
            ascii_text = _normalize_whitespace(strip_vietnamese_accents(working_text))
            for pat, rep in self._teencode_asc_re:
                ascii_text = pat.sub(rep, ascii_text)
            clauses = CLAUSE_SPLIT_ASCII_RE.split(ascii_text)
            patterns = self._ascii_patterns
            ignored_patterns = self._ignored_ascii
            neg_re = NEGATION_CUES_ASCII_RE
            uncert_res = self._uncertainty_asc
            past_res = self._past_asc
            hypo_res = self._hypo_asc
            temporal_res = self._temporal_asc
            oos_specs = self._oos_asc
            stopwords = self._stopwords_asc
            typo_vocab = self._typo_vocab_asc
            full_for_oos = ascii_text

        all_items: list[ExtractedSymptom] = []
        unrecognized: list[str] = []

        for raw_clause in clauses:
            clause = raw_clause.strip()
            if not clause:
                continue
            clause_items, clause_unrec = self._analyze_clause(
                clause=clause,
                use_accented=use_accented,
                patterns=patterns,
                ignored_patterns=ignored_patterns,
                neg_re=neg_re,
                uncert_res=uncert_res,
                past_res=past_res,
                hypo_res=hypo_res,
                temporal_res=temporal_res,
                stopwords=stopwords,
                typo_vocab=typo_vocab,
            )
            all_items.extend(clause_items)
            unrecognized.extend(clause_unrec)

        confirmed: dict[str, float] = {}
        for item in all_items:
            if item.status in ("certain", "uncertain"):
                confirmed[item.symptom_id] = item.cf
                if item.cf > 0.0:
                    self._expand_positive_implies(confirmed, item.symptom_id, item.cf)

        matched_topics: list[str] = []
        first_notice: Optional[str] = None
        for topic_id, notice, kw_pats in oos_specs:
            if any(p.search(full_for_oos) for p in kw_pats):
                matched_topics.append(topic_id)
                if first_notice is None:
                    first_notice = notice

        # Chỉ hiển thị thông báo ngoài phạm vi khi không trích xuất được triệu chứng nào trong tri thức.
        oos_notice = first_notice if (matched_topics and not confirmed) else None

        return NlpAnalysisResult(
            items=all_items,
            confirmed_symptoms=confirmed,
            unrecognized_phrases=unrecognized,
            out_of_scope_notice=oos_notice,
            out_of_scope_topics=matched_topics,
        )

    def _expand_positive_implies(
        self,
        results: dict[str, float],
        start_id: str,
        cf: float,
    ) -> None:
        """Lan truyền CF dương theo quan hệ implies nếu CF hiện tại đang thấp hơn."""
        visited: set[str] = {start_id}
        queue: deque[str] = deque([start_id])
        while queue:
            current_id = queue.popleft()
            sym = self.symptoms_by_id.get(current_id)
            if sym is None:
                continue
            for implied_id in sym.implies:
                if implied_id not in self.symptoms_by_id:
                    continue
                if results.get(implied_id, 0.0) < cf:
                    results[implied_id] = cf
                if implied_id not in visited:
                    visited.add(implied_id)
                    queue.append(implied_id)

    def _analyze_clause(
        self,
        clause: str,
        use_accented: bool,
        patterns: list[tuple[str, str, bool, re.Pattern[str], list[re.Pattern[str]]]],
        ignored_patterns: list[re.Pattern[str]],
        neg_re: re.Pattern[str],
        uncert_res: list[re.Pattern[str]],
        past_res: list[re.Pattern[str]],
        hypo_res: list[re.Pattern[str]],
        temporal_res: list[tuple[str, float, re.Pattern[str]]],
        stopwords: set[str],
        typo_vocab: list[tuple[str, str]],
    ) -> tuple[list[ExtractedSymptom], list[str]]:
        occupied: list[tuple[int, int]] = []
        for ign_pat in ignored_patterns:
            for match in ign_pat.finditer(clause):
                occupied.append((match.start(), match.end()))

        raw_matches: list[tuple[int, int, str, str, bool]] = []
        symptom_spans: list[tuple[int, int]] = []
        for phrase, sym_id, self_positive, pat, excl_pats in patterns:
            if excl_pats and any(ep.search(clause) for ep in excl_pats):
                continue
            for match in pat.finditer(clause):
                start, end = match.start(), match.end()
                if _spans_overlap(start, end, occupied):
                    continue
                occupied.append((start, end))
                symptom_spans.append((start, end))
                raw_matches.append((start, end, phrase, sym_id, self_positive))

        for sym_id, _t_cf, t_pat in temporal_res:
            for match in t_pat.finditer(clause):
                start, end = match.start(), match.end()
                if _spans_overlap(start, end, occupied):
                    continue
                occupied.append((start, end))
                symptom_spans.append((start, end))
                raw_matches.append((start, end, match.group(0), sym_id, False))

        def _has_cue_outside_symptoms(cue_patterns: list[re.Pattern[str]]) -> bool:
            for pat in cue_patterns:
                for m in pat.finditer(clause):
                    contained_inside = any(
                        s <= m.start() and m.end() <= e for s, e in symptom_spans
                    )
                    if not contained_inside:
                        return True
            return False

        ignore_reason: Optional[str] = None
        if _has_cue_outside_symptoms(past_res):
            ignore_reason = "nói về quá khứ"
        elif _has_cue_outside_symptoms(hypo_res):
            ignore_reason = "nói về giả định / hỏi chung"

        is_uncertain_clause = _has_cue_outside_symptoms(uncert_res)

        raw_matches.sort(key=lambda item: item[0])

        clause_items: list[ExtractedSymptom] = []
        matched_sym_ids: set[str] = set()
        prev_end = 0
        prev_negated: Optional[bool] = None

        for start, end, phrase, sym_id, self_positive in raw_matches:
            matched_sym_ids.add(sym_id)
            sym_obj = self.symptoms_by_id.get(sym_id)
            sym_name = sym_obj.name if sym_obj else sym_id

            if ignore_reason is not None:
                clause_items.append(
                    ExtractedSymptom(
                        symptom_id=sym_id,
                        symptom_name=sym_name,
                        status="ignored",
                        cf=0.0,
                        matched_phrase=phrase,
                        clause=clause,
                        reason=ignore_reason,
                    )
                )
                prev_end = end
                continue

            if self_positive:
                cf = self.nlp_config.uncertainty_cf if is_uncertain_clause else 1.0
                status: Literal["certain", "uncertain"] = (
                    "uncertain" if is_uncertain_clause else "certain"
                )
                prev_negated = False
            else:
                prefix = clause[prev_end:start]
                neg_count = len(neg_re.findall(prefix))
                if neg_count > 0:
                    is_negated = (neg_count % 2) == 1
                elif prev_negated is not None:
                    is_negated = prev_negated
                else:
                    is_negated = False

                if is_negated:
                    cf = -1.0
                    status = "certain"
                elif is_uncertain_clause:
                    cf = self.nlp_config.uncertainty_cf
                    status = "uncertain"
                else:
                    cf = 1.0
                    status = "certain"
                prev_negated = is_negated

            prev_end = end
            clause_items.append(
                ExtractedSymptom(
                    symptom_id=sym_id,
                    symptom_name=sym_name,
                    status=status,
                    cf=cf,
                    matched_phrase=phrase,
                    clause=clause,
                    reason="không chắc chắn (CF 0.5)" if status == "uncertain" else None,
                )
            )

        # Thu thập phần văn bản còn lại để tìm gợi ý lỗi chính tả & cụm không hiểu
        leftover_spans = self._collect_leftover_spans(
            clause, occupied, neg_re, uncert_res + past_res + hypo_res
        )
        unrecognized: list[str] = []
        typo_cfg = self.nlp_config.typo_config

        for span_text in leftover_spans:
            tokens = [t for t in span_text.split() if t not in stopwords]
            if not tokens:
                continue
            cleaned = " ".join(tokens)
            suggested_item = self._find_typo_suggestion(
                cleaned, clause, typo_vocab, typo_cfg.min_length, typo_cfg.min_ratio, typo_cfg.max_length_diff, matched_sym_ids
            )
            if suggested_item is not None:
                matched_sym_ids.add(suggested_item.symptom_id)
                clause_items.append(suggested_item)
            elif len(cleaned) >= 2:
                unrecognized.append(cleaned)

        return clause_items, unrecognized

    @staticmethod
    def _collect_leftover_spans(
        clause: str,
        occupied: list[tuple[int, int]],
        neg_re: re.Pattern[str],
        cue_patterns: list[re.Pattern[str]],
    ) -> list[str]:
        """Lấy các đoạn chưa được khớp trong mệnh đề và gọt bớt từ phủ định/nghi vấn."""
        spans = sorted(occupied)
        pieces: list[str] = []
        cursor = 0
        for s, e in spans:
            if s > cursor:
                pieces.append(clause[cursor:s])
            cursor = max(cursor, e)
        if cursor < len(clause):
            pieces.append(clause[cursor:])

        out: list[str] = []
        for piece in pieces:
            cleaned = neg_re.sub(" ", piece)
            for pat in cue_patterns:
                cleaned = pat.sub(" ", cleaned)
            cleaned = re.sub(r"\s+", " ", cleaned).strip()
            if cleaned:
                out.append(cleaned)
        return out

    def _find_typo_suggestion(
        self,
        phrase: str,
        clause: str,
        vocab: list[tuple[str, str]],
        min_length: int,
        min_ratio: float,
        max_length_diff: int,
        already_matched: set[str],
    ) -> Optional[ExtractedSymptom]:
        """Dùng difflib gợi ý lỗi chính tả gần đúng (chỉ cụm >= min_length)."""
        if not vocab or len(phrase) < min_length:
            return None

        best_ratio = 0.0
        best_sym_id: Optional[str] = None
        best_target = ""

        # Kiểm tra cả toàn cụm hoặc n-gram 1..4 từ trong cụm
        words = phrase.split()
        candidates = [phrase]
        for n in range(min(4, len(words)), 0, -1):
            for i in range(len(words) - n + 1):
                sub = " ".join(words[i : i + n])
                if len(sub) >= min_length and sub not in candidates:
                    candidates.append(sub)

        for cand in candidates:
            for target_phrase, sym_id in vocab:
                if sym_id in already_matched:
                    continue
                if abs(len(cand) - len(target_phrase)) > max_length_diff:
                    continue
                ratio = SequenceMatcher(None, cand, target_phrase).ratio()
                if ratio >= min_ratio and ratio > best_ratio:
                    best_ratio = ratio
                    best_sym_id = sym_id
                    best_target = target_phrase

        if best_sym_id is None:
            return None
        sym_obj = self.symptoms_by_id.get(best_sym_id)
        return ExtractedSymptom(
            symptom_id=best_sym_id,
            symptom_name=sym_obj.name if sym_obj else best_sym_id,
            status="suggested",
            cf=0.0,
            matched_phrase=phrase,
            clause=clause,
            reason=f"Gợi ý gần giống '{best_target}' ({round(best_ratio * 100)}%)",
        )
