"""Kiểm thử nâng cấp NLP từ JSON (tests/nlp_cases.json), gợi ý chính tả và /api/extract."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.inference_engine import _check_red_flags, apply_extracted_symptoms
from app.knowledge_loader import load_and_validate
from app.main import create_app
from app.symptom_extractor import SymptomExtractor
from app.working_memory import WorkingMemory

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
NLP_CASES_FILE = Path(__file__).resolve().parent / "nlp_cases.json"


def test_nlp_cases_suite():
    kb, res = load_and_validate(KNOWLEDGE_DIR, strict=True)
    assert res.errors == []
    extractor = SymptomExtractor(
        kb.symptoms.values(), nlp_config=kb.nlp, out_of_scope=kb.out_of_scope
    )
    cases = json.loads(NLP_CASES_FILE.read_text(encoding="utf-8"))["cases"]
    assert len(cases) >= 60

    for case in cases:
        analysis = extractor.analyze(case["text"])
        confirmed = analysis.confirmed_symptoms

        for sym_id, expected_cf in case.get("expected_confirmed", {}).items():
            assert confirmed.get(sym_id) == expected_cf, (
                f"[{case['id']}] '{case['text']}' -> expected {sym_id}={expected_cf}, got {confirmed}"
            )
        if case.get("expected_confirmed") == {}:
            assert confirmed == {}, f"[{case['id']}] '{case['text']}' -> got {confirmed}"

        for forb in case.get("forbidden_symptoms", []):
            assert forb not in confirmed, (
                f"[{case['id']}] '{case['text']}' chứa triệu chứng cấm {forb}: {confirmed}"
            )

        for sym_id, expected_status in case.get("expected_statuses", {}).items():
            statuses = {item.status for item in analysis.items if item.symptom_id == sym_id}
            assert expected_status in statuses, (
                f"[{case['id']}] '{case['text']}' -> expected status '{expected_status}' for {sym_id}, got {analysis.items}"
            )

        if case.get("expect_out_of_scope") is True:
            assert analysis.out_of_scope_notice is not None, case["id"]
        elif case.get("expect_out_of_scope") is False:
            assert analysis.out_of_scope_notice is None, case["id"]

        if "expected_red_flags" in case or "forbidden_red_flags" in case:
            wm = WorkingMemory()
            apply_extracted_symptoms(wm, confirmed, symptoms=kb.symptoms)
            alerts = _check_red_flags(
                kb.red_flags, wm, threshold=kb.config.premise_cf_threshold
            )
            rf_ids = {a.red_flag.id for a in alerts}
            for erf in case.get("expected_red_flags", []):
                assert erf in rf_ids, f"[{case['id']}] thiếu red_flag {erf}: {rf_ids}"
            for frf in case.get("forbidden_red_flags", []):
                assert frf not in rf_ids, f"[{case['id']}] dính red_flag cấm {frf}: {rf_ids}"


def test_typo_suggestion_stays_unconfirmed_until_user_accepts(monkeypatch):
    kb, _ = load_and_validate(KNOWLEDGE_DIR, strict=True)
    extractor = SymptomExtractor(
        kb.symptoms.values(), nlp_config=kb.nlp, out_of_scope=kb.out_of_scope
    )
    # "quay cuồngg" (cùng 2 từ >= 4 ký tự) gần giống "quay cuồng" -> suggested (CF 0), KHÔNG vào confirmed_symptoms
    analysis = extractor.analyze("quay cuồngg")
    assert analysis.confirmed_symptoms == {}
    suggested = [i for i in analysis.items if i.status == "suggested"]
    assert any(i.symptom_id == "chong_mat_quay_cuong" and i.cf == 0.0 for i in suggested)


def test_extract_then_diagnose_two_phase_and_red_flag_asymmetric_safety(monkeypatch):
    monkeypatch.setenv("EXPERTMED_INCLUDE_DRAFT", "1")
    client = TestClient(create_app(knowledge_dir=KNOWLEDGE_DIR))

    # Pha 1: câu ngoài phạm vi đá bóng -> out_of_scope_notice
    r_oos = client.post("/api/extract", json={"text": "tôi đá bóng bị bầm tím diện rộng"}).json()
    assert r_oos["confirmed_symptoms"] == {}
    assert "chấn thương" in (r_oos["out_of_scope_notice"] or "")

    # Pha 1: red flag hiện NGAY ở bước extract, kể cả với lỗi gõ nhẹ ở từ red flag ("lệch miệngg")
    r_rf_typo = client.post("/api/extract", json={"text": "lệch miệngg"}).json()
    assert r_rf_typo["confirmed_symptoms"] == {}
    assert any(rf["red_flag"]["id"] == "RF_14" for rf in r_rf_typo["red_flags"])

    # Pha 1 -> Pha 2: user xác nhận danh sách sau bước 2 (ví dụ nhận "hình như hơi sốt" = 0.5)
    r_ext = client.post(
        "/api/extract",
        json={"text": "tôi bị sốt cao đột ngột, đau nhức người, ho khan"},
    ).json()
    assert r_ext["confirmed_symptoms"]["dau_nhuc_co_the"] == 1.0

    r_diag = client.post(
        "/api/diagnose",
        json={"confirmed_symptoms": r_ext["confirmed_symptoms"]},
    ).json()
    assert r_diag["diseases"][0]["fact_id"] == "cum_mua"
