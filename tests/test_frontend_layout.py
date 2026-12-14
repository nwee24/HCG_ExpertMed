from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app


ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = ROOT_DIR / "frontend"


def test_frontend_static_assets_and_routes():
    client = TestClient(app)
    for url in [
        "/",
        "/admin",
        "/static/tokens.css",
        "/static/style.css",
        "/static/icons.svg",
        "/static/theme.js",
        "/static/app.js",
        "/static/admin.js",
        "/static/fonts/Inter-vietnamese.woff2",
        "/static/fonts/Inter-latin.woff2",
    ]:
        resp = client.get(url)
        assert resp.status_code == 200, f"Route {url} trả về {resp.status_code}"

    sym_resp = client.get("/api/symptoms")
    assert sym_resp.status_code == 200
    syms = sym_resp.json()["symptoms"]
    assert len(syms) > 0
    assert all(isinstance(s.get("short_name"), str) and 1 <= len(s["short_name"]) <= 24 for s in syms)


def test_responsive_breakpoints_and_design_rules():
    css = (FRONTEND_DIR / "style.css").read_text(encoding="utf-8")
    for expected in [
        "@media (min-width: 640px)",
        "@media (min-width: 1024px)",
        "@media (max-width: 639px)",
        "@media (hover: hover)",
        "@media print",
        "max-width: 720px",
        "max-width: 1200px",
        "max-width: 1400px",
        "max-width: 70ch",
        "minmax(0, 1fr) 360px",
        "repeat(auto-fill, minmax(180px, 1fr))",
        "height: 48px",
    ]:
        assert expected in css, f"Thiếu quy tắc bố cục {expected} trong style.css"

    index_html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    admin_html = (FRONTEND_DIR / "admin.html").read_text(encoding="utf-8")
    for html in (index_html, admin_html):
        assert 'lang="vi"' in html
        assert "Bỏ qua tới nội dung chính" in html
        assert "/static/theme.js" in html
        assert 'data-theme-option="light"' in html
        assert 'data-theme-option="dark"' in html
        assert 'data-theme-option="auto"' in html

    assert "Hôm nay" in index_html and "bạn thấy thế nào?" in index_html
    assert 'id="summarySidebar"' in index_html
    assert 'id="howItWorksDialog"' in index_html
    assert "illus-hero-medical" in index_html
    assert 'id="ruleDrawer"' in admin_html
    assert 'scope="col"' in admin_html

    icons_svg = (FRONTEND_DIR / "icons.svg").read_text(encoding="utf-8")
    for illus_id in ("illus-hero-medical", "illus-medical-empty", "illus-medical-badge"):
        assert f'id="{illus_id}"' in icons_svg

    raw_syms = json.loads((ROOT_DIR / "knowledge" / "symptoms.json").read_text(encoding="utf-8"))["symptoms"]
    assert all(1 <= len(s["short_name"]) <= 24 for s in raw_syms)


def test_frontend_js_avoids_innerhtml():
    for js_name in ("app.js", "admin.js", "theme.js"):
        content = (FRONTEND_DIR / js_name).read_text(encoding="utf-8")
        assert "innerHTML" not in content, f"Phát hiện innerHTML trong {js_name}"


def test_step2_quick_add_panel_present_and_bounded():
    index_html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    css = (FRONTEND_DIR / "style.css").read_text(encoding="utf-8")
    app_js = (FRONTEND_DIR / "app.js").read_text(encoding="utf-8")

    sidebar_pos = index_html.find('id="summarySidebar"')
    content_pos = index_html.find('id="sidebarContent"')
    add_card_pos = index_html.find('id="step2AddCard"')
    assert sidebar_pos != -1 and content_pos != -1 and add_card_pos != -1
    assert sidebar_pos < content_pos < add_card_pos
    assert "Bổ sung triệu chứng còn thiếu" in index_html
    assert 'id="step2SymptomSearch"' in index_html
    assert 'id="step2GroupTabs"' in index_html
    assert 'id="step2SymptomList"' in index_html

    assert ".step2-picker-scroll" in css
    assert "max-height: 280px" in css
    assert "overflow-y: auto" in css
    assert "expandConfirmedImplies" in app_js
    assert "renderStep2AddChips" in app_js
