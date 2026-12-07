"""Công cụ dòng lệnh hỗ trợ đọc và thống kê luật theo từng nhóm bệnh."""

import argparse
import sys
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.knowledge_loader import load_and_validate  # noqa: E402
from app.schemas import KnowledgeBase  # noqa: E402


def format_stats(kb: KnowledgeBase) -> str:
    """Tạo chuỗi thống kê số luật draft/verified theo từng nhóm và red_flags."""
    lines: list[str] = ["=== THỐNG KÊ LUẬT THEO NHÓM ==="]
    for group_id in sorted(kb.groups.keys()):
        group_rules = [r for r in kb.rules if r.group == group_id]
        draft_count = sum(1 for r in group_rules if r.status == "draft")
        verified_count = sum(1 for r in group_rules if r.status == "verified")
        core_count = sum(1 for r in group_rules if r.role == "core")
        support_count = sum(1 for r in group_rules if r.role == "support")
        neg_count = sum(1 for r in group_rules if r.role == "negative")
        lines.append(
            f"- {group_id}: tổng {len(group_rules)} luật "
            f"(core: {core_count}, support: {support_count}, negative: {neg_count} | "
            f"draft: {draft_count}, verified: {verified_count})"
        )

    rf_draft = sum(1 for rf in kb.red_flags if rf.status == "draft")
    rf_verified = sum(1 for rf in kb.red_flags if rf.status == "verified")
    lines.append(
        f"- red_flags: tổng {len(kb.red_flags)} cảnh báo "
        f"(draft: {rf_draft}, verified: {rf_verified})"
    )
    return "\n".join(lines)


def format_group_rules(kb: KnowledgeBase, group: Optional[str] = None) -> str:
    """Định dạng danh sách chi tiết từng luật để người phụ trách đọc và duyệt."""
    selected = [
        rule for rule in kb.rules if group is None or rule.group == group
    ]
    if not selected:
        return f"Không có luật nào cho nhóm '{group}'."

    lines: list[str] = []
    for rule in selected:
        src_str = (
            f"{rule.source.title} ({rule.source.url})"
            if rule.source is not None
            else "CHƯA CÓ"
        )
        cond_parts: list[str] = []
        if rule.if_.all:
            cond_parts.append(f"ALL={rule.if_.all}")
        if rule.if_.any:
            cond_parts.append(f"ANY={rule.if_.any}")
        if rule.if_.not_:
            cond_parts.append(f"NOT={rule.if_.not_}")
        if isinstance(rule.evidence, list):
            ev_lines = "\n    - ".join(rule.evidence)
            ev_str = f"\n    - {ev_lines}"
        else:
            ev_str = rule.evidence
        role_labels = {
            "core": "luật lõi",
            "support": "luật phụ",
            "negative": "luật loại trừ",
        }
        role_str = (
            f" | role={rule.role} ({role_labels[rule.role]})"
            if rule.role in role_labels
            else " | role=intermediate"
        )
        lines.append(
            "\n".join(
                [
                    f"[{rule.id}] ({rule.status}){role_str} | CF={rule.cf} | priority={rule.priority}",
                    f"  Tên     : {rule.name}",
                    f"  Điều kiện: {' ; '.join(cond_parts)} -> {rule.then.type}:{rule.then.fact_id}",
                    f"  Nguồn   : {src_str}",
                    f"  Evidence: {ev_str}",
                ]
            )
        )
    return "\n\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    """Điểm vào CLI của công cụ review luật."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(
        description="In danh sách luật và thống kê draft/verified trong cơ sở tri thức."
    )
    parser.add_argument(
        "--knowledge-dir",
        default="knowledge",
        help="Đường dẫn thư mục cơ sở tri thức (mặc định: knowledge)",
    )
    parser.add_argument(
        "--group",
        default=None,
        help="Lọc in chi tiết theo mã nhóm bệnh (ví dụ: ho_hap)",
    )
    parser.add_argument(
        "--stats-only",
        action="store_true",
        help="Chỉ in bảng thống kê số luật draft/verified mỗi nhóm",
    )
    args = parser.parse_args(argv)

    kb, validation = load_and_validate(args.knowledge_dir, strict=False)
    print(format_stats(kb))
    if not validation.is_valid:
        print("\n[LỖI VALIDATE]:")
        for err in validation.errors:
            print(f"  - {err}")
    if validation.warnings:
        print("\n[CẢNH BÁO VALIDATE]:")
        for warn in validation.warnings:
            print(f"  - {warn}")

    if not args.stats_only:
        print("\n=== CHI TIẾT LUẬT ===")
        print(format_group_rules(kb, group=args.group))
    return 0 if validation.is_valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
