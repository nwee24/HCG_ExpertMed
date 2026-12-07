# Hướng dẫn thiết kế giao diện (UI Guidelines) — ExpertMed

Tài liệu thiết kế (cập nhật trước khi chỉnh `frontend/`) áp dụng **ui-ux-pro-max**, **design-system**, **unslop** và các quy tắc thiết kế cơ bản (B1–B9), vận hành **offline 100%** (không CDN, không thư viện ngoài).

## 1. Hệ màu 60-30-10 & Token ([frontend/tokens.css](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/frontend/tokens.css))
- **60% Trung tính:** Sáng `--bg: #F6F8FB`, `--surface: #FFFFFF`, `--surface-2: #F1F5F9`, `--border: #E2E8F0`, `--border-strong: #CBD5E1`; Chữ `--ink-900: #0F172A`, `--ink-700: #334155`, `--ink-500: #526077`. Tối `--bg: #0B1020`, `--surface: #131A2E`, `--surface-2: #1B2440`, `--border: #26314F`, `--ink-900: #F1F5F9`, `--ink-700: #CBD5E1`, `--ink-500: #94A3B8`.
- **30% Thương hiệu xanh chàm:** Sáng `--brand-600: #4F46E5` (nút chính, chip đã chọn), `--brand-700: #3730A3` (hover, chữ nhấn), `--brand-50: #EEF2FF` (nền nhẹ hover/nhãn nhỏ). Tối: `--brand-600: #5B52EC` (nút chính đạt tương phản `5.44:1 >= 4.5:1`), `--brand-700: #A5B4FC` (chữ nhấn).
- **10% Màu nhấn xanh ngọc (Teal):** Sáng `--teal-600: #0F766E`, `--teal-50: #F0FDFA`; Tối `--teal-600: #2DD4BF` — dùng cho dấu tích đã xác nhận, trạng thái tốt và nét ECG trong minh họa.
- **Hero nền nhạt (bước 1):** Sáng `linear-gradient(135deg, #EEF2FF 0%, #E0F2FE 100%)` với chữ `--ink-900` và từ nhấn `--brand-700` (KHÔNG dùng khối xanh chàm đặc để tránh "tím trên tím").
- **Ngữ nghĩa giữ nguyên:** Đỏ `#DC2626`/`#FEF2F2`/`#991B1B` CHỈ dùng khi Red Flag kích hoạt; Hổ phách `#92400E`/`#FFFBEB` cho dấu hiệu cần đi khám sớm; Thông tin `#1E40AF`/`#EFF6FF`. Vòng `%` dùng thang `#4F46E5` (cao), `#818CF8` (trung bình), `#A5B4FC` (thấp) kèm chữ.

## 2. Thang phân cấp chữ 6 cấp (Font Inter cục bộ OFL)
1. **Cấp 1 — Tiêu đề hero:** `clamp(26px, 2.4vw, 32px)` / `40px` (`26px/34px` ở mobile), `700`, `--ink-900`. Văn bản: `"Hôm nay bạn thấy thế nào?"` (tối đa 1 dòng `>= 1024px`).
2. **Cấp 2 — Tiêu đề thẻ:** `22px/30px`, `700`, `--ink-900` (cỡ riêng của đầu thẻ/trang bước 2–4).
3. **Cấp 3 — Nhãn trường / Tiêu đề phụ:** `15px/22px`, `600`, `--ink-900` (chênh `7px` so với cấp 2, không phẳng).
4. **Cấp 4 — Thân bài:** `16px/26px`, `400`, `--ink-700` (phù hợp người lớn tuổi, dễ đọc).
5. **Cấp 5 — Chú thích:** `14px/20px`, `400`, `--ink-500`.
6. **Cấp 6 — Overline ngắn:** `12px/16px`, `700`, viết hoa, `letter-spacing: .08em`, `--brand-700` (ví dụ `"BƯỚC 1/4"`).
- **Số liệu & Nút:** Số `%` `28px/700` (`tabular-nums`); nút bấm `16px/600`.

## 3. Bố cục theo kích thước màn hình (Mobile-first)
- **`< 640px` (điện thoại):** Một cột toàn màn hình (`16px` padding). Hero thu nhỏ (`<= 120px`), thanh bước gọn (`"Bước n/4"` + tên bước), nút chính nằm trong thanh hành động dính đáy ngay trên disclaimer (`bottom: 48px`).
- **`640px – 1023px` (máy tính bảng):** Một cột trung tâm tối đa `720px` (`24px` padding), lưới chip `2–3` cột (`repeat(auto-fill, minmax(180px, 1fr))`), nút `Có / Không / Không rõ` 3 cột ngang.
- **`>= 1024px` (laptop & màn hình lớn `1440px+`):** Bỏ thanh bước dọc trái. Container tối đa `1200px` (`padding: 32px`), hai bên nền `--bg`. Thanh bước ngang gọn (`~56px`) nằm ngay dưới thanh điều hướng `56–64px`.
  - **Bước 1:** Hero nền sáng kéo hết chiều ngang container (`max-height: 168px`). Dưới hero là lưới 2 cột (`minmax(0, 1fr) 360px`, `gap: 24px`): cột chính chứa thẻ nhập liệu (`textarea` cao `140px`, mẫu ngang 1 hàng, nút `Tiếp tục` nằm ngay dưới ô nhập để nhìn thấy trọn vẹn trong `650px` đầu ở `1366x768`), thẻ thứ hai bên dưới chứa `"Hoặc chọn từ danh sách"`. Cột phụ dính (không thanh cuộn riêng) chứa đúng 2 thẻ ngắn (`Cách hoạt động`, `Mẹo mô tả`) + 1 dòng quyền riêng tư.
  - **Bước 2–4:** Ẩn hero, thay bằng tiêu đề trang cấp 2 + 1 dòng phụ; cột phụ giữ `"Triệu chứng đã hiểu"` và `"Khi nào cần đi khám ngay"` (trung tính).
- **Không cuộn lồng nhau (B6):** Ngoài `textarea` và bảng quản trị `/admin`, mọi danh sách chip không dùng `overflow-y: auto`. Mỗi nhóm hiện tối đa `12` chip đầu + nút `"Xem thêm n triệu chứng"`; mọi chip cao đúng `48px`, nhãn 1 dòng cắt `…` (`short_name <= 24` ký tự, `title` hiện đầy đủ).

## 4. Không khí y tế & Minh họa gốc ([frontend/icons.svg](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/frontend/icons.svg))
- **Minh họa gốc SVG (`#illus-hero-medical`, `#illus-medical-empty`, `#illus-medical-badge`):** Hình họa flat nhiều lớp với bác sĩ tưởng tượng áo blouse trắng, ống nghe xanh ngọc, bảng ghi chú có dấu tích và trái tim ECG trên nền dấu cộng/ECG mờ (`<= 8%` độ mờ).
- **Cách thay ảnh hero bằng ảnh riêng của người dùng:** Đặt tệp ảnh có giấy phép hợp lệ vào `frontend/images/` (ví dụ `frontend/images/hero-medical.png`), sau đó thay phần tử `<svg class="hero-illustration">...</svg>` trong `frontend/index.html` bằng một dòng `<img class="hero-illustration" src="/static/images/hero-medical.png" alt="Minh họa chăm sóc sức khỏe" />`. **Lưu ý:** Không sử dụng ảnh chân dung bác sĩ thật, đánh giá sao hay giao diện "chat với bác sĩ" khiến người dùng hiểu lầm có bác sĩ thật đang tư vấn trực tiếp.
- **Tham khảo bố cục các hệ thống sàng lọc triệu chứng (NHS 111 online, Ada, Infermedica, healthdirect):**
  1. Đưa nhiệm vụ chính (ô mô tả hoặc câu hỏi hiện tại) lên nửa trên màn hình ngay đầu phiên, không đẩy xuống dưới banner lớn.
  2. Tách bạch cảnh báo khẩn cấp (`999`/`115`) ở trên cùng với nền tương phản cao, chỉ hiện khi thật sự kích hoạt.
  3. Dùng một tiến trình tuyến tính ngắn (mỗi màn hình một câu hỏi hoặc một nhóm lựa chọn đồng đều) thay vì nhồi quá nhiều cột phụ.
  4. Cỡ chữ câu hỏi/kết quả đứng đầu lớn và dứt khoát hơn hẳn nhãn phụ để mắt định hướng tức thì.
  5. Nút lựa chọn/triệu chứng có kích thước đồng nhất, cắt nhãn gọn kèm giải thích ngắn để tránh lưới lệch hàng.

## 5. Kết quả kiểm tra tương phản ([tools/check_contrast.py](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/tools/check_contrast.py)) & Kiểm định thực tế
- **Tương phản WCAG AA (`>= 4.5:1`):** **29/29 cặp PASS** ở cả chế độ sáng (`--ink-900/--bg = 16.78:1`, `--ink-700/--surface = 10.35:1`, `--ink-500/--surface = 6.37:1`, `--on-brand/--brand-600 = 6.29:1`, `--teal-600/--teal-50 = 5.25:1`) và chế độ tối (`--ink-900/--bg = 17.28:1`, `--on-brand/#5B52EC = 5.44:1`, `#A5B4FC/#1E2547 = 7.47:1`, `#2DD4BF/--surface = 9.29:1`).
- **7 số đo thực tế bằng Microsoft Edge headless (vòng 3, ảnh lưu tại `docs/screenshots/`):**
  1. **Số dòng tiêu đề hero:** `1` dòng ở `768`, `1024`, `1366`, `1440`, `1920px` (cao `121–128px <= 168px`); `2` dòng ở `390px` (cao `161px`).
  2. **Vị trí `#symptomText` & `#btnContinue` (Bước 1):** Ở `1366x768` và `1440x900`: `textarea` (`top: 326px, bottom: 466px`), nút `"Tiếp tục"` (`top: 577px, bottom: 625px <= 650px`) — nằm trọn trong `650px` đầu, không cần cuộn.
  3. **Khung cuộn lồng nhau (trừ `textarea` & bảng admin):** `0` ở `768–1920px` (sáng & tối); ở `390px` chỉ còn thanh tab nhóm cuộn ngang `scroll-snap` (`overflow-x: auto` kèm bóng mờ mép phải), `0` khung cuộn dọc lồng nhau.
  4. **Chiều cao chip & số hàng tab nhóm:** mọi chip triệu chứng cao đúng `48px` (`chipHeightsUnique = [48]`), số hàng tab nhóm = `1` trên mọi độ rộng.
  5. **Số cỡ chữ đang dùng:** `7` cỡ ở Bước 1 (`12, 14, 15, 16, 18, 22, 32px`), `6` cỡ ở Bước 2–3, `8` cỡ ở Bước 4 (`12, 14, 15, 16, 18, 22, 24, 28px`) — đều `<= 8` cỡ.
  6. **Cuộn ngang trang:** `False` (`scrollWidth == innerWidth`) ở toàn bộ 390, 768, 1024, 1366, 1440, 1920px (cả sáng & tối).
  7. **Vùng trống:** Đã bỏ thanh bước dọc; hero trải ngang 2 cột; không còn cột trống vô nghĩa hay thanh cuộn riêng ở cột phụ.
- **Đối chiếu quy tắc B1–B9:**
  - `B1` (Đạt): Mỗi màn hình 1 điểm nhấn & 1 nút `.btn-primary`; các cấp chữ chênh rõ cỡ/đậm/màu (`32 -> 22 -> 15/600 -> 16/400 -> 14 -> 12/700`).
  - `B2` (Đạt): Hero 1 dòng ở `>= 768px`, 2 dòng ở `390px`.
  - `B3` (Đạt): Lưới 8px, `.chips-grid` CSS Grid ô `48px` đồng đều, `.confirm-grid` 2 cột đồng đều.
  - `B4` (Đạt): Nhóm liên quan gom chung thẻ (`padding: 20–24px`), khoảng cách giữa thẻ/nhóm `>= 24px`.
  - `B5` (Đạt): Hệ màu 60-30-10 (`#F6F8FB` trung tính, `#4F46E5` thương hiệu, `#0F766E` teal nhấn), hero nền sáng.
  - `B6` (Đạt): Bỏ khung cuộn dọc trong bộ chọn triệu chứng & cột phụ; dùng `"Xem thêm n triệu chứng"` sau `12` chip.
  - `B7` (Đạt): Bỏ cột bước dọc trống; cột phụ gọn 2 thẻ + 1 dòng chú thích.
  - `B8` (Đạt): Ở `1366x768` & `1440x900`, `btnContinue` kết thúc tại `y = 625px <= 650px`.
  - `B9` (Đạt): `29/29` cặp `>= 4.5:1`, vùng chạm `>= 44px` (`>= 48px` trên mobile), trạng thái luôn kèm icon + nhãn chữ.
