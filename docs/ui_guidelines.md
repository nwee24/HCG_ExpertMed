# Hướng dẫn thiết kế giao diện (UI Guidelines) — ExpertMed

Tài liệu áp dụng checklist của **ui-ux-pro-max** và **unslop**, điều chỉnh cho ứng dụng sàng lọc triệu chứng chạy **offline 100%** (không CDN, không thư viện JS/CSS ngoài).

## 1. Định hướng sản phẩm (Direction)
- **Product:** Hệ chuyên gia hỗ trợ người dùng mô tả triệu chứng, xác nhận hiểu đúng và nhận gợi ý bệnh ban đầu cùng cảnh báo cấp cứu.
- **Character:** Bình tĩnh, chuẩn xác, dịu nhẹ (`calm, exact, trustworthy`). Không dùng gradient tím/neon, không hiệu ứng phát sáng, không emoji trang trí.
- **World:** Hồ sơ y khoa sáng sạch — nền trắng ngà pha xanh nhạt, thẻ trắng viền mảnh, phân cấp bằng kích thước chữ và khoảng trắng theo lưới `4px`.
- **Signature:** Thanh tiến trình **4 bước rõ ràng** (`1. Mô tả -> 2. Xác nhận -> 3. Hỏi đáp -> 4. Kết quả`) và phân cấp 3 mức thông tin an toàn: **Cảnh báo Red Flag đã kích hoạt** (đỏ + nút `tel:115`), **Nên đi khám sớm nếu:** (cam nhạt), **Gọi 115 nếu xuất hiện:** (trung tính xám nhạt, thu gọn được), cùng mục **Nhóm cần thận trọng hơn**.
- **Ghi chú ngữ cảnh:** Hiển thị banner riêng cho mô tả mơ hồ (`vague_notice`), mô tả cho người thân (`third_person_notice`), và nhắc ưu tiên gọi 115/đi khám trước khi xem danh sách bệnh tham khảo nếu đã kích hoạt Red Flag.

## 2. Design Tokens (WCAG AA)
| Nhóm | Token | Giá trị | Ghi chú tương phản |
|---|---|---|---|
| Nền trang | `--bg-page` | `#F4F8FA` | Sáng dịu, giảm mỏi mắt |
| Bề mặt thẻ | `--bg-card` | `#FFFFFF` | Viền mảnh `--border: #CBD5E1` |
| Chữ chính | `--text-primary` | `#0F172A` | Tương phản > 14:1 trên `#FFFFFF` |
| Chữ phụ | `--text-muted` | `#475569` | Tương phản > 7:1 trên `#FFFFFF` |
| Chủ đạo (Y tế) | `--primary` | `#0F766E` (`hover #115E59`) | Tương phản 5.4:1 với chữ trắng `#FFFFFF` |
| Cảnh báo sớm | `--urgent-fg` / `--urgent-bg` | `#92400E` / `#FFFBEB` | Viền `#D97706` + icon đồng hồ/cảnh báo |
| Cấp cứu 115 | `--danger-fg` / `--danger-bg` | `#991B1B` / `#FEF2F2` | Viền `#DC2626` + nút `tel:115` nổi bật |

## 3. Quy tắc trợ năng, Offline & Bảo mật
- **Typography:** Font hệ thống tiếng Việt (`system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`), cỡ thân `16px`, `line-height: 1.55`, số liệu CF dùng `font-variant-numeric: tabular-nums`.
- **Icons:** Dùng **SVG nội tuyến (`18x18px`, `stroke-width: 1.75`)**; không dùng emoji làm icon; mọi trạng thái đều có chữ + icon (không chỉ truyền bằng màu).
- **Mobile & Touch:** Vùng bấm tối thiểu `44x44px` (`min-height: 44px`), hiển thị ổn định từ `375px` trở lên, không cuộn ngang.
- **Bàn phím & Screen reader:** Vòng focus `:focus-visible` rõ nét (`2px solid #0E7490`), dùng `aria-live="polite"` cho thẻ hỏi đáp và `aria-live="assertive"` cho khối Red Flag.
- **An toàn XSS:** 100% phần tử DOM dựng qua `document.createElement` và `textContent` (không dùng `innerHTML`).
- **Chế độ in/PDF:** CSS `@media print` ẩn form nhập và thanh điều hướng, chỉ giữ kết quả, nguồn giải thích và banner cảnh báo tham khảo.
