"""Kiểm thử WorkingMemory, combine_cf và evaluate_rule_premise (Bước b)."""

import pytest

from app.inference_engine import combine_cf, evaluate_rule_premise
from app.schemas import ProductionRule
from app.working_memory import InferenceTraceStep, WorkingMemory


def _make_rule(
    rule_id: str = "R_TEST",
    all_facts: list[str] | None = None,
    any_facts: list[str] | None = None,
    not_facts: list[str] | None = None,
    cf: float = 0.7,
) -> ProductionRule:
    """Tạo nhanh luật mẫu cho kiểm thử đơn vị."""
    return ProductionRule.model_validate(
        {
            "id": rule_id,
            "name": f"Luật {rule_id}",
            "if": {
                "all": all_facts or [],
                "any": any_facts or [],
                "not": not_facts or [],
            },
            "then": {"type": "disease", "fact_id": "benh_test"},
            "cf": cf,
            "priority": 5,
            "source": {"title": "Test", "url": "https://example.org/test"},
            "status": "draft",
        }
    )


def test_hand_worked_cf_example():
    # Ví dụ 1: sốt CF 0.8, ho CF 0.6, luật CF 0.7 -> 0.6 * 0.7 = 0.42
    wm = WorkingMemory()
    wm.set_fact("sot", 0.8, fact_type="symptom", source_type="user")
    wm.set_fact("ho", 0.6, fact_type="symptom", source_type="user")

    rule1 = _make_rule("R1", all_facts=["sot", "ho"], cf=0.7)
    ok1, cf_premise1 = evaluate_rule_premise(rule1, wm, threshold=0.2)
    assert ok1 is True
    assert cf_premise1 == pytest.approx(0.6)
    cf_step1 = cf_premise1 * rule1.cf
    assert cf_step1 == pytest.approx(0.42)

    # Ví dụ 2: thêm luật CF 0.5 (tiền đề 1.0) -> combine_cf(0.42, 0.5) = 0.71
    wm.set_fact("dau_hong", 1.0, fact_type="symptom", source_type="user")
    rule2 = _make_rule("R2", all_facts=["dau_hong"], cf=0.5)
    ok2, cf_premise2 = evaluate_rule_premise(rule2, wm, threshold=0.2)
    assert ok2 is True
    assert cf_premise2 == pytest.approx(1.0)
    cf_step2 = combine_cf(cf_step1, cf_premise2 * rule2.cf)
    assert cf_step2 == pytest.approx(0.71)

    # Ví dụ 3: thêm luật CF -0.4 (tiền đề 1.0) -> combine_cf(0.71, -0.4) = 0.31 / 0.6 ≈ 0.517
    wm.set_fact("trieu_chung_phu", 1.0, fact_type="symptom", source_type="user")
    rule3 = _make_rule("R3", all_facts=["trieu_chung_phu"], cf=-0.4)
    ok3, cf_premise3 = evaluate_rule_premise(rule3, wm, threshold=0.2)
    assert ok3 is True
    assert cf_premise3 == pytest.approx(1.0)
    cf_step3 = combine_cf(cf_step2, cf_premise3 * rule3.cf)
    assert cf_step3 == pytest.approx(0.31 / 0.6)
    assert cf_step3 == pytest.approx(0.517, abs=5e-4)


@pytest.mark.parametrize(
    "cf1, cf2",
    [
        (0.42, 0.5),
        (-0.4, -0.6),
        (0.71, -0.4),
        (-0.8, 0.3),
        (0.0, 0.65),
        (1.0, -1.0),
    ],
)
def test_combine_cf_is_commutative(cf1: float, cf2: float):
    assert combine_cf(cf1, cf2) == pytest.approx(combine_cf(cf2, cf1))


def test_combine_cf_negative_opposite_and_zero_denominator():
    # Hai CF cùng âm: cf1 + cf2 * (1 + cf1)
    assert combine_cf(-0.4, -0.5) == pytest.approx(-0.7)

    # Hai CF trái dấu: (cf1 + cf2) / (1 - min(|cf1|, |cf2|))
    assert combine_cf(0.6, -0.3) == pytest.approx(0.3 / 0.7)
    assert combine_cf(-0.7, 0.2) == pytest.approx(-0.5 / 0.8)

    # Mẫu = 0 (1.0 và -1.0) trả về 0.0
    assert combine_cf(1.0, -1.0) == pytest.approx(0.0)
    assert combine_cf(-1.0, 1.0) == pytest.approx(0.0)


def test_evaluate_premise_strict_threshold_at_point_two():
    wm = WorkingMemory()
    wm.set_fact("sot", 0.2)
    rule_all = _make_rule("R_ALL", all_facts=["sot"])
    assert evaluate_rule_premise(rule_all, wm, threshold=0.2) == (False, 0.0)

    rule_any = _make_rule("R_ANY", any_facts=["sot"])
    assert evaluate_rule_premise(rule_any, wm, threshold=0.2) == (False, 0.0)

    # Ngưỡng > 0.2: 0.2001 hoặc 0.21 phải bắn
    wm.set_fact("sot", 0.21)
    ok, cf_val = evaluate_rule_premise(rule_all, wm, threshold=0.2)
    assert ok is True
    assert cf_val == pytest.approx(0.21)


def test_evaluate_premise_not_condition_semantics():
    wm = WorkingMemory()
    wm.set_fact("sot", 0.9)
    rule_not = _make_rule("R_NOT", all_facts=["sot"], not_facts=["ngat"])

    # Chưa hỏi ngat (CF = 0.0) -> -0.0 = 0.0 <= 0.2 -> KHÔNG bắn
    assert evaluate_rule_premise(rule_not, wm) == (False, 0.0)

    # Trả lời "không rõ" (CF = 0.0) -> KHÔNG bắn
    wm.set_fact("ngat", 0.0, source_type="user")
    assert evaluate_rule_premise(rule_not, wm) == (False, 0.0)

    # Phủ định đúng bằng -0.2 (cf_not = 0.2 <= 0.2) -> KHÔNG bắn
    wm.set_fact("ngat", -0.2, source_type="user")
    assert evaluate_rule_premise(rule_not, wm) == (False, 0.0)

    # Trả lời rõ "Không" (CF = -1.0) -> cf_not = +1.0 -> bắn với min(0.9, 1.0) = 0.9
    wm.set_fact("ngat", -1.0, source_type="user")
    ok, cf_val = evaluate_rule_premise(rule_not, wm)
    assert ok is True
    assert cf_val == pytest.approx(0.9)


def test_evaluate_premise_rejects_empty_all_and_any():
    wm = WorkingMemory()
    wm.set_fact("ngat", -1.0)
    rule = _make_rule("R_ONLY_NOT", not_facts=["ngat"])
    assert evaluate_rule_premise(rule, wm) == (False, 0.0)


def test_working_memory_reset_inferred_keeps_user_facts():
    wm = WorkingMemory()
    wm.set_fact("sot", 0.8, fact_type="symptom", source_type="user")
    wm.mark_asked("ho")
    wm.set_fact("hoi_chung", 0.6, fact_type="intermediate", source_type="inferred")
    wm.set_fact("benh_a", 0.5, fact_type="disease", source_type="inferred")
    wm.fired_rules.add("R1")
    wm.record_trace(
        InferenceTraceStep(
            rule_id="R1",
            rule_name="Rule 1",
            cf_premise=0.8,
            rule_cf=0.75,
            cf_contribution=0.6,
            target_fact_id="hoi_chung",
            target_type="intermediate",
            cf_before=0.0,
            cf_after=0.6,
        )
    )

    wm.reset_inferred()

    assert wm.get_cf("sot") == pytest.approx(0.8)
    assert wm.get_source("sot") == "user"
    assert "ho" in wm.asked_symptoms
    assert wm.get_cf("hoi_chung") == 0.0
    assert wm.get_cf("benh_a") == 0.0
    assert wm.fired_rules == set()
    assert wm.trace == []
