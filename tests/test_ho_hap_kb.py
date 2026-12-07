"""Kiểm thử cơ sở tri thức thật dùng chung, red flags, implies và nhóm ho_hap."""

from pathlib import Path

from app.inference_engine import (
    apply_extracted_symptoms,
    conclude,
    forward_chain,
    should_stop_asking,
)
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
    apply_extracted_symptoms(wm, extracted, symptoms=kb.symptoms)

    fc = forward_chain(
        wm,
        kb.rules,
        kb.red_flags,
        include_draft=True,
        threshold=kb.config.premise_cf_threshold,
    )
    conc = conclude(fc, kb.config)
    return kb, wm, extracted, fc, conc


def test_real_kb_valid_without_warnings():
    kb, result = load_and_validate(KNOWLEDGE_DIR, strict=True)
    assert result.is_valid is True
    assert result.errors == []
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
    assert {
        "sot_cao_dot_ngot",
        "sot",
        "dau_nhuc_co_the",
        "ho_khan",
        "ho",
        "met_kiet_suc",
        "met_moi",
    } <= set(extracted.keys())
    assert conc.insufficient_evidence is False
    assert fc.used_draft is True
    assert conc.diseases[0].fact_id == "cum_mua"


def test_ho_hap_bronchitis_vs_pneumonia_ambiguous_needs_xray():
    kb, wm, extracted, fc, conc = _run_text_query("ho có đờm, đau ngực khi ho, sốt")
    assert {"co_dom", "ho", "dau_nguc", "sot"} <= set(extracted.keys())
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


def test_ho_hap_emergency_red_flag_and_mild_shortness_of_breath():
    # Khó thở nhẹ KHÔNG kích hoạt red flag
    _, _, ex_mild, fc_mild, _ = _run_text_query("khó thở nhẹ")
    assert ex_mild == {"kho_tho": 1.0}
    assert fc_mild.red_flags == []

    # Khó thở nặng + môi tím kích hoạt RF_01 ngay
    _, _, extracted, fc, _ = _run_text_query("khó thở nặng, môi tím")
    assert extracted["kho_tho_nang"] == 1.0
    assert extracted["tim_tai"] == 1.0
    assert any(rf.red_flag.id == "RF_01" and rf.label == "chưa kiểm duyệt" for rf in fc.red_flags)


def test_ho_hap_implies_sot_cao_dot_ngot_va_ho_co_dom():
    _, wm, extracted, fc, _ = _run_text_query("sốt cao đột ngột và ho có đờm")
    assert extracted["sot_cao_dot_ngot"] == 1.0
    assert extracted["sot"] == 1.0
    assert extracted["co_dom"] == 1.0
    assert extracted["ho"] == 1.0
    assert wm.get_cf("nghi_nhiem_trung_ho_hap_duoi") > 0.2
    assert {d.fact_id for d in fc.diseases} >= {"viem_phe_quan_cap", "viem_phoi"}


def test_red_flag_tho_doc_khong_noi_duoc_without_cyanosis():
    _, _, extracted, fc, _ = _run_text_query("thở dốc không nói được")
    assert extracted["kho_tho_nang"] == 1.0
    assert any(rf.red_flag.id == "RF_01" for rf in fc.red_flags)


def test_red_flag_vertigo_with_trouble_speaking():
    _, _, extracted, fc, _ = _run_text_query("chóng mặt quay cuồng, nói khó")
    assert extracted == {"chong_mat_quay_cuong": 1.0, "noi_kho": 1.0}
    assert any(rf.red_flag.id == "RF_08" for rf in fc.red_flags)


def test_review_rules_tool_prints_stats_and_ho_hap_rules():
    kb, result = load_and_validate(KNOWLEDGE_DIR, strict=True)
    assert result.is_valid is True
    stats_out = format_stats(kb)
    rules_out = format_group_rules(kb, group="ho_hap")
    assert "ho_hap: tổng 14 luật (core: 6, support: 4, negative: 2 | draft: 14, verified: 0)" in stats_out
    assert "red_flags: tổng 14 cảnh báo (draft: 14, verified: 0)" in stats_out
    assert "[R_HH_CL_01]" in rules_out
    assert "Evidence:" in rules_out
