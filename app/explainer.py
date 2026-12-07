"""Bộ giải thích vết suy diễn (ExplanationEngine) bằng tiếng Việt dễ hiểu."""

from typing import Literal, Optional, Union

from pydantic import BaseModel, Field

from app.inference_engine import ConclusionResult, ForwardChainResult
from app.schemas import KnowledgeBase, ProductionRule, SourceRef
from app.working_memory import InferenceTraceStep, WorkingMemory

ROLE_LABELS_VI: dict[Optional[str], str] = {
    "core": "luật lõi",
    "support": "luật phụ",
    "negative": "luật loại trừ",
    None: "luật trung gian",
}


class RuleTraceExplanation(BaseModel):
    """Giải thích chi tiết một bước bắn luật liên quan tới kết luận."""

    rule_id: str
    rule_name: str
    role: Optional[Literal["core", "support", "negative"]] = None
    role_label: str
    status: Literal["draft", "verified"] = "draft"
    unverified_label: Optional[str] = None
    target_fact_id: str
    target_type: Literal["intermediate", "disease"]
    cf_premise: float
    rule_cf: float
    cf_contribution: float
    cf_before: float
    cf_after: float
    source: Optional[SourceRef] = None
    evidence: Union[str, list[str]] = ""
    summary: str


class DiseaseExplanation(BaseModel):
    """Giải thích đầy đủ cho một bệnh được gợi ý."""

    disease_id: str
    disease_name: str
    cf: float
    cf_percent: int
    department: str
    risk_level: str
    inheritance_chain: list[str] = Field(default_factory=list)
    care_advice: list[str] = Field(default_factory=list)
    danger_signs_urgent: list[str] = Field(default_factory=list)
    danger_signs_emergency: list[str] = Field(default_factory=list)
    risk_groups: list[str] = Field(default_factory=list)
    source: Optional[SourceRef] = None
    has_unverified_rules: bool = False
    unverified_label: Optional[str] = None
    steps: list[RuleTraceExplanation] = Field(default_factory=list)
    summary_text: str


def _collect_related_intermediates(
    disease_id: str,
    rule_map: dict[str, ProductionRule],
    trace_steps: list[InferenceTraceStep],
) -> set[str]:
    """Thu thập các fact trung gian đã bắn có liên quan tới bệnh đích."""
    needed: set[str] = {disease_id}
    changed = True
    while changed:
        changed = False
        for step in trace_steps:
            if step.target_fact_id in needed:
                rule = rule_map.get(step.rule_id)
                if rule is None:
                    continue
                for prem in rule.if_.all + rule.if_.any + rule.if_.not_:
                    if prem not in needed:
                        needed.add(prem)
                        changed = True
    return needed


def _format_step_summary(
    step: InferenceTraceStep,
    role_label: str,
    unverified_label: Optional[str],
) -> str:
    """Tạo câu giải thích tiếng Việt ngắn gọn cho một bước bắn luật."""
    pct_contrib = round(step.cf_contribution * 100)
    pct_after = round(step.cf_after * 100)
    draft_note = f" [{unverified_label}]" if unverified_label else ""
    if step.rule_cf < 0.0:
        return (
            f"Áp dụng {role_label}{draft_note} [{step.rule_id}] ({step.rule_name}): "
            f"giảm độ tin cậy ({pct_contrib:+d}%), còn {pct_after}%."
        )
    return (
        f"Áp dụng {role_label}{draft_note} [{step.rule_id}] ({step.rule_name}): "
        f"cộng {pct_contrib:+d}%, độ tin cậy đạt {pct_after}%."
    )


def build_explanation(
    wm: WorkingMemory,
    kb: KnowledgeBase,
    forward_result: ForwardChainResult,
    conclusion: ConclusionResult,
) -> list[DiseaseExplanation]:
    """Dựng danh sách giải thích chi tiết theo từng bệnh trong kết luận."""
    rule_map = {rule.id: rule for rule in kb.rules}
    explanations: list[DiseaseExplanation] = []

    for cand in conclusion.diseases:
        disease_id = cand.fact_id
        frame = kb.frames.get(disease_id)
        disease_name = frame.name if frame is not None else disease_id
        related_targets = _collect_related_intermediates(disease_id, rule_map, wm.trace)

        steps: list[RuleTraceExplanation] = []
        has_unverified = False
        for step in wm.trace:
            if step.target_fact_id not in related_targets:
                continue
            rule = rule_map.get(step.rule_id)
            if step.target_type == "disease" and step.target_fact_id != disease_id:
                continue

            role_val = step.rule_role if step.rule_role is not None else (rule.role if rule else None)
            role_label = ROLE_LABELS_VI.get(role_val, "luật")
            status = rule.status if rule is not None else "draft"
            unverified_label = "chưa kiểm duyệt" if status != "verified" else None
            if unverified_label:
                has_unverified = True

            steps.append(
                RuleTraceExplanation(
                    rule_id=step.rule_id,
                    rule_name=step.rule_name,
                    role=role_val,  # type: ignore[arg-type]
                    role_label=role_label,
                    status=status,
                    unverified_label=unverified_label,
                    target_fact_id=step.target_fact_id,
                    target_type=step.target_type,
                    cf_premise=round(step.cf_premise, 4),
                    rule_cf=round(step.rule_cf, 4),
                    cf_contribution=round(step.cf_contribution, 4),
                    cf_before=round(step.cf_before, 4),
                    cf_after=round(step.cf_after, 4),
                    source=rule.source if rule is not None else None,
                    evidence=rule.evidence if rule is not None else "",
                    summary=_format_step_summary(step, role_label, unverified_label),
                )
            )

        cf_pct = round(cand.cf * 100)
        core_count = sum(1 for s in steps if s.role == "core")
        sup_count = sum(1 for s in steps if s.role == "support")
        neg_count = sum(1 for s in steps if s.role == "negative")
        summary_parts = [
            f"{disease_name} ({cf_pct}%): dựa trên {core_count} luật lõi",
        ]
        if sup_count:
            summary_parts.append(f"{sup_count} luật phụ")
        if neg_count:
            summary_parts.append(f"{neg_count} luật loại trừ")
        summary_text = ", ".join(summary_parts) + "."
        if has_unverified or forward_result.used_draft:
            summary_text += " (Có sử dụng luật chưa kiểm duyệt)."

        explanations.append(
            DiseaseExplanation(
                disease_id=disease_id,
                disease_name=disease_name,
                cf=round(cand.cf, 4),
                cf_percent=cf_pct,
                department=frame.department if frame is not None else kb.defaults.department,
                risk_level=frame.risk_level if frame is not None else kb.defaults.risk_level,
                inheritance_chain=list(frame.inheritance_chain) if frame is not None else [],
                care_advice=list(frame.care_advice) if frame is not None else [],
                danger_signs_urgent=list(frame.danger_signs_urgent) if frame is not None else [],
                danger_signs_emergency=list(frame.danger_signs_emergency) if frame is not None else [],
                risk_groups=list(frame.risk_groups) if frame is not None else [],
                source=frame.source if frame is not None else None,
                has_unverified_rules=has_unverified,
                unverified_label="chưa kiểm duyệt" if has_unverified else None,
                steps=steps,
                summary_text=summary_text,
            )
        )

    return explanations
