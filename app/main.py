"""Điểm vào ứng dụng FastAPI ExpertMed."""

import os
from pathlib import Path
from typing import Callable, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.routers import admin, diagnose
from app.runtime import AppRuntime
from app.session_store import SessionStore

DEFAULT_FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def _allowed_cors_origins() -> list[str]:
    """Đọc danh sách origin CORS hợp lệ từ env, không mở wildcard '*'."""
    raw = os.getenv(
        "EXPERTMED_CORS_ORIGINS",
        "http://127.0.0.1:8000,http://localhost:8000",
    )
    origins = [item.strip() for item in raw.split(",") if item.strip() and item.strip() != "*"]
    return origins or ["http://127.0.0.1:8000", "http://localhost:8000"]


def create_app(
    knowledge_dir: Optional[Path] = None,
    session_store: Optional[SessionStore] = None,
    clock: Optional[Callable[[], float]] = None,
    frontend_dir: Optional[Path] = None,
) -> FastAPI:
    """Khởi tạo ứng dụng FastAPI kèm runtime tri thức, CORS an toàn và static UI."""
    application = FastAPI(
        title="ExpertMed API",
        description="Hệ chuyên gia hỗ trợ sàng lọc triệu chứng và gợi ý bệnh ban đầu",
        version="1.0.0",
    )
    application.state.runtime = AppRuntime(
        knowledge_dir=knowledge_dir,
        session_store=session_store,
        clock=clock,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=_allowed_cors_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Admin-Password"],
    )

    application.include_router(diagnose.router)
    application.include_router(admin.router)

    ui_dir = Path(frontend_dir) if frontend_dir else DEFAULT_FRONTEND_DIR
    if ui_dir.is_dir():
        @application.get("/", include_in_schema=False)
        def serve_index() -> FileResponse:
            return FileResponse(ui_dir / "index.html")

        @application.get("/admin", include_in_schema=False)
        def serve_admin() -> FileResponse:
            return FileResponse(ui_dir / "admin.html")

        application.mount("/static", StaticFiles(directory=str(ui_dir)), name="static")

    return application


app = create_app()
