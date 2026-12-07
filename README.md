# ExpertMed — Hệ chuyên gia hỗ trợ sàng lọc triệu chứng

> **Cảnh báo:** Hệ thống chỉ phục vụ mục đích học tập và tham khảo ban đầu, **không thay thế bác sĩ** và **không kê đơn hay liều thuốc**.

## 1. Cài đặt môi trường
Yêu cầu **Python 3.10+**. Tạo virtual environment và cài thư viện từ `requirements.txt`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 2. Biến môi trường
- `EXPERTMED_INCLUDE_DRAFT`: đặt `1` để chạy thử với các luật đang ở trạng thái `draft` (mặc định `0` — chỉ chạy luật `verified`). Khi bật `1`, mọi kết quả sẽ gắn nhãn `"chưa kiểm duyệt"`.
- `EXPERTMED_ADMIN_PASSWORD`: mật khẩu đăng nhập trang quản trị `/admin` (bắt buộc đặt khi dùng chức năng quản trị, không hardcode trong code).
- `EXPERTMED_CORS_ORIGINS`: danh sách origin cho phép gọi API, phân tách bằng dấu phẩy (mặc định `http://127.0.0.1:8000,http://localhost:8000`, không mở `*`).

## 3. Chạy máy chủ (FastAPI + Giao diện)
```powershell
$env:EXPERTMED_INCLUDE_DRAFT="1"
$env:EXPERTMED_ADMIN_PASSWORD="doi-mat-khau-cua-ban"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Mở trình duyệt tại:
- Giao diện người dùng (4 bước: Mô tả -> Xác nhận -> Hỏi đáp -> Kết quả): `http://127.0.0.1:8000/`
- Trang quản trị: `http://127.0.0.1:8000/admin`
- Tài liệu API tự động (`POST /api/extract`, `POST /api/diagnose`, ...): `http://127.0.0.1:8000/docs`

## 4. Công cụ đọc/kiểm tra tri thức và chạy kiểm thử
```powershell
# Thống kê số luật core/support/negative và draft/verified
.\.venv\Scripts\python.exe tools\review_rules.py --stats-only

# Xem chi tiết luật của một nhóm
.\.venv\Scripts\python.exe tools\review_rules.py --group ho_hap

# Chạy toàn bộ kiểm thử tự động
.\.venv\Scripts\python.exe -m pytest -v
```

## 5. Tài nguyên giao diện offline (`frontend/`)
- Thiết kế tách token trong [frontend/tokens.css](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/frontend/tokens.css), thành phần dùng chung trong [frontend/style.css](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/frontend/style.css) và sprite SVG [frontend/icons.svg](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/frontend/icons.svg).
- Phông chữ **Inter** (`Inter-vietnamese.woff2`, `Inter-latin.woff2`) được đóng gói cục bộ trong `frontend/fonts/` theo giấy phép OFL ([frontend/fonts/LICENSE.txt](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/frontend/fonts/LICENSE.txt)), chạy hoàn toàn offline.
- Quy ước thiết kế và kiểm tra tương phản: xem [docs/ui_guidelines.md](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/docs/ui_guidelines.md) và `.\.venv\Scripts\python.exe tools\check_contrast.py`.
