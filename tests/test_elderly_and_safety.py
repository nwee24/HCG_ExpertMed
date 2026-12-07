"""Kiểm thử 16 câu dài giọng người lớn tuổi/khẩu ngữ phủ đủ 15 bệnh và an toàn cấp cứu."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.inference_engine import apply_extracted_symptoms, conclude, forward_chain
from app.knowledge_loader import load_and_validate
from app.main import create_app
from app.symptom_extractor import SymptomExtractor
from app.working_memory import WorkingMemory

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
ELDERLY_FILE = Path(__file__).resolve().parent / "nlp_elderly_cases.json"


def test_nlp_elderly_cases_end_to_end(monkeypatch):
    monkeypatch.setenv("EXPERTMED_INCLUDE_DRAFT", "1")
    kb, res = load_and_validate(KNOWLEDGE_DIR, strict=True)
    assert res.errors == []

    extractor = SymptomExtractor(
        kb.symptoms.values(), nlp_config=kb.nlp, out_of_scope=kb.out_of_scope
    )
    client = TestClient(create_app(knowledge_dir=KNOWLEDGE_DIR))
    cases = json.loads(ELDERLY_FILE.read_text(encoding="utf-8"))["cases"]
    assert len(cases) >= 15

    for case in cases:
        analysis = extractor.analyze(case["text"])
        confirmed = analysis.confirmed_symptoms

        for sid, expected_cf in case.get("expected_confirmed", {}).items():
            assert confirmed.get(sid) == expected_cf, (
                f"[{case['id']}] expected {sid}={expected_cf}, got {confirmed}"
            )
        if case.get("expected_confirmed") == {}:
            assert confirmed == {}, f"[{case['id']}] expected empty, got {confirmed}"

        for forb_s in case.get("forbidden_symptoms", []):
            assert forb_s not in confirmed, f"[{case['id']}] forbidden symptom {forb_s}: {confirmed}"

        suggested_ids = {i.symptom_id for i in analysis.items if i.status == "suggested"}
        for forb_sug in case.get("forbid_suggested_symptoms", []):
            assert forb_sug not in suggested_ids, (
                f"[{case['id']}] forbidden suggestion {forb_sug}: {analysis.items}"
            )

        if case.get("expect_vague_notice") is True:
            assert analysis.vague_notice is not None, case["id"]
        if case.get("expect_third_person") is True:
            assert analysis.third_person_notice is not None, case["id"]

        # Chạy qua cả engine + API 2 pha (/api/extract -> /api/diagnose)
        r_ext = client.post("/api/extract", json={"text": case["text"]}).json()
        r_diag = client.post(
            "/api/diagnose",
            json={"text": case["text"], "confirmed_symptoms": r_ext["confirmed_symptoms"]},
        ).json()

        rf_ids_ext = {rf["red_flag"]["id"] for rf in r_ext["red_flags"]}
        rf_ids_diag = {rf["red_flag"]["id"] for rf in r_diag["red_flags"]}
        if "expected_red_flags" in case:
            expected_rf = set(case["expected_red_flags"])
            if expected_rf:
                assert expected_rf <= rf_ids_ext, f"[{case['id']}] extract missing RF {expected_rf}: {rf_ids_ext}"
                assert expected_rf <= rf_ids_diag, f"[{case['id']}] diagnose missing RF {expected_rf}: {rf_ids_diag}"
            else:
                assert rf_ids_diag == set(), f"[{case['id']}] unexpected RF: {rf_ids_diag}"

        disease_ids = [d["fact_id"] for d in r_diag["diseases"]]
        if "expected_top_disease" in case:
            assert disease_ids and disease_ids[0] == case["expected_top_disease"], (
                f"[{case['id']}] top={disease_ids[:3]}, expected={case['expected_top_disease']}"
            )
        if "expected_any_diseases" in case:
            assert set(case["expected_any_diseases"]) & set(disease_ids), (
                f"[{case['id']}] diseases={disease_ids}"
            )
        for forb_d in case.get("forbidden_diseases", []):
            assert forb_d not in disease_ids, f"[{case['id']}] forbidden disease {forb_d}: {disease_ids}"
        if case.get("expected_insufficient") is True:
            assert r_diag["insufficient_evidence"] is True, case["id"]


def test_dau_co_kho_tho_and_headache_required_for_migraine():
    kb, _ = load_and_validate(KNOWLEDGE_DIR, strict=True)
    ext = SymptomExtractor(kb.symptoms.values(), nlp_config=kb.nlp, out_of_scope=kb.out_of_scope)
    assert ext.extract("đâu có khó thở") == {"kho_tho": -1.0}

    wm = WorkingMemory()
    apply_extracted_symptoms(wm, {"buon_non": 1.0, "so_anh_sang": 1.0}, symptoms=kb.symptoms)
    fc = forward_chain(wm, kb.rules, kb.red_flags, include_draft=True, threshold=kb.config.premise_cf_threshold)
    conc = conclude(fc, kb.config)
    assert all(d.fact_id not in {"migraine", "dau_dau_cang_thang"} for d in conc.diseases)
