# Quy ước thang điểm hệ số tin cậy (CF) trong ExpertMed

> **Lưu ý quan trọng:** **CF do nhóm đặt theo quy ước, không phải số liệu y khoa; cần người duyệt.** Các trang nguồn NHS và tài liệu Bộ Y tế Việt Nam chỉ mô tả triệu chứng định tính, không cung cấp sẵn xác suất hay trọng số CF. Toàn bộ luật khởi tạo đều mang trạng thái `draft` để người quản trị/giảng viên kiểm tra trước khi chuyển sang `verified`.

## 1. Thang giá trị CF quy ước cho luật sản xuất

| Nhóm luật | Khoảng `cf` quy ước | Ý nghĩa áp dụng |
|---|---|---|
| **Triệu chứng chính đơn lẻ / luật phụ hỗ trợ** | `0.35` đến `0.50` | Một biểu hiện đơn lẻ hoặc triệu chứng kèm theo giúp củng cố thêm niềm tin khi đã có bằng chứng khác. |
| **Cụm triệu chứng đặc trưng / luật lõi** | `0.65` đến `0.85` | Tổ hợp triệu chứng tiêu biểu thường gặp của bệnh (mọi luật dương không vượt quá `0.85`). |
| **Luật loại trừ / giảm niềm tin (CF âm)** | `-0.40` đến `-0.60` | Chỉ dùng khi nguồn NHS có đối chiếu phân biệt trực tiếp giữa hai bệnh; dùng công thức `COMBINE_CF` trái dấu để hạ điểm bệnh ít phù hợp hơn. |

**Giới hạn trần:** Không đặt bất kỳ luật nào có `|cf| > 0.85` để tránh một luật đơn lẻ chốt cứng chẩn đoán khi chưa hỏi thêm triệu chứng phân biệt.

## 2. Quy tắc sử dụng điều kiện phủ định (`not`) và luật CF âm

- Không dùng trường `not` trong các luật thông thường.
- Chỉ viết luật CF âm cho **2 cặp bệnh có căn cứ đối chiếu trực tiếp trên trang nguồn NHS**:
  1. **Cảm lạnh thông thường** vs **Cúm mùa** (khởi phát từ từ và vẫn sinh hoạt bình thường vs khởi phát đột ngột và mệt kiệt sức).
  2. **Đau đầu căng thẳng** vs **Đau nửa đầu (Migraine)** (đau âm ỉ hai bên, vẫn sinh hoạt bình thường vs đau nhói một bên kiểu mạch đập, buồn nôn, sợ ánh sáng/tiếng ồn).
- Với các cặp bệnh cần xét nghiệm/cận lâm sàng mới phân biệt chắc chắn (như *Viêm phế quản cấp* vs *Viêm phổi* cần X-quang ngực, *Cúm mùa* khẳng định chủng virus cần test nhanh/RT-PCR, *IBS* vs bệnh thực thể tiêu hóa cần xét nghiệm loại trừ), không viết luật khẳng định hoặc loại trừ tuyệt đối.
