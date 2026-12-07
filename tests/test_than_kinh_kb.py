"""Kiểm thử cơ sở tri thức thật nhóm than_kinh và nguyên tắc triệu chứng chung."""

from pathlib import Path

from app.inference_engine import (
    apply_extracted_symptoms,
    backward_next_question,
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


def test_than_kinh_loaded_valid_without_warnings():
    kb, result = load_and_validate(KNOWLEDGE_DIR, strict=True)
    assert result.is_valid is True
    assert result.errors == []
    assert "than_kinh" in kb.groups
    stats_out = format_stats(kb)
    assert "than_kinh: tổng 10 luật (core: 4, support: 4, negative: 2 | draft: 10, verified: 0)" in stats_out
    rules_out = format_group_rules(kb, group="than_kinh")
    assert "[R_TK_MIG_01]" in rules_out
    assert "[R_TK_MN_01]" in rules_out


def test_than_kinh_migraine_scenario():
    _, _, extracted, _, conc = _run_text_query(
        "đau một bên đầu kiểu mạch đập, buồn nôn, sợ ánh sáng"
    )
    assert {
        "dau_mot_ben_dau",
        "dau_kieu_mach_dap",
        "dau_dau",
        "buon_non",
        "so_anh_sang",
    } <= set(extracted.keys())
    assert conc.insufficient_evidence is False
    assert conc.diseases[0].fact_id == "migraine"


def test_than_kinh_tension_headache_scenario():
    _, _, extracted, _, conc = _run_text_query(
        "đau hai bên đầu như bị siết chặt, vẫn sinh hoạt bình thường"
    )
    assert {
        "dau_hai_ben_dau",
        "dau_dau",
        "dau_ep_siet_dau",
        "van_sinh_hoat_binh_thuong",
    } <= set(extracted.keys())
    assert conc.insufficient_evidence is False
    assert conc.diseases[0].fact_id == "dau_dau_cang_thang"


def test_than_kinh_vertigo_scenario():
    _, _, extracted, _, conc = _run_text_query("chóng mặt quay cuồng khi xoay đầu")
    assert extracted == {"chong_mat_quay_cuong": 1.0}
    assert conc.insufficient_evidence is False
    assert conc.diseases[0].fact_id == "chong_mat_tien_dinh"


def test_than_kinh_insomnia_scenario():
    _, _, extracted, _, conc = _run_text_query(
        "khó ngủ, thức giấc nhiều lần, mệt ban ngày"
    )
    assert {"mat_ngu", "thuc_giac_ban_dem", "cau_gat_ban_ngay"} <= set(extracted.keys())
    assert conc.insufficient_evidence is False
    assert conc.diseases[0].fact_id == "benh_mat_ngu"


def test_than_kinh_khong_ngu_duoc_exception_not_negated():
    kb, wm, extracted, fc, conc = _run_text_query("tôi không ngủ được")
    assert extracted == {"mat_ngu": 1.0}
    assert conc.insufficient_evidence is False
    assert conc.diseases[0].fact_id == "benh_mat_ngu"
    # Chỉ mới có 1 triệu chứng, chưa chạm ngưỡng dừng 0.8 -> hỏi thêm triệu chứng ban ngày
    assert should_stop_asking(wm, fc.diseases, kb.config) is False


def test_than_kinh_bare_headache_does_not_conclude_confidently():
    kb, wm, extracted, fc, conc = _run_text_query("tôi đau đầu")
    assert extracted == {"dau_dau": 1.0}
    assert conc.insufficient_evidence is True
    assert conc.diseases == []
    assert should_stop_asking(wm, fc.diseases, kb.config) is False
    # Suy diễn lùi vẫn chọn câu hỏi phân biệt bệnh đau đầu dựa trên typical_symptoms
    next_q = backward_next_question(
        wm, kb.rules, kb.frames, kb.symptoms, fc.diseases, kb.config, include_draft=True
    )
    assert next_q is not None
    assert next_q.symptom_id in {
        "dau_mot_ben_dau",
        "dau_hai_ben_dau",
        "dau_kieu_mach_dap",
        "dau_ep_siet_dau",
        "buon_non",
        "so_anh_sang",
    }
