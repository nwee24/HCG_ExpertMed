"""Động cơ suy diễn: CF, giải quyết xung đột và suy diễn tiến theo tầng DAG."""

from collections import defaultdict
from typing import Optional, Union

from pydantic import BaseModel, Field

from app.schemas import ProductionRule, RedFlagRule
from app.working_memory import InferenceTraceStep, WorkingMemory

RuleLike = Union[ProductionRule, RedFlagRule]
MAX_ITERATIONS = 1000


class RedFlagAlert(BaseModel):
    """Cảnh báo dấu hiệu cấp cứu được kích hoạt trong phiên suy diễn."""

    red_flag: RedFlagRule
    unverified: bool
    label: Optional[str] = None


class DiseaseCandidate(BaseModel):
    """Một bệnh ứng viên có CF dương sau khi chạy suy diễn tiến."""

    fact_id: str
    cf: float


class ForwardChainResult(BaseModel):
    """Kết quả trả về từ hàm suy diễn tiến forward_chain."""

    red_flags: list[RedFlagAlert] = Field(default_factory=list)
    diseases: list[DiseaseCandidate] = Field(default_factory=list)
    used_draft: bool = False


def combine_cf(cf1: float, cf2: float) -> float:
    """Kết hợp hai hệ số tin cậy CF trong đoạn [-1.0, 1.0] theo công thức chuẩn."""
    if cf1 == 0.0:
        return float(cf2)
    if cf2 == 0.0:
        return float(cf1)
    if cf1 > 0.0 and cf2 > 0.0:
        return cf1 + cf2 * (1.0 - cf1)
    if cf1 < 0.0 and cf2 < 0.0:
        return cf1 + cf2 * (1.0 + cf1)

    denom = 1.0 - min(abs(cf1), abs(cf2))
    if denom == 0.0:
        return 0.0
    return (cf1 + cf2) / denom


def evaluate_rule_premise(
    rule: RuleLike,
    wm: WorkingMemory,
    threshold: float = 0.2,
) -> tuple[bool, float]:
    """Đánh giá điều kiện tiền đề (all / any / not) với ngưỡng chặt (> threshold)."""
    cond = rule.if_
    if not cond.all and not cond.any:
        return (False, 0.0)

    branch_cfs: list[float] = []

    if cond.all:
        cf_all = float("inf")
        for fact_id in cond.all:
            cf_f = wm.get_cf(fact_id, default=0.0)
            if cf_f <= threshold:
                return (False, 0.0)
            if cf_f < cf_all:
                cf_all = cf_f
        branch_cfs.append(cf_all)

    if cond.any:
        cf_any = float("-inf")
        for fact_id in cond.any:
            cf_f = wm.get_cf(fact_id, default=0.0)
            if cf_f > cf_any:
                cf_any = cf_f
        if cf_any <= threshold:
            return (False, 0.0)
        branch_cfs.append(cf_any)

    if cond.not_:
        cf_not = float("inf")
        for fact_id in cond.not_:
            cf_f = wm.get_cf(fact_id, default=0.0)
            cf_not_item = -cf_f
            if cf_not_item <= threshold:
                return (False, 0.0)
            if cf_not_item < cf_not:
                cf_not = cf_not_item
        branch_cfs.append(cf_not)

    cf_premise = min(branch_cfs)
    if cf_premise <= threshold:
        return (False, 0.0)
    return (True, cf_premise)


def _rule_premises(rule: ProductionRule) -> list[str]:
    """Lấy toàn bộ fact điều kiện trong all, any, not của một luật."""
    return rule.if_.all + rule.if_.any + rule.if_.not_


def specificity(rule: ProductionRule) -> int:
    """Tính độ đặc hiệu của luật để giải quyết xung đột."""
    has_any = 1 if rule.if_.any else 0
    return len(rule.if_.all) + len(rule.if_.not_) + has_any


def resolve_conflict(
    conflict_set: list[tuple[ProductionRule, float]],
    wm: WorkingMemory,
) -> Optional[tuple[ProductionRule, float]]:
    """Chọn một luật duy nhất chưa bắn theo priority, specificity, |cf|, id."""
    candidates = [item for item in conflict_set if item[0].id not in wm.fired_rules]
    if not candidates:
        return None
    candidates.sort(
        key=lambda item: (
            -item[0].priority,
            -specificity(item[0]),
            -abs(item[0].cf),
            item[0].id,
        )
    )
    return candidates[0]


def compute_dependency_levels(
    rules: list[ProductionRule],
    max_iterations: int = MAX_ITERATIONS,
) -> tuple[dict[int, list[ProductionRule]], int]:
    """Phân tầng luật theo đồ thị phụ thuộc DAG, có giới hạn lặp an toàn."""
    fact_levels: dict[str, int] = {}
    for _ in range(max_iterations):
        changed = False
        for rule in rules:
            premises = _rule_premises(rule)
            rule_lv = 1 + max((fact_levels.get(f, 0) for f in premises), default=0)
            target = rule.then.fact_id
            if rule_lv > fact_levels.get(target, 0):
                fact_levels[target] = rule_lv
                changed = True
        if not changed:
            break

    rules_by_level: dict[int, list[ProductionRule]] = defaultdict(list)
    max_level = 0
    for rule in rules:
        premises = _rule_premises(rule)
        rule_lv = 1 + max((fact_levels.get(f, 0) for f in premises), default=0)
        rules_by_level[rule_lv].append(rule)
        if rule_lv > max_level:
            max_level = rule_lv
    return dict(rules_by_level), max_level


def _check_red_flags(
    red_flags: list[RedFlagRule],
    wm: WorkingMemory,
    threshold: float,
) -> list[RedFlagAlert]:
    """Luôn kiểm tra mọi red flag bất kể trạng thái và gắn nhãn nếu chưa kiểm duyệt."""
    alerts: list[RedFlagAlert] = []
    for rf in red_flags:
        ok, _ = evaluate_rule_premise(rf, wm, threshold=threshold)
        if ok:
            unverified = rf.status != "verified"
            alerts.append(
                RedFlagAlert(
                    red_flag=rf,
                    unverified=unverified,
                    label="chưa kiểm duyệt" if unverified else None,
                )
            )
    return alerts


def forward_chain(
    wm: WorkingMemory,
    all_rules: list[ProductionRule],
    red_flags: list[RedFlagRule],
    include_draft: bool = False,
    threshold: float = 0.2,
    max_iterations: int = MAX_ITERATIONS,
) -> ForwardChainResult:
    """Chạy suy diễn tiến theo từng tầng DAG, chống cộng điểm hai lần."""
    wm.reset_inferred()
    alerts = _check_red_flags(red_flags, wm, threshold=threshold)

    active_rules = [
        rule for rule in all_rules if rule.status == "verified" or include_draft
    ]
    rules_by_level, max_level = compute_dependency_levels(
        active_rules, max_iterations=max_iterations
    )

    used_draft = False
    step_count = 0
    for lv in range(1, max_level + 1):
        level_rules = rules_by_level.get(lv, [])
        while step_count < max_iterations:
            conflict_set: list[tuple[ProductionRule, float]] = []
            for rule in level_rules:
                if rule.id in wm.fired_rules:
                    continue
                ok, cf_premise = evaluate_rule_premise(rule, wm, threshold=threshold)
                if ok:
                    conflict_set.append((rule, cf_premise))

            chosen = resolve_conflict(conflict_set, wm)
            if chosen is None:
                break

            step_count += 1
            rule, cf_premise = chosen
            wm.fired_rules.add(rule.id)
            if rule.status == "draft":
                used_draft = True

            cf_contribution = cf_premise * rule.cf
            target_id = rule.then.fact_id
            cf_before = wm.get_cf(target_id, default=0.0)
            cf_after = combine_cf(cf_before, cf_contribution)

            wm.set_fact(
                target_id,
                cf_after,
                fact_type=rule.then.type,
                source_type="inferred",
            )
            wm.record_trace(
                InferenceTraceStep(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    cf_premise=cf_premise,
                    rule_cf=rule.cf,
                    cf_contribution=cf_contribution,
                    target_fact_id=target_id,
                    target_type=rule.then.type,
                    cf_before=cf_before,
                    cf_after=cf_after,
                )
            )

    diseases = [
        DiseaseCandidate(fact_id=fact.fact_id, cf=fact.cf)
        for fact in wm.facts.values()
        if fact.fact_type == "disease" and fact.cf > 0.0
    ]
    diseases.sort(key=lambda item: (-item.cf, item.fact_id))
    return ForwardChainResult(
        red_flags=alerts,
        diseases=diseases,
        used_draft=used_draft,
    )
