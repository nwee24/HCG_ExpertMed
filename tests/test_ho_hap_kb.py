"""Kiểm thử cơ sở tri thức thật dùng chung + nhóm ho_hap và tools/review_rules.py."""

from pathlib import Path

from app.inference_engine import conclude, forward_chain, should_stop_asking
from app.knowledge_loader import load_and_validate
from app.symptom_extractor import SymptomExtractor
from app.working_memory import WorkingMemory
from tools.review_rules import format_group_rules, format_stats

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"


def _run_text_query(text: str):
    kb, result = load_and_validate(KNOWLEDGE_DIR, strict=True)
    assert result.is_valid is True
    extractor = SymptomExtractor(kb.symptoms.values())
    extracted = extractor.extract(text)

    wm = WorkingMemory()
    for sym_id, cf_val in extracted.items():
        wm.set_fact(sym_id, cf_val, fact_type="symptom", source_type="user")

    fc = forward_chain(
        wm,
        kb.rules,
        kb.red_flags,
        include_draft=True,
        threshold=kb.config.premise_cf_threshold,
    )
    conc = conclude(fc, kb.config)
    return kb, wm, extracted, fc, conc


def test_real_kb_shared_and_ho_hap_valid_without_warnings():
    kb, result = load_and_validate(KNOWLEDGE_DIR, strict=True)
    assert result.is_valid is True
    assert result.errors == []
    assert result.warnings == []  # không dùng "not", không trùng symptom_id giữa các luật cùng đích
    assert "ho_hap" in kb.groups
    assert all(rule.status == "draft" for rule in kb.rules)
    assert all(rf.status == "draft" for rf in kb.red_flags)


def test_ho_hap_common_cold_scenario():
    _, _, extracted, fc, conc = _run_text_query("nghẹt mũi, hắt hơi, đau họng, khàn tiếng")
    assert {"nghet_chay_mui", "hat_hoi", "dau_hong", "khan_tieng"} <= set(extracted.keys())
    assert conc.insufficient_evidence is False
    assert fc.used_draft is True
    assert conc.diseases[0].fact_id == "cam_lanh"


def test_ho_hap_two_cold_symptoms_must_not_reach_stop_threshold():
    _, _, extracted, fc, _ = _run_text_query("nghẹt mũi, hắt hơi")
    assert extracted == {"nghet_chay_mui": 1.0, "hat_hoi": 1.0}
    cam_lanh = next(d for d in fc.diseases if d.fact_id == "cam_lanh")
    assert cam_lanh.cf < 0.8


def test_ho_hap_flu_scenario():
    _, _, extracted, fc, conc = _run_text_query(
        "sốt cao đột ngột, đau nhức cơ thể, ho khan, mệt kiệt sức"
    )
    assert {"sot_cao_dot_ngot", "dau_nhuc_co_the", "ho_khan", "met_kiet_suc"} <= set(
        extracted.keys()
    )
    assert conc.insufficient_evidence is False
    assert fc.used_draft is True
    assert conc.diseases[0].fact_id == "cum_mua"


def test_ho_hap_bronchitis_vs_pneumonia_ambiguous_needs_xray():
    kb, wm, extracted, fc, conc = _run_text_query("ho có đờm, đau ngực khi ho, sốt")
    assert {"co_dom", "dau_nguc", "sot"} <= set(extracted.keys())
    assert len(conc.diseases) >= 2
    top_two_ids = {conc.diseases[0].fact_id, conc.diseases[1].fact_id}
    assert top_two_ids == {"viem_phe_quan_cap", "viem_phoi"}

    cf1 = conc.diseases[0].cf
    cf2 = conc.diseases[1].cf
    assert (cf1 - cf2) < kb.config.stop_margin_threshold
    assert should_stop_asking(wm, fc.diseases, kb.config) is False


def test_ho_hap_out_of_scope_hungry_insufficient_evidence():
    _, _, extracted, _, conc = _run_text_query("tôi đang đói")
    assert extracted == {}
    assert conc.insufficient_evidence is True
    assert conc.diseases == []


def test_ho_hap_emergency_red_flag_triggers_immediately():
    _, _, extracted, fc, _ = _run_text_query("khó thở nặng, môi tím")
    assert extracted == {"kho_tho": 1.0, "tim_tai": 1.0}
    assert len(fc.red_flags) >= 1
    assert fc.red_flags[0].red_flag.id == "RF_01"
    assert fc.red_flags[0].unverified is True
    assert fc.red_flags[0].label == "chưa kiểm duyệt"


def test_review_rules_tool_prints_stats_and_ho_hap_rules():
    kb, result = load_and_validate(KNOWLEDGE_DIR, strict=True)
    assert result.is_valid is True
    stats_out = format_stats(kb)
    rules_out = format_group_rules(kb, group="ho_hap")
    assert "ho_hap: tổng 12 luật (draft: 12, verified: 0)" in stats_out
    assert "red_flags: tổng 8 cảnh báo (draft: 8, verified: 0)" in stats_out
    assert "[R_HH_CL_01]" in rules_out
    assert "Evidence:" in rules_out
