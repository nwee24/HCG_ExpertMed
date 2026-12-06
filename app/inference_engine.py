"""Động cơ suy diễn: tính kết hợp CF và đánh giá tiền đề luật."""

from typing import Union

from app.schemas import ProductionRule, RedFlagRule
from app.working_memory import WorkingMemory

RuleLike = Union[ProductionRule, RedFlagRule]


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
