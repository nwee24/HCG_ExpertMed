"""Kiểm tra tỷ lệ tương phản WCAG 2.1 (chuẩn thư viện chuẩn Python) cho tokens.css."""

from __future__ import annotations


def _srgb_channel(c: int) -> float:
    v = c / 255.0
    return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return 0.2126 * _srgb_channel(r) + 0.7152 * _srgb_channel(g) + 0.0722 * _srgb_channel(b)


def contrast_ratio(fg: str, bg: str) -> float:
    l1 = relative_luminance(fg)
    l2 = relative_luminance(bg)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


PAIRS = [
    # Chế độ sáng (hệ màu 60-30-10 mới)
    ("Light: --ink-900 trên --bg", "#0F172A", "#F6F8FB", 4.5),
    ("Light: --ink-900 trên --surface", "#0F172A", "#FFFFFF", 4.5),
    ("Light: --ink-700 trên --surface", "#334155", "#FFFFFF", 4.5),
    ("Light: --ink-500 trên --surface", "#526077", "#FFFFFF", 4.5),
    ("Light: --ink-500 trên --bg", "#526077", "#F6F8FB", 4.5),
    ("Light: --ink-900 trên hero sáng (#EEF2FF)", "#0F172A", "#EEF2FF", 4.5),
    ("Light: --brand-700 trên hero sáng (#E0F2FE)", "#3730A3", "#E0F2FE", 4.5),
    ("Light: --on-brand trên --brand-600", "#FFFFFF", "#4F46E5", 4.5),
    ("Light: --on-brand trên --brand-700", "#FFFFFF", "#3730A3", 4.5),
    ("Light: --brand-700 trên --brand-50", "#3730A3", "#EEF2FF", 4.5),
    ("Light: --teal-600 trên --teal-50", "#0F766E", "#F0FDFA", 4.5),
    ("Light: --teal-600 trên --surface", "#0F766E", "#FFFFFF", 4.5),
    ("Light: --on-brand trên --danger (nút 115)", "#FFFFFF", "#DC2626", 4.5),
    ("Light: --danger-text trên --danger-bg", "#991B1B", "#FEF2F2", 4.5),
    ("Light: --warning-text trên --warning-bg", "#92400E", "#FFFBEB", 4.5),
    ("Light: --info-text trên --info-bg", "#1E40AF", "#EFF6FF", 4.5),
    ("Light: --disabled-text trên --disabled-bg", "#526077", "#E2E8F0", 4.5),
    # Chế độ tối
    ("Dark: --ink-900 trên --bg", "#F1F5F9", "#0B1020", 4.5),
    ("Dark: --ink-900 trên --surface", "#F1F5F9", "#131A2E", 4.5),
    ("Dark: --ink-700 trên --surface", "#CBD5E1", "#131A2E", 4.5),
    ("Dark: --ink-500 trên --surface", "#94A3B8", "#131A2E", 4.5),
    ("Dark: --ink-900 trên hero tối (#17203B)", "#F1F5F9", "#17203B", 4.5),
    ("Dark: --on-brand trên nút chính (#5B52EC)", "#FFFFFF", "#5B52EC", 4.5),
    ("Dark: --brand-700 (#A5B4FC) trên --brand-50 (#1E2547)", "#A5B4FC", "#1E2547", 4.5),
    ("Dark: --teal-600 (#2DD4BF) trên --surface", "#2DD4BF", "#131A2E", 4.5),
    ("Dark: --teal-600 (#2DD4BF) trên --teal-50 (#112A2E)", "#2DD4BF", "#112A2E", 4.5),
    ("Dark: --danger-text trên --danger-bg", "#FECACA", "#2A1517", 4.5),
    ("Dark: --warning-text trên --warning-bg", "#FCD34D", "#2A2210", 4.5),
    ("Dark: --info-text trên --info-bg", "#BFDBFE", "#14213D", 4.5),
]


def main() -> int:
    failed = 0
    for label, fg, bg, target in PAIRS:
        ratio = contrast_ratio(fg, bg)
        ok = ratio >= target
        if not ok:
            failed += 1
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {label}: {fg} / {bg} = {ratio:.2f}:1 (min {target}:1)")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
