"""Trích xuất triệu chứng từ văn bản tiếng Việt theo mệnh đề, hỗ trợ không dấu.

Quy ước xử lý chính:
- Chỉ dùng khớp không dấu khi văn bản đầu vào hoàn toàn không chứa dấu tiếng Việt;
  nếu văn bản có ít nhất một ký tự tiếng Việt có dấu thì chỉ khớp trên bản có dấu
  (ví dụ: "họ nói chuyện" không khớp nhầm thành "ho").
- Tách mệnh đề tại dấu câu (`.`, `,`, `;`, `!`, `?`, `:`, xuống dòng) và liên từ
  chuyển ý (`nhưng`, `mà`, `tuy nhiên`, `song`). Từ nối `và` KHÔNG phải ranh giới
  mệnh đề, nên trong `"không sốt và ho"` phủ định ở đầu mệnh đề áp dụng cho cả
  hai triệu chứng (`sot = -1.0`, `ho = -1.0`).
- Nếu cùng một triệu chứng xuất hiện ở nhiều mệnh đề trái dấu (ví dụ
  `"không sốt nhưng hơi sốt"`), hệ thống lấy kết quả của mệnh đề đứng sau.
- Một số cụm ngoại lệ được xử lý trước khi quét triệu chứng: `"không ngủ được"`,
  `"không thể ngủ"`, `"khó ngủ"` ánh xạ sang `mat_ngu (+1.0)`; các thành ngữ như
  `"sốt ruột"`, `"sốt sắng"`, `"giật mình"` bị loại trừ để tránh nhận nhầm.
"""

from collections import deque
import re
import unicodedata
from typing import Iterable, Optional

from pydantic import BaseModel

from app.schemas import Symptom

VIETNAMESE_DIACRITICS = set(
    "àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợ"
    "ùúủũụưừứửữựỳýỷỹỵđ"
)

CLAUSE_SPLIT_ACCENTED_RE = re.compile(
    r"[.,;!?\n:]+\s*|(?<!\w)(?:nhưng|mà|tuy\s+nhiên|song)(?!\w)",
    flags=re.IGNORECASE,
)
CLAUSE_SPLIT_ASCII_RE = re.compile(
    r"[.,;!?\n:]+\s*|(?<!\w)(?:nhung|ma|tuy\s+nhien|song)(?!\w)",
    flags=re.IGNORECASE,
)

# Sắp xếp cụm dài trước để "không bị" hay "chưa hết" được đếm đúng số lần phủ định.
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

# Cụm tự mang nghĩa khẳng định dù chứa từ phủ định/khó.
POSITIVE_EXCEPTION_PHRASES: dict[str, str] = {
    "không ngủ được": "mat_ngu",
    "không thể ngủ": "mat_ngu",
    "ngủ không được": "mat_ngu",
    "chẳng ngủ được": "mat_ngu",
    "khó ngủ": "mat_ngu",
}


class ExtractedSymptom(BaseModel):
    """Thông tin chi tiết một triệu chứng được trích xuất từ câu nhập."""

    symptom_id: str
    cf: float
    matched_phrase: str
    clause: str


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


class SymptomExtractor:
    """Bộ trích xuất triệu chứng tự nhiên theo mệnh đề và ranh giới từ."""

    def __init__(
        self,
        symptoms: Iterable[Symptom],
        ignored_phrases: Iterable[str] = DEFAULT_IGNORED_PHRASES,
    ) -> None:
        self.symptoms_by_id: dict[str, Symptom] = {s.id: s for s in symptoms}

        accented_entries: list[tuple[str, str, bool, re.Pattern[str]]] = []
        ascii_entries: list[tuple[str, str, bool, re.Pattern[str]]] = []

        self._build_phrase_tables(
            ignored_phrases=ignored_phrases,
            accented_entries=accented_entries,
            ascii_entries=ascii_entries,
        )

        # Ưu tiên cụm dài hơn trước để khớp "sốt cao" trước "sốt", ngoại lệ trước từ gốc.
        accented_entries.sort(key=lambda item: (-len(item[0]), item[1]))
        ascii_entries.sort(key=lambda item: (-len(item[0]), item[1]))
        self._accented_patterns = accented_entries
        self._ascii_patterns = ascii_entries

        self._ignored_accented = self._compile_phrase_list(
            [_normalize_whitespace(p) for p in ignored_phrases]
        )
        self._ignored_ascii = self._compile_phrase_list(
            [_normalize_whitespace(strip_vietnamese_accents(p)) for p in ignored_phrases]
        )

    def _build_phrase_tables(
        self,
        ignored_phrases: Iterable[str],
        accented_entries: list[tuple[str, str, bool, re.Pattern[str]]],
        ascii_entries: list[tuple[str, str, bool, re.Pattern[str]]],
    ) -> None:
        """Lập bảng mẫu khớp có dấu và không dấu từ danh mục triệu chứng."""
        ignored_norm = {_normalize_whitespace(p) for p in ignored_phrases}
        seen_acc: set[tuple[str, str]] = set()
        seen_asc: set[tuple[str, str]] = set()

        def add_phrase(raw_phrase: str, sym_id: str, self_positive: bool) -> None:
            acc = _normalize_whitespace(raw_phrase)
            if not acc or acc in ignored_norm:
                return
            if (acc, sym_id) not in seen_acc:
                seen_acc.add((acc, sym_id))
                pat = re.compile(rf"(?<!\w){re.escape(acc)}(?!\w)")
                accented_entries.append((acc, sym_id, self_positive, pat))

            asc = _normalize_whitespace(strip_vietnamese_accents(acc))
            if asc and (asc, sym_id) not in seen_asc:
                seen_asc.add((asc, sym_id))
                pat_asc = re.compile(rf"(?<!\w){re.escape(asc)}(?!\w)")
                ascii_entries.append((asc, sym_id, self_positive, pat_asc))

        for exc_phrase, sym_id in POSITIVE_EXCEPTION_PHRASES.items():
            if sym_id in self.symptoms_by_id:
                is_self_pos = exc_phrase.startswith("không") or exc_phrase.startswith("chẳng")
                add_phrase(exc_phrase, sym_id, is_self_pos)

        for sym in self.symptoms_by_id.values():
            candidates = list(sym.synonyms) + [sym.name]
            for phrase in candidates:
                norm_p = _normalize_whitespace(phrase)
                is_self_pos = norm_p in POSITIVE_EXCEPTION_PHRASES and (
                    norm_p.startswith("không") or norm_p.startswith("chẳng")
                )
                add_phrase(phrase, sym.id, is_self_pos)

    @staticmethod
    def _compile_phrase_list(phrases: list[str]) -> list[re.Pattern[str]]:
        """Biên dịch danh sách cụm bỏ qua theo thứ tự độ dài giảm dần."""
        unique = sorted({p for p in phrases if p}, key=len, reverse=True)
        return [re.compile(rf"(?<!\w){re.escape(p)}(?!\w)") for p in unique]

    def extract(self, text: str) -> dict[str, float]:
        """Trích xuất từ điển {symptom_id: cf} từ mô tả triệu chứng tự nhiên.

        Khi một triệu chứng được trích xuất dương tính (CF > 0) và có khai báo
        `implies`, các triệu chứng kéo theo cũng được gán CF tương ứng nếu CF hiện
        tại của triệu chứng kéo theo đang thấp hơn. Phủ định (CF < 0) không lan
        truyền ngược lên triệu chứng rộng hơn.
        """
        results: dict[str, float] = {}
        for item in self.extract_details(text):
            # Cùng một triệu chứng xuất hiện lại ở mệnh đề sau sẽ ghi đè mệnh đề trước.
            results[item.symptom_id] = item.cf
            if item.cf > 0.0:
                self._expand_positive_implies(results, item.symptom_id, item.cf)
        return results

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

    def extract_details(self, text: str) -> list[ExtractedSymptom]:
        """Trích xuất danh sách chi tiết theo đúng thứ tự mệnh đề trong văn bản."""
        if not text or not text.strip():
            return []

        use_accented = has_vietnamese_diacritics(text)
        working_text = _normalize_whitespace(text)
        if use_accented:
            clauses = CLAUSE_SPLIT_ACCENTED_RE.split(working_text)
            patterns = self._accented_patterns
            ignored_patterns = self._ignored_accented
            neg_re = NEGATION_CUES_ACCENTED_RE
        else:
            ascii_text = _normalize_whitespace(strip_vietnamese_accents(working_text))
            clauses = CLAUSE_SPLIT_ASCII_RE.split(ascii_text)
            patterns = self._ascii_patterns
            ignored_patterns = self._ignored_ascii
            neg_re = NEGATION_CUES_ASCII_RE

        extracted: list[ExtractedSymptom] = []
        for raw_clause in clauses:
            clause = raw_clause.strip()
            if not clause:
                continue
            extracted.extend(
                self._extract_clause(
                    clause=clause,
                    patterns=patterns,
                    ignored_patterns=ignored_patterns,
                    neg_re=neg_re,
                )
            )
        return extracted

    def _extract_clause(
        self,
        clause: str,
        patterns: list[tuple[str, str, bool, re.Pattern[str]]],
        ignored_patterns: list[re.Pattern[str]],
        neg_re: re.Pattern[str],
    ) -> list[ExtractedSymptom]:
        """Khớp triệu chứng và xét phủ định trong phạm vi một mệnh đề đơn."""
        occupied: list[tuple[int, int]] = []
        for ign_pat in ignored_patterns:
            for match in ign_pat.finditer(clause):
                occupied.append((match.start(), match.end()))

        raw_matches: list[tuple[int, int, str, str, bool]] = []
        for phrase, sym_id, self_positive, pat in patterns:
            for match in pat.finditer(clause):
                start, end = match.start(), match.end()
                if _spans_overlap(start, end, occupied):
                    continue
                occupied.append((start, end))
                raw_matches.append((start, end, phrase, sym_id, self_positive))

        if not raw_matches:
            return []

        raw_matches.sort(key=lambda item: item[0])

        clause_items: list[ExtractedSymptom] = []
        prev_end = 0
        prev_negated: Optional[bool] = None

        for start, end, phrase, sym_id, self_positive in raw_matches:
            if self_positive:
                cf = 1.0
                prev_negated = False
            else:
                prefix = clause[prev_end:start]
                neg_count = len(neg_re.findall(prefix))
                if neg_count > 0:
                    is_negated = (neg_count % 2) == 1
                elif prev_negated is not None:
                    # Trong cùng mệnh đề (ví dụ nối bằng "và"), lan truyền trạng thái phủ định trước đó.
                    is_negated = prev_negated
                else:
                    is_negated = False
                cf = -1.0 if is_negated else 1.0
                prev_negated = is_negated

            prev_end = end
            clause_items.append(
                ExtractedSymptom(
                    symptom_id=sym_id,
                    cf=cf,
                    matched_phrase=phrase,
                    clause=clause,
                )
            )
        return clause_items
