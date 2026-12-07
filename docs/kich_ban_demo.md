# Kịch bản Demo 5–7 phút — ExpertMed

## Chuẩn bị trước khi demo (30 giây)
```powershell
$env:EXPERTMED_INCLUDE_DRAFT="1"
$env:EXPERTMED_ADMIN_PASSWORD="mat-khau-demo"
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```
Mở sẵn 2 tab: `http://127.0.0.1:8000/` và `http://127.0.0.1:8000/admin`.

## Các bước trình bày
1. **Phút 1 — Giới thiệu kiến trúc tách tri thức & cảnh báo an toàn**:
   - Chỉ ra banner cảnh báo cố định ("chỉ tham khảo, không thay thế bác sĩ, không kê thuốc") và thư mục `knowledge/` gồm 4 nhóm (`ho_hap`, `tieu_hoa`, `than_kinh`, `da` - 15 bệnh).
2. **Phút 2 — Câu bẫy ngôn ngữ & phủ định (`SymptomExtractor`)**:
   - Nhập `"tôi không sốt nhưng ho"` -> hệ thống hiểu `sot=-1.0`, `ho=+1.0`.
   - Nhập `"tôi không ngủ được"` -> không bị phủ định, nhận diện `mat_ngu=+1.0` -> gợi ý Mất ngủ.
   - Nhập `"tôi đang đói"` hoặc `"tôi bị buồn nôn"` -> trả `"không đủ cơ sở"` (nhờ cổng `core/support` chống nhiễu triệu chứng chung).
3. **Phút 3–4 — Suy diễn tiến nhiều tầng, suy diễn lùi & giải thích**:
   - Nhập `"tôi bị sốt và ho"` -> suy diễn tiến qua fact trung gian `nghi_nhiem_trung_ho_hap_duoi` ra `Viêm phế quản cấp` và `Viêm phổi`.
   - Trả lời 1–2 câu hỏi `Có / Không / Không rõ` từ suy diễn lùi (hoặc bấm `"Kết thúc và xem kết quả"`).
   - Mở mục **Xem chi tiết giải thích**: chỉ rõ `luật lõi`, `luật phụ`, `luật trung gian`, CF dạng %, nhãn `"chưa kiểm duyệt"`, và 2 hộp riêng **Gọi 115** vs **Đi khám sớm**.
4. **Phút 5 — Cờ đỏ cấp cứu (Red Flag)**:
   - Nhập `"thở dốc không nói được"` -> hộp đỏ **CẢNH BÁO CẤP CỨU** hiện ngay trên cùng (`RF_01`).
5. **Phút 6 — Trang quản trị `/admin`**:
   - Đăng nhập bằng `EXPERTMED_ADMIN_PASSWORD`, bấm **Kiểm tra Validate** (`0 error`), chạy thử **Sandbox**, và minh họa nút **Duyệt cả nhóm sang verified** (sao lưu `.bak` + ghi atomic).
