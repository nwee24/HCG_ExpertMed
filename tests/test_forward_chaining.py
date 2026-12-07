"""Kiểm thử suy diễn tiến theo tầng DAG, giải quyết xung đột và Red Flag (Bước c)."""

from pathlib import Path

import pytest

from app.inference_engine import (
    compute_dependency_levels,
    forward_chain,
    resolve_conflict,
)
from app.knowledge_loader import load_and_validate
from app.schemas import ProductionRule, RedFlagRule
from app.working_memory import WorkingMemory

FIXTURE_KB = Path(__file__).parent / "fixtures" / "sample_kb"


def _make_rule(
    rule_id: str,
    target_id: str,
    target_type: str = "disease",
    all_facts: list[str] | None = None,
    any_facts: list[str] | None = None,
    not_facts: list[str] | None = None,
    cf: float = 0.7,
    priority: int = 5,
    status: str = "verified",
    role: str | None = None,
) -> ProductionRule:
    """Tạo nhanh một ProductionRule phục vụ test."""
    effective_role = role
    if effective_role is None and target_type == "disease":
        effective_role = "negative" if cf < 0.0 else "core"
    return ProductionRule.model_validate(
        {
            "id": rule_id,
            "name": f"Luật {rule_id}",
            "role": effective_role,
            "if": {
                "all": all_facts or [],
                "any": any_facts or [],
                "not": not_facts or [],
            },
            "then": {"type": target_type, "fact_id": target_id},
            "cf": cf,
            "priority": priority,
            "source": {"title": "Test", "url": "https://example.org/test"},
            "status": status,
        }
    )


def _make_red_flag(
    rf_id: str,
    all_facts: list[str],
    status: str = "draft",
) -> RedFlagRule:
    """Tạo nhanh một RedFlagRule phục vụ test."""
    return RedFlagRule.model_validate(
        {
            "id": rf_id,
            "name": f"Cảnh báo {rf_id}",
            "if": {"all": all_facts, "any": [], "not": []},
            "message": "Đi cấp cứu ngay.",
            "department": "Khoa Cấp cứu",
            "source": {"title": "Test RF", "url": "https://example.org/rf"},
            "status": status,
        }
    )


def test_hand_worked_multilevel_and_negative_cf_example():
    # Luật 1 (tầng 1): all [ho, sot] -> X, cf 0.75
    # Luật 2 (tầng 2): all [X], any [dau_hong] -> D, cf 0.85
    # Luật 3 (tầng 1): all [tho_nhanh_nang] -> D, cf -0.6
    r1 = _make_rule("R1", "X", "intermediate", all_facts=["ho", "sot"], cf=0.75)
    r2 = _make_rule("R2", "D", "disease", all_facts=["X"], any_facts=["dau_hong"], cf=0.85)
    r3 = _make_rule("R3", "D", "disease", all_facts=["tho_nhanh_nang"], cf=-0.6)

    wm = WorkingMemory()
    wm.set_fact("ho", 1.0, fact_type="symptom", source_type="user")
    wm.set_fact("sot", 0.6, fact_type="symptom", source_type="user")
    wm.set_fact("dau_hong", 1.0, fact_type="symptom", source_type="user")

    res1 = forward_chain(wm, [r1, r2, r3], [])
    assert wm.get_cf("X") == pytest.approx(0.45)
    assert len(res1.diseases) == 1
    assert res1.diseases[0].fact_id == "D"
    assert res1.diseases[0].cf == pytest.approx(0.3825)

    # Thêm tho_nhanh_nang = 1.0 -> D ≈ -0.352 và KHÔNG nằm trong kết_quả_bệnh (cf > 0)
    wm.set_fact("tho_nhanh_nang", 1.0, fact_type="symptom", source_type="user")
    res2 = forward_chain(wm, [r1, r2, r3], [])
    assert wm.get_cf("D") == pytest.approx(-0.2175 / 0.6175)
    assert wm.get_cf("D") == pytest.approx(-0.352, abs=5e-4)
    assert res2.diseases == []


def test_forward_chain_rerun_is_idempotent_no_double_counting():
    r1 = _make_rule("R1", "X", "intermediate", all_facts=["ho", "sot"], cf=0.75)
    r2 = _make_rule("R2", "D", "disease", all_facts=["X"], cf=0.85)

    wm = WorkingMemory()
    wm.set_fact("ho", 1.0)
    wm.set_fact("sot", 0.6)

    first = forward_chain(wm, [r1, r2], [])
    trace_first = list(wm.trace)
    second = forward_chain(wm, [r1, r2], [])

    assert first.diseases[0].cf == pytest.approx(second.diseases[0].cf)
    assert len(wm.trace) == len(trace_first)
    assert wm.get_cf("X") == pytest.approx(0.45)
    assert wm.get_cf("D") == pytest.approx(0.3825)


def test_each_rule_fires_at_most_once_per_run():
    r1 = _make_rule("R1", "X", "intermediate", all_facts=["ho"], cf=0.5, priority=7)
    r2 = _make_rule("R2", "X", "intermediate", all_facts=["sot"], cf=0.5, priority=5)
    r3 = _make_rule("R3", "D", "disease", all_facts=["X"], cf=0.8, priority=6)

    wm = WorkingMemory()
    wm.set_fact("ho", 1.0)
    wm.set_fact("sot", 1.0)

    res = forward_chain(wm, [r1, r2, r3], [])
    fired_ids = [step.rule_id for step in wm.trace]
    assert len(fired_ids) == len(set(fired_ids)) == 3
    # X nhận cả R1 và R2 (0.5 + 0.5*0.5 = 0.75) trước khi R3 bắn -> D = 0.75 * 0.8 = 0.6
    assert wm.get_cf("X") == pytest.approx(0.75)
    assert res.diseases[0].cf == pytest.approx(0.6)


def test_level_order_layer2_waits_for_all_layer1_rules():
    # Cố tình đặt R_L2 đứng trước R_L1_A và R_L1_B trong danh sách đầu vào
    r_l2 = _make_rule("R_L2", "D", "disease", all_facts=["X"], cf=0.8, priority=10)
    r_l1_a = _make_rule("R_L1_A", "X", "intermediate", all_facts=["ho"], cf=0.4, priority=1)
    r_l1_b = _make_rule("R_L1_B", "X", "intermediate", all_facts=["sot"], cf=0.5, priority=1)

    wm = WorkingMemory()
    wm.set_fact("ho", 1.0)
    wm.set_fact("sot", 1.0)

    forward_chain(wm, [r_l2, r_l1_a, r_l1_b], [])
    fired_ids = [step.rule_id for step in wm.trace]
    assert fired_ids.index("R_L2") == 2
    assert wm.trace[2].cf_premise == pytest.approx(0.7)


def test_resolve_conflict_deterministic_ordering():
    r_low_prio = _make_rule("R_A", "D", all_facts=["sot", "ho"], cf=0.9, priority=5)
    r_high_prio = _make_rule("R_B", "D", all_facts=["sot"], cf=0.4, priority=8)
    r_more_spec = _make_rule("R_C", "D", all_facts=["sot", "ho"], any_facts=["dau_hong"], cf=0.5, priority=7)
    r_less_spec = _make_rule("R_D", "D", all_facts=["sot"], cf=0.9, priority=7)
    r_tie_cf_high = _make_rule("R_E", "D", all_facts=["sot"], cf=-0.8, priority=6)
    r_tie_cf_low = _make_rule("R_F", "D", all_facts=["sot"], cf=0.5, priority=6)
    r_id_b = _make_rule("R_ID_B", "D", all_facts=["sot"], cf=0.5, priority=4)
    r_id_a = _make_rule("R_ID_A", "D", all_facts=["sot"], cf=0.5, priority=4)

    wm = WorkingMemory()
    for _ in range(5):
        # 1. priority
        picked1 = resolve_conflict([(r_low_prio, 1.0), (r_high_prio, 1.0)], wm)
        assert picked1 is not None and picked1[0].id == "R_B"
        # 2. specificity
        picked2 = resolve_conflict([(r_less_spec, 1.0), (r_more_spec, 1.0)], wm)
        assert picked2 is not None and picked2[0].id == "R_C"
        # 3. abs(cf)
        picked3 = resolve_conflict([(r_tie_cf_low, 1.0), (r_tie_cf_high, 1.0)], wm)
        assert picked3 is not None and picked3[0].id == "R_E"
        # 4. rule.id tăng dần
        picked4 = resolve_conflict([(r_id_b, 1.0), (r_id_a, 1.0)], wm)
        assert picked4 is not None and picked4[0].id == "R_ID_A"


def test_draft_rules_skipped_by_default_and_flagged_when_enabled():
    kb, result = load_and_validate(FIXTURE_KB, strict=True)
    assert result.is_valid is True

    wm = WorkingMemory()
    wm.set_fact("tc_a", 1.0)
    wm.set_fact("tc_b", 1.0)

    # Mặc định bỏ qua các luật draft trong fixture
    res_default = forward_chain(wm, kb.rules, kb.red_flags, include_draft=False)
    assert res_default.diseases == []
    assert res_default.used_draft is False

    # Bật include_draft=True thì bắn qua 2 tầng và gắn cờ used_draft=True
    res_draft = forward_chain(wm, kb.rules, kb.red_flags, include_draft=True)
    assert res_draft.used_draft is True
    assert len(res_draft.diseases) == 1
    assert res_draft.diseases[0].fact_id == "benh_gia_1"
    assert res_draft.diseases[0].cf == pytest.approx(0.65 * 0.70)


def test_red_flags_always_checked_and_labeled_if_draft():
    rf_draft = _make_red_flag("RF_DRAFT", ["tc_cap_cuu"], status="draft")
    rf_verified = _make_red_flag("RF_VERIFIED", ["tc_nguy_hiem"], status="verified")

    wm = WorkingMemory()
    wm.set_fact("tc_cap_cuu", 1.0)
    wm.set_fact("tc_nguy_hiem", 1.0)

    res = forward_chain(wm, [], [rf_draft, rf_verified], include_draft=False)
    by_id = {item.red_flag.id: item for item in res.red_flags}

    assert set(by_id.keys()) == {"RF_DRAFT", "RF_VERIFIED"}
    assert by_id["RF_DRAFT"].unverified is True
    assert by_id["RF_DRAFT"].label == "chưa kiểm duyệt"
    assert by_id["RF_VERIFIED"].unverified is False
    assert by_id["RF_VERIFIED"].label is None


def test_max_iterations_prevents_infinite_loop_on_cyclic_bad_data():
    r_a = _make_rule("R_CYC_A", "fact_a", "intermediate", all_facts=["fact_b"], cf=0.8)
    r_b = _make_rule("R_CYC_B", "fact_b", "intermediate", all_facts=["fact_a"], cf=0.8)

    rules_by_lv, max_lv = compute_dependency_levels([r_a, r_b], max_iterations=5)
    assert max_lv >= 1
    assert sum(len(items) for items in rules_by_lv.values()) == 2

    wm = WorkingMemory()
    wm.set_fact("fact_a", 1.0)
    res = forward_chain(wm, [r_a, r_b], [], max_iterations=5)
    assert len(wm.trace) <= 5
    assert res.diseases == []


def test_negative_symptom_from_user_prevents_all_rule_from_firing():
    r1 = _make_rule("R_ALL", "benh_1", "disease", all_facts=["sot", "ho"], cf=0.8)
    wm = WorkingMemory()
    wm.set_fact("sot", -1.0, fact_type="symptom", source_type="user")
    wm.set_fact("ho", 1.0, fact_type="symptom", source_type="user")

    res = forward_chain(wm, [r1], [])
    assert res.diseases == []
    assert wm.trace == []
