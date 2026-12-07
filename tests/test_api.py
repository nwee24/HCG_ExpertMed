"""Kiểm thử toàn bộ FastAPI endpoints bằng TestClient trên thư mục tạm."""

import shutil
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.routers.admin import reset_admin_rate_limiter
from app.session_store import SessionStore

REAL_KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"


def _make_temp_kb(tmp_path: Path) -> Path:
    dest = tmp_path / "knowledge"
    shutil.copytree(REAL_KNOWLEDGE_DIR, dest)
    return dest


def test_public_health_symptoms_groups_and_cors(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("EXPERTMED_INCLUDE_DRAFT", raising=False)
    app = create_app(knowledge_dir=_make_temp_kb(tmp_path))
    client = TestClient(app)

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    data = r_health.json()
    assert data["groups_count"] == 4
    assert data["diseases_count"] == 15
    assert data["include_draft_env"] is False

    r_sym = client.get("/api/symptoms")
    assert r_sym.status_code == 200
    assert len(r_sym.json()["symptoms"]) >= 70

    r_grp = client.get("/api/groups")
    assert r_grp.status_code == 200
    assert {g["group_id"] for g in r_grp.json()["groups"]} == {
        "da",
        "ho_hap",
        "than_kinh",
        "tieu_hoa",
    }

    # CORS không mở "*"
    r_opt = client.options(
        "/api/health",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert r_opt.headers.get("access-control-allow-origin") != "*"


def test_diagnose_draft_env_off_vs_on_and_validation_errors(tmp_path: Path, monkeypatch):
    kb_dir = _make_temp_kb(tmp_path)
    monkeypatch.delenv("EXPERTMED_INCLUDE_DRAFT", raising=False)
    client = TestClient(create_app(knowledge_dir=kb_dir))

    # Khi EXPERTMED_INCLUDE_DRAFT chưa bật, người dùng gửi include_draft=true vẫn bị khóa ở verified
    r_off = client.post(
        "/api/diagnose",
        json={"text": "nghẹt mũi, hắt hơi", "include_draft": True},
    )
    assert r_off.status_code == 200
    body_off = r_off.json()
    assert body_off["diseases"] == []
    assert body_off["insufficient_evidence"] is True
    assert "tham khảo" in body_off["disclaimer"]

    # Quá độ dài 2000 ký tự -> 422
    r_long = client.post("/api/diagnose", json={"text": "a" * 2001})
    assert r_long.status_code == 422

    # Triệu chứng không hợp lệ -> 422
    r_bad_sym = client.post("/api/diagnose", json={"selected_symptoms": ["khong_ton_tai"]})
    assert r_bad_sym.status_code == 422

    # Bật EXPERTMED_INCLUDE_DRAFT=1 -> chạy draft và gắn nhãn "chưa kiểm duyệt"
    monkeypatch.setenv("EXPERTMED_INCLUDE_DRAFT", "1")
    client_draft = TestClient(create_app(knowledge_dir=kb_dir))
    r_on = client_draft.post(
        "/api/diagnose",
        json={"text": "đau một bên đầu kiểu mạch đập, buồn nôn, sợ ánh sáng"},
    )
    assert r_on.status_code == 200
    body_on = r_on.json()
    assert body_on["uses_unverified_rules"] is True
    assert body_on["unverified_label"] == "chưa kiểm duyệt"
    assert body_on["diseases"][0]["fact_id"] == "migraine"
    assert body_on["explanation"][0]["steps"][0]["role_label"] in {
        "luật lõi",
        "luật phụ",
        "luật loại trừ",
        "luật trung gian",
    }


def test_session_answer_ttl_expiration_and_max_sessions(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("EXPERTMED_INCLUDE_DRAFT", "1")
    now = [100.0]

    def fake_clock() -> float:
        return now[0]

    store = SessionStore(ttl_seconds=60, max_sessions=2, clock=fake_clock)
    app = create_app(knowledge_dir=_make_temp_kb(tmp_path), session_store=store, clock=fake_clock)
    client = TestClient(app)

    r1 = client.post("/api/diagnose", json={"text": "nghẹt mũi, hắt hơi"})
    assert r1.status_code == 200
    sid1 = r1.json()["session_id"]
    next_q = r1.json()["next_question"]
    assert next_q is not None

    # Trả lời câu hỏi hợp lệ
    r_ans = client.post(
        f"/api/session/{sid1}/answer",
        json={"symptom_id": next_q["symptom_id"], "answer": "yes"},
    )
    assert r_ans.status_code == 200

    # Kết thúc sớm
    r_fin = client.post(f"/api/session/{sid1}/answer", json={"finish": True})
    assert r_fin.status_code == 200
    assert r_fin.json()["should_stop"] is True

    # Trần max_sessions=2: tạo thêm 2 session sau đó sẽ đẩy session cũ nhất (sid1) ra -> 404
    now[0] += 1.0
    r2 = client.post("/api/diagnose", json={"text": "tôi đau đầu"})
    now[0] += 1.0
    r3 = client.post("/api/diagnose", json={"text": "tôi bị ngứa"})
    assert r2.status_code == 200 and r3.status_code == 200
    r_evicted = client.post(f"/api/session/{sid1}/answer", json={"finish": True})
    assert r_evicted.status_code == 404

    # Hết hạn TTL -> 404
    sid3 = r3.json()["session_id"]
    now[0] += 61.0
    r_exp = client.post(f"/api/session/{sid3}/answer", json={"finish": True})
    assert r_exp.status_code == 404


def test_admin_auth_rate_limit_path_traversal_and_atomic_write(tmp_path: Path, monkeypatch):
    reset_admin_rate_limiter()
    kb_dir = _make_temp_kb(tmp_path)
    monkeypatch.setenv("EXPERTMED_ADMIN_PASSWORD", "mat-khau-thu-nghiem-123")
    client = TestClient(create_app(knowledge_dir=kb_dir))

    # Sai mật khẩu 5 lần -> 401, lần 6 -> 429
    for _ in range(5):
        r_bad = client.post("/api/admin/login", headers={"X-Admin-Password": "sai"})
        assert r_bad.status_code == 401
    r_locked = client.post("/api/admin/login", headers={"X-Admin-Password": "sai"})
    assert r_locked.status_code == 429

    # Reset limiter và đăng nhập đúng
    reset_admin_rate_limiter()
    headers = {"X-Admin-Password": "mat-khau-thu-nghiem-123"}
    assert client.post("/api/admin/login", headers=headers).status_code == 200

    # Path traversal bị chặn 400
    assert client.get("/api/admin/rules?group=../app", headers=headers).status_code == 400
    assert client.get("/api/admin/rules?group=khong_co", headers=headers).status_code == 404

    # Validate & Test-infer sandbox
    assert client.get("/api/admin/knowledge/validate", headers=headers).json()["is_valid"] is True
    r_sb = client.post(
        "/api/admin/test-infer",
        headers=headers,
        json={"text": "da nhờn nhiều mụn đầu đen"},
    )
    assert r_sb.status_code == 200
    assert r_sb.json()["diseases"][0]["fact_id"] == "acne"

    # Tạo luật mới (ép về draft), sửa, đổi trạng thái, xóa luật draft -> tạo .bak trên thư mục tạm
    new_rule = {
        "id": "R_DA_TEST_99",
        "name": "Luật thử nghiệm",
        "role": "support",
        "if": {"all": ["seo_sau_mun"], "any": [], "not": []},
        "then": {"type": "disease", "fact_id": "acne"},
        "cf": 0.4,
        "priority": 4,
        "source": {"title": "Acne - NHS", "url": "https://www.nhs.uk/conditions/acne/"},
        "evidence": "changes to your skin colour and texture",
        "status": "verified",
    }
    r_create = client.post(
        "/api/admin/rules",
        headers=headers,
        json={"group": "da", "rule": new_rule},
    )
    assert r_create.status_code == 200
    assert (kb_dir / "da" / "rules.json.bak").is_file()

    # Kiểm tra ép về draft
    r_list = client.get("/api/admin/rules?group=da", headers=headers).json()["rules"]
    created = next(item for item in r_list if item["id"] == "R_DA_TEST_99")
    assert created["status"] == "draft"

    # Đổi sang verified -> không cho xóa; đổi lại draft -> xóa được
    assert (
        client.patch(
            "/api/admin/rules/R_DA_TEST_99/status",
            headers=headers,
            json={"status": "verified"},
        ).status_code
        == 200
    )
    assert client.delete("/api/admin/rules/R_DA_TEST_99", headers=headers).status_code == 400
    assert (
        client.patch(
            "/api/admin/rules/R_DA_TEST_99/status",
            headers=headers,
            json={"status": "draft"},
        ).status_code
        == 200
    )
    assert client.delete("/api/admin/rules/R_DA_TEST_99", headers=headers).status_code == 200

    # Duyệt cả nhóm 'da' sang verified
    r_app = client.post("/api/admin/groups/da/approve", headers=headers)
    assert r_app.status_code == 200
    da_rules = client.get("/api/admin/rules?group=da", headers=headers).json()["rules"]
    assert all(r["status"] == "verified" for r in da_rules)
