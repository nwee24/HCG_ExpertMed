"""Kiểm thử bộ giải thích (app/explainer.py)."""

from pathlib import Path

from app.explainer import build_explanation
from app.inference_engine import apply_extracted_symptoms, conclude, forward_chain
from app.knowledge_loader import load_and_validate
from app.symptom_extractor import SymptomExtractor
from app.working_memory import WorkingMemory

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"


def test_explainer_lists_core_support_negative_and_frame_details():
    kb, _ = load_and_validate(KNOWLEDGE_DIR, strict=True)
    extractor = SymptomExtractor(kb.symptoms.values())
    wm = WorkingMemory()
    extracted = extractor.extract("đau một bên đầu kiểu mạch đập, buồn nôn, sợ ánh sáng")
    apply_extracted_symptoms(wm, extracted, symptoms=kb.symptoms)

    fc = forward_chain(
        wm, kb.rules, kb.red_flags, include_draft=True, threshold=kb.config.premise_cf_threshold
    )
    conc = conclude(fc, kb.config)
    explanations = build_explanation(wm, kb, fc, conc)

    assert len(explanations) == 1
    exp = explanations[0]
    assert exp.disease_id == "migraine"
    assert exp.cf_percent == round(exp.cf * 100)
    assert exp.has_unverified_rules is True
    assert exp.unverified_label == "chưa kiểm duyệt"
    assert "luật lõi" in exp.summary_text
    assert "luật phụ" in exp.summary_text
    assert len(exp.danger_signs_emergency) > 0
    assert len(exp.danger_signs_urgent) > 0
    assert exp.inheritance_chain[-1] == "migraine"

    roles = {s.role for s in exp.steps}
    assert roles == {"core", "support"}
    for step in exp.steps:
        assert step.role_label in {"luật lõi", "luật phụ", "luật loại trừ", "luật trung gian"}
        assert step.role_label in step.summary
        assert step.unverified_label == "chưa kiểm duyệt"


def test_explainer_includes_intermediate_and_negative_rule_labels():
    kb, _ = load_and_validate(KNOWLEDGE_DIR, strict=True)
    wm = WorkingMemory()
    apply_extracted_symptoms(
        wm,
        {
            "nghet_chay_mui": 1.0,
            "hat_hoi": 1.0,
            "khoi_phat_dot_ngot": 1.0,
            "met_kiet_suc": 1.0,
        },
        symptoms=kb.symptoms,
    )
    fc = forward_chain(
        wm, kb.rules, kb.red_flags, include_draft=True, threshold=kb.config.premise_cf_threshold
    )
    conc = conclude(fc, kb.config)
    explanations = build_explanation(wm, kb, fc, conc)

    cam_lanh = next(e for e in explanations if e.disease_id == "cam_lanh")
    role_labels = {s.role_label for s in cam_lanh.steps}
    assert "luật lõi" in role_labels
    assert "luật loại trừ" in role_labels

    wm_resp = WorkingMemory()
    apply_extracted_symptoms(
        wm_resp,
        {"ho": 1.0, "co_dom": 1.0, "sot": 1.0},
        symptoms=kb.symptoms,
    )
    fc_resp = forward_chain(
        wm_resp, kb.rules, kb.red_flags, include_draft=True, threshold=kb.config.premise_cf_threshold
    )
    conc_resp = conclude(fc_resp, kb.config)
    exps_resp = build_explanation(wm_resp, kb, fc_resp, conc_resp)
    vpq = next(e for e in exps_resp if e.disease_id == "viem_phe_quan_cap")
    assert any(s.role_label == "luật trung gian" for s in vpq.steps)
