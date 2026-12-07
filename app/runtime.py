"""Quản lý trạng thái runtime của ứng dụng ExpertMed (tri thức, bộ trích xuất, session)."""

import os
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from app.knowledge_loader import load_and_validate
from app.schemas import KnowledgeBase, ValidationResult
from app.session_store import SessionStore
from app.symptom_extractor import SymptomExtractor

DEFAULT_KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
DISCLAIMER_TEXT = (
    "Kết quả chỉ mang tính tham khảo, không thay thế bác sĩ và không kê đơn/liều thuốc."
)


def is_draft_enabled() -> bool:
    """Kiểm tra biến môi trường cho phép dùng luật draft hay không (mặc định tắt)."""
    return os.getenv("EXPERTMED_INCLUDE_DRAFT", "0").strip() == "1"


class AppRuntime:
    """Lưu trữ tri thức đã nạp, bộ trích xuất triệu chứng và kho session dùng chung."""

    def __init__(
        self,
        knowledge_dir: Optional[Path] = None,
        session_store: Optional[SessionStore] = None,
        clock: Optional[Callable[[], float]] = None,
    ) -> None:
        self.knowledge_dir = Path(knowledge_dir) if knowledge_dir else DEFAULT_KNOWLEDGE_DIR
        self._lock = threading.RLock()
        self.clock: Callable[[], float] = clock or time.monotonic
        self.session_store = (
            session_store
            if session_store is not None
            else SessionStore(ttl_seconds=1800, max_sessions=1000, clock=self.clock)
        )
        self.kb: KnowledgeBase
        self.validation_result: ValidationResult
        self.extractor: SymptomExtractor
        self.reload_kb()

    def reload_kb(self) -> ValidationResult:
        """Nạp lại cơ sở tri thức từ đĩa một cách đồng bộ và an toàn."""
        with self._lock:
            kb, result = load_and_validate(self.knowledge_dir, strict=True)
            self.kb = kb
            self.validation_result = result
            self.extractor = SymptomExtractor(
                kb.symptoms.values(),
                nlp_config=kb.nlp,
                out_of_scope=kb.out_of_scope,
            )
            return result
