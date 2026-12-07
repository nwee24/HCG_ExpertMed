# Câu hỏi vấn đáp thường gặp (ExpertMed)

1. **Vì sao hệ thống không dùng LLM hay Machine Learning để chẩn đoán?**
   - Theo yêu cầu môn Hệ chuyên gia, toàn bộ suy luận phải minh bạch, tất định, giải thích được từng bước bắn luật từ cơ sở tri thức tường minh, không phụ thuộc mô hình hộp đen.

2. **Vì sao giá trị CF trong luật do nhóm đặt và chưa phải số liệu y khoa?**
   - Trang nguồn NHS mô tả triệu chứng theo mức độ (triệu chứng chính, có thể kèm, cấp cứu) chứ không cung cấp xác suất CF. Nhóm đặt thang CF quy ước trong `docs/cf_convention.md` để engine tính toán, ghi rõ trong kết quả và cần bác sĩ kiểm duyệt trước khi chuyển `verified`.

3. **Nguồn tri thức y khoa lấy ở đâu? Có tự bịa không?**
   - Toàn bộ 15 bệnh và 13 cờ đỏ lấy từ các trang chính thức của **NHS (nhs.uk)**, mỗi luật đều có `source` (tên + URL) và `evidence` chép nguyên văn từ trang nguồn.

4. **Vì sao chỉ làm 15 bệnh thuộc 4 nhóm?**
   - Để đảm bảo chất lượng kiểm chứng từng câu `evidence`, thiết kế độc lập bằng chứng giữa các luật và kiểm thử kỹ các cặp bệnh dễ nhầm (như Cảm lạnh vs Cúm, Viêm phế quản vs Viêm phổi, Migraine vs Đau đầu căng thẳng).

5. **Cách mở rộng thêm bệnh hoặc nhóm bệnh mới?**
   - Tạo thư mục `knowledge/<nhom_moi>/` với `diseases.json` và `rules.json`, khai báo triệu chứng mới (nếu có) trong `symptoms.json`, rồi chạy `validate`. `knowledge_loader.py` tự quét động mà không cần sửa code Python.

6. **Luật `core` (lõi) và `support` (phụ) dùng để làm gì?**
   - Một bệnh chỉ xuất hiện trong kết quả nếu có ít nhất 1 luật `core` bắn dương. Điều này ngăn triệu chứng chung (`sốt`, `buồn nôn`, `mệt mỏi`) hoặc triệu chứng điều chỉnh (`nặng hơn khi nằm`) tự ý kích hoạt bệnh ở nhóm khác.

7. **Công thức cộng dồn CF giả định điều gì và có hạn chế gì?**
   - Công thức `COMBINE_CF` (Shortliffe-Buchanan) giả định các bằng chứng là độc lập có điều kiện. Nếu hai luật cùng một bệnh dùng chung một triệu chứng thì điểm CF sẽ bị thổi phồng; vì vậy nhóm thêm kiểm tra `validate` cảnh báo trùng `symptom_id` trong cùng bệnh.

8. **Vì sao hệ thống không dùng `"not"` trong luật chẩn đoán thông thường?**
   - Trong hỏi đáp y khoa, triệu chứng chưa hỏi hoặc người dùng trả lời `"Không rõ"` (`CF = 0`) không đồng nghĩa với `"Không có"` (`CF = -1`). Thay vào đó, nhóm dùng luật `CF` âm (`role: "negative"`) khi có bằng chứng đối nghịch rõ ràng.

9. **Động cơ suy diễn giải quyết xung đột (Conflict Resolution) theo thứ tự nào?**
   - Theo thứ tự tất định: `priority` cao hơn -> `specificity` (nhiều điều kiện `all/any/not` hơn) -> `|cf|` lớn hơn -> `id` theo bảng chữ cái.

10. **Làm thế nào để suy diễn tiến không bị cộng điểm hai lần khi chạy lại?**
    - Mỗi lần gọi `forward_chain`, engine gọi `wm.reset_inferred()` để xóa toàn bộ fact suy ra và vết cũ, chỉ giữ fact người dùng cung cấp, rồi bắn lại theo từng tầng DAG (mỗi luật tối đa 1 lần).

11. **Suy diễn lùi chọn câu hỏi tiếp theo bằng cách nào và khi nào dừng?**
    - Ưu tiên triệu chứng chưa hỏi giúp phân biệt 2 bệnh đứng đầu (`CF` cao nhất), chỉ hỏi 1 triệu chứng mỗi lần. Dừng khi `CF1 >= 0.8` và `CF1 - CF2 >= 0.2`, hoặc khi đã hỏi đủ `max_questions = 10`, hoặc người dùng bấm kết thúc sớm.

12. **Khung (Frame) và kế thừa `is_a` mang lại lợi ích gì?**
    - Các thông tin dùng chung (`department`, `risk_level`, `care_advice`, `danger_signs_*`) được đặt ở Frame cha (`benh_tong_quat`, `nhom_*`) và tự gộp xuống Frame bệnh con, tránh lặp dữ liệu và tách riêng được 2 mức cảnh báo `urgent` / `emergency`.

13. **Cờ đỏ (Red Flag) hoạt động khác luật bệnh thường thế nào?**
    - Cờ đỏ luôn được kiểm tra ở mọi lượt ngay cả khi đang ở trạng thái `draft` (có gắn nhãn `"chưa kiểm duyệt"`), và hiển thị nổi bật trên cùng trước kết quả chẩn đoán.

14. **Bộ trích xuất triệu chứng (`SymptomExtractor`) xử lý câu tiếng Việt ra sao?**
    - Tách mệnh đề theo dấu câu và từ nối tương phản (`nhưng`, `mà`, `tuy nhiên`), xử lý phủ định (`không`, `chưa`, `hết`), ngoại lệ (`không ngủ được` vẫn là `mat_ngu`), chặn thành ngữ (`sốt ruột`), và chỉ dùng khớp không dấu khi toàn câu không có dấu tiếng Việt.

15. **Hệ thống có giới hạn nào quan trọng cần lưu ý?**
    - Không xử lý được các bệnh ngoài 15 bệnh đã nạp; không có khả năng xét nghiệm/chẩn đoán hình ảnh (ví dụ phân biệt Viêm phế quản cấp và Viêm phổi cần bác sĩ nghe phổi/chụp X-quang); hiện trạng các luật mặc định là `draft` chờ người phụ trách duyệt.

16. **Dữ liệu người dùng và mật khẩu quản trị được bảo vệ thế nào?**
    - Nội dung người dùng nhập chỉ giữ trong RAM theo `session_id` (tự hết hạn TTL) và không ghi log; giao diện dùng `textContent` chống XSS; mật khẩu admin so sánh bằng `secrets.compare_digest` kèm khóa 5 phút nếu sai quá 5 lần.

17. **Vì sao không dùng AI/LLM để hiểu ngôn ngữ, hệ thống chống nhầm từ khóa thế nào và giới hạn còn lại là gì?**
    - Không dùng AI/LLM vì hệ thống cần chạy offline, tất định, minh bạch và giải thích được từng bước không dựa vào mô hình hộp đen.
    - Để chống nhầm từ khóa, hệ thống đọc dữ liệu từ `knowledge/nlp.json`, `knowledge/out_of_scope.json` và `exclude_phrases`: hỗ trợ từ đệm đời thường (`<= 2` từ đệm), tách mệnh đề theo từ nối tương phản, chuẩn hóa teencode theo chế độ dấu, phủ định khẩu ngữ trước/sau cụm (`đâu có`, `chả có`, `gì đâu`), chặn thành ngữ/từ ghép (`sốt ruột`, `nước sốt`, `đá bóng`), tách riêng mô tả mơ hồ/quá khứ/giả định, gán `CF = 0.5` cho độ chắc chắn chưa rõ, gợi ý chính tả qua `difflib` (cùng số từ 1–3, mỗi từ `>= 4` ký tự) chờ người dùng xác nhận ở Bước 2, và kiểm tra Red Flag ngay ở pha đầu.
    - **Giới hạn của xử lý ngôn ngữ dựa trên luật:** Cách nói của người bệnh (đặc biệt khẩu ngữ vùng miền của người lớn tuổi) rất phong phú nên luật/từ đồng nghĩa không thể bao phủ 100% mọi biến thể diễn đạt ngay lập tức — **đó chính là lý do hệ thống bắt buộc có Bước 2 (Xác nhận triệu chứng)** để người dùng rà soát, bỏ bớt hiểu nhầm hoặc chọn thêm triệu chứng còn thiếu trước khi suy diễn.

