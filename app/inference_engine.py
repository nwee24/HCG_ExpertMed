"""Động cơ suy diễn: CF, giải quyết xung đột và suy diễn tiến theo tầng DAG."""

from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Literal, Optional, Union

from pydantic import BaseModel, Field

from app.schemas import (
    EngineConfig,
    ProductionRule,
    RedFlagRule,
    ResolvedDiseaseFrame,
    Symptom,
)
from app.working_memory import InferenceTraceStep, WorkingMemory

RuleLike = Union[ProductionRule, RedFlagRule]
MAX_ITERATIONS = 1000


class RedFlagAlert(BaseModel):
    """Cảnh báo dấu hiệu cấp cứu được kích hoạt trong phiên suy diễn."""

    red_flag: RedFlagRule
    unverified: bool
    label: Optional[str] = None


class DiseaseCandidate(BaseModel):
    """Một bệnh ứng viên có CF dương sau khi chạy suy diễn tiến."""

    fact_id: str
    cf: float


class ForwardChainResult(BaseModel):
    """Kết quả trả về từ hàm suy diễn tiến forward_chain."""

    red_flags: list[RedFlagAlert] = Field(default_factory=list)
    diseases: list[DiseaseCandidate] = Field(default_factory=list)
    used_draft: bool = False


class MissingSymptomChoice(BaseModel):
    """Triệu chứng ứng viên tốt nhất cho một mục tiêu kèm điểm ưu tiên."""

    sym_id: str
    score: tuple[int, int, int]


class BackwardQuestion(BaseModel):
    """Câu hỏi đơn (1 symptom_id) được chọn bởi suy diễn lùi."""

    symptom_id: str
    question: str
    goal_disease: str
    why: str


class ConclusionResult(BaseModel):
    """Kết quả kết luận cuối cùng sau khi lọc theo min_conclusion_cf."""

    diseases: list[DiseaseCandidate] = Field(default_factory=list)
    insufficient_evidence: bool = True
    message: Optional[str] = None


@dataclass
class _SymptomCollectInfo:
    """Thông tin tổng hợp tạm cho một triệu chứng thiếu trong cây luật."""

    polarities: set[str] = field(default_factory=set)
    rule_count: int = 0
    max_priority: int = 0


def combine_cf(cf1: float, cf2: float) -> float:
    """Kết hợp hai hệ số tin cậy CF trong đoạn [-1.0, 1.0] theo công thức chuẩn."""
    if cf1 == 0.0:
        return float(cf2)
    if cf2 == 0.0:
        return float(cf1)
    if cf1 > 0.0 and cf2 > 0.0:
        return cf1 + cf2 * (1.0 - cf1)
    if cf1 < 0.0 and cf2 < 0.0:
        return cf1 + cf2 * (1.0 + cf1)

    denom = 1.0 - min(abs(cf1), abs(cf2))
    if denom == 0.0:
        return 0.0
    return (cf1 + cf2) / denom


def evaluate_rule_premise(
    rule: RuleLike,
    wm: WorkingMemory,
    threshold: float = 0.2,
) -> tuple[bool, float]:
    """Đánh giá điều kiện tiền đề (all / any / not) với ngưỡng chặt (> threshold)."""
    cond = rule.if_
    if not cond.all and not cond.any:
        return (False, 0.0)

    branch_cfs: list[float] = []

    if cond.all:
        cf_all = float("inf")
        for fact_id in cond.all:
            cf_f = wm.get_cf(fact_id, default=0.0)
            if cf_f <= threshold:
                return (False, 0.0)
            if cf_f < cf_all:
                cf_all = cf_f
        branch_cfs.append(cf_all)

    if cond.any:
        cf_any = float("-inf")
        for fact_id in cond.any:
            cf_f = wm.get_cf(fact_id, default=0.0)
            if cf_f > cf_any:
                cf_any = cf_f
        if cf_any <= threshold:
            return (False, 0.0)
        branch_cfs.append(cf_any)

    if cond.not_:
        cf_not = float("inf")
        for fact_id in cond.not_:
            cf_f = wm.get_cf(fact_id, default=0.0)
            cf_not_item = -cf_f
            if cf_not_item <= threshold:
                return (False, 0.0)
            if cf_not_item < cf_not:
                cf_not = cf_not_item
        branch_cfs.append(cf_not)

    cf_premise = min(branch_cfs)
    if cf_premise <= threshold:
        return (False, 0.0)
    return (True, cf_premise)


def _rule_premises(rule: ProductionRule) -> list[str]:
    """Lấy toàn bộ fact điều kiện trong all, any, not của một luật."""
    return rule.if_.all + rule.if_.any + rule.if_.not_


def specificity(rule: ProductionRule) -> int:
    """Tính độ đặc hiệu của luật để giải quyết xung đột."""
    has_any = 1 if rule.if_.any else 0
    return len(rule.if_.all) + len(rule.if_.not_) + has_any


def resolve_conflict(
    conflict_set: list[tuple[ProductionRule, float]],
    wm: WorkingMemory,
) -> Optional[tuple[ProductionRule, float]]:
    """Chọn một luật duy nhất chưa bắn theo priority, specificity, |cf|, id."""
    candidates = [item for item in conflict_set if item[0].id not in wm.fired_rules]
    if not candidates:
        return None
    candidates.sort(
        key=lambda item: (
            -item[0].priority,
            -specificity(item[0]),
            -abs(item[0].cf),
            item[0].id,
        )
    )
    return candidates[0]


def compute_dependency_levels(
    rules: list[ProductionRule],
    max_iterations: int = MAX_ITERATIONS,
) -> tuple[dict[int, list[ProductionRule]], int]:
    """Phân tầng luật theo đồ thị phụ thuộc DAG, có giới hạn lặp an toàn."""
    fact_levels: dict[str, int] = {}
    for _ in range(max_iterations):
        changed = False
        for rule in rules:
            premises = _rule_premises(rule)
            rule_lv = 1 + max((fact_levels.get(f, 0) for f in premises), default=0)
            target = rule.then.fact_id
            if rule_lv > fact_levels.get(target, 0):
                fact_levels[target] = rule_lv
                changed = True
        if not changed:
            break

    rules_by_level: dict[int, list[ProductionRule]] = defaultdict(list)
    max_level = 0
    for rule in rules:
        premises = _rule_premises(rule)
        rule_lv = 1 + max((fact_levels.get(f, 0) for f in premises), default=0)
        rules_by_level[rule_lv].append(rule)
        if rule_lv > max_level:
            max_level = rule_lv
    return dict(rules_by_level), max_level


def _check_red_flags(
    red_flags: list[RedFlagRule],
    wm: WorkingMemory,
    threshold: float,
) -> list[RedFlagAlert]:
    """Luôn kiểm tra mọi red flag bất kể trạng thái và gắn nhãn nếu chưa kiểm duyệt."""
    alerts: list[RedFlagAlert] = []
    for rf in red_flags:
        ok, _ = evaluate_rule_premise(rf, wm, threshold=threshold)
        if ok:
            unverified = rf.status != "verified"
            alerts.append(
                RedFlagAlert(
                    red_flag=rf,
                    unverified=unverified,
                    label="chưa kiểm duyệt" if unverified else None,
                )
            )
    return alerts


def forward_chain(
    wm: WorkingMemory,
    all_rules: list[ProductionRule],
    red_flags: list[RedFlagRule],
    include_draft: bool = False,
    threshold: float = 0.2,
    max_iterations: int = MAX_ITERATIONS,
) -> ForwardChainResult:
    """Chạy suy diễn tiến theo từng tầng DAG, chống cộng điểm hai lần."""
    wm.reset_inferred()
    alerts = _check_red_flags(red_flags, wm, threshold=threshold)

    active_rules = [
        rule for rule in all_rules if rule.status == "verified" or include_draft
    ]
    rules_by_level, max_level = compute_dependency_levels(
        active_rules, max_iterations=max_iterations
    )

    used_draft = False
    step_count = 0
    fired_core_diseases: set[str] = set()
    for lv in range(1, max_level + 1):
        level_rules = rules_by_level.get(lv, [])
        while step_count < max_iterations:
            conflict_set: list[tuple[ProductionRule, float]] = []
            for rule in level_rules:
                if rule.id in wm.fired_rules:
                    continue
                ok, cf_premise = evaluate_rule_premise(rule, wm, threshold=threshold)
                if ok:
                    conflict_set.append((rule, cf_premise))

            chosen = resolve_conflict(conflict_set, wm)
            if chosen is None:
                break

            step_count += 1
            rule, cf_premise = chosen
            wm.fired_rules.add(rule.id)
            if rule.status == "draft":
                used_draft = True

            cf_contribution = cf_premise * rule.cf
            target_id = rule.then.fact_id
            if rule.then.type == "disease" and rule.role == "core" and cf_contribution > 0.0:
                fired_core_diseases.add(target_id)
            cf_before = wm.get_cf(target_id, default=0.0)
            cf_after = combine_cf(cf_before, cf_contribution)

            wm.set_fact(
                target_id,
                cf_after,
                fact_type=rule.then.type,
                source_type="inferred",
            )
            wm.record_trace(
                InferenceTraceStep(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    rule_role=rule.role,
                    cf_premise=cf_premise,
                    rule_cf=rule.cf,
                    cf_contribution=cf_contribution,
                    target_fact_id=target_id,
                    target_type=rule.then.type,
                    cf_before=cf_before,
                    cf_after=cf_after,
                )
            )

    diseases = [
        DiseaseCandidate(fact_id=fact.fact_id, cf=fact.cf)
        for fact in wm.facts.values()
        if fact.fact_type == "disease"
        and fact.cf > 0.0
        and fact.fact_id in fired_core_diseases
    ]
    diseases.sort(key=lambda item: (-item.cf, item.fact_id))
    return ForwardChainResult(
        red_flags=alerts,
        diseases=diseases,
        used_draft=used_draft,
    )


def expand_symptom_implies(
    wm: WorkingMemory,
    symptom_id: str,
    cf: float,
    symptoms: Optional[dict[str, Symptom]] = None,
) -> None:
    """Lan truyền CF dương theo chuỗi implies sang triệu chứng rộng hơn nếu CF hiện thấp hơn."""
    if cf <= 0.0 or not symptoms:
        return
    visited: set[str] = {symptom_id}
    queue: deque[str] = deque([symptom_id])
    while queue:
        current_id = queue.popleft()
        sym = symptoms.get(current_id)
        if sym is None:
            continue
        for implied_id in sym.implies:
            if implied_id not in symptoms:
                continue
            if wm.get_cf(implied_id, default=0.0) < cf:
                wm.set_fact(
                    implied_id,
                    cf,
                    fact_type="symptom",
                    source_type="user",
                )
            if implied_id not in visited:
                visited.add(implied_id)
                queue.append(implied_id)


def apply_extracted_symptoms(
    wm: WorkingMemory,
    extracted: dict[str, float],
    symptoms: Optional[dict[str, Symptom]] = None,
) -> None:
    """Đưa các triệu chứng trích xuất vào WM và lan truyền implies cho giá trị dương."""
    for sym_id, cf_val in extracted.items():
        wm.set_fact(sym_id, cf_val, fact_type="symptom", source_type="user")
    for sym_id, cf_val in extracted.items():
        if cf_val > 0.0:
            expand_symptom_implies(wm, sym_id, cf_val, symptoms=symptoms)


def apply_user_answer(
    wm: WorkingMemory,
    symptom_id: str,
    answer: Literal["yes", "no", "unknown"],
    symptoms: Optional[dict[str, Symptom]] = None,
) -> None:
    """Ghi câu trả lời suy diễn lùi vào bộ nhớ làm việc và đánh dấu đã hỏi.

    Nếu trả lời 'yes' (+1.0), tự động lan truyền qua `implies` cho triệu chứng rộng hơn
    (nếu CF hiện đang thấp hơn); triệu chứng được implied có source_type='user' nên sẽ
    không bị hỏi lại. Nếu trả lời 'no' (-1.0), KHÔNG suy ra phủ định cho triệu chứng rộng hơn.
    """
    answer_cf_map = {"yes": 1.0, "no": -1.0, "unknown": 0.0}
    if answer not in answer_cf_map:
        raise ValueError(f"Câu trả lời không hợp lệ: {answer}")
    cf_val = answer_cf_map[answer]
    wm.set_fact(
        symptom_id,
        cf_val,
        fact_type="symptom",
        source_type="user",
    )
    wm.mark_asked(symptom_id)
    if cf_val > 0.0:
        expand_symptom_implies(wm, symptom_id, cf_val, symptoms=symptoms)


def conclude(
    forward_result: ForwardChainResult,
    config: EngineConfig,
) -> ConclusionResult:
    """Lọc các bệnh đạt ngưỡng min_conclusion_cf; báo không đủ cơ sở nếu rỗng."""
    qualified = [
        item for item in forward_result.diseases if item.cf >= config.min_conclusion_cf
    ]
    qualified.sort(key=lambda item: (-item.cf, item.fact_id))
    if not qualified:
        return ConclusionResult(
            diseases=[],
            insufficient_evidence=True,
            message=(
                "Không đủ cơ sở để gợi ý bệnh cụ thể. "
                "Vui lòng đến cơ sở y tế để được bác sĩ thăm khám trực tiếp."
            ),
        )
    return ConclusionResult(
        diseases=qualified,
        insufficient_evidence=False,
        message=None,
    )


def should_stop_asking(
    wm: WorkingMemory,
    diseases: list[DiseaseCandidate],
    config: EngineConfig,
) -> bool:
    """Kiểm tra điều kiện dừng hỏi suy diễn lùi theo ngưỡng cấu hình."""
    if len(wm.asked_symptoms) >= config.max_questions:
        return True
    if diseases:
        cf1 = diseases[0].cf
        cf2 = diseases[1].cf if len(diseases) > 1 else 0.0
        if (
            cf1 >= config.stop_cf_threshold
            and round(cf1 - cf2, 9) >= config.stop_margin_threshold
        ):
            return True
    return False


def _collect_rule_tree_all_facts(
    goal_id: str,
    rules_by_target: dict[str, list[ProductionRule]],
    symptoms: dict[str, Symptom],
    visited: set[str],
) -> set[str]:
    """Thu thập toàn bộ symptom_id xuất hiện trong cây luật của một bệnh."""
    if goal_id in visited:
        return set()
    next_visited = visited | {goal_id}
    found: set[str] = set()
    for rule in rules_by_target.get(goal_id, []):
        for fact_id in _rule_premises(rule):
            if fact_id in symptoms:
                found.add(fact_id)
            else:
                found.update(
                    _collect_rule_tree_all_facts(
                        fact_id, rules_by_target, symptoms, next_visited
                    )
                )
    return found


def select_related_candidate_goals(
    wm: WorkingMemory,
    rules: list[ProductionRule],
    frames: dict[str, ResolvedDiseaseFrame],
    symptoms: dict[str, Symptom],
    config: EngineConfig,
) -> list[str]:
    """Chỉ chọn các bệnh ứng viên có liên quan tới triệu chứng đã có."""
    positive_facts = {
        fact_id
        for fact_id, state in wm.facts.items()
        if state.cf > config.premise_cf_threshold
    }
    if not positive_facts:
        return []

    rules_by_target: dict[str, list[ProductionRule]] = defaultdict(list)
    for rule in rules:
        rules_by_target[rule.then.fact_id].append(rule)

    candidates: list[tuple[str, float, int]] = []
    for frame in frames.values():
        if frame.is_frame_class:
            continue
        cf_now = wm.get_cf(frame.id, default=0.0)
        if cf_now <= -0.5:
            continue
        tree_symptoms = _collect_rule_tree_all_facts(
            frame.id, rules_by_target, symptoms, set()
        )
        related_set = set(frame.typical_symptoms) | tree_symptoms
        matched_count = len(positive_facts & related_set)
        if cf_now > 0.0 or matched_count > 0:
            candidates.append((frame.id, cf_now, matched_count))

    candidates.sort(key=lambda item: (-item[1], -item[2], item[0]))
    return [item[0] for item in candidates]


def rule_is_blocked(
    rule: ProductionRule,
    wm: WorkingMemory,
    threshold: float = 0.2,
) -> bool:
    """Luật chỉ bị khóa khi dữ liệu người dùng mâu thuẫn trực tiếp (unknown 0.0 không khóa)."""
    for fact_id in rule.if_.all:
        if (
            wm.get_source(fact_id) == "user"
            and wm.get_cf(fact_id, default=0.0) < -threshold
        ):
            return True
    for fact_id in rule.if_.not_:
        if (
            wm.get_source(fact_id) == "user"
            and wm.get_cf(fact_id, default=0.0) > threshold
        ):
            return True
    return False


def collect_rule_symptoms(
    goal_id: str,
    wm: WorkingMemory,
    rules: list[ProductionRule],
    symptoms: dict[str, Symptom],
    visited: set[str],
    threshold: float = 0.2,
) -> dict[str, _SymptomCollectInfo]:
    """Thu thập triệu chứng chưa hỏi và chưa do người dùng nhập trong cây luật goal_id."""
    if goal_id in visited:
        return {}
    next_visited = visited | {goal_id}

    collected: dict[str, _SymptomCollectInfo] = {}
    for rule in rules:
        if rule.then.fact_id != goal_id:
            continue
        if rule_is_blocked(rule, wm, threshold=threshold):
            continue

        rule_sign = 1 if rule.cf >= 0.0 else -1
        branches = [
            (rule.if_.all, 1),
            (rule.if_.any, 1),
            (rule.if_.not_, -1),
        ]
        for fact_list, branch_sign in branches:
            polarity = "+" if (rule_sign * branch_sign) > 0 else "-"
            for fact_id in fact_list:
                if fact_id in symptoms:
                    unasked = (
                        fact_id not in wm.asked_symptoms
                        and wm.get_source(fact_id) != "user"
                    )
                    if unasked:
                        info = collected.setdefault(fact_id, _SymptomCollectInfo())
                        info.polarities.add(polarity)
                        info.rule_count += 1
                        if rule.priority > info.max_priority:
                            info.max_priority = rule.priority
                else:
                    sub = collect_rule_symptoms(
                        fact_id, wm, rules, symptoms, next_visited, threshold
                    )
                    for sub_sym, sub_info in sub.items():
                        info = collected.setdefault(sub_sym, _SymptomCollectInfo())
                        info.polarities.update(sub_info.polarities)
                        info.rule_count += sub_info.rule_count
                        if sub_info.max_priority > info.max_priority:
                            info.max_priority = sub_info.max_priority
    return collected


def find_missing_symptom_for_goal(
    goal_id: str,
    wm: WorkingMemory,
    rules: list[ProductionRule],
    symptoms: dict[str, Symptom],
    visited: set[str],
    top_two_goals: list[str],
    config: EngineConfig,
) -> Optional[MissingSymptomChoice]:
    """Tìm triệu chứng thiếu tốt nhất cho goal, ưu tiên phân biệt 2 bệnh đứng đầu."""
    threshold = config.premise_cf_threshold
    candidates = collect_rule_symptoms(
        goal_id, wm, rules, symptoms, visited, threshold=threshold
    )
    if not candidates:
        return None

    map_top1 = (
        collect_rule_symptoms(
            top_two_goals[0], wm, rules, symptoms, set(), threshold=threshold
        )
        if len(top_two_goals) >= 1
        else {}
    )
    map_top2 = (
        collect_rule_symptoms(
            top_two_goals[1], wm, rules, symptoms, set(), threshold=threshold
        )
        if len(top_two_goals) >= 2
        else {}
    )

    ranked: list[MissingSymptomChoice] = []
    for sym_id, info in candidates.items():
        in_top1 = sym_id in map_top1
        in_top2 = sym_id in map_top2
        is_discriminating = 0
        if len(top_two_goals) >= 2:
            if in_top1 != in_top2:
                is_discriminating = 1
            elif in_top1 and in_top2 and map_top1[sym_id].polarities != map_top2[sym_id].polarities:
                is_discriminating = 1

        ranked.append(
            MissingSymptomChoice(
                sym_id=sym_id,
                score=(is_discriminating, info.rule_count, info.max_priority),
            )
        )

    ranked.sort(
        key=lambda item: (
            -item.score[0],
            -item.score[1],
            -item.score[2],
            item.sym_id,
        )
    )
    return ranked[0]


def backward_next_question(
    wm: WorkingMemory,
    rules: list[ProductionRule],
    frames: dict[str, ResolvedDiseaseFrame],
    symptoms: dict[str, Symptom],
    diseases: list[DiseaseCandidate],
    config: EngineConfig,
    include_draft: bool = False,
) -> Optional[BackwardQuestion]:
    """Chọn đúng 1 câu hỏi (1 symptom_id) tiếp theo theo suy diễn lùi."""
    if should_stop_asking(wm, diseases, config):
        return None

    active_rules = [
        rule for rule in rules if rule.status == "verified" or include_draft
    ]
    goals = select_related_candidate_goals(wm, active_rules, frames, symptoms, config)
    if not goals:
        return None

    top_two = (
        [item.fact_id for item in diseases[:2]]
        if len(diseases) >= 2
        else goals[:2]
    )

    top2_choices: list[tuple[int, str, MissingSymptomChoice]] = []
    for rank, goal_id in enumerate(top_two):
        choice = find_missing_symptom_for_goal(
            goal_id, wm, active_rules, symptoms, set(), top_two, config
        )
        if choice is not None:
            top2_choices.append((rank, goal_id, choice))

    if top2_choices:
        top2_choices.sort(
            key=lambda item: (
                -item[2].score[0],
                -item[2].score[1],
                -item[2].score[2],
                item[2].sym_id,
                item[0],
            )
        )
        _, chosen_goal, chosen = top2_choices[0]
        return BackwardQuestion(
            symptom_id=chosen.sym_id,
            question=symptoms[chosen.sym_id].question,
            goal_disease=chosen_goal,
            why=f"Phân biệt / kiểm chứng khả năng {frames[chosen_goal].name}",
        )

    for goal_id in goals:
        choice = find_missing_symptom_for_goal(
            goal_id, wm, active_rules, symptoms, set(), top_two, config
        )
        if choice is not None:
            return BackwardQuestion(
                symptom_id=choice.sym_id,
                question=symptoms[choice.sym_id].question,
                goal_disease=goal_id,
                why=f"Kiểm chứng khả năng {frames[goal_id].name}",
            )

    return None
