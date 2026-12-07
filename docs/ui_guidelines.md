# Hướng dẫn thiết kế giao diện (UI Guidelines) — ExpertMed

Tài liệu thiết kế (viết trước khi cài đặt `frontend/`) áp dụng hướng dẫn **ui-ux-pro-max**, **design-system** và **unslop**, vận hành **offline 100%** (không CDN, không thư viện JS/CSS ngoài).

## 1. Phong cách & Định hướng (Direction)
- **Tinh thần:** Ứng dụng y tế sạch, dịu, đáng tin với nền lavender nhạt (`#F5F6FF`), sắc chàm (`#4F46E5`), font **Inter** nạp cục bộ (`woff2`, giấy phép OFL tại [frontend/fonts/LICENSE.txt](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/frontend/fonts/LICENSE.txt)), bộ icon nét mảnh thống nhất (`1.75px`, [frontend/icons.svg](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/frontend/icons.svg) — tự vẽ nguyên bản không phụ thuộc bên ngoài).
- **Chống "slop" & giả mạo:** Không dùng ảnh bác sĩ/ảnh stock, không đánh giá sao/lời chứng thực giả, không đặt lịch hay "chat với bác sĩ", không sao chép logo bệnh viện có thật. Biểu tượng ExpertMed tự vẽ (ô vuông bo góc nền `--primary` với dấu cộng trắng).

## 2. Hệ thống Token ([frontend/tokens.css](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/frontend/tokens.css))
- **Chế độ sáng (`:root`):** `--bg: #F5F6FF`, `--surface: #FFFFFF`, `--surface-2: #F9FAFF`, `--text: #111827`, `--text-muted: #4B5563`, `--text-subtle: #6B7280` (chỉ dùng cho chú thích `>= 14px`), `--border: #E5E7EB`, `--border-strong: #D1D5DB`, `--primary: #4F46E5`, `--primary-hover: #4338CA`, `--primary-press: #3730A3`, `--primary-50: #EEF2FF`, `--primary-100: #E0E7FF`, `--primary-200: #C7D2FE`, `--on-primary: #FFFFFF`, `--danger: #DC2626`, `--danger-bg: #FEF2F2`, `--danger-border: #FCA5A5`, `--danger-text: #991B1B`, `--warning-text: #92400E`, `--warning-bg: #FFFBEB`, `--warning-border: #FCD34D`, `--info-text: #1E40AF`, `--info-bg: #EFF6FF`, `--info-border: #BFDBFE`, `--success: #047857`, `--disabled-bg: #E5E7EB`, `--disabled-text: #6B7280`.
- **Chế độ tối (`@media (prefers-color-scheme: dark)`):** `--bg: #0F1020`, `--surface: #1A1B30`, `--surface-2: #212341`, `--text: #F3F4F6`, `--text-muted: #C4C7DB`, `--border: #2E3050`, `--primary: #818CF8`, `--primary-btn: #554EE8` (điều chỉnh từ `#6366F1` để chữ `#FFFFFF` đạt tương phản `5.77:1 >= 4.5:1`), `--primary-50: #25274A`, `--danger: #F87171`, `--danger-bg: #2A1517`, `--danger-text: #FECACA`, `--warning-bg: #2A2210`, `--warning-text: #FCD34D`, `--info-bg: #14213D`, `--info-text: #BFDBFE`. Bỏ bóng màu ở dark mode, dùng viền `--border`.
- **Thang mức phù hợp:** Cao `#4F46E5`, Trung bình `#818CF8`, Thấp `#A5B4FC`; luôn kèm nhãn chữ `"cao / trung bình / thấp"`.
- **Lưới & Hình khối:** `--space-1: 4px` .. `--space-7: 48px`; bo góc thẻ `16px`, nút/ô nhập `12px`, chip `999px`, khung cảnh báo `14px`; chuyển động `150–200ms ease-out` và tắt hoàn toàn khi `prefers-reduced-motion: reduce`.

## 3. Kết quả tự kiểm tra tương phản ([tools/check_contrast.py](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/tools/check_contrast.py))
- Light mode: `--text/--bg = 16.48:1`, `--text/--surface = 17.74:1`, `--text-muted/--surface = 7.56:1`, `--text-subtle/--surface = 4.83:1`, `--on-primary/--primary = 6.29:1`, `--primary/--primary-50 = 5.62:1`, `--on-primary/--danger = 4.83:1`, `--danger-text/--danger-bg = 7.60:1`, `--warning-text/--warning-bg = 6.84:1`, `--info-text/--info-bg = 8.01:1`, `--success/--surface = 5.48:1`.
- Dark mode: `--text/--bg = 17.11:1`, `--text/--surface = 15.35:1`, `--text-muted/--surface = 10.08:1`, `--on-primary/--primary-btn (#554EE8) = 5.77:1`, `--primary/--primary-50 = 4.80:1`, `--danger-text/--danger-bg = 11.92:1`, `--warning-text/--warning-bg = 10.91:1`, `--info-text/--info-bg = 11.24:1`. **23/23 cặp PASS >= 4.5:1.**

## 4. Thành phần, Trạng thái & Bố cục 4 bước
- **Mobile-first:** `<= 480px` một cột full width (`16px` padding), `481–1023px` cột giữa `560px` (`24px`), `>= 1024px` cột giữa `560px` (trang quản trị `1100px`).
- **Thanh cố định đáy (`48px`):** Chứa icon `info` + `"Chỉ để tham khảo, không thay thế bác sĩ, không kê thuốc."`; `main` có `padding-bottom: 84px` để không bị che.
- **Trạng thái đầy đủ:** Skeleton khi tải; banner lỗi tiếng Việt rõ hướng xử lý kèm nút đóng; thẻ trống thân thiện; `aria-live="assertive"` cho Red Flag và `aria-live="polite"` cho hỏi đáp/kết quả.
- **Cảnh báo 3 mức:** (1) Đỏ ĐÃ KÍCH HOẠT (`6px` viền trái, nút `Gọi 115`), (2) Hổ phách `"Nên đi khám sớm nếu:"`, (3) Xám trung tính thu gọn `"Gọi 115 nếu xuất hiện:"` (không nút gọi, không màu đỏ) & `"Nhóm cần thận trọng hơn"`.

## 5. Checklist tự phê bình (Mục 9)
*(Kết quả kiểm chứng bằng `tools/check_contrast.py`, `TestClient` và rà soát trực tiếp mã HTML/CSS/JS; chụp ảnh trình duyệt thật chưa thực hiện được do Chrome DevTools MCP báo thiếu `DevToolsActivePort` khi chạy.)*
- [x] Tương phản >= 4.5:1 ở cả sáng và tối (`tools/check_contrast.py`: 23/23 cặp PASS)
- [x] Vùng chạm >= 48px (nút chính `52px`, nút trả lời `56px`, nút dòng admin `48px`, chip chọn `44px`), khoảng cách >= 10px (`gap: 10px–16px`)
- [x] Focus rõ khi dùng bàn phím (`:focus-visible` `3px` + `2px` offset + vòng trắng trong `var(--focus-inner)`), thứ tự DOM theo luồng 1->4
- [x] Phân cấp thị giác rõ: cảnh báo Red Flag (`6px` viền trái, nền đỏ) > bệnh đứng đầu (`2px` viền nổi bật + vòng tròn %) > hướng dẫn
- [x] Mỗi màn hình/thẻ tối đa 1 nút `.btn-primary`; khoảng trắng theo lưới `--space-1..--space-7`
- [x] Khung mobile-first `16px` padding (full width <= 480px) và `.table-scroll` (`overflow-x: auto`) cho bảng admin (kiểm tra quy tắc CSS; chưa chụp ảnh 390px/1280px trên trình duyệt thật)
- [x] Không dùng `innerHTML` (`0` lần xuất hiện trong `app.js`/`admin.js`), dịch lỗi HTTP sang tiếng Việt, `lang="vi"`
- [x] In PDF gọn (`@media print` ẩn `.no-print` gồm thanh tiến trình, thẻ chào, nút bấm; giữ nguyên cảnh báo và disclaimer)
