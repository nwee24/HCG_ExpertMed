"""Kiểm thử cơ sở tri thức thật nhóm tieu_hoa và red_flags mới bổ sung."""

from pathlib import Path

from app.inference_engine import apply_extracted_symptoms, conclude, forward_chain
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


def test_tieu_hoa_loaded_valid_without_warnings():
    kb, result = load_and_validate(KNOWLEDGE_DIR, strict=True)
    assert result.is_valid is True
    assert result.errors == []
    assert "tieu_hoa" in kb.groups
    stats_out = format_stats(kb)
    assert "tieu_hoa: tổng 9 luật (core: 4, support: 5, negative: 0 | draft: 9, verified: 0)" in stats_out
    rules_out = format_group_rules(kb, group="tieu_hoa")
    assert "[R_TH_GERD_01]" in rules_out
    assert "[R_TH_IBS_01]" in rules_out


def test_tieu_hoa_gerd_scenario():
    _, _, extracted, _, conc = _run_text_query("ợ nóng, vị chua trong miệng, nặng hơn khi nằm")
    assert {"o_nong", "vi_chua_mieng", "nang_hon_khi_nam"} <= set(extracted.keys())
    assert conc.insufficient_evidence is False
    assert conc.diseases[0].fact_id == "trao_nguoc_da_day"


def test_tieu_hoa_acute_gastroenteritis_scenario():
    _, _, extracted, _, conc = _run_text_query("tiêu chảy, nôn, sốt, bắt đầu đột ngột")
    assert {"tieu_chay", "non_mua", "sot", "khoi_phat_dot_ngot"} <= set(extracted.keys())
    assert conc.insufficient_evidence is False
    assert conc.diseases[0].fact_id == "viem_da_day_ruot_cap"


def test_tieu_hoa_ibs_scenario():
    _, _, extracted, _, conc = _run_text_query(
        "đau quặn bụng đỡ sau đi tiêu, đầy hơi, táo bón xen tiêu chảy kéo dài 4 tuần"
    )
    assert {
        "dau_bung",
        "dau_giam_sau_di_tieu",
        "day_chuong_bung",
        "tao_bon",
        "tieu_chay",
        "trieu_chung_tren_4_tuan",
    } <= set(extracted.keys())
    assert conc.insufficient_evidence is False
    assert conc.diseases[0].fact_id == "hoi_chung_ruot_kich_thich"


def test_tieu_hoa_gastritis_scenario():
    _, _, extracted, _, conc = _run_text_query(
        "đau bụng, khó tiêu, đầy chướng bụng, nhanh no, buồn nôn"
    )
    assert {"dau_bung", "kho_tieu", "day_chuong_bung", "nhanh_no", "buon_non"} <= set(
        extracted.keys()
    )
    assert conc.insufficient_evidence is False
    assert conc.diseases[0].fact_id == "viem_da_day"


def test_new_red_flags_trigger_correctly():
    # Xuất huyết tiêu hóa (RF_03)
    _, _, _, fc_bleed, _ = _run_text_query("nôn ra máu, đi ngoài phân đen")
    assert any(rf.red_flag.id == "RF_03" for rf in fc_bleed.red_flags)

    # Đau bụng/ngực dữ dội đột ngột (RF_11)
    _, _, _, fc_pain, _ = _run_text_query("đau bụng dữ dội đột ngột")
    assert any(rf.red_flag.id == "RF_11" for rf in fc_pain.red_flags)

    # Đau đầu cực kỳ dữ dội đột ngột (RF_10)
    _, _, _, fc_head, _ = _run_text_query("đau đầu cực kỳ dữ dội")
    assert any(rf.red_flag.id == "RF_10" for rf in fc_head.red_flags)

    # Lú lẫn đột ngột (RF_12) & Không kích hoạt nhầm RF_08
    _, _, _, fc_conf, _ = _run_text_query("đột nhiên lú lẫn")
    rf_ids_conf = {rf.red_flag.id for rf in fc_conf.red_flags}
    assert "RF_12" in rf_ids_conf
    assert "RF_08" not in rf_ids_conf

    # Mất thị lực kích hoạt RF_13; hoa mắt tiền triệu migraine KHÔNG kích hoạt RF_13
    _, _, _, fc_vis, _ = _run_text_query("mất thị lực")
    assert any(rf.red_flag.id == "RF_13" for rf in fc_vis.red_flags)
    _, _, _, fc_aura, _ = _run_text_query("hoa mắt")
    assert not any(rf.red_flag.id == "RF_13" for rf in fc_aura.red_flags)

    # Chấn thương đầu đứng một mình kích hoạt RF_07
    _, _, _, fc_head_inj, _ = _run_text_query("té ngã chấn thương đầu")
    assert any(rf.red_flag.id == "RF_07" for rf in fc_head_inj.red_flags)
