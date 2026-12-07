"""Kiểm toán tự động cơ sở tri thức và bộ kịch bản chuẩn (C1 - C5)."""

import itertools
import json
from pathlib import Path

from app.inference_engine import apply_extracted_symptoms, conclude, forward_chain
from app.knowledge_loader import _compute_common_symptoms, load_and_validate
from app.symptom_extractor import SymptomExtractor
from app.working_memory import WorkingMemory

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
SCENARIOS_FILE = Path(__file__).resolve().parent / "scenarios.json"

MODIFIER_SYMPTOMS = {
    "khoi_phat_tu_tu",
    "khoi_phat_dot_ngot",
    "van_sinh_hoat_binh_thuong",
    "trieu_chung_tren_4_tuan",
    "nang_hon_khi_nam",
    "cau_gat_ban_ngay",
}


def test_c1_single_symptom_audit_no_common_or_modifier_concludes():
    kb, result = load_and_validate(KNOWLEDGE_DIR, strict=True)
    assert result.errors == []
    common = _compute_common_symptoms(kb.rules, set(kb.symptoms.keys()), kb.raw_frames)

    single_hits: list[tuple[str, str, float]] = []
    for sym_id in sorted(kb.symptoms.keys()):
        wm = WorkingMemory()
        apply_extracted_symptoms(wm, {sym_id: 1.0}, symptoms=kb.symptoms)
        fc = forward_chain(
            wm,
            kb.rules,
            kb.red_flags,
            include_draft=True,
            threshold=kb.config.premise_cf_threshold,
        )
        conc = conclude(fc, kb.config)
        for cand in conc.diseases:
            single_hits.append((sym_id, cand.fact_id, round(cand.cf, 4)))
            assert sym_id not in common, (
                f"C1 lỗi: triệu chứng chung '{sym_id}' đứng một mình vẫn ra bệnh '{cand.fact_id}' (CF={cand.cf})"
            )
            assert sym_id not in MODIFIER_SYMPTOMS, (
                f"C1 lỗi: triệu chứng điều chỉnh '{sym_id}' đứng một mình vẫn ra bệnh '{cand.fact_id}' (CF={cand.cf})"
            )

    assert len(single_hits) > 0


def test_c2_common_symptom_pairs_never_reach_high_confidence_top():
    kb, _ = load_and_validate(KNOWLEDGE_DIR, strict=True)
    common = sorted(_compute_common_symptoms(kb.rules, set(kb.symptoms.keys()), kb.raw_frames))

    for s1, s2 in itertools.combinations(common, 2):
        wm = WorkingMemory()
        apply_extracted_symptoms(wm, {s1: 1.0, s2: 1.0}, symptoms=kb.symptoms)
        fc = forward_chain(
            wm,
            kb.rules,
            kb.red_flags,
            include_draft=True,
            threshold=kb.config.premise_cf_threshold,
        )
        if fc.diseases:
            top = fc.diseases[0]
            assert top.cf < 0.8, (
                f"C2 lỗi: cặp triệu chứng chung ({s1}, {s2}) cho '{top.fact_id}' CF={top.cf} >= 0.8"
            )


def test_c3_all_scenarios_from_json():
    kb, _ = load_and_validate(KNOWLEDGE_DIR, strict=True)
    extractor = SymptomExtractor(kb.symptoms.values())
    scenarios = json.loads(SCENARIOS_FILE.read_text(encoding="utf-8"))["scenarios"]

    for sc in scenarios:
        wm = WorkingMemory()
        extracted = extractor.extract(sc["text"])
        apply_extracted_symptoms(wm, extracted, symptoms=kb.symptoms)
        fc = forward_chain(
            wm,
            kb.rules,
            kb.red_flags,
            include_draft=True,
            threshold=kb.config.premise_cf_threshold,
        )
        conc = conclude(fc, kb.config)
        disease_ids = [d.fact_id for d in conc.diseases]
        rf_ids = {rf.red_flag.id for rf in fc.red_flags}

        if "expected_insufficient" in sc:
            assert conc.insufficient_evidence is sc["expected_insufficient"], (
                f"[{sc['id']}] '{sc['text']}' -> insufficient={conc.insufficient_evidence}, diseases={disease_ids}"
            )
        if "expected_top_disease" in sc:
            assert disease_ids and disease_ids[0] == sc["expected_top_disease"], (
                f"[{sc['id']}] '{sc['text']}' -> top={disease_ids[:2]}, expected={sc['expected_top_disease']}"
            )
        if "expected_any_diseases" in sc:
            assert set(sc["expected_any_diseases"]) <= set(disease_ids), (
                f"[{sc['id']}] '{sc['text']}' -> diseases={disease_ids}, expected={sc['expected_any_diseases']}"
            )
        for forbidden in sc.get("forbidden_diseases", []):
            assert forbidden not in disease_ids, (
                f"[{sc['id']}] '{sc['text']}' vẫn chứa bệnh cấm '{forbidden}': {disease_ids}"
            )
        for expected_rf in sc.get("expected_red_flags", []):
            assert expected_rf in rf_ids, (
                f"[{sc['id']}] '{sc['text']}' thiếu red_flag '{expected_rf}': {rf_ids}"
            )
        for forbidden_rf in sc.get("forbidden_red_flags", []):
            assert forbidden_rf not in rf_ids, (
                f"[{sc['id']}] '{sc['text']}' kích hoạt nhầm red_flag '{forbidden_rf}': {rf_ids}"
            )


def test_c4_evidence_format_integrity():
    kb, _ = load_and_validate(KNOWLEDGE_DIR, strict=True)
    items = [("Rule", r.id, r.evidence) for r in kb.rules] + [
        ("RedFlag", rf.id, rf.evidence) for rf in kb.red_flags
    ]
    for kind, item_id, ev in items:
        ev_text = " ".join(ev) if isinstance(ev, list) else ev
        assert ev_text.strip(), f"{kind} '{item_id}' có evidence rỗng"
        assert "..." not in ev_text, f"{kind} '{item_id}' chứa '...'"
        assert " / " not in ev_text, f"{kind} '{item_id}' chứa ' / '"


def test_c5_knowledge_base_has_zero_errors():
    _, result = load_and_validate(KNOWLEDGE_DIR, strict=True)
    assert result.is_valid is True
    assert result.errors == []
