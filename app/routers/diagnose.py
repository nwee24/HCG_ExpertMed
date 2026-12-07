"""Router API chẩn đoán cho người dùng cuối."""

from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.explainer import DiseaseExplanation, build_explanation
from app.inference_engine import (
    BackwardQuestion,
    DiseaseCandidate,
    RedFlagAlert,
    _check_red_flags,
    apply_extracted_symptoms,
    apply_user_answer,
    backward_next_question,
    conclude,
    forward_chain,
    should_stop_asking,
)
from app.runtime import DISCLAIMER_TEXT, AppRuntime, is_draft_enabled
from app.session_store import SessionExpiredError, SessionNotFoundError
from app.symptom_extractor import ExtractedSymptom
from app.working_memory import WorkingMemory

router = APIRouter(prefix="/api", tags=["diagnose"])


class ExtractRequest(BaseModel):
    """Dữ liệu đầu vào pha 1: trích xuất và kiểm tra an toàn trước khi xác nhận."""

    text: str = Field(default="", max_length=2000)
    selected_symptoms: list[str] = Field(default_factory=list, max_length=50)


class ExtractResponse(BaseModel):
    """Kết quả pha 1 cho bước xác nhận triệu chứng của người dùng."""

    items: list[ExtractedSymptom] = Field(default_factory=list)
    confirmed_symptoms: dict[str, float] = Field(default_factory=dict)
    unrecognized_phrases: list[str] = Field(default_factory=list)
    out_of_scope_notice: Optional[str] = None
    vague_notice: Optional[str] = None
    third_person_notice: Optional[str] = None
    red_flags: list[RedFlagAlert] = Field(default_factory=list)
    disclaimer: str = DISCLAIMER_TEXT


class DiagnoseRequest(BaseModel):
    """Dữ liệu đầu vào khi người dùng bắt đầu phiên chẩn đoán."""

    text: str = Field(default="", max_length=2000)
    selected_symptoms: list[str] = Field(default_factory=list, max_length=50)
    confirmed_symptoms: Optional[dict[str, float]] = None
    include_draft: Optional[bool] = None


class AnswerRequest(BaseModel):
    """Dữ liệu trả lời một câu hỏi suy diễn lùi hoặc kết thúc sớm."""

    symptom_id: Optional[str] = Field(default=None, max_length=100)
    answer: Optional[Literal["yes", "no", "unknown"]] = None
    finish: bool = False


class DiagnoseResponse(BaseModel):
    """Kết quả trả về cho một lượt suy diễn tiến + lùi."""

    session_id: str
    extracted: dict[str, float]
    red_flags: list[RedFlagAlert]
    diseases: list[DiseaseCandidate]
    insufficient_evidence: bool
    message: Optional[str] = None
    next_question: Optional[BackwardQuestion] = None
    should_stop: bool = False
    asked_count: int = 0
    uses_unverified_rules: bool = False
    unverified_label: Optional[str] = None
    explanation: list[DiseaseExplanation] = Field(default_factory=list)
    out_of_scope_notice: Optional[str] = None
    vague_notice: Optional[str] = None
    third_person_notice: Optional[str] = None
    disclaimer: str = DISCLAIMER_TEXT


def _get_runtime(request: Request) -> AppRuntime:
    return request.app.state.runtime


def _collect_red_flag_symptom_ids(runtime: AppRuntime) -> set[str]:
    rf_syms: set[str] = set()
    for rf in runtime.kb.red_flags:
        rf_syms.update(rf.if_.all)
        rf_syms.update(rf.if_.any)
    return rf_syms


@router.post("/extract", response_model=ExtractResponse)
def extract_symptoms(req: ExtractRequest, request: Request) -> ExtractResponse:
    """Pha 1: phân tích câu mô tả, trả về các triệu chứng kèm trạng thái và cờ đỏ ngay lập tức."""
    runtime = _get_runtime(request)
    kb = runtime.kb

    unknown_syms = [sid for sid in req.selected_symptoms if sid not in kb.symptoms]
    if unknown_syms:
        raise HTTPException(
            status_code=422,
            detail=f"Triệu chứng không hợp lệ: {', '.join(unknown_syms)}",
        )

    analysis = runtime.extractor.analyze(req.text)
    confirmed = dict(analysis.confirmed_symptoms)
    items = list(analysis.items)
    existing_ids = {item.symptom_id for item in items}

    for sid in req.selected_symptoms:
        confirmed[sid] = 1.0
        runtime.extractor._expand_positive_implies(confirmed, sid, 1.0)
        if sid not in existing_ids:
            sym_obj = kb.symptoms[sid]
            items.append(
                ExtractedSymptom(
                    symptom_id=sid,
                    symptom_name=sym_obj.name,
                    status="certain",
                    cf=1.0,
                    matched_phrase=sym_obj.name,
                    clause="chọn từ danh sách",
                )
            )
            existing_ids.add(sid)

    # An toàn bất đối xứng: không bỏ sót triệu chứng thuộc nhóm red flag (kể cả gợi ý chính tả).
    rf_sym_ids = _collect_red_flag_symptom_ids(runtime)
    rf_input = dict(confirmed)
    for item in items:
        if item.status == "suggested" and item.symptom_id in rf_sym_ids:
            rf_input.setdefault(item.symptom_id, 0.5)

    wm_rf = WorkingMemory()
    apply_extracted_symptoms(wm_rf, rf_input, symptoms=kb.symptoms)
    alerts = _check_red_flags(
        kb.red_flags, wm_rf, threshold=kb.config.premise_cf_threshold
    )

    oos_notice = analysis.out_of_scope_notice if not confirmed else None
    return ExtractResponse(
        items=items,
        confirmed_symptoms=confirmed,
        unrecognized_phrases=analysis.unrecognized_phrases,
        out_of_scope_notice=oos_notice,
        vague_notice=analysis.vague_notice,
        third_person_notice=analysis.third_person_notice,
        red_flags=alerts,
        disclaimer=DISCLAIMER_TEXT,
    )


def build_diagnose_response(
    runtime: AppRuntime,
    session_id: str,
    wm: WorkingMemory,
    extracted: dict[str, float],
    include_draft: bool,
    force_finish: bool = False,
) -> DiagnoseResponse:
    """Chạy suy diễn tiến, suy diễn lùi và bộ giải thích từ WorkingMemory hiện tại."""
    kb = runtime.kb
    fc = forward_chain(
        wm,
        kb.rules,
        kb.red_flags,
        include_draft=include_draft,
        threshold=kb.config.premise_cf_threshold,
    )
    conc = conclude(fc, kb.config)
    stop = True if force_finish else should_stop_asking(wm, fc.diseases, kb.config)
    next_q = (
        None
        if stop
        else backward_next_question(
            wm,
            kb.rules,
            kb.frames,
            kb.symptoms,
            fc.diseases,
            kb.config,
            include_draft=include_draft,
        )
    )
    if next_q is None:
        stop = True

    explanations = build_explanation(wm, kb, fc, conc)
    uses_unverified = fc.used_draft or any(rf.unverified for rf in fc.red_flags)
    return DiagnoseResponse(
        session_id=session_id,
        extracted=extracted,
        red_flags=fc.red_flags,
        diseases=conc.diseases,
        insufficient_evidence=conc.insufficient_evidence,
        message=conc.message,
        next_question=next_q,
        should_stop=stop,
        asked_count=len(wm.asked_symptoms),
        uses_unverified_rules=uses_unverified,
        unverified_label="chưa kiểm duyệt" if uses_unverified else None,
        explanation=explanations,
        disclaimer=DISCLAIMER_TEXT,
    )


@router.get("/health")
def get_health(request: Request) -> dict:
    """Thống kê nhanh trạng thái hệ thống và cơ sở tri thức."""
    runtime = _get_runtime(request)
    kb = runtime.kb
    disease_count = sum(1 for f in kb.frames.values() if not f.is_frame_class)
    verified_rules = sum(1 for r in kb.rules if r.status == "verified")
    draft_rules = sum(1 for r in kb.rules if r.status == "draft")
    return {
        "status": "ok",
        "groups_count": len(kb.groups),
        "diseases_count": disease_count,
        "symptoms_count": len(kb.symptoms),
        "rules_total": len(kb.rules),
        "verified_rules": verified_rules,
        "draft_rules": draft_rules,
        "red_flags_total": len(kb.red_flags),
        "include_draft_env": is_draft_enabled(),
    }


@router.get("/symptoms")
def list_symptoms(request: Request) -> dict:
    """Trả về danh mục triệu chứng để người dùng chọn nhanh hoặc tra cứu."""
    runtime = _get_runtime(request)
    items = [
        {
            "id": sym.id,
            "name": sym.name,
            "short_name": sym.short_name,
            "question": sym.question,
            "implies": sym.implies,
        }
        for sym in runtime.kb.symptoms.values()
    ]
    return {"symptoms": items}


@router.get("/groups")
def list_groups(request: Request) -> dict:
    """Trả về danh sách nhóm bệnh và các bệnh thuộc từng nhóm (nạp động)."""
    runtime = _get_runtime(request)
    kb = runtime.kb
    groups_out: list[dict] = []
    for gid in sorted(kb.groups.keys()):
        summary = kb.groups[gid]
        diseases = [
            {
                "id": f.id,
                "name": f.name,
                "department": f.department,
                "risk_level": f.risk_level,
                "typical_symptoms": f.typical_symptoms,
            }
            for f in kb.frames.values()
            if not f.is_frame_class and f.group == gid
        ]
        groups_out.append(
            {
                "group_id": summary.group_id,
                "group_name": summary.group_name,
                "department": summary.department,
                "disease_count": summary.disease_count,
                "diseases": diseases,
            }
        )
    return {"groups": groups_out}


@router.post("/diagnose", response_model=DiagnoseResponse)
def diagnose(req: DiagnoseRequest, request: Request) -> DiagnoseResponse:
    """Pha 2: nhận danh sách triệu chứng đã xác nhận hoặc text trực tiếp để suy diễn."""
    runtime = _get_runtime(request)
    kb = runtime.kb

    unknown_syms = [sid for sid in req.selected_symptoms if sid not in kb.symptoms]
    if unknown_syms:
        raise HTTPException(
            status_code=422,
            detail=f"Triệu chứng không hợp lệ: {', '.join(unknown_syms)}",
        )

    if req.confirmed_symptoms is not None:
        if len(req.confirmed_symptoms) > 50:
            raise HTTPException(
                status_code=422,
                detail="Số lượng triệu chứng xác nhận không vượt quá 50.",
            )
        for sid, cf_val in req.confirmed_symptoms.items():
            if sid not in kb.symptoms:
                raise HTTPException(
                    status_code=422,
                    detail=f"Triệu chứng không hợp lệ: {sid}",
                )
            if not (-1.0 <= float(cf_val) <= 1.0):
                raise HTTPException(
                    status_code=422,
                    detail=f"Giá trị CF cho '{sid}' phải nằm trong [-1.0, 1.0].",
                )

    draft_allowed = is_draft_enabled()
    effective_include_draft = (
        draft_allowed if req.include_draft is None else (req.include_draft and draft_allowed)
    )

    oos_notice: Optional[str] = None
    vague_notice: Optional[str] = None
    third_person_notice: Optional[str] = None
    analysis = runtime.extractor.analyze(req.text) if req.text.strip() else None
    if analysis:
        vague_notice = analysis.vague_notice
        third_person_notice = analysis.third_person_notice

    if req.confirmed_symptoms is not None:
        combined_input = {k: float(v) for k, v in req.confirmed_symptoms.items()}
        for sid in req.selected_symptoms:
            combined_input[sid] = 1.0
        if not combined_input and analysis:
            oos_notice = analysis.out_of_scope_notice
    else:
        combined_input = dict(analysis.confirmed_symptoms) if analysis else {}
        for sid in req.selected_symptoms:
            combined_input[sid] = 1.0
        if analysis and not combined_input:
            oos_notice = analysis.out_of_scope_notice

    wm = WorkingMemory()
    apply_extracted_symptoms(wm, combined_input, symptoms=kb.symptoms)
    session = runtime.session_store.create_session(
        wm=wm, include_draft=effective_include_draft
    )
    resp = build_diagnose_response(
        runtime=runtime,
        session_id=session.session_id,
        wm=session.wm,
        extracted=combined_input,
        include_draft=session.include_draft,
    )
    resp.vague_notice = vague_notice
    resp.third_person_notice = third_person_notice
    if oos_notice and resp.insufficient_evidence:
        resp.out_of_scope_notice = oos_notice
        resp.message = oos_notice
    elif vague_notice and resp.insufficient_evidence and not resp.red_flags:
        resp.message = vague_notice
    return resp


@router.post("/session/{session_id}/answer", response_model=DiagnoseResponse)
def answer_question(
    session_id: str, req: AnswerRequest, request: Request
) -> DiagnoseResponse:
    """Cập nhật câu trả lời Có/Không/Không rõ cho phiên đang hỏi đáp."""
    runtime = _get_runtime(request)
    kb = runtime.kb
    try:
        session = runtime.session_store.get_session(session_id)
    except (SessionNotFoundError, SessionExpiredError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    if not req.finish:
        if not req.symptom_id or req.answer is None:
            raise HTTPException(
                status_code=422,
                detail="Cần truyền symptom_id và answer khi chưa kết thúc.",
            )
        if req.symptom_id not in kb.symptoms:
            raise HTTPException(
                status_code=422,
                detail=f"Triệu chứng '{req.symptom_id}' không tồn tại.",
            )
        apply_user_answer(
            session.wm, req.symptom_id, req.answer, symptoms=kb.symptoms
        )
        runtime.session_store.save_session(session)

    user_facts = {
        fid: state.cf
        for fid, state in session.wm.facts.items()
        if state.source_type == "user"
    }
    return build_diagnose_response(
        runtime=runtime,
        session_id=session.session_id,
        wm=session.wm,
        extracted=user_facts,
        include_draft=session.include_draft,
        force_finish=req.finish,
    )
