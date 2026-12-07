"""Kiểm thử nạp động cơ sở tri thức, kế thừa Frame và bộ kiểm tra validate."""

import json
import shutil
from pathlib import Path

import pytest

from app.knowledge_loader import KnowledgeValidationError, load_and_validate

FIXTURE_KB = Path(__file__).parent / "fixtures" / "sample_kb"


def _copy_fixture_kb(tmp_path: Path) -> Path:
    """Sao chép cơ sở tri thức giả sang thư mục tạm để test từng ca lỗi."""
    target = tmp_path / "kb"
    shutil.copytree(FIXTURE_KB, target)
    return target


def _mutate_json(path: Path, modifier) -> None:
    """Đọc, sửa và ghi lại tệp JSON trong thư mục test tạm."""
    data = json.loads(path.read_text(encoding="utf-8"))
    modifier(data)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def test_load_valid_fixture_kb_and_dynamic_groups():
    kb, result = load_and_validate(FIXTURE_KB, strict=True)

    assert result.is_valid is True
    assert result.errors == []
    assert result.warnings == []
    assert set(kb.groups.keys()) == {"nhom_thu_1", "nhom_thu_2"}
    assert set(kb.symptoms.keys()) == {"tc_a", "tc_b", "tc_c", "tc_cap_cuu"}
    assert len(kb.rules) == 3
    assert len(kb.red_flags) == 1


def test_frame_inheritance_merges_lists_and_falls_back_to_defaults():
    kb, result = load_and_validate(FIXTURE_KB, strict=True)
    assert result.is_valid is True

    # benh_gia_1 kế thừa risk_level, department từ frame_nhom_1; gộp cha + con và khử trùng
    f1 = kb.frames["benh_gia_1"]
    assert f1.inheritance_chain == ["benh_tong_quat", "frame_nhom_1", "benh_gia_1"]
    assert f1.risk_level == "trung_binh"
    assert f1.department == "Khoa Thử 1"
    assert f1.care_advice == [
        "Uống đủ nước mỗi ngày",
        "Không tự ý dùng thuốc quá liều",
        "Giữ ấm cơ thể",
        "Theo dõi thân nhiệt",
    ]
    assert f1.danger_signs_urgent == [
        "Triệu chứng nặng lên nhanh",
        "Sốt cao kéo dài",
        "Mệt lả nhiều",
    ]
    assert f1.danger_signs_emergency == [
        "Khó thở dữ dội",
        "Tím tái",
        "Lú lẫn đột ngột",
    ]

    # benh_gia_2 fallback department từ defaults (vì benh_tong_quat và frame_nhom_2 đều null)
    f2 = kb.frames["benh_gia_2"]
    assert f2.department == "Khoa Khám bệnh mặc định"
    assert f2.risk_level == "thap"


def test_dynamic_third_group_discovered_without_code_change(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path)
    grp3 = kb_dir / "nhom_thu_3"
    grp3.mkdir()
    (grp3 / "diseases.json").write_text(
        json.dumps(
            {
                "version": "1.0",
                "group_id": "nhom_thu_3",
                "group_name": "Nhóm thử 3",
                "frames": [
                    {
                        "id": "benh_gia_3",
                        "is_frame_class": False,
                        "name": "Bệnh giả 3",
                        "group": "nhom_thu_3",
                        "is_a": "benh_tong_quat",
                        "typical_symptoms": ["tc_a"],
                        "department": "Khoa Mới",
                        "source": {"title": "Nguon 3", "url": "https://example.org/d3"},
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    (grp3 / "rules.json").write_text(
        json.dumps(
            {
                "version": "1.0",
                "group": "nhom_thu_3",
                "rules": [
                    {
                        "id": "R_T3_01",
                        "name": "Luật giả 3",
                        "role": "core",
                        "if": {"all": ["tc_a"], "any": [], "not": []},
                        "then": {"type": "disease", "fact_id": "benh_gia_3"},
                        "cf": 0.5,
                        "source": {"title": "Nguon R3", "url": "https://example.org/r3"},
                        "evidence": "Sample evidence 3.",
                        "status": "draft",
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    kb, result = load_and_validate(kb_dir, strict=True)
    assert result.is_valid is True
    assert "nhom_thu_3" in kb.groups
    assert kb.groups["nhom_thu_3"].department == "Khoa Khám bệnh mặc định"
    assert kb.frames["benh_gia_3"].department == "Khoa Mới"


def test_validate_detects_duplicate_ids(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path)
    _mutate_json(
        kb_dir / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"].append({**d["rules"][0], "id": "R_T1_01"}),
    )

    _, result = load_and_validate(kb_dir)
    assert result.is_valid is False
    assert any("Trùng rule id 'R_T1_01'" in err for err in result.errors)


def test_validate_detects_rule_cycle(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path)
    _mutate_json(
        kb_dir / "nhom_thu_1" / "rules.json",
        lambda d: d["rules"].extend(
            [
                {
                    "id": "R_CYC_1",
                    "name": "Chu trình 1",
                    "if": {"all": ["tg_y"], "any": [], "not": []},
                    "then": {"type": "intermediate", "fact_id": "tg_x"},
                    "cf": 0.5,
                    "source": {"title": "Src", "url": "https://example.org/c1"},
                    "evidence": "Cycle evidence 1.",
                    "status": "draft",
                },
                {
                    "id": "R_CYC_2",
                    "name": "Chu trình 2",
                    "if": {"all": ["tg_x"], "any": [], "not": []},
                    "then": {"type": "intermediate", "fact_id": "tg_y"},
                    "cf": 0.5,
                    "source": {"title": "Src", "url": "https://example.org/c2"},
                    "evidence": "Cycle evidence 2.",
                    "status": "draft",
                },
            ]
        ),
    )

    _, result = load_and_validate(kb_dir)
    assert result.is_valid is False
    assert any("chu trình phụ thuộc" in err.lower() for err in result.errors)


def test_validate_detects_missing_source(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path)
    _mutate_json(
        kb_dir / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"][0].__setitem__("source", None),
    )

    _, result = load_and_validate(kb_dir)
    assert result.is_valid is False
    assert any("thiếu source" in err.lower() for err in result.errors)


def test_validate_rejects_rule_with_empty_all_and_any(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path)
    _mutate_json(
        kb_dir / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"][0].__setitem__(
            "if", {"all": [], "any": [], "not": ["tc_c"]}
        ),
    )

    _, result = load_and_validate(kb_dir)
    assert result.is_valid is False
    assert any("'all' và 'any' không được đồng thời rỗng" in err for err in result.errors)


def test_validate_warns_when_diagnostic_rule_uses_not(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path)
    _mutate_json(
        kb_dir / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"][0].__setitem__(
            "if", {"all": ["tc_c"], "any": [], "not": ["tc_a"]}
        ),
    )

    _, result = load_and_validate(kb_dir, strict=True)
    assert result.is_valid is True
    assert result.errors == []
    assert any("đang dùng 'not'" in w for w in result.warnings)


def test_validate_detects_bad_reference_and_strict_raises(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path)
    _mutate_json(
        kb_dir / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"][0].__setitem__(
            "if", {"all": ["khong_ton_tai"], "any": [], "not": []}
        ),
    )

    _, result = load_and_validate(kb_dir)
    assert result.is_valid is False
    assert any("khong_ton_tai" in err for err in result.errors)

    with pytest.raises(KnowledgeValidationError):
        load_and_validate(kb_dir, strict=True)


def test_validate_rejects_non_ascii_symptom_id(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path)
    _mutate_json(
        kb_dir / "symptoms.json",
        lambda d: d["symptoms"].append(
            {
                "id": "sốt_cao",
                "name": "Sốt cao",
                "synonyms": ["sốt cao"],
                "question": "Bạn có sốt cao không?",
            }
        ),
    )

    _, result = load_and_validate(kb_dir)
    assert result.is_valid is False
    assert any("snake_case" in err for err in result.errors)


def test_validate_detects_frame_is_a_cycle(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path)
    _mutate_json(
        kb_dir / "nhom_thu_1" / "diseases.json",
        lambda d: d["frames"][0].__setitem__("is_a", "benh_gia_1"),
    )

    _, result = load_and_validate(kb_dir)
    assert result.is_valid is False
    assert any("vòng lặp kế thừa Frame" in err for err in result.errors)


def test_validate_rejects_rule_cf_out_of_range(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path)
    _mutate_json(
        kb_dir / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"][0].__setitem__("cf", 1.2),
    )
    _, result_high = load_and_validate(kb_dir)
    assert result_high.is_valid is False
    assert any("nằm ngoài [-1.0, 1.0]" in err for err in result_high.errors)

    _mutate_json(
        kb_dir / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"][0].__setitem__("cf", -1.5),
    )
    _, result_low = load_and_validate(kb_dir)
    assert result_low.is_valid is False
    assert any("nằm ngoài [-1.0, 1.0]" in err for err in result_low.errors)


def test_validate_detects_duplicate_frame_id_across_groups(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path)
    _mutate_json(
        kb_dir / "nhom_thu_2" / "diseases.json",
        lambda d: d["frames"].append({**d["frames"][1], "id": "benh_gia_1"}),
    )

    _, result = load_and_validate(kb_dir)
    assert result.is_valid is False
    assert any("Trùng frame id 'benh_gia_1'" in err for err in result.errors)


def test_validate_rejects_invalid_then_type(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path)
    _mutate_json(
        kb_dir / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"][0]["then"].__setitem__("type", "invalid_type"),
    )

    _, result = load_and_validate(kb_dir)
    assert result.is_valid is False
    assert len(result.errors) >= 1


def test_validate_rejects_disease_consequence_without_disease_frame(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path)
    _mutate_json(
        kb_dir / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"][0]["then"].__setitem__("fact_id", "benh_khong_ton_tai"),
    )

    _, result = load_and_validate(kb_dir)
    assert result.is_valid is False
    assert any("benh_khong_ton_tai" in err and "không tồn tại" in err for err in result.errors)

    # Trỏ tới frame lớp (is_frame_class=True) cũng không hợp lệ làm kết luận bệnh
    _mutate_json(
        kb_dir / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"][0]["then"].__setitem__("fact_id", "frame_nhom_1"),
    )
    _, result_class = load_and_validate(kb_dir)
    assert result_class.is_valid is False
    assert any("frame_nhom_1" in err for err in result_class.errors)


def test_validate_rejects_premise_not_symptom_and_not_produced_by_any_rule(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path)
    # Tham chiếu trung gian chưa có luật sinh
    _mutate_json(
        kb_dir / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"][0].__setitem__("if", {"all": ["fact_chua_sinh"], "any": [], "not": []}),
    )

    _, result = load_and_validate(kb_dir)
    assert result.is_valid is False
    assert any("fact_chua_sinh" in err and "chưa được khai báo" in err for err in result.errors)

    # Tham chiếu một disease frame tồn tại nhưng KHÔNG có luật nào sinh ra nó
    _mutate_json(
        kb_dir / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"].clear(),
    )
    _mutate_json(
        kb_dir / "nhom_thu_1" / "rules.json",
        lambda d: d["rules"][1].__setitem__("if", {"all": ["trung_gian_1", "benh_gia_2"], "any": [], "not": []}),
    )
    _, result_unproduced = load_and_validate(kb_dir)
    assert result_unproduced.is_valid is False
    assert any("benh_gia_2" in err and "chưa được khai báo" in err for err in result_unproduced.errors)


def test_validate_detects_missing_evidence(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path)
    _mutate_json(
        kb_dir / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"][0].__setitem__("evidence", "   "),
    )

    _, result = load_and_validate(kb_dir)
    assert result.is_valid is False
    assert any("thiếu evidence" in err.lower() for err in result.errors)

    kb_dir_rf = _copy_fixture_kb(tmp_path / "rf")
    _mutate_json(
        kb_dir_rf / "red_flags.json",
        lambda d: d["red_flags"][0].__setitem__("evidence", ""),
    )
    _, result_rf = load_and_validate(kb_dir_rf)
    assert result_rf.is_valid is False
    assert any("thiếu evidence" in err.lower() for err in result_rf.errors)

    # Danh sách rỗng hoặc chứa phần tử rỗng cũng báo lỗi; danh sách câu hợp lệ được chấp nhận
    kb_dir_list = _copy_fixture_kb(tmp_path / "ev_list")
    _mutate_json(
        kb_dir_list / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"][0].__setitem__("evidence", ["Cau 1.", "Cau 2."]),
    )
    _, result_ok_list = load_and_validate(kb_dir_list, strict=True)
    assert result_ok_list.is_valid is True

    _mutate_json(
        kb_dir_list / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"][0].__setitem__("evidence", []),
    )
    _, result_empty_list = load_and_validate(kb_dir_list)
    assert result_empty_list.is_valid is False
    assert any("thiếu evidence" in err.lower() for err in result_empty_list.errors)


def test_validate_warns_when_same_target_rules_share_symptom(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path)
    _mutate_json(
        kb_dir / "nhom_thu_1" / "rules.json",
        lambda d: d["rules"].append(
            {
                "id": "R_T1_SHARED",
                "name": "Luật thêm trùng tc_a",
                "if": {"all": ["tc_a"], "any": [], "not": []},
                "then": {"type": "intermediate", "fact_id": "trung_gian_1"},
                "cf": 0.4,
                "priority": 4,
                "source": {"title": "Src", "url": "https://example.org/shared"},
                "evidence": "Sample shared symptom evidence.",
                "status": "draft",
            }
        ),
    )

    _, result = load_and_validate(kb_dir, strict=True)
    assert result.is_valid is True
    assert any(
        "trùng bằng chứng" in w.lower()
        and "trung_gian_1" in w
        and "tc_a" in w
        for w in result.warnings
    )


def test_validate_rejects_unknown_implies_and_implies_cycle(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path / "unknown_imp")
    _mutate_json(
        kb_dir / "symptoms.json",
        lambda d: d["symptoms"][0].__setitem__("implies", ["khong_ton_tai"]),
    )
    _, res_unknown = load_and_validate(kb_dir)
    assert res_unknown.is_valid is False
    assert any("implies='khong_ton_tai'" in err for err in res_unknown.errors)

    kb_cyc = _copy_fixture_kb(tmp_path / "cyc_imp")
    _mutate_json(
        kb_cyc / "symptoms.json",
        lambda d: (
            d["symptoms"][0].__setitem__("implies", ["tc_b"]),
            d["symptoms"][1].__setitem__("implies", ["tc_a"]),
        ),
    )
    _, res_cyc = load_and_validate(kb_cyc)
    assert res_cyc.is_valid is False
    assert any("chu trình" in err.lower() and "implies" in err.lower() for err in res_cyc.errors)


def test_validate_warns_when_cf_gt_035_uses_only_common_symptoms(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path / "common_warn")
    # Tạo thêm nhóm thứ 3 dùng tc_c -> tc_c xuất hiện ở >= 3 bệnh (benh_gia_1, benh_gia_2, benh_gia_3)
    _mutate_json(
        kb_dir / "nhom_thu_1" / "diseases.json",
        lambda d: d["frames"].append(
            {
                "id": "benh_gia_1b",
                "is_frame_class": False,
                "name": "Bệnh giả 1b",
                "group": "nhom_thu_1",
                "is_a": "frame_nhom_1",
                "typical_symptoms": ["tc_c"],
                "source": {"title": "Src 1b", "url": "https://example.org/1b"},
            }
        ),
    )
    _mutate_json(
        kb_dir / "nhom_thu_1" / "rules.json",
        lambda d: d["rules"].extend(
            [
                {
                    "id": "R_CM_1",
                    "name": "Dùng tc_c 1",
                    "role": "support",
                    "if": {"all": ["tc_c"], "any": [], "not": []},
                    "then": {"type": "disease", "fact_id": "benh_gia_1"},
                    "cf": 0.35,
                    "source": {"title": "Src", "url": "https://example.org/cm1"},
                    "evidence": "Main symptom C.",
                    "status": "draft",
                },
                {
                    "id": "R_CM_1B_CORE",
                    "name": "Core cho benh_gia_1b",
                    "role": "core",
                    "if": {"all": ["tc_a", "tc_b"], "any": [], "not": []},
                    "then": {"type": "disease", "fact_id": "benh_gia_1b"},
                    "cf": 0.7,
                    "source": {"title": "Src", "url": "https://example.org/cm1bc"},
                    "evidence": "Main symptom B.",
                    "status": "draft",
                },
                {
                    "id": "R_CM_1B",
                    "name": "Dùng tc_c 1b với CF > 0.35",
                    "role": "support",
                    "if": {"all": ["tc_c"], "any": [], "not": []},
                    "then": {"type": "disease", "fact_id": "benh_gia_1b"},
                    "cf": 0.5,
                    "source": {"title": "Src", "url": "https://example.org/cm1b"},
                    "evidence": "Main symptom C.",
                    "status": "draft",
                },
            ]
        ),
    )
    _mutate_json(
        kb_dir / "nhom_thu_2" / "rules.json",
        lambda d: (
            d["rules"][0].__setitem__("role", "support"),
            d["rules"].append(
                {
                    "id": "R_T2_CORE",
                    "name": "Core giả 2",
                    "role": "core",
                    "if": {"all": ["tc_a", "tc_b"], "any": [], "not": []},
                    "then": {"type": "disease", "fact_id": "benh_gia_2"},
                    "cf": 0.7,
                    "source": {"title": "Src", "url": "https://example.org/t2c"},
                    "evidence": "Main symptom B.",
                    "status": "draft",
                }
            ),
        ),
    )

    _, res = load_and_validate(kb_dir, strict=True)
    assert res.is_valid is True
    assert any("Triệu chứng chung" in w and "R_CM_1B" in w for w in res.warnings)
    assert any("Triệu chứng chung" in w and "R_T2_01" in w for w in res.warnings)
    # R_CM_1 có cf == 0.35 thì không bị cảnh báo
    assert not any("Triệu chứng chung" in w and "R_CM_1'" in w for w in res.warnings)


def test_validate_warns_when_rule_uses_only_secondary_symptoms(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path / "sec_warn")
    _mutate_json(
        kb_dir / "nhom_thu_2" / "diseases.json",
        lambda d: d["frames"][1].__setitem__("secondary_symptoms", ["tc_c"]),
    )

    _, res = load_and_validate(kb_dir, strict=True)
    assert res.is_valid is True
    assert any("có thể kèm" in w and "R_T2_01" in w for w in res.warnings)

    # Kiểm tra nhận diện qua evidence chứa "You may also have" khi không khai báo secondary_symptoms
    kb_dir2 = _copy_fixture_kb(tmp_path / "sec_ev_warn")
    _mutate_json(
        kb_dir2 / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"][0].__setitem__(
            "evidence", "You may also have: mild symptom C."
        ),
    )
    _, res2 = load_and_validate(kb_dir2, strict=True)
    assert any("có thể kèm" in w and "R_T2_01" in w for w in res2.warnings)


def test_validate_requires_role_and_core_rule_for_each_disease(tmp_path: Path):
    kb_dir = _copy_fixture_kb(tmp_path / "missing_role")
    _mutate_json(
        kb_dir / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"][0].__setitem__("role", "support"),
    )
    _, res = load_and_validate(kb_dir, strict=False)
    assert res.is_valid is False
    assert any("thiếu luật lõi" in err and "benh_gia_2" in err for err in res.errors)

    kb_dir2 = _copy_fixture_kb(tmp_path / "none_role")
    _mutate_json(
        kb_dir2 / "nhom_thu_2" / "rules.json",
        lambda d: d["rules"][0].pop("role", None),
    )
    _, res2 = load_and_validate(kb_dir2, strict=False)
    assert res2.is_valid is False
    assert any("thiếu trường 'role'" in err and "R_T2_01" in err for err in res2.errors)


def test_validate_core_rule_paths_with_common_symptoms(tmp_path: Path):
    # tc_c xuất hiện ở 2 bệnh cùng nhóm -> là triệu chứng chung
    kb_dir = _copy_fixture_kb(tmp_path / "core_bad")
    _mutate_json(
        kb_dir / "nhom_thu_1" / "diseases.json",
        lambda d: d["frames"].append(
            {
                "id": "benh_gia_1b",
                "is_frame_class": False,
                "name": "Bệnh giả 1b",
                "group": "nhom_thu_1",
                "is_a": "frame_nhom_1",
                "typical_symptoms": ["tc_c"],
                "source": {"title": "Src 1b", "url": "https://example.org/1b"},
            }
        ),
    )
    _mutate_json(
        kb_dir / "nhom_thu_1" / "rules.json",
        lambda d: d["rules"].append(
            {
                "id": "R_BAD_CORE",
                "name": "Core vi phạm vì ANY=[tc_c, tc_b]",
                "role": "core",
                "if": {"all": [], "any": ["tc_c", "tc_b"], "not": []},
                "then": {"type": "disease", "fact_id": "benh_gia_1b"},
                "cf": 0.7,
                "source": {"title": "Src", "url": "https://example.org/bad"},
                "evidence": "Main symptom C or B.",
                "status": "draft",
            }
        ),
    )
    _, res = load_and_validate(kb_dir, strict=False)
    assert res.is_valid is False
    assert any("vi phạm điều kiện triệu chứng chung" in e and "R_BAD_CORE" in e for e in res.errors)

    # Đổi thành ALL=[tc_c], ANY=[tc_b, tc_a] -> mọi đường đều có >= 2 triệu chứng chung khác nhau -> hợp lệ
    _mutate_json(
        kb_dir / "nhom_thu_1" / "rules.json",
        lambda d: d["rules"][-1].__setitem__("if", {"all": ["tc_c"], "any": ["tc_b", "tc_a"], "not": []}),
    )
    _, res_ok = load_and_validate(kb_dir, strict=True)
    assert res_ok.is_valid is True


def test_forward_chain_requires_core_rule_before_concluding_disease():
    from app.inference_engine import forward_chain
    from app.schemas import ProductionRule
    from app.working_memory import WorkingMemory

    r_support = ProductionRule.model_validate(
        {
            "id": "R_SUP",
            "name": "Support only",
            "role": "support",
            "if": {"all": ["tc_a"], "any": [], "not": []},
            "then": {"type": "disease", "fact_id": "benh_x"},
            "cf": 0.5,
            "source": {"title": "S", "url": "https://example.org/s"},
            "evidence": "Symptom A.",
            "status": "verified",
        }
    )
    r_core = ProductionRule.model_validate(
        {
            "id": "R_CORE",
            "name": "Core rule",
            "role": "core",
            "if": {"all": ["tc_b"], "any": [], "not": []},
            "then": {"type": "disease", "fact_id": "benh_x"},
            "cf": 0.7,
            "source": {"title": "S", "url": "https://example.org/c"},
            "evidence": "Symptom B.",
            "status": "verified",
        }
    )
    wm = WorkingMemory()
    wm.set_fact("tc_a", 1.0, fact_type="symptom", source_type="user")
    res_only_sup = forward_chain(wm, [r_support, r_core], [], include_draft=False)
    assert res_only_sup.diseases == []

    wm.set_fact("tc_b", 1.0, fact_type="symptom", source_type="user")
    res_with_core = forward_chain(wm, [r_support, r_core], [], include_draft=False)
    assert len(res_with_core.diseases) == 1
    assert res_with_core.diseases[0].fact_id == "benh_x"
    assert res_with_core.diseases[0].cf > 0.7
