"""Router API quản trị tri thức (bảo vệ bằng mật khẩu env, rate-limit, ghi atomic + .bak)."""

import json
import os
import re
import secrets
import shutil
import tempfile
import threading
import time
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

from app.knowledge_loader import KnowledgeValidationError, load_and_validate
from app.routers.diagnose import DiagnoseRequest, DiagnoseResponse, build_diagnose_response
from app.runtime import AppRuntime
from app.schemas import ProductionRule
from app.working_memory import WorkingMemory
from app.inference_engine import apply_extracted_symptoms

router = APIRouter(prefix="/api/admin", tags=["admin"])

GROUP_NAME_RE = re.compile(r"^[a-z_]+$")
MAX_LOGIN_FAILS = 5
LOCK_WINDOW_SECONDS = 300.0

_WRITE_LOCK = threading.Lock()


class _LoginRateLimiter:
    """Giới hạn số lần đăng nhập sai trong RAM (tối đa 5 lần / 5 phút)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._failures: dict[str, list[float]] = {}

    def check_blocked(self, client_key: str) -> None:
        now = time.monotonic()
        with self._lock:
            recent = [
                ts for ts in self._failures.get(client_key, [])
                if now - ts < LOCK_WINDOW_SECONDS
            ]
            self._failures[client_key] = recent
            if len(recent) >= MAX_LOGIN_FAILS:
                raise HTTPException(
                    status_code=429,
                    detail="Bạn đã nhập sai mật khẩu quá 5 lần. Vui lòng thử lại sau 5 phút.",
                )

    def record_failure(self, client_key: str) -> None:
        now = time.monotonic()
        with self._lock:
            recent = [
                ts for ts in self._failures.get(client_key, [])
                if now - ts < LOCK_WINDOW_SECONDS
            ]
            recent.append(now)
            self._failures[client_key] = recent

    def reset(self, client_key: str) -> None:
        with self._lock:
            self._failures.pop(client_key, None)


_LOGIN_LIMITER = _LoginRateLimiter()


def reset_admin_rate_limiter() -> None:
    """Hỗ trợ kiểm thử đặt lại trạng thái giới hạn đăng nhập."""
    with _LOGIN_LIMITER._lock:
        _LOGIN_LIMITER._failures.clear()


def require_admin(
    request: Request,
    x_admin_password: Optional[str] = Header(default=None, alias="X-Admin-Password"),
) -> str:
    """Xác thực mật khẩu quản trị từ biến môi trường EXPERTMED_ADMIN_PASSWORD."""
    client_key = request.client.host if request.client else "unknown"
    _LOGIN_LIMITER.check_blocked(client_key)

    expected = os.getenv("EXPERTMED_ADMIN_PASSWORD", "")
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Chưa cấu hình biến môi trường EXPERTMED_ADMIN_PASSWORD.",
        )

    if not x_admin_password or not secrets.compare_digest(
        x_admin_password.encode("utf-8"), expected.encode("utf-8")
    ):
        _LOGIN_LIMITER.record_failure(client_key)
        raise HTTPException(status_code=401, detail="Sai mật khẩu quản trị.")

    _LOGIN_LIMITER.reset(client_key)
    return "admin"


class RuleCreateRequest(BaseModel):
    """Dữ liệu tạo mới một luật sản xuất trong nhóm bệnh."""

    group: str
    rule: ProductionRule


class RuleUpdateRequest(BaseModel):
    """Dữ liệu cập nhật một luật sản xuất."""

    rule: ProductionRule


class RuleStatusRequest(BaseModel):
    """Yêu cầu đổi trạng thái luật (draft <-> verified)."""

    status: Literal["draft", "verified"]


def _validate_group_name(runtime: AppRuntime, group: str) -> Path:
    """Kiểm tra tên nhóm khớp ^[a-z_]+$ và tồn tại thư mục thật (chống path traversal)."""
    if not GROUP_NAME_RE.match(group):
        raise HTTPException(status_code=400, detail="Tên nhóm không hợp lệ.")
    base_dir = runtime.knowledge_dir.resolve()
    target_dir = (base_dir / group).resolve()
    if target_dir.parent != base_dir or not target_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Không tìm thấy nhóm '{group}'.")
    rules_path = target_dir / "rules.json"
    if not rules_path.is_file():
        raise HTTPException(status_code=404, detail=f"Nhóm '{group}' thiếu rules.json.")
    return rules_path


def _atomic_update_group_rules(
    runtime: AppRuntime,
    group: str,
    mutator,
) -> dict:
    """Sửa file rules.json trên bản sao tạm để validate trước khi backup .bak và ghi atomic."""
    with _WRITE_LOCK:
        rules_path = _validate_group_name(runtime, group)
        raw_data = json.loads(rules_path.read_text(encoding="utf-8"))
        updated_data = mutator(raw_data)

        with tempfile.TemporaryDirectory() as tmpdir:
            temp_kb = Path(tmpdir) / "knowledge"
            shutil.copytree(runtime.knowledge_dir, temp_kb)
            temp_rules_path = temp_kb / group / "rules.json"
            temp_rules_path.write_text(
                json.dumps(updated_data, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            try:
                _, val_res = load_and_validate(temp_kb, strict=True)
            except KnowledgeValidationError as exc:
                raise HTTPException(
                    status_code=400,
                    detail={"message": "Dữ liệu luật không hợp lệ", "errors": exc.result.errors},
                ) from exc

        bak_path = rules_path.with_suffix(".json.bak")
        shutil.copy2(rules_path, bak_path)

        fd, tmp_file = tempfile.mkstemp(
            dir=str(rules_path.parent), prefix=".rules_", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(
                    json.dumps(updated_data, ensure_ascii=False, indent=2) + "\n"
                )
            os.replace(tmp_file, rules_path)
        finally:
            if os.path.exists(tmp_file):
                os.remove(tmp_file)

        runtime.reload_kb()
        return {"validation": val_res.model_dump(), "backup": bak_path.name}


def _find_rule_group(runtime: AppRuntime, rule_id: str) -> str:
    for r in runtime.kb.rules:
        if r.id == rule_id and r.group:
            return r.group
    raise HTTPException(status_code=404, detail=f"Không tìm thấy luật '{rule_id}'.")


@router.post("/login")
def admin_login(_: str = Depends(require_admin)) -> dict:
    """Kiểm tra mật khẩu quản trị."""
    return {"status": "ok", "authenticated": True}


@router.get("/rules")
def admin_list_rules(
    request: Request,
    group: Optional[str] = None,
    status: Optional[Literal["draft", "verified"]] = None,
    _: str = Depends(require_admin),
) -> dict:
    """Liệt kê luật theo nhóm hoặc trạng thái cho trang quản trị."""
    runtime: AppRuntime = request.app.state.runtime
    if group is not None:
        _validate_group_name(runtime, group)
    rules = [
        r.model_dump(by_alias=True)
        for r in runtime.kb.rules
        if (group is None or r.group == group)
        and (status is None or r.status == status)
    ]
    return {"rules": rules, "total": len(rules)}


@router.post("/rules")
def admin_create_rule(
    req: RuleCreateRequest,
    request: Request,
    _: str = Depends(require_admin),
) -> dict:
    """Thêm luật mới (mặc định ép về draft), validate và tạo .bak."""
    runtime: AppRuntime = request.app.state.runtime
    new_rule_dict = req.rule.model_dump(by_alias=True, exclude={"group"})
    new_rule_dict["status"] = "draft"

    def mutator(data: dict) -> dict:
        data["rules"].append(new_rule_dict)
        return data

    info = _atomic_update_group_rules(runtime, req.group, mutator)
    return {"status": "created", "rule_id": req.rule.id, **info}


@router.put("/rules/{rule_id}")
def admin_update_rule(
    rule_id: str,
    req: RuleUpdateRequest,
    request: Request,
    _: str = Depends(require_admin),
) -> dict:
    """Cập nhật nội dung luật theo rule_id, validate và tạo .bak."""
    runtime: AppRuntime = request.app.state.runtime
    if req.rule.id != rule_id:
        raise HTTPException(
            status_code=400, detail="ID trong nội dung luật phải khớp đường dẫn."
        )
    group = _find_rule_group(runtime, rule_id)
    updated_dict = req.rule.model_dump(by_alias=True, exclude={"group"})

    def mutator(data: dict) -> dict:
        for idx, item in enumerate(data["rules"]):
            if item.get("id") == rule_id:
                data["rules"][idx] = updated_dict
                return data
        raise HTTPException(status_code=404, detail=f"Không tìm thấy luật '{rule_id}'.")

    info = _atomic_update_group_rules(runtime, group, mutator)
    return {"status": "updated", "rule_id": rule_id, **info}


@router.patch("/rules/{rule_id}/status")
def admin_change_rule_status(
    rule_id: str,
    req: RuleStatusRequest,
    request: Request,
    _: str = Depends(require_admin),
) -> dict:
    """Chuyển trạng thái một luật giữa draft và verified."""
    runtime: AppRuntime = request.app.state.runtime
    group = _find_rule_group(runtime, rule_id)

    def mutator(data: dict) -> dict:
        for item in data["rules"]:
            if item.get("id") == rule_id:
                item["status"] = req.status
                return data
        raise HTTPException(status_code=404, detail=f"Không tìm thấy luật '{rule_id}'.")

    info = _atomic_update_group_rules(runtime, group, mutator)
    return {"status": "ok", "rule_id": rule_id, "new_status": req.status, **info}


@router.post("/groups/{group}/approve")
def admin_approve_group(
    group: str,
    request: Request,
    _: str = Depends(require_admin),
) -> dict:
    """Duyệt cả nhóm sang verified sau khi kiểm tra validate toàn bộ KB đạt 0 error."""
    runtime: AppRuntime = request.app.state.runtime
    _, pre_val = load_and_validate(runtime.knowledge_dir, strict=False)
    if not pre_val.is_valid:
        raise HTTPException(
            status_code=400,
            detail={"message": "Cơ sở tri thức còn lỗi, không thể duyệt", "errors": pre_val.errors},
        )

    def mutator(data: dict) -> dict:
        for item in data["rules"]:
            item["status"] = "verified"
        return data

    info = _atomic_update_group_rules(runtime, group, mutator)
    return {"status": "approved", "group": group, **info}


@router.delete("/rules/{rule_id}")
def admin_delete_draft_rule(
    rule_id: str,
    request: Request,
    _: str = Depends(require_admin),
) -> dict:
    """Xóa một luật đang ở trạng thái draft (không cho xóa luật verified)."""
    runtime: AppRuntime = request.app.state.runtime
    group = _find_rule_group(runtime, rule_id)
    target = next((r for r in runtime.kb.rules if r.id == rule_id), None)
    if target and target.status == "verified":
        raise HTTPException(
            status_code=400,
            detail="Không thể xóa luật đã verified; hãy chuyển về draft trước.",
        )

    def mutator(data: dict) -> dict:
        before = len(data["rules"])
        data["rules"] = [item for item in data["rules"] if item.get("id") != rule_id]
        if len(data["rules"]) == before:
            raise HTTPException(status_code=404, detail=f"Không tìm thấy luật '{rule_id}'.")
        return data

    info = _atomic_update_group_rules(runtime, group, mutator)
    return {"status": "deleted", "rule_id": rule_id, **info}


@router.get("/knowledge/validate")
def admin_validate_knowledge(
    request: Request,
    _: str = Depends(require_admin),
) -> dict:
    """Kiểm tra toàn bộ cơ sở tri thức và trả về errors/warnings."""
    runtime: AppRuntime = request.app.state.runtime
    _, result = load_and_validate(runtime.knowledge_dir, strict=False)
    return result.model_dump()


@router.post("/test-infer", response_model=DiagnoseResponse)
def admin_test_infer(
    req: DiagnoseRequest,
    request: Request,
    _: str = Depends(require_admin),
) -> DiagnoseResponse:
    """Chạy thử suy diễn trong sandbox quản trị (mặc định bật luật draft)."""
    runtime: AppRuntime = request.app.state.runtime
    kb = runtime.kb
    unknown_syms = [sid for sid in req.selected_symptoms if sid not in kb.symptoms]
    if unknown_syms:
        raise HTTPException(
            status_code=422,
            detail=f"Triệu chứng không hợp lệ: {', '.join(unknown_syms)}",
        )
    include_draft = True if req.include_draft is None else req.include_draft
    extracted = runtime.extractor.extract(req.text) if req.text.strip() else {}
    combined_input = dict(extracted)
    for sid in req.selected_symptoms:
        combined_input[sid] = 1.0

    wm = WorkingMemory()
    apply_extracted_symptoms(wm, combined_input, symptoms=kb.symptoms)
    return build_diagnose_response(
        runtime=runtime,
        session_id="admin-sandbox",
        wm=wm,
        extracted=combined_input,
        include_draft=include_draft,
    )
