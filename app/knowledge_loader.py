"""Nạp động cơ sở tri thức JSON, giải quyết kế thừa Frame và kiểm tra hợp lệ."""

import json
import re
from pathlib import Path
from typing import Optional, Union

from pydantic import ValidationError

from app.schemas import (
    BaseFramesFile,
    DiseaseFrame,
    EngineConfig,
    FrameDefaults,
    GroupDiseasesFile,
    GroupRulesFile,
    GroupSummary,
    KnowledgeBase,
    NlpConfig,
    OutOfScopeFile,
    ProductionRule,
    RedFlagRule,
    RedFlagsFile,
    ResolvedDiseaseFrame,
    SourceRef,
    Symptom,
    SymptomsFile,
    ValidationResult,
)

SNAKE_CASE_ASCII_RE = re.compile(r"^[a-z][a-z0-9_]*$")
VALID_URL_RE = re.compile(r"^https?://\S+$")


class KnowledgeValidationError(Exception):
    """Ngoại lệ khi nạp tri thức ở chế độ strict nhưng phát hiện lỗi."""

    def __init__(self, result: ValidationResult) -> None:
        self.result = result
        super().__init__("; ".join(result.errors))


def _read_json(path: Path) -> dict:
    """Đọc nội dung JSON UTF-8 từ đĩa."""
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _merge_unique_lists(lists: list[list[str]], fallback: list[str]) -> list[str]:
    """Gộp danh sách từ cha tới con theo thứ tự và bỏ mục trùng lặp."""
    seen: set[str] = set()
    merged: list[str] = []
    for items in lists:
        for text in items:
            if text not in seen:
                seen.add(text)
                merged.append(text)
    if merged:
        return merged
    return list(dict.fromkeys(fallback))


def _is_valid_source(source: Optional[SourceRef]) -> bool:
    """Kiểm tra nguồn có đủ tiêu đề và URL http/https hợp lệ không."""
    if source is None:
        return False
    return bool(source.title.strip()) and bool(VALID_URL_RE.match(source.url.strip()))


def _build_inheritance_chain(
    frame_id: str,
    raw_frames: dict[str, DiseaseFrame],
    errors: list[str],
) -> list[DiseaseFrame]:
    """Dựng chuỗi kế thừa từ Frame gốc đến Frame hiện tại; phát hiện thiếu/vòng lặp."""
    chain_bottom_up: list[DiseaseFrame] = []
    visiting: set[str] = set()
    current_id: Optional[str] = frame_id

    while current_id is not None:
        if current_id in visiting:
            errors.append(f"Phát hiện vòng lặp kế thừa Frame (is_a) tại '{current_id}'")
            return []
        if current_id not in raw_frames:
            errors.append(f"Frame '{frame_id}' kế thừa is_a='{current_id}' không tồn tại")
            return []
        visiting.add(current_id)
        frame = raw_frames[current_id]
        chain_bottom_up.append(frame)
        current_id = frame.is_a

    chain_bottom_up.reverse()
    return chain_bottom_up


def _resolve_single_slot(chain: list[DiseaseFrame], attr: str, fallback: Optional[object]) -> object:
    """Lấy giá trị slot đơn đầu tiên khác None từ con lên cha rồi về defaults."""
    for frame in reversed(chain):
        value = getattr(frame, attr)
        if value is not None:
            return value
    return fallback


def resolve_all_frames(
    raw_frames: dict[str, DiseaseFrame],
    defaults: FrameDefaults,
    errors: list[str],
) -> dict[str, ResolvedDiseaseFrame]:
    """Giải quyết kế thừa toàn bộ Frame từ cha tới con."""
    resolved: dict[str, ResolvedDiseaseFrame] = {}
    for frame_id, frame in raw_frames.items():
        chain = _build_inheritance_chain(frame_id, raw_frames, errors)
        if not chain:
            continue

        resolved[frame_id] = ResolvedDiseaseFrame(
            id=frame.id,
            is_frame_class=frame.is_frame_class,
            name=frame.name,
            group=_resolve_single_slot(chain, "group", None),
            is_a=frame.is_a,
            typical_symptoms=list(frame.typical_symptoms),
            risk_level=_resolve_single_slot(chain, "risk_level", defaults.risk_level),
            department=_resolve_single_slot(chain, "department", defaults.department),
            care_advice=_merge_unique_lists(
                [item.care_advice for item in chain], defaults.care_advice
            ),
            danger_signs_urgent=_merge_unique_lists(
                [item.danger_signs_urgent for item in chain], defaults.danger_signs_urgent
            ),
            danger_signs_emergency=_merge_unique_lists(
                [item.danger_signs_emergency for item in chain],
                defaults.danger_signs_emergency,
            ),
            risk_groups=_merge_unique_lists(
                [item.risk_groups for item in chain],
                [],
            ),
            source=_resolve_single_slot(chain, "source", None),
            inheritance_chain=[item.id for item in chain],
        )
    return resolved


def _detect_implies_cycles(
    symptoms: dict[str, Symptom],
    errors: list[str],
) -> None:
    """Kiểm tra đồ thị quan hệ implies giữa các triệu chứng không được có chu trình."""
    state: dict[str, int] = {}

    def dfs(sym_id: str, path: list[str]) -> bool:
        state[sym_id] = 1
        sym = symptoms.get(sym_id)
        if sym is not None:
            for nxt in sym.implies:
                if nxt not in symptoms:
                    continue
                nxt_state = state.get(nxt, 0)
                if nxt_state == 1:
                    start = path.index(nxt) if nxt in path else 0
                    cycle_str = " -> ".join(path[start:] + [nxt])
                    errors.append(
                        f"Phát hiện chu trình trong quan hệ implies triệu chứng: {cycle_str}"
                    )
                    return True
                if nxt_state == 0 and dfs(nxt, path + [nxt]):
                    return True
        state[sym_id] = 2
        return False

    for sym_id in sorted(symptoms.keys()):
        if state.get(sym_id, 0) == 0 and dfs(sym_id, [sym_id]):
            break


def _detect_rule_cycles(rules: list[ProductionRule], errors: list[str]) -> None:
    """Kiểm tra đồ thị phụ thuộc giữa các luật phải là DAG (không có chu trình)."""
    adjacency: dict[str, set[str]] = {}
    for rule in rules:
        premises = rule.if_.all + rule.if_.any + rule.if_.not_
        for src in premises:
            adjacency.setdefault(src, set()).add(rule.then.fact_id)

    state: dict[str, int] = {}  # 0: chưa thăm, 1: đang thăm, 2: đã xong

    def dfs(node: str, path: list[str]) -> bool:
        state[node] = 1
        for nxt in sorted(adjacency.get(node, set())):
            nxt_state = state.get(nxt, 0)
            if nxt_state == 1:
                cycle_start = path.index(nxt) if nxt in path else 0
                cycle_str = " -> ".join(path[cycle_start:] + [nxt])
                errors.append(f"Phát hiện chu trình phụ thuộc giữa các luật: {cycle_str}")
                return True
            if nxt_state == 0 and dfs(nxt, path + [nxt]):
                return True
        state[node] = 2
        return False

    for start_node in sorted(adjacency.keys()):
        if state.get(start_node, 0) == 0:
            if dfs(start_node, [start_node]):
                break


def _is_valid_evidence(evidence: Union[str, list[str]]) -> bool:
    """Kiểm tra evidence là một câu liền mạch hoặc danh sách các câu nguyên văn không rỗng."""
    if isinstance(evidence, str):
        return bool(evidence.strip())
    if isinstance(evidence, list):
        return len(evidence) > 0 and all(
            isinstance(item, str) and bool(item.strip()) for item in evidence
        )
    return False


def _validate_rule_common(
    rule_id: str,
    condition_all: list[str],
    condition_any: list[str],
    condition_not: list[str],
    source: Optional[SourceRef],
    evidence: Union[str, list[str]],
    known_premises: set[str],
    errors: list[str],
    label: str,
) -> None:
    """Kiểm tra phần dùng chung cho ProductionRule và RedFlagRule."""
    if not _is_valid_source(source):
        errors.append(f"{label} '{rule_id}' thiếu source hợp lệ (title và url http/https)")

    if not _is_valid_evidence(evidence):
        errors.append(
            f"{label} '{rule_id}' thiếu evidence (câu trích nguyên văn từ trang nguồn)"
        )

    if not condition_all and not condition_any:
        errors.append(
            f"{label} '{rule_id}' không hợp lệ: 'all' và 'any' không được đồng thời rỗng"
        )

    for fact_id in condition_all + condition_any + condition_not:
        if fact_id not in known_premises:
            errors.append(
                f"{label} '{rule_id}' tham chiếu điều kiện '{fact_id}' chưa được khai báo"
            )


def _validate_loaded_kb(
    symptoms: dict[str, Symptom],
    raw_frames: dict[str, DiseaseFrame],
    resolved_frames: dict[str, ResolvedDiseaseFrame],
    rules: list[ProductionRule],
    red_flags: list[RedFlagRule],
    group_folders: dict[str, GroupDiseasesFile],
    errors: list[str],
    warnings: list[str],
) -> None:
    """Kiểm tra toàn bộ ràng buộc ngữ nghĩa trên cơ sở tri thức đã nạp."""
    symptom_ids = set(symptoms.keys())
    disease_ids = {
        fid for fid, frame in raw_frames.items() if not frame.is_frame_class
    }
    produced_ids = {rule.then.fact_id for rule in rules}
    rule_ids = {rule.id for rule in rules}

    for sym_id, sym in symptoms.items():
        if not SNAKE_CASE_ASCII_RE.match(sym_id):
            errors.append(
                f"Triệu chứng '{sym_id}' phải dùng ASCII không dấu dạng snake_case"
            )
        if sym_id in raw_frames:
            errors.append(f"ID '{sym_id}' bị trùng giữa triệu chứng và Frame")
        for implied_id in sym.implies:
            if implied_id not in symptom_ids:
                errors.append(
                    f"Triệu chứng '{sym_id}' khai báo implies='{implied_id}' không tồn tại"
                )
    _detect_implies_cycles(symptoms, errors)

    for fid, frame in raw_frames.items():
        if not frame.is_frame_class:
            resolved = resolved_frames.get(fid)
            effective_source = resolved.source if resolved else frame.source
            if not _is_valid_source(effective_source):
                errors.append(f"Bệnh '{fid}' thiếu source hợp lệ (title và url http/https)")
        for sym_id in frame.typical_symptoms + frame.secondary_symptoms:
            if sym_id not in symptom_ids:
                errors.append(
                    f"Frame '{fid}' tham chiếu triệu chứng '{sym_id}' không tồn tại"
                )

    for group_id, group_file in group_folders.items():
        if group_file.group_id != group_id:
            errors.append(
                f"Thư mục '{group_id}' không khớp group_id '{group_file.group_id}' trong diseases.json"
            )
        for frame in group_file.frames:
            if frame.group and frame.group != group_id:
                errors.append(
                    f"Frame '{frame.id}' trong nhóm '{group_id}' có group='{frame.group}' không khớp"
                )

    known_premises = symptom_ids | produced_ids
    for rule in rules:
        _validate_rule_common(
            rule.id,
            rule.if_.all,
            rule.if_.any,
            rule.if_.not_,
            rule.source,
            rule.evidence,
            known_premises,
            errors,
            "Luật",
        )
        if not (-1.0 <= rule.cf <= 1.0):
            errors.append(f"Luật '{rule.id}' có cf={rule.cf} nằm ngoài [-1.0, 1.0]")
        if rule.then.type == "disease":
            if rule.role is None:
                errors.append(
                    f"Luật bệnh '{rule.id}' thiếu trường 'role' (core | support | negative)"
                )
            elif rule.cf < 0.0 and rule.role != "negative":
                errors.append(
                    f"Luật '{rule.id}' có cf={rule.cf} < 0 nhưng role='{rule.role}' (phải là 'negative')"
                )
            elif rule.cf >= 0.0 and rule.role == "negative":
                errors.append(
                    f"Luật '{rule.id}' có role='negative' nhưng cf={rule.cf} >= 0"
                )
        if rule.then.type == "disease" and rule.then.fact_id not in disease_ids:
            errors.append(
                f"Luật '{rule.id}' kết luận bệnh '{rule.then.fact_id}' không tồn tại trong danh sách bệnh"
            )
        if rule.then.type == "intermediate" and (
            rule.then.fact_id in symptom_ids or rule.then.fact_id in disease_ids
        ):
            errors.append(
                f"Fact trung gian '{rule.then.fact_id}' ở luật '{rule.id}' bị trùng với triệu chứng hoặc bệnh"
            )
        if rule.if_.not_:
            warnings.append(
                f"Luật chẩn đoán '{rule.id}' đang dùng 'not'; nên ưu tiên tách thành luật có cf < 0."
            )

    core_diseases = {
        rule.then.fact_id
        for rule in rules
        if rule.then.type == "disease" and rule.role == "core" and rule.cf > 0.0
    }
    for did in sorted(disease_ids):
        if did not in core_diseases:
            errors.append(f"Bệnh '{did}' thiếu luật lõi (role='core')")

    for rf in red_flags:
        if rf.id in rule_ids:
            errors.append(f"ID '{rf.id}' bị trùng giữa red_flag và luật chẩn đoán")
        _validate_rule_common(
            rf.id,
            rf.if_.all,
            rf.if_.any,
            rf.if_.not_,
            rf.source,
            rf.evidence,
            known_premises,
            errors,
            "RedFlag",
        )

    _warn_shared_symptoms_same_target(rules, symptom_ids, warnings)
    common_symptoms = _compute_common_symptoms(rules, symptom_ids, raw_frames)
    _validate_core_rule_paths(rules, symptom_ids, common_symptoms, errors)
    _warn_common_and_secondary_rules(rules, symptom_ids, common_symptoms, raw_frames, warnings)
    _detect_rule_cycles(rules, errors)


def _compute_common_symptoms(
    rules: list[ProductionRule],
    symptom_ids: set[str],
    raw_frames: Optional[dict[str, DiseaseFrame]] = None,
) -> set[str]:
    """Xác định triệu chứng chung: xuất hiện ở >= 2 bệnh cùng nhóm hoặc >= 3 bệnh nói chung."""
    rules_by_target: dict[str, list[ProductionRule]] = {}
    for rule in rules:
        rules_by_target.setdefault(rule.then.fact_id, []).append(rule)

    def collect_for_fact(fact_id: str, visited: set[str]) -> set[str]:
        if fact_id in visited:
            return set()
        next_visited = visited | {fact_id}
        found: set[str] = set()
        for r in rules_by_target.get(fact_id, []):
            if r.cf <= 0.0:
                continue
            for f in r.if_.all + r.if_.any + r.if_.not_:
                if f in symptom_ids:
                    found.add(f)
                else:
                    found.update(collect_for_fact(f, next_visited))
        return found

    sym_to_diseases: dict[str, set[str]] = {}
    sym_to_group_diseases: dict[tuple[str, str], set[str]] = {}
    for rule in rules:
        if rule.then.type != "disease" or rule.cf <= 0.0:
            continue
        disease_id = rule.then.fact_id
        frame = raw_frames.get(disease_id) if raw_frames else None
        group_id = (frame.group if frame and frame.group else rule.group) or "__default__"
        for sym_id in collect_for_fact(disease_id, set()):
            sym_to_diseases.setdefault(sym_id, set()).add(disease_id)
            sym_to_group_diseases.setdefault((sym_id, group_id), set()).add(disease_id)

    common = {sym_id for sym_id, diseases in sym_to_diseases.items() if len(diseases) >= 3}
    for (sym_id, _), diseases in sym_to_group_diseases.items():
        if len(diseases) >= 2:
            common.add(sym_id)
    return common


def _expand_fact_paths(
    fact_id: str,
    rules_by_target: dict[str, list[ProductionRule]],
    symptom_ids: set[str],
    visited: set[str],
) -> list[frozenset[str]]:
    if fact_id in symptom_ids:
        return [frozenset({fact_id})]
    if fact_id in visited:
        return []
    next_visited = visited | {fact_id}
    paths: list[frozenset[str]] = []
    for r in rules_by_target.get(fact_id, []):
        if r.cf <= 0.0:
            continue
        paths.extend(_expand_rule_paths(r, rules_by_target, symptom_ids, next_visited))
    return paths


def _expand_rule_paths(
    rule: ProductionRule,
    rules_by_target: dict[str, list[ProductionRule]],
    symptom_ids: set[str],
    visited: set[str],
) -> list[frozenset[str]]:
    paths: list[frozenset[str]] = [frozenset()]
    for fact_id in rule.if_.all:
        sub_paths = _expand_fact_paths(fact_id, rules_by_target, symptom_ids, visited)
        if not sub_paths:
            return []
        paths = [p | sp for p in paths for sp in sub_paths]

    if rule.if_.any:
        any_paths: list[frozenset[str]] = []
        for fact_id in rule.if_.any:
            any_paths.extend(_expand_fact_paths(fact_id, rules_by_target, symptom_ids, visited))
        if not any_paths:
            return []
        paths = [p | ap for p in paths for ap in any_paths]
    return paths


def _validate_core_rule_paths(
    rules: list[ProductionRule],
    symptom_ids: set[str],
    common_symptoms: set[str],
    errors: list[str],
) -> None:
    """Lỗi nếu luật core tồn tại đường kích hoạt chỉ cần <= 1 triệu chứng chung."""
    rules_by_target: dict[str, list[ProductionRule]] = {}
    for rule in rules:
        rules_by_target.setdefault(rule.then.fact_id, []).append(rule)

    for rule in rules:
        if rule.then.type != "disease" or rule.role != "core" or rule.cf <= 0.0:
            continue
        paths = _expand_rule_paths(rule, rules_by_target, symptom_ids, set())
        for path in paths:
            has_distinctive = any(s not in common_symptoms for s in path)
            common_count = sum(1 for s in path if s in common_symptoms)
            if not has_distinctive and common_count < 2:
                errors.append(
                    f"Luật lõi '{rule.id}' vi phạm điều kiện triệu chứng chung: "
                    f"tồn tại đường kích hoạt chỉ cần 1 triệu chứng chung ({sorted(path)})."
                )
                break


def _warn_common_and_secondary_rules(
    rules: list[ProductionRule],
    symptom_ids: set[str],
    common_symptoms: set[str],
    raw_frames: dict[str, DiseaseFrame],
    warnings: list[str],
) -> None:
    """Cảnh báo luật support CF > 0.35 chỉ dùng triệu chứng chung hoặc luật chỉ dùng triệu chứng có thể kèm."""
    secondary_markers = ("you may also have", "may also get", "can also cause", "có thể kèm")
    primary_markers = (
        "main symptoms",
        "symptoms include",
        "common symptoms",
        "symptoms of",
        "worse after eating",
    )

    for rule in rules:
        pos_facts = rule.if_.all + rule.if_.any
        pos_syms = [f for f in pos_facts if f in symptom_ids]
        has_intermediate = any(f not in symptom_ids for f in pos_facts)
        if not pos_syms or has_intermediate:
            continue

        if (
            rule.role == "support"
            and rule.cf > 0.35
            and all(s in common_symptoms for s in pos_syms)
        ):
            warnings.append(
                f"Triệu chứng chung: luật '{rule.id}' có cf={rule.cf} > 0.35 "
                f"nhưng mọi symptom_id trong all/any ({pos_syms}) đều là triệu chứng chung."
            )

        warned_secondary = False
        if rule.then.type == "disease":
            frame = raw_frames.get(rule.then.fact_id)
            if frame is not None and frame.secondary_symptoms:
                if all(s in frame.secondary_symptoms for s in pos_syms):
                    warnings.append(
                        f"Triệu chứng có thể kèm: luật '{rule.id}' chỉ dùng triệu chứng "
                        f"trong secondary_symptoms của '{frame.id}' ({pos_syms})."
                    )
                    warned_secondary = True

        if not warned_secondary:
            ev_text = (
                " ".join(rule.evidence) if isinstance(rule.evidence, list) else rule.evidence
            ).lower()
            if any(m in ev_text for m in secondary_markers) and not any(
                m in ev_text for m in primary_markers
            ):
                warnings.append(
                    f"Triệu chứng có thể kèm: luật '{rule.id}' có evidence chỉ trích mục 'may also have'."
                )


def _warn_shared_symptoms_same_target(
    rules: list[ProductionRule],
    symptom_ids: set[str],
    warnings: list[str],
) -> None:
    """Cảnh báo nếu hai luật trở lên cùng sinh ra 1 bệnh/fact mà dùng chung symptom_id."""
    usage: dict[tuple[str, str], list[str]] = {}
    for rule in rules:
        target_id = rule.then.fact_id
        rule_symptoms = {
            f
            for f in (rule.if_.all + rule.if_.any + rule.if_.not_)
            if f in symptom_ids
        }
        for sym_id in sorted(rule_symptoms):
            usage.setdefault((target_id, sym_id), []).append(rule.id)

    for (target_id, sym_id), rule_ids in sorted(usage.items()):
        if len(rule_ids) >= 2:
            warnings.append(
                f"Trùng bằng chứng: các luật {rule_ids} cùng sinh ra '{target_id}' "
                f"nhưng dùng chung symptom_id '{sym_id}'."
            )


def load_and_validate(
    knowledge_dir: Path | str = Path("knowledge"),
    strict: bool = False,
) -> tuple[KnowledgeBase, ValidationResult]:
    """Nạp toàn bộ cơ sở tri thức từ thư mục và chạy kiểm tra hợp lệ."""
    base_path = Path(knowledge_dir)
    errors: list[str] = []
    warnings: list[str] = []

    config = EngineConfig()
    config_path = base_path / "config.json"
    if config_path.exists():
        try:
            config = EngineConfig.model_validate(_read_json(config_path))
        except (ValidationError, json.JSONDecodeError) as exc:
            errors.append(f"Lỗi đọc config.json: {exc}")
    else:
        errors.append("Thiếu tệp knowledge/config.json")

    symptoms: dict[str, Symptom] = {}
    symptoms_path = base_path / "symptoms.json"
    if symptoms_path.exists():
        try:
            sym_file = SymptomsFile.model_validate(_read_json(symptoms_path))
            for sym in sym_file.symptoms:
                if sym.id in symptoms:
                    errors.append(f"Trùng symptom id '{sym.id}' trong symptoms.json")
                else:
                    symptoms[sym.id] = sym
        except (ValidationError, json.JSONDecodeError) as exc:
            errors.append(f"Lỗi đọc symptoms.json: {exc}")
    else:
        errors.append("Thiếu tệp knowledge/symptoms.json")

    defaults = FrameDefaults()
    raw_frames: dict[str, DiseaseFrame] = {}
    base_frames_path = base_path / "base_frames.json"
    if base_frames_path.exists():
        try:
            base_file = BaseFramesFile.model_validate(_read_json(base_frames_path))
            defaults = base_file.defaults
            for frame in base_file.frames:
                if frame.id in raw_frames:
                    errors.append(f"Trùng frame id '{frame.id}' trong base_frames.json")
                else:
                    raw_frames[frame.id] = frame
        except (ValidationError, json.JSONDecodeError) as exc:
            errors.append(f"Lỗi đọc base_frames.json: {exc}")
    else:
        errors.append("Thiếu tệp knowledge/base_frames.json")

    red_flags: list[RedFlagRule] = []
    seen_rf_ids: set[str] = set()
    rf_path = base_path / "red_flags.json"
    if rf_path.exists():
        try:
            rf_file = RedFlagsFile.model_validate(_read_json(rf_path))
            for rf in rf_file.red_flags:
                if rf.id in seen_rf_ids:
                    errors.append(f"Trùng red_flag id '{rf.id}' trong red_flags.json")
                else:
                    seen_rf_ids.add(rf.id)
                    red_flags.append(rf)
        except (ValidationError, json.JSONDecodeError) as exc:
            errors.append(f"Lỗi đọc red_flags.json: {exc}")
    else:
        errors.append("Thiếu tệp knowledge/red_flags.json")

    group_folders: dict[str, GroupDiseasesFile] = {}
    rules: list[ProductionRule] = []
    seen_rule_ids: set[str] = set()

    if base_path.exists():
        for subdir in sorted(p for p in base_path.iterdir() if p.is_dir() and not p.name.startswith(".")):
            group_name = subdir.name
            diseases_path = subdir / "diseases.json"
            rules_path = subdir / "rules.json"

            if not diseases_path.exists():
                errors.append(f"Nhóm '{group_name}' thiếu tệp diseases.json")
            else:
                try:
                    grp_diseases = GroupDiseasesFile.model_validate(_read_json(diseases_path))
                    group_folders[group_name] = grp_diseases
                    for frame in grp_diseases.frames:
                        if frame.id in raw_frames:
                            errors.append(
                                f"Trùng frame id '{frame.id}' giữa các nhóm hoặc trong nhóm '{group_name}'"
                            )
                        else:
                            raw_frames[frame.id] = frame
                except (ValidationError, json.JSONDecodeError) as exc:
                    errors.append(f"Lỗi đọc {group_name}/diseases.json: {exc}")

            if not rules_path.exists():
                errors.append(f"Nhóm '{group_name}' thiếu tệp rules.json")
            else:
                try:
                    grp_rules = GroupRulesFile.model_validate(_read_json(rules_path))
                    if grp_rules.group != group_name:
                        errors.append(
                            f"Thư mục '{group_name}' không khớp group='{grp_rules.group}' trong rules.json"
                        )
                    for rule in grp_rules.rules:
                        if rule.id in seen_rule_ids:
                            errors.append(
                                f"Trùng rule id '{rule.id}' tại nhóm '{group_name}'"
                            )
                        else:
                            seen_rule_ids.add(rule.id)
                            rule.group = grp_rules.group
                            rules.append(rule)
                except (ValidationError, json.JSONDecodeError) as exc:
                    errors.append(f"Lỗi đọc {group_name}/rules.json: {exc}")

    resolved_frames = resolve_all_frames(raw_frames, defaults, errors)
    _validate_loaded_kb(
        symptoms=symptoms,
        raw_frames=raw_frames,
        resolved_frames=resolved_frames,
        rules=rules,
        red_flags=red_flags,
        group_folders=group_folders,
        errors=errors,
        warnings=warnings,
    )

    groups: dict[str, GroupSummary] = {}
    for group_id, grp_file in group_folders.items():
        group_class = next(
            (f for f in grp_file.frames if f.is_frame_class), None
        )
        resolved_class = resolved_frames.get(group_class.id) if group_class else None
        department = resolved_class.department if resolved_class else defaults.department
        disease_count = sum(1 for f in grp_file.frames if not f.is_frame_class)
        groups[group_id] = GroupSummary(
            group_id=group_id,
            group_name=grp_file.group_name,
            department=department,
            disease_count=disease_count,
        )

    nlp_cfg = NlpConfig()
    nlp_path = base_path / "nlp.json"
    if nlp_path.exists():
        try:
            nlp_cfg = NlpConfig.model_validate(_read_json(nlp_path))
        except (ValidationError, json.JSONDecodeError) as exc:
            errors.append(f"Lỗi đọc nlp.json: {exc}")

    oos_cfg = OutOfScopeFile()
    oos_path = base_path / "out_of_scope.json"
    if oos_path.exists():
        try:
            oos_cfg = OutOfScopeFile.model_validate(_read_json(oos_path))
        except (ValidationError, json.JSONDecodeError) as exc:
            errors.append(f"Lỗi đọc out_of_scope.json: {exc}")

    kb = KnowledgeBase(
        config=config,
        symptoms=symptoms,
        groups=groups,
        raw_frames=raw_frames,
        frames=resolved_frames,
        rules=rules,
        red_flags=red_flags,
        defaults=defaults,
        nlp=nlp_cfg,
        out_of_scope=oos_cfg,
    )
    result = ValidationResult(is_valid=(len(errors) == 0), errors=errors, warnings=warnings)
    if strict and not result.is_valid:
        raise KnowledgeValidationError(result)
    return kb, result
