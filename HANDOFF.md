# HANDOFF — Việc còn lại & Hướng dẫn bàn giao nhóm ExpertMed

Tài liệu này tổng hợp **đúng thực trạng** từ mã nguồn, kiểm thử và tài liệu hiện tại (cập nhật ngày 10/12/2026) để các thành viên trong nhóm tiếp tục hoàn thiện trước hạn nộp dự kiến **14/12/2026**.

---

## Tổng quan kiểm thử hiện tại

- **`python -m pytest -q`**: **`124 passed`**, `0 failed` (2 deprecation warnings từ `anyio`/`starlette`).
- **`validate` cơ sở tri thức**: **`0 errors`**, `2 warnings` (xem mục D).
- **`tools/check_contrast.py`**: **`29/29` cặp màu PASS >= 4.5:1** cho cả chế độ Sáng và Tối.

---

## A. AN TOÀN (Ưu tiên cao nhất)

- **[ĐÃ XONG] Cờ đỏ `RF_08` cho ca `"đau đầu dữ dội kèm chóng mặt, nói khó"`:**
  - Mô tả thực trạng: Đã hoàn tất trong [knowledge/red_flags.json](knowledge/red_flags.json) (`RF_08`: `ALL=[chong_mat_quay_cuong]`, `ANY=[nhin_doi_mat_thi_luc, giam_thinh_luc, noi_kho, yeu_liet_chi]`) cùng `RF_10` và `RF_14` (đột quỵ FAST). Khi chạy qua API `POST /api/diagnose` với câu `"đau đầu dữ dội kèm chóng mặt, nói khó"`, hệ thống kích hoạt `3` cảnh báo đỏ (`RF_08`, `RF_10`, `RF_14`) và **không** trả về `Migraine` (đã chặn bởi yêu cầu `dau_dau` bắt buộc cho luật lõi Migraine).
  - File liên quan: [knowledge/red_flags.json](knowledge/red_flags.json), [knowledge/symptoms.json](knowledge/symptoms.json), [tests/test_elderly_and_safety.py](tests/test_elderly_and_safety.py).
  - Kiểm tra lại: chạy `python -m pytest tests/test_elderly_and_safety.py -v`.
- **[ĐÃ XONG] Ẩn nút/khung đỏ `"Gọi 115 ngay"` trên từng thẻ bệnh khi chưa có dấu hiệu cấp cứu:**
  - Mô tả thực trạng: Trong [frontend/app.js](frontend/app.js) và [frontend/style.css](frontend/style.css), khung đỏ + nút `Gọi 115` (`#redFlagSection`) **chỉ hiển thị** ở đầu cột chính khi có Red Flag thật sự kích hoạt. Các dấu hiệu `danger_signs_emergency` gắn theo Frame bệnh được gom vào hộp trung tính thu gọn `"Gọi 115 nếu xuất hiện:"` (nền xám, không màu đỏ, không nút gọi).
  - File liên quan: [frontend/app.js](frontend/app.js), [frontend/index.html](frontend/index.html), [frontend/style.css](frontend/style.css).
  - Kiểm tra lại: mở giao diện, nhập `"tôi bị sốt cao đột ngột, đau nhức người, ho khan"`, xác nhận ở Bước 4 chỉ thấy hộp xám thu gọn, không có nút đỏ gọi 115.

---

## B. GIAO DIỆN (Ưu tiên trung bình — Phần chính đã xong, còn kiểm tra bổ sung)

- **[ĐÃ XONG] Sửa 5 lỗi bố cục theo quy tắc cơ bản B1–B9 (commit `c2abf71`):**
  - Khoảng trống & hero laptop: Bỏ thanh bước dọc trái, thu gọn hero bước 1 nền sáng (`max-height: 128px`, 1 dòng chữ ở `>= 768px`), đưa ô nhập `textarea` (`140px`) + nút `"Tiếp tục"` nằm trọn trong `625px <= 650px` đầu trên màn hình `1366x768` và `1440x900`.
  - Phân cấp chữ 6 cấp (`32 -> 22 -> 15/600 -> 16/400 -> 14 -> 12/700`) tách biệt rõ giữa tiêu đề thẻ và nhãn trường.
  - Bộ chọn triệu chứng: Dùng `short_name` (`<= 24` ký tự) cho 84 triệu chứng, CSS Grid chip `48px` cao đồng đều, segmented tab 1 hàng, phân nhóm tối đa 12 chip + nút `"Xem thêm n triệu chứng"`, bỏ khung cuộn lồng nhau.
  - Hệ màu 60-30-10 (`#F6F8FB` trung tính, `#4F46E5` thương hiệu, `#0F766E` teal nhấn) + bộ minh họa SVG y tế gốc trong [frontend/icons.svg](frontend/icons.svg).
  - Bố cục riêng desktop (`1200px`, 2 cột `1fr + 360px` cột phụ dính), tablet (`720px`), điện thoại (`< 640px` kèm thanh hành động dính đáy).
- **[CẦN LÀM THÊM] Kiểm tra trực quan trên trình duyệt thật & trang `/admin`:**
  - Mô tả: Chưa kiểm tra ảnh chụp Bước 2–4 riêng ở độ rộng `768/1024/1440/1920px`, chưa chụp lại ảnh trang `/admin` sau khi đổi bảng token mới, và chưa thử bấm trực tiếp trên màn hình cảm ứng / xuất in PDF thật (`Ctrl+P`).
  - File liên quan: [frontend/style.css](frontend/style.css), [frontend/tokens.css](frontend/tokens.css), [frontend/index.html](frontend/index.html), [frontend/app.js](frontend/app.js), [frontend/admin.html](frontend/admin.html), [frontend/admin.js](frontend/admin.js), [docs/ui_guidelines.md](docs/ui_guidelines.md).
  - Cách kiểm tra xong: Chạy server (`uvicorn app.main:app --reload`), mở `http://127.0.0.1:8000` và `/admin` trên Chrome/Edge DevTools ở các cỡ `390px`, `768px`, `1024px`, `1366x768`, `1440px`, cả Sáng/Tối, kiểm tra đạt 7 tiêu chí đo trong [docs/ui_guidelines.md](docs/ui_guidelines.md) mục 5 (`0` cuộn ngang, `0` cuộn lồng nhau ngoài `textarea`/bảng admin, nút chính bước 1 `bottom <= 650px`).

---

## C. XỬ LÝ NGÔN NGỮ TỰ NHIÊN (Đã xong bộ luật & test hiện tại)

- **[ĐÃ XONG] Khẩu ngữ người lớn tuổi & gợi ý chính tả:**
  - Đã nhận `"ớn lạnh"`, `"nóng ran"` -> `sot`; `"ăn thì chán"` (nhờ hỗ trợ chèn `0..2` từ đệm `filler_words`) -> `chan_an`.
  - Đã siết `difflib` chỉ so n-gram cùng số từ `1–3`, mỗi từ `>= 4` ký tự, tỷ lệ `>= 0.85` và lọc cụm mơ hồ (`"mấy hôm nay tui thấy trong người nó cứ làm sao ấy con"` trả `[]`, không gợi ý sai `"Sốt"`).
- **Kết quả kiểm thử thực tế:**
  - [tests/nlp_cases.json](tests/nlp_cases.json): **`68` ca**, đạt `100%` qua [tests/test_nlp_upgrade.py](tests/test_nlp_upgrade.py).
  - [tests/nlp_elderly_cases.json](tests/nlp_elderly_cases.json): **`16` ca**, đạt `100%` qua [tests/test_elderly_and_safety.py](tests/test_elderly_and_safety.py).
  - Tổng hợp các file test NLP/An toàn (`test_nlp_upgrade.py`, `test_elderly_and_safety.py`, `test_audit_and_scenarios.py`): **`10 passed, 0 failed`**.
- **[LƯU Ý CÒN LẠI] Giới hạn khớp từ khóa theo luật:**
  - Mô tả: Vì không dùng LLM, các cách nói địa phương mới chưa nằm trong `synonyms` hoặc `filler_words` có thể bị đưa vào mục `"Cụm từ hệ thống chưa hiểu"`, đòi hỏi người dùng kiểm tra/bổ sung thủ công ở Bước 2. Khi phát hiện câu nói phổ biến bị sót, có thể bổ sung trực tiếp vào [knowledge/symptoms.json](knowledge/symptoms.json) hoặc [knowledge/nlp.json](knowledge/nlp.json).
  - Cách kiểm tra xong: Thêm ca mới vào `tests/nlp_cases.json` rồi chạy `python -m pytest tests/test_nlp_upgrade.py tests/test_synonym_coverage.py`.

---

## D. TRI THỨC (Ưu tiên cao trước khi nộp)

- **[CHƯA XONG] Kiểm duyệt toàn bộ luật và cờ đỏ từ `draft` sang `verified`:**
  - Mô tả: Toàn bộ **`39` luật sản xuất** và **`14` cờ đỏ** hiện đang ở trạng thái **`draft` (`verified: 0`)**. Nếu tắt `EXPERTMED_INCLUDE_DRAFT=1`, hệ thống sẽ trả rỗng vì chưa có luật nào `verified`. Nhóm cần phân công đọc từng luật, mở URL NHS trong trường `source`, đối chiếu khớp nguyên văn với trường `evidence`, rồi đăng nhập `/admin` để bấm duyệt nhóm sang `verified`.
  - File liên quan: `knowledge/*/rules.json`, `knowledge/red_flags.json`, `tools/review_rules.py`, [frontend/admin.html](frontend/admin.html).
  - Cách kiểm tra xong: Chạy `python tools/review_rules.py --stats-only` thấy `verified` đạt 39/39 (hoặc các nhóm đã phân công) và `0` lỗi validate.
- **[THÔNG TIN] Xử lý 2 cảnh báo validate hiện còn (tùy chọn):**
  - `R_HH_VPQ_02` (`cf=0.45 > 0.35`, `ANY=['dau_hong', 'nghet_chay_mui']`) và `R_TH_VDD_02` (`cf=0.4 > 0.35`, `ANY=['day_chuong_bung', 'chan_an']`) đang bị cảnh báo vì toàn là triệu chứng chung. Các cảnh báo này **không** làm lỗi chương trình (`errors=0`), nhóm có thể cân nhắc giảm `cf <= 0.35` (nếu đúng quy ước [docs/cf_convention.md](docs/cf_convention.md)) hoặc giữ nguyên và giải thích khi vấn đáp.
- **Tóm tắt kết quả chạy thật `python tools/review_rules.py --stats-only`:**
  ```text
  === THỐNG KÊ LUẬT THEO NHÓM ===
  - da: tổng 6 luật (core: 3, support: 3, negative: 0 | draft: 6, verified: 0)
  - ho_hap: tổng 14 luật (core: 6, support: 4, negative: 2 | draft: 14, verified: 0)
  - than_kinh: tổng 10 luật (core: 4, support: 4, negative: 2 | draft: 10, verified: 0)
  - tieu_hoa: tổng 9 luật (core: 4, support: 5, negative: 0 | draft: 9, verified: 0)
  - red_flags: tổng 14 cảnh báo (draft: 14, verified: 0)

  [CẢNH BÁO VALIDATE]:
    - R_HH_VPQ_02 có cf=0.45 > 0.35 nhưng mọi symptom_id trong all/any đều là triệu chứng chung.
    - R_TH_VDD_02 có cf=0.4 > 0.35 nhưng mọi symptom_id trong all/any đều là triệu chứng chung.
  ```
- **Danh sách bệnh hiện có (15 bệnh Đợt 1) & Backlog mở rộng:**
  - **Đã có (15 bệnh):** `da` (`eczema`, `hives`, `acne`), `ho_hap` (`cam_lanh`, `cum_mua`, `viem_phe_quan_cap`, `viem_phoi`), `than_kinh` (`migraine`, `dau_dau_cang_thang`, `chong_mat_tien_dinh`, `benh_mat_ngu`), `tieu_hoa` (`trao_nguoc_da_day`, `viem_da_day`, `viem_da_day_ruot_cap`, `hoi_chung_ruot_kich_thich`).
  - **Backlog mở rộng (Đợt 2 — chưa cam kết trong hạn nộp):** **64 bệnh trên 14 nhóm** (`ho_hap` +4, `tieu_hoa` +5, `than_kinh` +4, `da` +5, `tim_mach` 5, `co_xuong_khop` 5, `tiet_nieu` 4, `noi_tiet` 4, `tai_mui_hong` 5, `mat` 5, `truyen_nhiem` 5, `tam_than` 5, `san_phu_khoa` 4, `nhi` 4) liệt kê chi tiết tại [docs/design.md](docs/design.md) mục 7.3.

---

## E. TRƯỚC KHI NỘP (Dự kiến 14/12/2026)

1. **[CHƯA XONG] Chốt cấu hình `EXPERTMED_INCLUDE_DRAFT`:**
   - Nếu giảng viên yêu cầu bản chạy chính thức chỉ dùng luật đã kiểm duyệt: phải duyệt xong mục D trước, sau đó **tắt** `EXPERTMED_INCLUDE_DRAFT` (không đặt `=1`) khi chạy demo cuối.
2. **[CHƯA XONG] Chuẩn bị báo cáo, slide & tập thuyết trình:**
   - Dùng tài liệu [docs/anh_xa_kien_thuc.md](docs/anh_xa_kien_thuc.md), [docs/kich_ban_demo.md](docs/kich_ban_demo.md) và [docs/cau_hoi_van_dap.md](docs/cau_hoi_van_dap.md) để chuẩn bị kịch bản demo 5–7 phút và trả lời vấn đáp.
   - Đọc kỹ [docs/cau_hoi_van_dap.md](docs/cau_hoi_van_dap.md) về lý do CF do nhóm tự đặt và phạm vi 15 bệnh để trả lời trung thực.
3. **[CHƯA XONG] Bổ sung ảnh chụp hoàn thiện vào `docs/screenshots/`:**
   - Đã có 22 ảnh giao diện người dùng (390–1920px Sáng/Tối) trong `docs/screenshots/`. Nhóm nên chụp thêm ảnh trang `/admin` và ảnh trạng thái Red Flag thực tế để đưa vào báo cáo/slide.

---

## F. LỖI ĐÃ BIẾT KHI LÀM VIỆC VỚI ANTIGRAVITY

1. **"Failed to save: content of the file is newer":** Đóng tab file đang mở trong IDE trước khi giao agent sửa file đó; nếu đã lỡ xung đột thì bấm **Compare** để đối chiếu từng dòng, tuyệt đối không bấm **Overwrite** bừa làm mất thay đổi trước đó.
2. **Server chạy mã cũ dẫn tới báo `"Not Found"` hoặc không thấy giao diện mới:** Nhấn `Ctrl+C` trong terminal đang chạy `uvicorn`, bật lại `uvicorn app.main:app --reload`, sau đó nhấn **`Ctrl+F5`** trên trình duyệt để xóa cache tĩnh.
3. **Quy trình kiểm tra bắt buộc sau mỗi lượt agent sửa code:** Luôn chạy `python -m pytest -q`, kiểm tra `git status` (đảm bảo `_reference/` không bị sửa) rồi mới `git commit`.

---

## Quy tắc làm việc nhóm

- **Nhánh & Pull Request:** Mỗi thành viên làm trên một nhánh riêng theo cú pháp `feature/<ten-thanh-vien>` (ví dụ `feature/minh-duyet-luat`), không commit trực tiếp lên `main`; xong việc thì tạo Pull Request để thành viên khác review.
- **Tránh xung đột file:** Không để 2 người (hoặc 2 agent AI) cùng chỉnh một file trong cùng một thời điểm (đặc biệt là `frontend/style.css`, `frontend/app.js`, `knowledge/symptoms.json`).
- **Bảo mật:** Tuyệt đối không commit file `.env`, mật khẩu `EXPERTMED_ADMIN_PASSWORD` thật, `.venv/`, hay thư mục `_reference/`. Luôn quét bí mật trước khi push.
