# Kịch bản Demo 5–7 phút — ExpertMed

## Chuẩn bị trước khi demo (30 giây)
```powershell
$env:EXPERTMED_INCLUDE_DRAFT="1"
$env:EXPERTMED_ADMIN_PASSWORD="mat-khau-demo"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```
Mở sẵn 2 tab: `http://127.0.0.1:8000/` và `http://127.0.0.1:8000/admin`.

## Các bước trình bày
1. **Phút 1 — Giới thiệu kiến trúc tách tri thức & giao diện đa màn hình (4 bước)**:
   - Trên laptop (`>= 1024px`): thanh điều hướng có nút đổi giao diện `Sáng / Tối / Tự động` và hộp thoại **Cách hoạt động**, thanh bước ngang gọn, hero nền sáng (`Hôm nay bạn thấy thế nào?`) cùng ô nhập & nút **Tiếp tục** thấy ngay trong vùng nhìn thấy, cột phụ bên phải (`Tóm tắt phiên`), thẻ **Hoặc chọn từ danh sách** phân nhóm kèm nút **Xem thêm**; trên điện thoại có thanh hành động dính đáy ngay trên disclaimer.
2. **Phút 2 — Nâng cấp NLP bằng luật JSON & Bước xác nhận**:
   - Nhập `"tôi bị sốt cao đột ngột, đau nhức người, ho khan"` -> bấm **Tiếp tục** -> qua Bước 2 thấy rõ các chip xác nhận -> bấm **Xác nhận và bắt đầu** -> sang Bước 3/4 ra **Cúm mùa** đứng đầu.
   - Nhập `"hình như hơi sốt"` -> Bước 2 hiện nhãn `Không chắc (50%)`; `"năm ngoái tôi từng bị sốt"` -> nằm mục `Đã bỏ qua (nói về quá khứ hoặc giả định)`.
   - Nhập `"tôi đá bóng bị bầm tím diện rộng"` -> trả thông báo ngoài phạm vi; nhập `"tôi bị ngã đập đầu, đau đầu dữ dội"` -> Red Flag kèm nút **Gọi 115** hiện **NGAY ở Bước 2**.
3. **Phút 3–4 — Suy diễn tiến nhiều tầng, suy diễn lùi & giải thích**:
   - Nhập `"tôi bị sốt và ho"` -> qua Bước 2 bấm **Xác nhận và bắt đầu** -> Bước 3 hiện thẻ hỏi từng câu (`Có / Không / Không rõ`, hoặc `"Xem kết quả ngay"`).
   - Bước 4 mở **Vì sao hệ thống gợi ý?**: chỉ rõ `luật lõi`, `luật phụ`, `luật trung gian`, vòng tròn %, khối **Nên đi khám sớm nếu:**, mục thu gọn **Gọi 115 nếu xuất hiện:** / **Nhóm cần thận trọng hơn**, nút **In / Lưu PDF** và **Tư vấn phiên mới**.
4. **Phút 5 — Cờ đỏ cấp cứu & Trang quản trị `/admin`**:
   - Đăng nhập `/admin` bằng `EXPERTMED_ADMIN_PASSWORD`, thanh công cụ một hàng phía trên, bấm **Validate** (`0 error`), mở **Sandbox**, bấm vào một dòng trong bảng 8 cột để xem chi tiết ở ngăn kéo bên phải, và minh họa nút **Duyệt cả nhóm**.
