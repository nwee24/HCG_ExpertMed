"""Bộ nhớ làm việc lưu các fact, lịch sử hỏi đáp và vết suy diễn."""

from typing import Literal, Optional

from pydantic import BaseModel, Field


class FactState(BaseModel):
    """Trạng thái hiện tại của một fact trong bộ nhớ làm việc."""

    fact_id: str
    cf: float
    fact_type: Literal["symptom", "intermediate", "disease"] = "symptom"
    source_type: Literal["user", "inferred"] = "user"


class InferenceTraceStep(BaseModel):
    """Một bước bắn luật được ghi lại để bộ giải thích sử dụng."""

    rule_id: str
    rule_name: str
    rule_role: Optional[str] = None
    cf_premise: float
    rule_cf: float
    cf_contribution: float
    target_fact_id: str
    target_type: Literal["intermediate", "disease"]
    cf_before: float
    cf_after: float


class WorkingMemory(BaseModel):
    """Bộ nhớ làm việc cho một phiên suy diễn."""

    facts: dict[str, FactState] = Field(default_factory=dict)
    asked_symptoms: set[str] = Field(default_factory=set)
    fired_rules: set[str] = Field(default_factory=set)
    trace: list[InferenceTraceStep] = Field(default_factory=list)

    def get_cf(self, fact_id: str, default: float = 0.0) -> float:
        """Lấy giá trị CF của một fact; trả về default nếu chưa có."""
        state = self.facts.get(fact_id)
        if state is None:
            return default
        return state.cf

    def get_source(self, fact_id: str) -> Optional[str]:
        """Lấy nguồn của fact ('user' hoặc 'inferred'); trả về None nếu chưa có."""
        state = self.facts.get(fact_id)
        return state.source_type if state is not None else None

    def set_fact(
        self,
        fact_id: str,
        cf: float,
        fact_type: Literal["symptom", "intermediate", "disease"] = "symptom",
        source_type: Literal["user", "inferred"] = "user",
    ) -> None:
        """Cập nhật giá trị CF của fact và kẹp an toàn trong [-1.0, 1.0]."""
        clamped_cf = max(-1.0, min(1.0, float(cf)))
        self.facts[fact_id] = FactState(
            fact_id=fact_id,
            cf=clamped_cf,
            fact_type=fact_type,
            source_type=source_type,
        )

    def mark_asked(self, symptom_id: str) -> None:
        """Đánh dấu một triệu chứng đã được hỏi để không hỏi lại."""
        self.asked_symptoms.add(symptom_id)

    def record_trace(self, step: InferenceTraceStep) -> None:
        """Ghi nhận một bước suy diễn vào vết."""
        self.trace.append(step)

    def reset_inferred(self) -> None:
        """Xóa toàn bộ fact suy ra, luật đã bắn và vết cũ để tính lại từ đầu."""
        self.facts = {
            fid: state
            for fid, state in self.facts.items()
            if state.source_type == "user"
        }
        self.fired_rules.clear()
        self.trace.clear()
