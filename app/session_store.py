"""Kho lưu phiên suy diễn trong RAM theo session_id, an toàn đa luồng và giới hạn TTL."""

import secrets
import threading
import time
from typing import Callable, Optional

from pydantic import BaseModel

from app.working_memory import WorkingMemory


class SessionNotFoundError(KeyError):
    """Lỗi khi session_id không tồn tại hoặc đã bị dọn khỏi bộ nhớ."""


class SessionExpiredError(Exception):
    """Lỗi khi session đã quá thời gian sống (TTL)."""


class SessionData(BaseModel):
    """Dữ liệu trạng thái của một phiên hỏi đáp."""

    session_id: str
    wm: WorkingMemory
    include_draft: bool = False
    created_at: float
    last_accessed_at: float
    expires_at: float


class SessionStore:
    """Quản lý session trong RAM với khóa đồng bộ, TTL, đồng hồ tiêm được và trần max_sessions."""

    def __init__(
        self,
        ttl_seconds: int = 1800,
        max_sessions: int = 1000,
        clock: Optional[Callable[[], float]] = None,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds phải lớn hơn 0")
        if max_sessions <= 0:
            raise ValueError("max_sessions phải lớn hơn 0")

        self.ttl_seconds = ttl_seconds
        self.max_sessions = max_sessions
        self._clock: Callable[[], float] = clock or time.monotonic
        self._lock = threading.RLock()
        self._sessions: dict[str, SessionData] = {}

    def _generate_unique_id(self) -> str:
        """Sinh session_id ngẫu nhiên an toàn không đoán được."""
        while True:
            token = secrets.token_urlsafe(24)
            if token not in self._sessions:
                return token

    def cleanup_expired(self) -> int:
        """Dọn toàn bộ các phiên đã hết hạn tính tới thời điểm hiện tại."""
        with self._lock:
            now = self._clock()
            expired_ids = [
                sid
                for sid, session in self._sessions.items()
                if now >= session.expires_at
            ]
            for sid in expired_ids:
                del self._sessions[sid]
            return len(expired_ids)

    def create_session(
        self,
        wm: Optional[WorkingMemory] = None,
        include_draft: bool = False,
    ) -> SessionData:
        """Tạo phiên mới; dọn phiên hết hạn và giải phóng phiên cũ nhất nếu chạm trần."""
        with self._lock:
            self.cleanup_expired()
            if len(self._sessions) >= self.max_sessions:
                oldest_id = min(
                    self._sessions,
                    key=lambda sid: (
                        self._sessions[sid].last_accessed_at,
                        self._sessions[sid].created_at,
                    ),
                )
                del self._sessions[oldest_id]

            now = self._clock()
            session_id = self._generate_unique_id()
            session = SessionData(
                session_id=session_id,
                wm=wm if wm is not None else WorkingMemory(),
                include_draft=include_draft,
                created_at=now,
                last_accessed_at=now,
                expires_at=now + self.ttl_seconds,
            )
            self._sessions[session_id] = session
            return session

    def get_session(self, session_id: str) -> SessionData:
        """Lấy phiên theo session_id và gia hạn TTL; báo lỗi rõ nếu không có hoặc hết hạn."""
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                raise SessionNotFoundError(
                    f"Không tìm thấy phiên làm việc '{session_id}'."
                )

            now = self._clock()
            if now >= session.expires_at:
                del self._sessions[session_id]
                raise SessionExpiredError(
                    f"Phiên làm việc '{session_id}' đã hết hạn."
                )

            session.last_accessed_at = now
            session.expires_at = now + self.ttl_seconds
            return session

    def save_session(self, session: SessionData) -> None:
        """Cập nhật lại dữ liệu phiên đang hoạt động vào kho."""
        with self._lock:
            existing = self.get_session(session.session_id)
            now = self._clock()
            existing.wm = session.wm
            existing.include_draft = session.include_draft
            existing.last_accessed_at = now
            existing.expires_at = now + self.ttl_seconds

    def delete_session(self, session_id: str) -> bool:
        """Xóa thủ công một phiên nếu tồn tại."""
        with self._lock:
            return self._sessions.pop(session_id, None) is not None

    def __len__(self) -> int:
        with self._lock:
            return len(self._sessions)
