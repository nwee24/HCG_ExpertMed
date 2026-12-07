"""Trích xuất triệu chứng từ văn bản tiếng Việt theo mệnh đề, dữ liệu quy tắc nạp từ JSON.

Quy ước xử lý chính:
- Chỉ dùng khớp không dấu khi văn bản đầu vào hoàn toàn không chứa dấu tiếng Việt;
  nếu văn bản có ít nhất một ký tự tiếng Việt có dấu thì chỉ khớp trên bản có dấu.
- Chuẩn hóa viết tắt/teencode theo bảng JSON (tách riêng bản có dấu và không dấu).
- Cho phép tối đa 2 từ đệm (`filler_words` trong nlp.json) giữa các từ của một cụm >= 2 từ.
- Tách mệnh đề tại dấu câu (không cắt dấu thập phân như 38.5) và liên từ chuyển ý
  (`nhưng mà`, `nhưng`, `mà`, `tuy nhiên`, `song`). Từ nối `và` không ngắt mệnh đề.
- Hỗ trợ phủ định khẩu ngữ (tiền tố và hậu tố từ nlp.json), mức chắc chắn (CF 0.5,
  riêng phủ định rõ ràng vẫn -1.0), quá khứ/giả định (`ignored`), mô tả mơ hồ (`vague_notice`),
  người nói về người thân (`third_person_notice`), ngoài phạm vi (`out_of_scope.json`)
  và gợi ý lỗi chính tả `difflib` (chỉ so n-gram cùng số từ 1-3, mỗi từ >= 4 ký tự, >= 0.85).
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
    r"(?:(?<!\d)[.,](?!\d)|[;!?\n:])+\s*|(?<!\w)(?:nhưng\s+mà|nhưng|mà|tuy\s+nhiên|song)(?!\w)",
    flags=re.IGNORECASE,
)
CLAUSE_SPLIT_ASCII_RE = re.compile(
    r"(?:(?<!\d)[.,](?!\d)|[;!?\n:])+\s*|(?<!\w)(?:nhung\s+ma|nhung|ma|tuy\s+nhien|song)(?!\w)",
    flags=re.IGNORECASE,
)

DEFAULT_NEGATION_ACCENTED: tuple[str, ...] = (
    "làm gì có", "không hề", "không bị", "không có", "không thấy", "không còn",
    "đâu có", "đâu bị", "đâu thấy", "chả có", "chả bị", "chẳng có", "chẳng bị",
    "hổng có", "hông có", "chưa bị", "chưa có", "chưa thấy", "chưa từng",
    "hết bị", "hết thấy", "hết còn", "nào có",
    "không", "chưa", "chả", "chẳng", "hết", "hổng", "hông",
)
DEFAULT_NEGATION_ASCII: tuple[str, ...] = (
    "lam gi co", "khong he", "khong bi", "khong co", "khong thay", "khong con",
    "dau co", "dau bi", "dau thay", "cha co", "cha bi", "chang co", "chang bi",
    "hong co", "chua bi", "chua co", "chua thay", "chua tung",
    "het bi", "het thay", "het con", "nao co",
    "khong", "chua", "cha", "chang", "het", "hong",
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
    vague_notice: Optional[str] = None
    third_person_notice: Optional[str] = None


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


def _compile_cue_regex_union(cues: Iterable[str], ascii_mode: bool = False) -> re.Pattern[str]:
    items = []
    for c in cues:
        norm = _normalize_whitespace(strip_vietnamese_accents(c) if ascii_mode else c)
        if norm:
            items.append(re.escape(norm).replace(r"\ ", r"\s+"))
    items = sorted(set(items), key=len, reverse=True)
    if not items:
        return re.compile(r"(?!)")
    return re.compile(rf"(?<!\w)(?:{'|'.join(items)})(?!\w)")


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

        neg_acc_list = self.nlp_config.negation_cues_accented or list(DEFAULT_NEGATION_ACCENTED)
        neg_asc_list = self.nlp_config.negation_cues_ascii or list(DEFAULT_NEGATION_ASCII)
        self._neg_acc_re = _compile_cue_regex_union(neg_acc_list, False)
        self._neg_asc_re = _compile_cue_regex_union(neg_asc_list, True)
        self._post_neg_acc_re = _compile_cue_regex_union(self.nlp_config.post_negation_cues_accented, False)
        self._post_neg_asc_re = _compile_cue_regex_union(self.nlp_config.post_negation_cues_ascii, True)

        self._filler_sep_acc = self._build_filler_sep(self.nlp_config.filler_words, False)
        self._filler_sep_asc = self._build_filler_sep(self.nlp_config.filler_words, True)

        accented_entries: list[tuple[str, str, bool, re.Pattern[str], list[re.Pattern[str]]]] = []
        ascii_entries: list[tuple[str, str, bool, re.Pattern[str], list[re.Pattern[str]]]] = []

        self._build_phrase_tables(
            ignored_phrases=raw_global_ignores,
            accented_entries=accented_entries,
            ascii_entries=ascii_entries,
        )

        # Sắp xếp ưu tiên cụm có nhiều từ / dài hơn trước để cụm chi tiết không bị từ đơn đè.
        accented_entries.sort(key=lambda item: (-len(item[0].split()), -len(item[0]), item[1]))
        ascii_entries.sort(key=lambda item: (-len(item[0].split()), -len(item[0]), item[1]))
        self._accented_patterns = accented_entries
        self._ascii_patterns = ascii_entries

        self._ignored_accented = self._compile_phrase_list(
            [_normalize_whitespace(p) for p in raw_global_ignores]
        )
        self._ignored_ascii = self._compile_phrase_list(
            [_normalize_whitespace(strip_vietnamese_accents(p)) for p in raw_global_ignores]
        )

        self._vague_acc = _compile_cue_patterns(self.nlp_config.vague_descriptions, False)
        self._vague_asc = _compile_cue_patterns(self.nlp_config.vague_descriptions, True)
        self._third_person_acc = _compile_cue_patterns(self.nlp_config.third_person_cues, False)
        self._third_person_asc = _compile_cue_patterns(self.nlp_config.third_person_cues, True)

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

        # Bảng từ khóa chuẩn bị cho gợi ý lỗi chính tả difflib (nhóm theo số từ 1..3, mỗi từ >= min_word_length)
        typo_cfg = self.nlp_config.typo_config
        self._typo_vocab_acc: dict[int, list[tuple[str, str]]] = {}
        self._typo_vocab_asc: dict[int, list[tuple[str, str]]] = {}
        for sym in self.symptoms_by_id.values():
            for phr in sym.synonyms:
                acc = _normalize_whitespace(phr)
                acc_words = acc.split()
                if (
                    typo_cfg.min_words <= len(acc_words) <= typo_cfg.max_words
                    and len(acc) >= typo_cfg.min_length
                    and all(len(w) >= typo_cfg.min_word_length for w in acc_words)
                ):
                    self._typo_vocab_acc.setdefault(len(acc_words), []).append((acc, sym.id))

                asc = _normalize_whitespace(strip_vietnamese_accents(acc))
                asc_words = asc.split()
                if (
                    typo_cfg.min_words <= len(asc_words) <= typo_cfg.max_words
                    and len(asc) >= typo_cfg.min_length
                    and all(len(w) >= typo_cfg.min_word_length for w in asc_words)
                ):
                    self._typo_vocab_asc.setdefault(len(asc_words), []).append((asc, sym.id))

    @staticmethod
    def _build_filler_sep(filler_words: list[str], ascii_mode: bool) -> str:
        """Tạo regex khoảng nối cho phép chen 0..2 từ đệm giữa các từ trong cụm."""
        words = []
        for w in filler_words:
            norm = _normalize_whitespace(strip_vietnamese_accents(w) if ascii_mode else w)
            if norm:
                words.append(re.escape(norm))
        if not words:
            return r"\s+"
        joined = "|".join(sorted(set(words), key=len, reverse=True))
        return rf"\s+(?:(?:{joined})\s+){{0,2}}"

    @staticmethod
    def _compile_phrase_with_filler(phrase: str, filler_sep: str) -> re.Pattern[str]:
        parts = phrase.split()
        if len(parts) <= 1:
            return re.compile(rf"(?<!\w){re.escape(phrase)}(?!\w)")
        body = filler_sep.join(re.escape(p) for p in parts)
        return re.compile(rf"(?<!\w){body}(?!\w)")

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
        """Lập bảng mẫu khớp có dấu và không dấu kèm từ đệm và exclude_phrases."""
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
                pat = self._compile_phrase_with_filler(acc, self._filler_sep_acc)
                accented_entries.append((acc, sym_id, self_positive, pat, excl_acc))

            asc = _normalize_whitespace(strip_vietnamese_accents(acc))
            if asc and (asc, sym_id) not in seen_asc:
                seen_asc.add((asc, sym_id))
                pat_asc = self._compile_phrase_with_filler(asc, self._filler_sep_asc)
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
        """Phân tích toàn diện: trích xuất, từ đệm, phủ định khẩu ngữ, mơ hồ và người thân."""
        if not text or not text.strip():
            return NlpAnalysisResult()

        use_accented = has_vietnamese_diacritics(text)
        raw_norm = _normalize_whitespace(text)

        # Kiểm tra người nói về người thân trước khi teencode chuẩn hóa đại từ
        tp_source = raw_norm if use_accented else _normalize_whitespace(strip_vietnamese_accents(raw_norm))
        tp_pats = self._third_person_acc if use_accented else self._third_person_asc
        has_third_person = any(p.search(tp_source) for p in tp_pats)
        third_person_notice = (
            self.nlp_config.third_person_notice if has_third_person else None
        )

        if use_accented:
            working_text = raw_norm
            for pat, rep in self._teencode_acc_re:
                working_text = pat.sub(rep, working_text)
            clauses = CLAUSE_SPLIT_ACCENTED_RE.split(working_text)
            patterns = self._accented_patterns
            ignored_patterns = self._ignored_accented
            vague_patterns = self._vague_acc
            neg_re = self._neg_acc_re
            post_neg_re = self._post_neg_acc_re
            uncert_res = self._uncertainty_acc
            past_res = self._past_acc
            hypo_res = self._hypo_acc
            temporal_res = self._temporal_acc
            oos_specs = self._oos_acc
            stopwords = self._stopwords_acc
            typo_vocab = self._typo_vocab_acc
            full_for_oos = working_text
        else:
            ascii_text = _normalize_whitespace(strip_vietnamese_accents(raw_norm))
            for pat, rep in self._teencode_asc_re:
                ascii_text = pat.sub(rep, ascii_text)
            clauses = CLAUSE_SPLIT_ASCII_RE.split(ascii_text)
            patterns = self._ascii_patterns
            ignored_patterns = self._ignored_ascii
            vague_patterns = self._vague_asc
            neg_re = self._neg_asc_re
            post_neg_re = self._post_neg_asc_re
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
        has_vague = False

        for raw_clause in clauses:
            clause = raw_clause.strip()
            if not clause:
                continue
            clause_items, clause_unrec, clause_vague = self._analyze_clause(
                clause=clause,
                patterns=patterns,
                ignored_patterns=ignored_patterns,
                vague_patterns=vague_patterns,
                neg_re=neg_re,
                post_neg_re=post_neg_re,
                uncert_res=uncert_res,
                past_res=past_res,
                hypo_res=hypo_res,
                temporal_res=temporal_res,
                stopwords=stopwords,
                typo_vocab=typo_vocab,
            )
            all_items.extend(clause_items)
            unrecognized.extend(clause_unrec)
            if clause_vague:
                has_vague = True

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

        oos_notice = first_notice if (matched_topics and not confirmed) else None
        vague_notice = self.nlp_config.vague_notice if has_vague else None

        return NlpAnalysisResult(
            items=all_items,
            confirmed_symptoms=confirmed,
            unrecognized_phrases=unrecognized,
            out_of_scope_notice=oos_notice,
            out_of_scope_topics=matched_topics,
            vague_notice=vague_notice,
            third_person_notice=third_person_notice,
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
        patterns: list[tuple[str, str, bool, re.Pattern[str], list[re.Pattern[str]]]],
        ignored_patterns: list[re.Pattern[str]],
        vague_patterns: list[re.Pattern[str]],
        neg_re: re.Pattern[str],
        post_neg_re: re.Pattern[str],
        uncert_res: list[re.Pattern[str]],
        past_res: list[re.Pattern[str]],
        hypo_res: list[re.Pattern[str]],
        temporal_res: list[tuple[str, float, re.Pattern[str]]],
        stopwords: set[str],
        typo_vocab: dict[int, list[tuple[str, str]]],
    ) -> tuple[list[ExtractedSymptom], list[str], bool]:
        occupied: list[tuple[int, int]] = []
        clause_vague = False

        for ign_pat in ignored_patterns:
            for match in ign_pat.finditer(clause):
                occupied.append((match.start(), match.end()))

        for v_pat in vague_patterns:
            for match in v_pat.finditer(clause):
                occupied.append((match.start(), match.end()))
                clause_vague = True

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
                raw_matches.append((start, end, match.group(0), sym_id, self_positive))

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

        for idx, (start, end, phrase, sym_id, self_positive) in enumerate(raw_matches):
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
                next_start = raw_matches[idx + 1][0] if idx + 1 < len(raw_matches) else len(clause)
                suffix = clause[end:next_start]

                neg_count = len(neg_re.findall(prefix))
                post_neg = bool(post_neg_re.search(suffix))
                if neg_count > 0:
                    is_negated = (neg_count % 2) == 1
                elif post_neg:
                    is_negated = True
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

        leftover_spans = self._collect_leftover_spans(
            clause, occupied, neg_re, post_neg_re, uncert_res + past_res + hypo_res
        )
        unrecognized: list[str] = []
        typo_cfg = self.nlp_config.typo_config

        for span_text in leftover_spans:
            tokens = [t for t in span_text.split() if t not in stopwords]
            if not tokens:
                continue
            suggested_item = self._find_typo_suggestion(
                tokens=tokens,
                clause=clause,
                vocab_by_len=typo_vocab,
                min_words=typo_cfg.min_words,
                max_words=typo_cfg.max_words,
                min_word_length=typo_cfg.min_word_length,
                min_ratio=typo_cfg.min_ratio,
                max_length_diff=typo_cfg.max_length_diff,
                already_matched=matched_sym_ids,
            )
            if suggested_item is not None:
                matched_sym_ids.add(suggested_item.symptom_id)
                clause_items.append(suggested_item)
            else:
                cleaned = " ".join(tokens)
                if len(cleaned) >= 2:
                    unrecognized.append(cleaned)

        return clause_items, unrecognized, clause_vague

    @staticmethod
    def _collect_leftover_spans(
        clause: str,
        occupied: list[tuple[int, int]],
        neg_re: re.Pattern[str],
        post_neg_re: re.Pattern[str],
        cue_patterns: list[re.Pattern[str]],
    ) -> list[str]:
        """Lấy các đoạn chưa khớp trong mệnh đề và loại bỏ từ phủ định/nghi vấn."""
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
            cleaned = post_neg_re.sub(" ", cleaned)
            for pat in cue_patterns:
                cleaned = pat.sub(" ", cleaned)
            cleaned = re.sub(r"\s+", " ", cleaned).strip()
            if cleaned:
                out.append(cleaned)
        return out

    def _find_typo_suggestion(
        self,
        tokens: list[str],
        clause: str,
        vocab_by_len: dict[int, list[tuple[str, str]]],
        min_words: int,
        max_words: int,
        min_word_length: int,
        min_ratio: float,
        max_length_diff: int,
        already_matched: set[str],
    ) -> Optional[ExtractedSymptom]:
        """Chỉ so n-gram 1..3 từ có CÙNG số từ với cụm đồng nghĩa, mỗi từ >= min_word_length."""
        if not vocab_by_len or not tokens:
            return None

        best_ratio = 0.0
        best_sym_id: Optional[str] = None
        best_target = ""
        best_phrase = ""

        for n in range(min(max_words, len(tokens)), min_words - 1, -1):
            targets = vocab_by_len.get(n)
            if not targets:
                continue
            for i in range(len(tokens) - n + 1):
                sub_tokens = tokens[i : i + n]
                if any(len(w) < min_word_length for w in sub_tokens):
                    continue
                cand = " ".join(sub_tokens)
                for target_phrase, sym_id in targets:
                    if sym_id in already_matched:
                        continue
                    if abs(len(cand) - len(target_phrase)) > max_length_diff:
                        continue
                    ratio = SequenceMatcher(None, cand, target_phrase).ratio()
                    if ratio >= min_ratio and ratio > best_ratio:
                        best_ratio = ratio
                        best_sym_id = sym_id
                        best_target = target_phrase
                        best_phrase = cand

        if best_sym_id is None:
            return None
        sym_obj = self.symptoms_by_id.get(best_sym_id)
        return ExtractedSymptom(
            symptom_id=best_sym_id,
            symptom_name=sym_obj.name if sym_obj else best_sym_id,
            status="suggested",
            cf=0.0,
            matched_phrase=best_phrase,
            clause=clause,
            reason=f"Gợi ý gần giống '{best_target}' ({round(best_ratio * 100)}%)",
        )
