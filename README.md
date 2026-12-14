# ExpertMed — Hệ chuyên gia hỗ trợ sàng lọc triệu chứng

> **Cảnh báo:** Đề tài **"Hệ chuyên gia chẩn đoán bệnh"** (môn **Hệ Chuyên Gia — Trường ĐH CNTT & Truyền thông Việt - Hàn, VKU**). Hệ thống chỉ phục vụ mục đích học tập và tham khảo ban đầu, **không thay thế bác sĩ** và **không kê đơn hay liều thuốc**.

---

## 1. Giới thiệu

Người dùng nhập mô tả triệu chứng bằng tiếng Việt tự nhiên (hoặc chọn nhanh từ danh sách). Hệ thống dùng **động cơ suy diễn tự viết dựa trên luật sản xuất và hệ số tin cậy (CF)** — **không gọi LLM hay mô hình học máy** — để:
- Phát hiện sớm **cờ đỏ cấp cứu (Red Flags)** và nhắc gọi **115** khi thật sự có dấu hiệu nguy hiểm.
- Hỏi làm rõ từng triệu chứng nếu cần, rồi gợi ý bệnh có thể gặp, **khoa nên khám**, **hướng chăm sóc tham khảo** và giải thích vì sao đưa ra gợi ý đó.

---

## 2. Cách hoạt động

Khi bạn nhập một câu mô tả, hệ thống đi qua 7 bước rõ ràng:

```text
[1] Người dùng nhập câu ("tôi bị sốt cao, đau nhức người, ho khan")
       │
       ▼
[2] Tách triệu chứng bằng luật JSON (knowledge/nlp.json + symptoms.json)
    • Hiểu từ đồng nghĩa, từ đệm, viết tắt, phủ định ("đâu có"), độ chắc chắn ("hơi" -> CF 0.5)
    • Kiểm tra ngay Red Flag cấp cứu & chủ đề ngoài phạm vi
       │
       ▼
[3] Người dùng kiểm tra & xác nhận lại danh sách triệu chứng
       │
       ▼
[4] Suy diễn tiến (Forward Chaining): khớp triệu chứng với tập luật -> tính fact trung gian & bệnh ứng viên
       │
       ▼
[5] Suy diễn lùi (Backward Chaining): chọn câu hỏi Có / Không / Không rõ có lợi nhất (tối đa 10 câu)
       │
       ▼
[6] Cộng dồn Hệ số tin cậy (Certainty Factor - CF) qua Working Memory
       │
       ▼
[7] Kết quả xếp hạng + Giải thích từng luật đã bắn + Dấu hiệu nguy hiểm & khoa nên khám
```

---

## 3. Cấu trúc thư mục

- **`app/`**: Mã nguồn Backend FastAPI và động cơ suy diễn:
  - `main.py`: khởi tạo FastAPI, CORS an toàn và phục vụ giao diện tĩnh `frontend/`.
  - `schemas.py`, `knowledge_loader.py`: định nghĩa cấu trúc và kiểm tra (`validate`) toàn bộ file tri thức JSON, giải quyết kế thừa Frame.
  - `symptom_extractor.py`, `working_memory.py`: tách triệu chứng tiếng Việt theo luật JSON và quản lý CF trong phiên.
  - `inference_engine.py`, `explainer.py`: tự viết suy diễn tiến, suy diễn lùi, cờ đỏ cấp cứu và giải thích luật lõi / luật phụ / luật loại trừ.
  - `session_store.py`, `runtime.py`: lưu trạng thái hỏi đáp trong RAM (có TTL hết hạn, không ghi log nội dung người dùng).
  - `routers/diagnose.py`, `routers/admin.py`: API người dùng (`/api/extract`, `/api/diagnose`, `/api/session/{id}/answer`) và API quản trị (`/api/admin/*`).
- **`frontend/`**: Giao diện HTML/CSS/JS thuần, chạy offline 100% (không CDN):
  - `index.html`, `app.js`: giao diện 4 bước cho người dùng (desktop 2 cột + cột phụ, mobile 1 cột có thanh hành động dính đáy).
  - `admin.html`, `admin.js`: trang quản trị (`/admin`) lọc/tìm luật, Validate, Sandbox, ngăn kéo chi tiết và duyệt luật `draft` sang `verified`.
  - `tokens.css`, `style.css`, `theme.js`, `icons.svg`, `fonts/`: hệ màu 60-30-10, chế độ Sáng/Tối/Tự động, bộ minh họa SVG y tế và font Inter cục bộ (OFL).
- **`knowledge/`**: Toàn bộ cơ sở tri thức JSON tách khỏi code:
  - `config.json`, `base_frames.json`, `symptoms.json` (84 triệu chứng có `short_name`), `red_flags.json` (14 cờ đỏ), `nlp.json`, `out_of_scope.json`.
  - `ho_hap/`, `tieu_hoa/`, `than_kinh/`, `da/`: mỗi thư mục gồm `diseases.json` (Frame bệnh) và `rules.json` (luật `core`/`support`/`negative`).
- **`tests/`**: Bộ kiểm thử tự động `pytest` (gồm kịch bản y khoa, NLP, khẩu ngữ người lớn tuổi, kiểm toán đơn-triệu-chứng, API và giao diện) với dữ liệu thử `scenarios.json`, `nlp_cases.json` (68 ca), `nlp_elderly_cases.json` (16 ca).
- **`tools/`**: Công cụ hỗ trợ nhóm:
  - `review_rules.py`: thống kê và in chi tiết luật kèm `evidence` nguyên văn để kiểm duyệt.
  - `check_contrast.py`: kiểm tra tự động tỷ lệ tương phản WCAG AA (`>= 4.5:1`) cho cả chế độ Sáng và Tối.
- **`docs/`**: Tài liệu thiết kế, quy ước CF, nhật ký quyết định, hướng dẫn giao diện, kịch bản demo, câu hỏi vấn đáp và ảnh chụp kiểm thử `docs/screenshots/`.

---

## 4. Cách cài đặt và chạy thử

Yêu cầu **Python 3.10+**.

### Windows PowerShell
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Đặt biến môi trường cho phiên hiện tại (KHÔNG ghi mật khẩu thật vào git)
$env:EXPERTMED_ADMIN_PASSWORD="<mat-khau-cua-ban>"
$env:EXPERTMED_INCLUDE_DRAFT="1"

uvicorn app.main:app --reload
```

### macOS / Linux
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

export EXPERTMED_ADMIN_PASSWORD="<mat-khau-cua-ban>"
export EXPERTMED_INCLUDE_DRAFT="1"

uvicorn app.main:app --reload
```

### Đường dẫn sử dụng & lưu ý
- **Giao diện người dùng:** `http://127.0.0.1:8000` (nếu trình duyệt còn lưu giao diện/JS cũ sau khi kéo code mới, nhấn **Ctrl+F5** để tải lại sạch).
- **Trang quản trị tri thức:** `http://127.0.0.1:8000/admin` (đăng nhập bằng giá trị `EXPERTMED_ADMIN_PASSWORD` bạn đã đặt; sai quá 5 lần trong 5 phút sẽ tạm khóa).
- **Tài liệu API tự động:** `http://127.0.0.1:8000/docs`.
- **Biến `EXPERTMED_INCLUDE_DRAFT=1`:** Mặc định hệ thống chỉ chạy luật đã duyệt (`verified`). Vì hiện tại toàn bộ luật đang ở trạng thái `draft`, cần bật `EXPERTMED_INCLUDE_DRAFT=1` khi chạy thử; khi bật biến này, mọi kết quả đều gắn nhãn **"chưa kiểm duyệt"**.

### Chạy kiểm thử tự động
```bash
python -m pytest -q
```
Kết quả thực tế mới nhất tại lần kiểm tra bàn giao: **`124 passed`** (`0 failed`, kèm 2 deprecation warnings của thư viện `anyio`/`starlette`).

---

## 5. Cách thêm bệnh, triệu chứng và luật mới

Không viết cứng bệnh hay luật trong code Python. Mọi tri thức khai báo bằng JSON:

1. **Triệu chứng ([knowledge/symptoms.json](knowledge/symptoms.json))**: thêm `id` (`snake_case`), `name`, `short_name` (`<= 24` ký tự để hiển thị nút gọn), `synonyms` (`>= 5` cách nói tiếng Việt tự nhiên), `exclude_phrases` (nếu dễ nhầm), `question`, `implies`.
2. **Bệnh ([knowledge/<nhom>/diseases.json](knowledge/ho_hap/diseases.json))**: khai báo Frame bệnh kế thừa từ nhóm cha (`is_a`), `typical_symptoms`, `department`, `care_advice` (không kê liều thuốc), `danger_signs_urgent`, `danger_signs_emergency`, `risk_groups`, `source`.
3. **Luật sản xuất ([knowledge/<nhom>/rules.json](knowledge/ho_hap/rules.json))**:
   - **`role`**: `"core"` (luật lõi đặc trưng — bệnh chỉ vào kết luận khi có ít nhất 1 luật lõi bắn), `"support"` (luật phụ bổ trợ CF), hoặc `"negative"` (luật loại trừ CF âm).
   - **`evidence`**: trích **nguyên văn, liền mạch** từ tài liệu y khoa (không viết tắt `...`, không chế nội dung), kèm `source` (`title` + `url` hợp lệ).
   - **`status`**: luôn khởi tạo là `"draft"`; chỉ đổi sang `"verified"` sau khi thành viên kiểm duyệt đối chiếu xong nguồn gốc qua trang `/admin`.
4. **Kiểm tra sau khi thêm/sửa:**
```bash
python tools/review_rules.py --stats-only
python tools/review_rules.py --group ho_hap
python -m pytest -q
```

---

## 6. Quy ước quan trọng

- **Hệ số tin cậy (CF):** Toàn bộ giá trị CF hiện tại do nhóm tự gán theo quy ước thực hành tại [docs/cf_convention.md](docs/cf_convention.md), **không phải xác suất dịch tễ học hay số liệu thống kê y khoa**.
- **Bằng chứng & Nguồn:** Mọi luật và cờ đỏ đều phải có `source` (`title` + `url`) và `evidence` trích nguyên văn từ tài liệu uy tín.
- **Quyền duyệt luật:** Chỉ người dùng/quản trị viên sau khi rà soát nguồn gốc mới được chuyển `status` từ `draft` sang `verified` trên `/admin`.
- **An toàn thông tin:** Không kê liều thuốc; mọi kết quả luôn kèm cảnh báo chỉ mang tính tham khảo, không thay thế bác sĩ.

---

## 7. Nguồn tham khảo

- **NHS (nhs.uk):** Nguồn kiến thức triệu chứng, cảnh báo cấp cứu (999/115) và hướng chăm sóc cho 15 bệnh Đợt 1 và 14 cờ đỏ (URL chi tiết nằm trong từng `rules.json`, `diseases.json`, `red_flags.json`).
- **HealthMate (`_reference/HealthMate`):** Chỉ dùng để đọc tham khảo ý tưởng kiến trúc ban đầu và phân tích hạn chế trong [docs/phan_tich_module_cu.md](docs/phan_tich_module_cu.md); hoàn toàn không sửa hay đẩy mã nguồn HealthMate lên repo này.

---

## 8. Tài liệu trong `docs/`

- [docs/design.md](docs/design.md): Thiết kế kiến trúc tổng thể, lược đồ dữ liệu, thuật toán suy diễn và danh sách bệnh Đợt 1 + backlog Đợt 2.
- [docs/cf_convention.md](docs/cf_convention.md): Quy ước đặt CF, cộng dồn CF và nguyên tắc triệu chứng chung.
- [docs/anh_xa_kien_thuc.md](docs/anh_xa_kien_thuc.md): Bảng ánh xạ khái niệm môn Hệ chuyên gia vào từng file/hàm trong code.
- [docs/decisions.md](docs/decisions.md): Nhật ký các quyết định thiết kế quan trọng của dự án.
- [docs/ui_guidelines.md](docs/ui_guidelines.md): Quy chuẩn màu sắc, phân cấp chữ, bố cục đa màn hình, tương phản WCAG AA và số đo kiểm định giao diện.
- [docs/kich_ban_demo.md](docs/kich_ban_demo.md): Kịch bản trình bày demo 5–7 phút.
- [docs/cau_hoi_van_dap.md](docs/cau_hoi_van_dap.md): Tổng hợp câu hỏi vấn đáp thường gặp và cách trả lời trung thực.
- [docs/phan_tich_module_cu.md](docs/phan_tich_module_cu.md): So sánh và phân tích module tham khảo cũ.
- [HANDOFF.md](HANDOFF.md): Danh sách công việc còn lại và hướng dẫn bàn giao cho nhóm.

---

## 9. Hướng dẫn deploy lên Render.com (máy nào cũng vào link được)

Repo đã kèm sẵn [render.yaml](render.yaml) và [.python-version](.python-version). Khi nối với GitHub, mỗi lần `git push` Render sẽ tự cập nhật web.

1. **Đẩy code mới lên GitHub:** `git push` nhánh `main`.
2. **Tạo dịch vụ trên Render (`render.com`):**
   - Đăng nhập bằng tài khoản GitHub → bấm **New +** → chọn **Blueprint** (đọc tự động file `render.yaml`) hoặc **Web Service** → chọn repo `HCG_ExpertMed`.
   - Nếu tự tạo **Web Service**, điền:
     - **Runtime:** Python 3 (`3.10.11`)
     - **Build Command:** `pip install -r requirements.txt`
     - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1` *(giữ `--workers 1` vì `SessionStore` lưu phiên trong RAM)*
     - **Health Check Path:** `/api/health`
3. **Đặt biến môi trường (mục Environment trên Render):**
   - `EXPERTMED_INCLUDE_DRAFT` = `1` *(bắt buộc nếu vẫn đang dùng các luật `draft`)*
   - `EXPERTMED_ADMIN_PASSWORD` = mật khẩu riêng đủ mạnh (nếu dùng Blueprint, Render tự sinh mật khẩu ngẫu nhiên; vào **Environment** để xem hoặc đổi)
   - `EXPERTMED_CORS_ORIGINS` = `https://<ten-app-cua-ban>.onrender.com`
4. **Giữ web thức 24/7 (tránh Render ngủ sau 15 phút):**
   - Render gói miễn phí cho `750` giờ/tháng (đủ chạy liên tục 1 dịch vụ cả tháng).
   - Tạo tài khoản miễn phí tại **UptimeRobot** (`uptimerobot.com`) → **Add New Monitor** (`HTTP(s)`) → dán link `https://<ten-app-cua-ban>.onrender.com/api/health` → chọn chu kỳ **10 phút** (hoặc 5 phút).
5. **Lưu ý quan trọng khi dùng Render miễn phí:**
   - Gói miễn phí dùng ổ đĩa tạm thời nên các thay đổi sửa/duyệt luật qua `/admin` trên web Render sẽ trở về bản Git khi server khởi động lại. Muốn lưu lâu dài, hãy duyệt/sửa ở máy cá nhân rồi `git push`.
