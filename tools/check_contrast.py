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
    # Chế độ sáng
    ("Light: --text trên --bg", "#111827", "#F5F6FF", 4.5),
    ("Light: --text trên --surface", "#111827", "#FFFFFF", 4.5),
    ("Light: --text-muted trên --surface", "#4B5563", "#FFFFFF", 4.5),
    ("Light: --text-muted trên --surface-2", "#4B5563", "#F9FAFF", 4.5),
    ("Light: --text-subtle trên --surface (chú thích >=14px)", "#6B7280", "#FFFFFF", 4.5),
    ("Light: --on-primary trên --primary", "#FFFFFF", "#4F46E5", 4.5),
    ("Light: --on-primary trên --primary-hover", "#FFFFFF", "#4338CA", 4.5),
    ("Light: --primary trên --primary-50 (chip)", "#4F46E5", "#EEF2FF", 4.5),
    ("Light: --on-primary trên --danger (nút 115)", "#FFFFFF", "#DC2626", 4.5),
    ("Light: --danger-text trên --danger-bg", "#991B1B", "#FEF2F2", 4.5),
    ("Light: --warning-text trên --warning-bg", "#92400E", "#FFFBEB", 4.5),
    ("Light: --info-text trên --info-bg", "#1E40AF", "#EFF6FF", 4.5),
    ("Light: --success trên --surface", "#047857", "#FFFFFF", 4.5),
    ("Light: --disabled-text trên --disabled-bg (nút khóa)", "#4B5563", "#E5E7EB", 4.5),
    # Chế độ tối
    ("Dark: --text trên --bg", "#F3F4F6", "#0F1020", 4.5),
    ("Dark: --text trên --surface", "#F3F4F6", "#1A1B30", 4.5),
    ("Dark: --text-muted trên --surface", "#C4C7DB", "#1A1B30", 4.5),
    ("Dark: --text-muted trên --surface-2", "#C4C7DB", "#212341", 4.5),
    ("Dark: --on-primary trên nút chính (#554EE8)", "#FFFFFF", "#554EE8", 4.5),
    ("Dark: --primary (#818CF8) trên --primary-50 (#25274A)", "#818CF8", "#25274A", 4.5),
    ("Dark: --success trên --surface", "#34D399", "#1A1B30", 4.5),
    ("Dark: --text-subtle trên --surface (chú thích >=14px)", "#A5A9C4", "#1A1B30", 4.5),
    ("Dark: --disabled-text trên --disabled-bg (nút khóa)", "#B4B8D0", "#2E3050", 4.5),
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
