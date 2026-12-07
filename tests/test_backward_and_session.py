"""Kiểm thử suy diễn lùi (Backward Chaining), conclude và SessionStore (Bước e)."""

import threading

import pytest

from app.inference_engine import (
    DiseaseCandidate,
    ForwardChainResult,
    apply_user_answer,
    backward_next_question,
    conclude,
    find_missing_symptom_for_goal,
    forward_chain,
    rule_is_blocked,
    select_related_candidate_goals,
    should_stop_asking,
)
from app.schemas import EngineConfig, ProductionRule, ResolvedDiseaseFrame, Symptom
from app.session_store import (
    SessionExpiredError,
    SessionNotFoundError,
    SessionStore,
)
from app.working_memory import WorkingMemory


def _sym(sym_id: str, question: str | None = None) -> Symptom:
    return Symptom(
        id=sym_id,
        name=sym_id.upper(),
        synonyms=[sym_id],
        question=question or f"Bạn có bị {sym_id} không?",
    )


def _frame(disease_id: str, typical: list[str] | None = None) -> ResolvedDiseaseFrame:
    return ResolvedDiseaseFrame(
        id=disease_id,
        is_frame_class=False,
        name=f"Bệnh {disease_id}",
        group="nhom_test",
        is_a="benh_tong_quat",
        typical_symptoms=typical or [],
        risk_level="thap",
        department="Khoa Test",
    )


def _rule(
    rule_id: str,
    target_id: str,
    target_type: str = "disease",
    all_facts: list[str] | None = None,
    any_facts: list[str] | None = None,
    not_facts: list[str] | None = None,
    cf: float = 0.8,
    priority: int = 5,
    status: str = "verified",
    role: str | None = None,
) -> ProductionRule:
    effective_role = role
    if effective_role is None and target_type == "disease":
        effective_role = "negative" if cf < 0.0 else "core"
    return ProductionRule.model_validate(
        {
            "id": rule_id,
            "name": f"Luật {rule_id}",
            "role": effective_role,
            "if": {
                "all": all_facts or [],
                "any": any_facts or [],
                "not": not_facts or [],
            },
            "then": {"type": target_type, "fact_id": target_id},
            "cf": cf,
            "priority": priority,
            "source": {"title": "Test", "url": "https://example.org/test"},
            "status": status,
        }
    )


def test_hand_worked_backward_yes_and_no():
    config = EngineConfig()
    symptoms = {s: _sym(s) for s in ["ho", "sot", "dau_hong"]}
    frames = {"D": _frame("D", typical=["ho", "sot", "dau_hong"])}
    r1 = _rule("R1", "X", "intermediate", all_facts=["ho", "sot"], cf=0.75)
    r2 = _rule("R2", "D", "disease", all_facts=["X"], any_facts=["dau_hong"], cf=0.85)
    rules = [r1, r2]

    # Nhánh 1: Trả lời "yes" (+1.0) -> D = 0.3825 >= 0.35 -> đưa vào kết luận
    wm_yes = WorkingMemory()
    wm_yes.set_fact("ho", 1.0, fact_type="symptom", source_type="user")
    wm_yes.set_fact("sot", 0.6, fact_type="symptom", source_type="user")

    fc1 = forward_chain(wm_yes, rules, [])
    assert fc1.diseases == []

    q1 = backward_next_question(wm_yes, rules, frames, symptoms, fc1.diseases, config)
    assert q1 is not None
    assert q1.symptom_id == "dau_hong"

    apply_user_answer(wm_yes, q1.symptom_id, "yes")
    fc_yes = forward_chain(wm_yes, rules, [])
    assert len(fc_yes.diseases) == 1
    assert fc_yes.diseases[0].fact_id == "D"
    assert fc_yes.diseases[0].cf == pytest.approx(0.3825)

    conc_yes = conclude(fc_yes, config)
    assert conc_yes.insufficient_evidence is False
    assert [d.fact_id for d in conc_yes.diseases] == ["D"]

    # Nhánh 2: Trả lời "no" (-1.0) -> D không bắn -> "không đủ cơ sở"
    wm_no = WorkingMemory()
    wm_no.set_fact("ho", 1.0, fact_type="symptom", source_type="user")
    wm_no.set_fact("sot", 0.6, fact_type="symptom", source_type="user")
    fc_no_init = forward_chain(wm_no, rules, [])
    q_no = backward_next_question(
        wm_no, rules, frames, symptoms, fc_no_init.diseases, config
    )
    assert q_no is not None and q_no.symptom_id == "dau_hong"

    apply_user_answer(wm_no, "dau_hong", "no")
    fc_no = forward_chain(wm_no, rules, [])
    assert fc_no.diseases == []
    conc_no = conclude(fc_no, config)
    assert conc_no.insufficient_evidence is True
    assert conc_no.message is not None
    assert "không đủ cơ sở" in conc_no.message.lower()


def test_unknown_answer_not_asked_again_and_does_not_block_not_rule():
    config = EngineConfig()
    symptoms = {s: _sym(s) for s in ["sot", "ho", "ngat"]}
    frames = {"D": _frame("D", typical=["sot", "ho"])}
    rule_with_not = _rule("R_NOT", "D", "disease", all_facts=["sot", "ho"], not_facts=["ngat"], cf=0.8)

    wm = WorkingMemory()
    wm.set_fact("sot", 1.0, fact_type="symptom", source_type="user")
    # Người dùng trả lời "unknown" cho điều kiện not ("ngat")
    apply_user_answer(wm, "ngat", "unknown")

    # unknown (CF = 0.0) KHÔNG được khóa luật có "not"
    assert rule_is_blocked(rule_with_not, wm, threshold=config.premise_cf_threshold) is False
    # Không hỏi lại "ngat", và vẫn hỏi tiếp triệu chứng còn thiếu "ho" của cùng luật đó
    next_q = backward_next_question(wm, [rule_with_not], frames, symptoms, [], config)
    assert next_q is not None
    assert next_q.symptom_id == "ho"

    # Nếu user trả lời rõ "Có" (CF > 0.2) cho điều kiện not -> luật bị khóa
    wm_yes_not = WorkingMemory()
    wm_yes_not.set_fact("sot", 1.0, fact_type="symptom", source_type="user")
    apply_user_answer(wm_yes_not, "ngat", "yes")
    assert rule_is_blocked(rule_with_not, wm_yes_not, threshold=0.2) is True

    # Nếu user trả lời rõ "Không" (CF < -0.2) cho điều kiện all -> luật bị khóa
    wm_no_all = WorkingMemory()
    wm_no_all.set_fact("sot", 1.0, fact_type="symptom", source_type="user")
    apply_user_answer(wm_no_all, "ho", "no")
    assert rule_is_blocked(rule_with_not, wm_no_all, threshold=0.2) is True


def test_never_asks_entered_or_already_asked_symptoms():
    config = EngineConfig()
    symptoms = {s: _sym(s) for s in ["sot", "ho", "met_moi"]}
    frames = {"D": _frame("D", typical=["sot", "ho", "met_moi"])}
    rules = [_rule("R1", "D", "disease", all_facts=["sot", "ho", "met_moi"])]

    wm = WorkingMemory()
    wm.set_fact("sot", 1.0, fact_type="symptom", source_type="user")
    apply_user_answer(wm, "ho", "unknown")  # đã hỏi rồi

    q = backward_next_question(wm, rules, frames, symptoms, [], config)
    assert q is not None
    assert q.symptom_id == "met_moi"

    apply_user_answer(wm, "met_moi", "unknown")
    q2 = backward_next_question(wm, rules, frames, symptoms, [], config)
    assert q2 is None


def test_empty_or_negative_only_wm_asks_nothing():
    config = EngineConfig()
    symptoms = {"sot": _sym("sot"), "ho": _sym("ho")}
    frames = {"D": _frame("D", typical=["sot", "ho"])}
    rules = [_rule("R1", "D", "disease", all_facts=["sot", "ho"])]

    wm_empty = WorkingMemory()
    assert select_related_candidate_goals(wm_empty, rules, frames, symptoms, config) == []
    assert backward_next_question(wm_empty, rules, frames, symptoms, [], config) is None

    wm_neg = WorkingMemory()
    wm_neg.set_fact("sot", -1.0, fact_type="symptom", source_type="user")
    assert backward_next_question(wm_neg, rules, frames, symptoms, [], config) is None


def test_stop_conditions_margin_boundary_and_max_questions():
    config = EngineConfig(stop_cf_threshold=0.8, stop_margin_threshold=0.2, max_questions=10)
    wm = WorkingMemory()

    # CF1 = 0.85, CF2 = 0.70 -> chênh 0.15 < 0.2 -> KHÔNG dừng
    diseases_close = [
        DiseaseCandidate(fact_id="D1", cf=0.85),
        DiseaseCandidate(fact_id="D2", cf=0.70),
    ]
    assert should_stop_asking(wm, diseases_close, config) is False

    # CF1 = 0.80, CF2 = 0.59 -> đạt >= 0.8 và chênh >= 0.2 -> DỪNG
    diseases_clear = [
        DiseaseCandidate(fact_id="D1", cf=0.80),
        DiseaseCandidate(fact_id="D2", cf=0.59),
    ]
    assert should_stop_asking(wm, diseases_clear, config) is True

    # Chạm max_questions = 10 -> DỪNG dù CF1 chưa đạt 0.8
    for idx in range(10):
        wm.mark_asked(f"sym_{idx}")
    assert should_stop_asking(wm, diseases_close, config) is True


def test_all_unknown_answers_terminate_within_max_questions():
    config = EngineConfig(max_questions=10)
    sym_ids = ["sot"] + [f"tc_{i:02d}" for i in range(1, 15)]
    symptoms = {sid: _sym(sid) for sid in sym_ids}
    frames = {"D1": _frame("D1", typical=sym_ids)}
    rules = [
        _rule(f"R_{i}", "D1", "disease", any_facts=["sot", f"tc_{i:02d}"], cf=0.3)
        for i in range(1, 15)
    ]

    wm = WorkingMemory()
    wm.set_fact("sot", 1.0, fact_type="symptom", source_type="user")

    asked_count = 0
    for _ in range(25):
        fc = forward_chain(wm, rules, [])
        q = backward_next_question(wm, rules, frames, symptoms, fc.diseases, config)
        if q is None:
            break
        apply_user_answer(wm, q.symptom_id, "unknown")
        asked_count += 1

    assert asked_count <= config.max_questions
    assert len(wm.asked_symptoms) <= 10


def test_prioritizes_discriminating_symptom_between_top_two_diseases():
    config = EngineConfig()
    symptoms = {
        s: _sym(s)
        for s in ["sot", "tc_chung", "tc_rieng_d1", "tc_rieng_d2"]
    }
    frames = {
        "D1": _frame("D1", typical=["sot", "tc_chung", "tc_rieng_d1"]),
        "D2": _frame("D2", typical=["sot", "tc_chung", "tc_rieng_d2"]),
    }
    # tc_chung xuất hiện ở cả D1 và D2 với priority cao hơn hẳn (9),
    # nhưng tc_rieng_d1 / tc_rieng_d2 phân biệt được 2 bệnh nên phải được ưu tiên hỏi trước.
    rules = [
        _rule("R_D1_BASE", "D1", "disease", all_facts=["sot"], cf=0.6, priority=5),
        _rule("R_D2_BASE", "D2", "disease", all_facts=["sot"], cf=0.55, priority=5),
        _rule("R_D1_COM", "D1", "disease", all_facts=["sot", "tc_chung"], cf=0.5, priority=9),
        _rule("R_D2_COM", "D2", "disease", all_facts=["sot", "tc_chung"], cf=0.5, priority=9),
        _rule("R_D1_UNIQ", "D1", "disease", all_facts=["sot", "tc_rieng_d1"], cf=0.7, priority=4),
        _rule("R_D2_UNIQ", "D2", "disease", all_facts=["sot", "tc_rieng_d2"], cf=0.7, priority=4),
    ]

    wm = WorkingMemory()
    wm.set_fact("sot", 1.0, fact_type="symptom", source_type="user")
    fc = forward_chain(wm, rules, [])

    choice = find_missing_symptom_for_goal("D1", wm, rules, symptoms, set(), ["D1", "D2"], config)
    assert choice is not None
    assert choice.sym_id == "tc_rieng_d1"
    assert choice.score[0] == 1  # phân_biệt_top2 = 1

    q = backward_next_question(wm, rules, frames, symptoms, fc.diseases, config)
    assert q is not None
    assert q.symptom_id in {"tc_rieng_d1", "tc_rieng_d2"}
    assert q.symptom_id != "tc_chung"


def test_disease_with_cf_le_minus_point_five_not_selected_as_goal():
    config = EngineConfig()
    symptoms = {s: _sym(s) for s in ["sot", "trieu_chung_loai", "dau_hong", "ho"]}
    frames = {
        "D_BI_LOAI": _frame("D_BI_LOAI", typical=["sot", "dau_hong"]),
        "D_UNG_VIEN": _frame("D_UNG_VIEN", typical=["sot", "ho"]),
    }
    rules = [
        _rule("R_NEG", "D_BI_LOAI", "disease", all_facts=["trieu_chung_loai"], cf=-0.5),
        _rule("R_D1_Q", "D_BI_LOAI", "disease", all_facts=["sot", "dau_hong"], cf=0.7),
        _rule("R_D2_Q", "D_UNG_VIEN", "disease", all_facts=["sot", "ho"], cf=0.7),
    ]

    wm = WorkingMemory()
    wm.set_fact("sot", 1.0, fact_type="symptom", source_type="user")
    wm.set_fact("trieu_chung_loai", 1.0, fact_type="symptom", source_type="user")
    fc = forward_chain(wm, rules, [])
    assert wm.get_cf("D_BI_LOAI") == pytest.approx(-0.5)

    goals = select_related_candidate_goals(wm, rules, frames, symptoms, config)
    assert "D_BI_LOAI" not in goals
    assert goals == ["D_UNG_VIEN"]

    q = backward_next_question(wm, rules, frames, symptoms, fc.diseases, config)
    assert q is not None
    assert q.symptom_id == "ho"


def test_order_independence_for_answers_a_then_b_vs_b_then_a():
    rules = [
        _rule("R1", "TG", "intermediate", any_facts=["sym_a", "sym_b"], cf=0.6),
        _rule("R2", "D", "disease", all_facts=["TG"], cf=0.8),
        _rule("R3", "D", "disease", all_facts=["sym_a"], cf=0.5),
        _rule("R4", "D", "disease", all_facts=["sym_b"], cf=-0.4),
    ]

    wm_ab = WorkingMemory()
    wm_ab.set_fact("sot", 1.0)
    apply_user_answer(wm_ab, "sym_a", "yes")
    forward_chain(wm_ab, rules, [])
    apply_user_answer(wm_ab, "sym_b", "yes")
    res_ab = forward_chain(wm_ab, rules, [])

    wm_ba = WorkingMemory()
    wm_ba.set_fact("sot", 1.0)
    apply_user_answer(wm_ba, "sym_b", "yes")
    forward_chain(wm_ba, rules, [])
    apply_user_answer(wm_ba, "sym_a", "yes")
    res_ba = forward_chain(wm_ba, rules, [])

    assert res_ab.diseases[0].cf == pytest.approx(res_ba.diseases[0].cf)


def test_conclude_filters_below_threshold_and_flags_insufficient_evidence():
    config = EngineConfig(min_conclusion_cf=0.35)
    fc_low = ForwardChainResult(diseases=[DiseaseCandidate(fact_id="D_LOW", cf=0.349)])
    conc_low = conclude(fc_low, config)
    assert conc_low.diseases == []
    assert conc_low.insufficient_evidence is True

    fc_ok = ForwardChainResult(
        diseases=[
            DiseaseCandidate(fact_id="D_OK", cf=0.35),
            DiseaseCandidate(fact_id="D_LOW", cf=0.34),
        ]
    )
    conc_ok = conclude(fc_ok, config)
    assert conc_ok.insufficient_evidence is False
    assert [d.fact_id for d in conc_ok.diseases] == ["D_OK"]


def test_session_store_ttl_expiration_with_fake_clock():
    now = [100.0]
    store = SessionStore(ttl_seconds=60, max_sessions=10, clock=lambda: now[0])

    s1 = store.create_session()
    assert len(store) == 1

    # Trước hạn (159s < 160s): lấy được và tự gia hạn thêm 60s -> 219s
    now[0] = 159.0
    fetched = store.get_session(s1.session_id)
    assert fetched.session_id == s1.session_id

    # Sau thời hạn mới (219s >= 219s): hết hạn -> SessionExpiredError và bị xóa
    now[0] = 219.0
    with pytest.raises(SessionExpiredError):
        store.get_session(s1.session_id)
    assert len(store) == 0

    # Sau khi đã bị dọn: truy cập lại báo SessionNotFoundError
    with pytest.raises(SessionNotFoundError):
        store.get_session(s1.session_id)

    # Kiểm tra cleanup_expired chủ động
    s2 = store.create_session()
    now[0] = 280.0
    removed = store.cleanup_expired()
    assert removed == 1
    assert len(store) == 0
    with pytest.raises(SessionNotFoundError):
        store.get_session(s2.session_id)


def test_session_ids_are_unpredictable_and_unique():
    store = SessionStore(ttl_seconds=60, max_sessions=200)
    ids = [store.create_session().session_id for _ in range(100)]
    assert len(set(ids)) == 100
    assert all(len(sid) >= 32 for sid in ids)


def test_session_store_max_sessions_limit_and_thread_safety():
    # Kiểm tra trần max_sessions
    tick = [0.0]

    def next_clock() -> float:
        tick[0] += 1.0
        return tick[0]

    bounded = SessionStore(ttl_seconds=1000, max_sessions=5, clock=next_clock)
    created_ids = [bounded.create_session().session_id for _ in range(10)]
    assert len(bounded) == 5
    # 5 phiên đầu đã bị giải phóng để giữ RAM trong giới hạn max_sessions
    for old_id in created_ids[:5]:
        with pytest.raises(SessionNotFoundError):
            bounded.get_session(old_id)
    for recent_id in created_ids[5:]:
        assert bounded.get_session(recent_id).session_id == recent_id

    # Kiểm tra an toàn đa luồng khi nhiều request tạo/đọc/cập nhật đồng thời
    concurrent_store = SessionStore(ttl_seconds=1000, max_sessions=50)
    thread_errors: list[Exception] = []

    def worker(worker_idx: int) -> None:
        try:
            for step in range(20):
                sess = concurrent_store.create_session()
                sess.wm.set_fact(f"s_{worker_idx}_{step}", 1.0)
                concurrent_store.save_session(sess)
                loaded = concurrent_store.get_session(sess.session_id)
                assert loaded.wm.get_cf(f"s_{worker_idx}_{step}") == 1.0
        except Exception as exc:  # pragma: no cover
            thread_errors.append(exc)

    threads = [threading.Thread(target=worker, args=(idx,)) for idx in range(10)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()

    assert thread_errors == []
    assert len(concurrent_store) <= 50


def test_backward_yes_propagates_implies_and_never_asks_implied_symptom_again():
    config = EngineConfig()
    symptoms = {
        "ho": _sym("ho"),
        "ho_khan": Symptom(
            id="ho_khan",
            name="Ho khan",
            synonyms=["ho khan"],
            question="Bạn có ho khan không?",
            implies=["ho"],
        ),
        "met_moi": _sym("met_moi"),
    }
    frames = {"D": _frame("D", typical=["ho", "met_moi"])}
    rules = [_rule("R_D", "D", "disease", all_facts=["ho", "met_moi"], cf=0.8)]

    wm = WorkingMemory()
    apply_user_answer(wm, "ho_khan", "yes", symptoms=symptoms)
    assert wm.get_cf("ho_khan") == 1.0
    assert wm.get_cf("ho") == 1.0
    assert wm.get_source("ho") == "user"

    # Triệu chứng 'ho' đã được implied nên suy diễn lùi không hỏi lại 'ho', chỉ hỏi 'met_moi'
    q = backward_next_question(wm, rules, frames, symptoms, [], config)
    assert q is not None
    assert q.symptom_id == "met_moi"

    # Trả lời "no" cho ho_khan KHÔNG được gán ho = -1.0
    wm_no = WorkingMemory()
    apply_user_answer(wm_no, "ho_khan", "no", symptoms=symptoms)
    assert wm_no.get_cf("ho_khan") == -1.0
    assert wm_no.get_cf("ho") == 0.0
    assert wm_no.get_source("ho") is None
