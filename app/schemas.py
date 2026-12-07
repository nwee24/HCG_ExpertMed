"""Định nghĩa schema dữ liệu cho cơ sở tri thức và kết quả kiểm tra."""

from typing import Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field


class EngineConfig(BaseModel):
    """Cấu hình ngưỡng suy diễn và thời gian sống phiên làm việc."""

    version: str = "1.0"
    premise_cf_threshold: float = 0.2
    stop_cf_threshold: float = 0.8
    stop_margin_threshold: float = 0.2
    min_conclusion_cf: float = 0.35
    max_questions: int = 10
    session_ttl_seconds: int = 1800
    max_sessions: int = 1000


class SourceRef(BaseModel):
    """Tài liệu tham khảo cho bệnh, luật sản xuất hoặc cảnh báo đỏ."""

    title: str
    url: str


class Symptom(BaseModel):
    """Một triệu chứng trong danh mục dùng chung."""

    id: str
    name: str
    short_name: Optional[str] = None
    synonyms: list[str] = Field(default_factory=list)
    exclude_phrases: dict[str, list[str]] = Field(default_factory=dict)
    question: str
    implies: list[str] = Field(default_factory=list)


class SymptomsFile(BaseModel):
    """Cấu trúc tệp knowledge/symptoms.json."""

    version: str = "1.0"
    symptoms: list[Symptom] = Field(default_factory=list)


class FrameDefaults(BaseModel):
    """Giá trị mặc định cuối cùng khi kế thừa Frame bị thiếu."""

    risk_level: str = "trung_binh"
    department: str = "Khoa Nội tổng quát"
    care_advice: list[str] = Field(default_factory=list)
    danger_signs_urgent: list[str] = Field(default_factory=list)
    danger_signs_emergency: list[str] = Field(default_factory=list)


class DiseaseFrame(BaseModel):
    """Khung tri thức (Frame) cho nhóm bệnh hoặc một bệnh cụ thể."""

    id: str
    is_frame_class: bool = False
    name: str
    group: Optional[str] = None
    is_a: Optional[str] = None
    typical_symptoms: list[str] = Field(default_factory=list)
    secondary_symptoms: list[str] = Field(default_factory=list)
    risk_level: Optional[str] = None
    department: Optional[str] = None
    care_advice: list[str] = Field(default_factory=list)
    danger_signs_urgent: list[str] = Field(default_factory=list)
    danger_signs_emergency: list[str] = Field(default_factory=list)
    risk_groups: list[str] = Field(default_factory=list)
    source: Optional[SourceRef] = None


class ResolvedDiseaseFrame(BaseModel):
    """Frame bệnh đã được giải quyết đầy đủ kế thừa từ chuỗi cha."""

    id: str
    is_frame_class: bool
    name: str
    group: Optional[str] = None
    is_a: Optional[str] = None
    typical_symptoms: list[str] = Field(default_factory=list)
    risk_level: str
    department: str
    care_advice: list[str] = Field(default_factory=list)
    danger_signs_urgent: list[str] = Field(default_factory=list)
    danger_signs_emergency: list[str] = Field(default_factory=list)
    risk_groups: list[str] = Field(default_factory=list)
    source: Optional[SourceRef] = None
    inheritance_chain: list[str] = Field(default_factory=list)


class BaseFramesFile(BaseModel):
    """Cấu trúc tệp knowledge/base_frames.json."""

    version: str = "1.0"
    defaults: FrameDefaults = Field(default_factory=FrameDefaults)
    frames: list[DiseaseFrame] = Field(default_factory=list)


class GroupDiseasesFile(BaseModel):
    """Cấu trúc tệp knowledge/<nhom>/diseases.json."""

    version: str = "1.0"
    group_id: str
    group_name: str
    frames: list[DiseaseFrame] = Field(default_factory=list)


class RuleCondition(BaseModel):
    """Điều kiện tiền đề của luật sản xuất hoặc red flag."""

    model_config = ConfigDict(populate_by_name=True)

    all: list[str] = Field(default_factory=list)
    any: list[str] = Field(default_factory=list)
    not_: list[str] = Field(default_factory=list, alias="not")


class RuleConsequence(BaseModel):
    """Kết luận của luật sản xuất."""

    type: Literal["intermediate", "disease"]
    fact_id: str


class ProductionRule(BaseModel):
    """Một luật sản xuất IF-THEN kèm hệ số tin cậy CF."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    name: str
    role: Optional[Literal["core", "support", "negative"]] = None
    if_: RuleCondition = Field(alias="if")
    then: RuleConsequence
    cf: float
    priority: int = 5
    source: Optional[SourceRef] = None
    evidence: Union[str, list[str]] = ""
    status: Literal["draft", "verified"] = "draft"
    group: Optional[str] = None


class GroupRulesFile(BaseModel):
    """Cấu trúc tệp knowledge/<nhom>/rules.json."""

    version: str = "1.0"
    group: str
    rules: list[ProductionRule] = Field(default_factory=list)


class RedFlagRule(BaseModel):
    """Luật cảnh báo dấu hiệu cấp cứu toàn cục."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    name: str
    if_: RuleCondition = Field(alias="if")
    message: str
    department: str = "Khoa Cấp cứu"
    source: Optional[SourceRef] = None
    evidence: Union[str, list[str]] = ""
    status: Literal["draft", "verified"] = "draft"


class RedFlagsFile(BaseModel):
    """Cấu trúc tệp knowledge/red_flags.json."""

    version: str = "1.0"
    red_flags: list[RedFlagRule] = Field(default_factory=list)


class GroupSummary(BaseModel):
    """Thông tin tóm tắt một nhóm bệnh nạp động từ thư mục con."""

    group_id: str
    group_name: str
    department: str
    disease_count: int


class ValidationResult(BaseModel):
    """Kết quả kiểm tra tính nhất quán cơ sở tri thức."""

    is_valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class TemporalNumericRule(BaseModel):
    """Quy tắc regex trích xuất thời gian hoặc chỉ số số học (không viết cứng trong code)."""

    id: str
    symptom_id: str
    pattern: str
    cf: float = 1.0
    note: str = ""


class TypoConfig(BaseModel):
    """Cấu hình gợi ý lỗi chính tả bằng difflib."""

    min_length: int = 5
    min_word_length: int = 4
    min_words: int = 1
    max_words: int = 3
    min_ratio: float = 0.85
    max_length_diff: int = 2


class NlpConfig(BaseModel):
    """Cấu trúc tệp knowledge/nlp.json."""

    version: str = "1.0"
    teencode_accented: dict[str, str] = Field(default_factory=dict)
    teencode_ascii: dict[str, str] = Field(default_factory=dict)
    filler_words: list[str] = Field(default_factory=list)
    negation_cues_accented: list[str] = Field(default_factory=list)
    negation_cues_ascii: list[str] = Field(default_factory=list)
    post_negation_cues_accented: list[str] = Field(default_factory=list)
    post_negation_cues_ascii: list[str] = Field(default_factory=list)
    global_exclude_phrases: list[str] = Field(default_factory=list)
    positive_exception_phrases: dict[str, str] = Field(default_factory=dict)
    uncertainty_cues: list[str] = Field(default_factory=list)
    uncertainty_cf: float = 0.5
    past_cues: list[str] = Field(default_factory=list)
    hypothetical_cues: list[str] = Field(default_factory=list)
    vague_descriptions: list[str] = Field(default_factory=list)
    vague_notice: str = (
        "Mô tả còn chung chung, bạn có thể nói rõ hơn (ví dụ: sốt, đau ở đâu, ho, khó thở...)."
    )
    third_person_cues: list[str] = Field(default_factory=list)
    third_person_notice: str = (
        "Bạn đang mô tả cho người khác. Kết quả áp dụng cho người được mô tả."
    )
    temporal_numeric_patterns: list[TemporalNumericRule] = Field(default_factory=list)
    typo_config: TypoConfig = Field(default_factory=TypoConfig)
    stopwords: list[str] = Field(default_factory=list)


class OutOfScopeTopic(BaseModel):
    """Một chủ đề ngoài phạm vi hỗ trợ."""

    id: str
    name: str
    keywords: list[str] = Field(default_factory=list)
    notice: str


class OutOfScopeFile(BaseModel):
    """Cấu trúc tệp knowledge/out_of_scope.json."""

    version: str = "1.0"
    topics: list[OutOfScopeTopic] = Field(default_factory=list)


class KnowledgeBase(BaseModel):
    """Toàn bộ cơ sở tri thức đã nạp và gộp kế thừa Frame."""

    config: EngineConfig
    symptoms: dict[str, Symptom] = Field(default_factory=dict)
    groups: dict[str, GroupSummary] = Field(default_factory=dict)
    raw_frames: dict[str, DiseaseFrame] = Field(default_factory=dict)
    frames: dict[str, ResolvedDiseaseFrame] = Field(default_factory=dict)
    rules: list[ProductionRule] = Field(default_factory=list)
    red_flags: list[RedFlagRule] = Field(default_factory=list)
    defaults: FrameDefaults = Field(default_factory=FrameDefaults)
    nlp: NlpConfig = Field(default_factory=NlpConfig)
    out_of_scope: OutOfScopeFile = Field(default_factory=OutOfScopeFile)
