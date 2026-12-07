"""Kiểm thử 4 kịch bản demo của docs/design.md mục 6 qua FastAPI và đối chiếu scenarios.json."""

import json
import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.routers.admin import reset_admin_rate_limiter

REAL_KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
SCENARIOS_FILE = Path(__file__).resolve().parent / "scenarios.json"


def _temp_kb(tmp_path: Path) -> Path:
    dest = tmp_path / "knowledge"
    shutil.copytree(REAL_KNOWLEDGE_DIR, dest)
    return dest


def test_four_demo_scenarios_via_api_and_scenarios_json(tmp_path: Path, monkeypatch):
    reset_admin_rate_limiter()
    kb_dir = _temp_kb(tmp_path)
    monkeypatch.setenv("EXPERTMED_INCLUDE_DRAFT", "1")
    monkeypatch.setenv("EXPERTMED_ADMIN_PASSWORD", "demo-admin-pass")

    client = TestClient(create_app(knowledge_dir=kb_dir))

    # Kịch bản 1: Câu bẫy phủ định, ngoại lệ mất ngủ, ngoài phạm vi, không dấu
    assert client.post("/api/diagnose", json={"text": "tôi không bị sốt, không ho"}).json()["extracted"] == {
        "sot": -1.0,
        "ho": -1.0,
    }
    assert client.post("/api/diagnose", json={"text": "tôi không sốt nhưng ho"}).json()["extracted"] == {
        "sot": -1.0,
        "ho": 1.0,
    }
    r_mn = client.post("/api/diagnose", json={"text": "tôi không ngủ được"}).json()
    assert r_mn["extracted"] == {"mat_ngu": 1.0}
    assert r_mn["diseases"][0]["fact_id"] == "benh_mat_ngu"

    r_hungry = client.post("/api/diagnose", json={"text": "tôi đang đói"}).json()
    assert r_hungry["insufficient_evidence"] is True
    assert r_hungry["diseases"] == []

    # Kịch bản 2: Suy diễn tiến nhiều tầng + suy diễn lùi hỏi tiếp + gộp Frame
    r_resp = client.post("/api/diagnose", json={"text": "tôi bị sốt và ho"}).json()
    assert r_resp["insufficient_evidence"] is False
    assert {d["fact_id"] for d in r_resp["diseases"]} >= {"viem_phe_quan_cap", "viem_phoi"}
    assert r_resp["next_question"] is not None
    assert len(r_resp["explanation"][0]["danger_signs_urgent"]) > 0

    # Kịch bản 3: Cờ đỏ cấp cứu toàn cục & Ngoài phạm vi
    r_rf = client.post("/api/diagnose", json={"text": "thở dốc không nói được"}).json()
    assert any(rf["red_flag"]["id"] == "RF_01" for rf in r_rf["red_flags"])
    assert r_rf["red_flags"][0]["label"] == "chưa kiểm duyệt"

    r_out = client.post("/api/diagnose", json={"text": "tôi bị đau móng chân lạ"}).json()
    assert r_out["insufficient_evidence"] is True

    # Kịch bản 4: Trang quản trị (đăng nhập, validate, duyệt nhóm sang verified, chạy chế độ mặc định)
    headers = {"X-Admin-Password": "demo-admin-pass"}
    assert client.post("/api/admin/login", headers=headers).status_code == 200
    assert client.get("/api/admin/knowledge/validate", headers=headers).json()["is_valid"] is True
    assert client.post("/api/admin/groups/than_kinh/approve", headers=headers).status_code == 200

    monkeypatch.setenv("EXPERTMED_INCLUDE_DRAFT", "0")
    r_ver = client.post(
        "/api/diagnose",
        json={"text": "đau một bên đầu kiểu mạch đập, buồn nôn, sợ ánh sáng"},
    ).json()
    assert r_ver["diseases"][0]["fact_id"] == "migraine"
    assert r_ver["uses_unverified_rules"] is False

    # Đối chiếu toàn bộ scenarios.json qua /api/diagnose
    monkeypatch.setenv("EXPERTMED_INCLUDE_DRAFT", "1")
    scenarios = json.loads(SCENARIOS_FILE.read_text(encoding="utf-8"))["scenarios"]
    for sc in scenarios:
        res = client.post("/api/diagnose", json={"text": sc["text"]}).json()
        d_ids = [d["fact_id"] for d in res["diseases"]]
        rf_ids = {rf["red_flag"]["id"] for rf in res["red_flags"]}
        if "expected_top_disease" in sc:
            assert d_ids and d_ids[0] == sc["expected_top_disease"], sc["id"]
        if "expected_insufficient" in sc:
            assert res["insufficient_evidence"] is sc["expected_insufficient"], sc["id"]
        for forb in sc.get("forbidden_diseases", []):
            assert forb not in d_ids, sc["id"]
        for erf in sc.get("expected_red_flags", []):
            assert erf in rf_ids, sc["id"]
