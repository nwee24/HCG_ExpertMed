# Nhật ký quyết định thiết kế (Decisions)

1. **Độc lập bằng chứng ở `R_HH_VP_02` và `R_HH_VP_03`**:
   - Vấn đề: Yêu cầu A5 đặt `R_HH_VP_03` dùng `[dau_nhuc_co_the, chan_an, met_kiet_suc]`, nhưng `R_HH_VP_02` cũ từng dùng 3 triệu chứng này.
   - Quyết định & lý do: Tách `R_HH_VP_02` thành `core` (`ALL=['nghi_nhiem_trung_ho_hap_duoi'], ANY=['tho_kho_khe', 'lu_lan']`) và `R_HH_VP_03` thành `support` (`ANY=['dau_nhuc_co_the', 'chan_an', 'met_kiet_suc']`) để không trùng `symptom_id` trong cùng bệnh `viem_phoi`.

2. **Tạo `app/explainer.py` tối thiểu ở bước hiện tại**:
   - Vấn đề: Yêu cầu 1 nhắc `explainer (nêu rõ "luật lõi" / "luật phụ")`, trong khi `app/explainer.py` theo lộ trình nằm ở bước (f).
   - Quyết định & lý do: Lưu `rule_role` trong `InferenceTraceStep`, hiển thị `luật lõi`/`luật phụ` trong `tools/review_rules.py`, cập nhật `docs/design.md` mục 3.4 & 4.3 (chưa dựng API/UI đầy đủ của bước (f)).

3. **Tách triệu chứng thị giác cho `RF_08` và `RF_13`**:
   - Vấn đề: `roi_loan_thi_giac` gộp cả aura migraine (`hoa mắt`) lẫn dấu hiệu cấp cứu (`nhìn đôi`, `mất thị lực`).
   - Quyết định & lý do: Thay `roi_loan_thi_giac` bằng `nhin_doi_mat_thi_luc` (cho `RF_08`, `RF_13`) và `hoa_mat_tien_trieu` (cho `R_TK_MIG_02` `support`) để aura migraine không kích hoạt cảnh báo đỏ.

4. **Rà lại điều kiện `ALL`/`ANY` cho 13 Red Flags**:
   - Vấn đề: `RF_07` cũ dùng `ALL=['dau_dau', 'chan_thuong_dau']` trong khi câu trích NHS chỉ nêu `"have a head injury – for example, from a fall or accident"`.
   - Quyết định & lý do: Đổi `RF_07` sang `ANY=['chan_thuong_dau']`; các flag còn lại (`RF_01`..`RF_06`, `RF_08`..`RF_13`) khớp đúng cấu trúc "và/hoặc" trong câu `evidence` nguyên văn.

5. **Nguồn tài liệu Bộ Y tế cho nhóm `da`**:
   - Vấn đề: Kiểm tra tài liệu Da liễu Bộ Y tế (`75/QĐ-BYT` trên `kcb.vn`) có đoạn nguyên văn triệu chứng hay không.
   - Quyết định & lý do: Chỉ dùng nguồn NHS đã mở trực tiếp và chép nguyên văn; không thêm đoạn Bộ Y tế nếu không mở/đối chiếu được văn bản gốc để tránh bịa nguồn.

6. **Khóa chế độ `draft` bằng `EXPERTMED_INCLUDE_DRAFT`**:
   - Vấn đề: Người dùng cuối mặc định chỉ chạy luật `verified`, nhưng hiện toàn bộ luật đang ở `draft`.
   - Quyết định & lý do: Mặc định tắt (`0`); chỉ khi đặt `EXPERTMED_INCLUDE_DRAFT=1` mới cho chạy `draft` và mọi kết quả đều gắn nhãn `"chưa kiểm duyệt"`.

7. **Giới hạn đăng nhập sai & giao thức lưu file admin**:
   - Vấn đề: Cần chống dò mật khẩu admin và chống ghi hỏng/lộ file JSON khi sửa luật.
   - Quyết định & lý do: Dùng `secrets.compare_digest` với `EXPERTMED_ADMIN_PASSWORD`, khóa 5 phút nếu sai >= 5 lần (trong RAM), validate trên bản sao tạm trước rồi tạo `.bak` và ghi atomic (`os.replace`).

8. **Chống XSS & bảo mật dữ liệu người dùng ở Frontend**:
   - Vấn đề: Dữ liệu nhập tự do và nội dung tri thức hiển thị lên DOM có nguy cơ XSS.
   - Quyết định & lý do: Toàn bộ `frontend/app.js` và `frontend/admin.js` chỉ dùng `textContent` (không `innerHTML`), không lưu/log nội dung người dùng nhập ra file.

9. **Phân tách từ đồng nghĩa & hai luật lõi cho Cúm mùa (`cum_mua`)**:
   - Vấn đề: Câu `"tôi bị sốt cao đột ngột, đau nhức người, ho khan"` bỏ sót `dau_nhuc_co_the` và không bắn luật lõi cúm cũ; đồng thời `R_HH_CM_03` trước đây khóa `ALL=[met_kiet_suc]`.
   - Quyết định & lý do: Mở rộng mỗi triệu chứng >= 5 cụm không trùng; tách 2 luật lõi cúm (`R_HH_CM_01`: `ALL=[sot_cao_dot_ngot]` CF 0.6; `R_HH_CM_02`: `ALL=[dau_nhuc_co_the, khoi_phat_dot_ngot]` CF 0.7) và bỏ khóa `ALL=[met_kiet_suc]` ở `R_HH_CM_03` (`ANY`, CF 0.45) để `ho_khan` góp điểm hỗ trợ khi đã có luật lõi bắn.

10. **Phân biệt "nôn nao" vs "nôn nóng" và các cụm loại trừ trong `knowledge/nlp.json`**:
    - Vấn đề: Từ khóa ngắn (`sốt`, `nôn`, `ho`, `đầu`, `tiêu`) dễ khớp nhầm thành ngữ/từ ghép đời thường, và `"hơi"` trong `"đầy hơi"`, `"hắt hơi"` dễ nhầm thành từ không chắc chắn.
    - Quyết định & lý do: Giữ `"nôn nao"` là `buon_non` (cảm giác buồn nôn thật), loại `"nôn nóng"` và các cụm nhiễu (`đá bóng`, `sốt ruột`, `nước sốt`, `tiêu tiền`, `đầu bếp`, `đầu tuần`, `mục tiêu`...) bằng `exclude_phrases` + `global_exclude_phrases`; chỉ xét `uncertainty/past/hypothetical` ngoài span triệu chứng đã khớp.

11. **Ngưỡng nhiệt độ sốt (`sot 39 độ`) dựa trên NHS**:
    - Vấn đề: Xác định ngưỡng độ C nào được ánh xạ khi người dùng nhập nhiệt độ.
    - Quyết định & lý do: Trang *High temperature (fever) in adults - NHS* (`https://www.nhs.uk/symptoms/fever-in-adults/`) nêu `"38C or above"` là sốt (`sot`), không có ngưỡng riêng cho `39C`, nên regex `38–42°C` ánh xạ về `sot` (không gán `sot_cao`).

12. **Khớp cụm từ đệm, `"ói không ra"` / `"nôn khan"`, và `difflib` cùng số từ**:
    - Vấn đề: Người lớn tuổi nói chen từ đệm (`ăn thì chán`, `cái nhà nó quay tròn`), nói `"ói không ra"` (không nôn ra thật) và câu mơ hồ `"trong người nó cứ làm sao ấy"`.
    - Quyết định & lý do: Cho phép `0..2` từ đệm (`filler_words` trong `nlp.json`); gán `"ói không ra"`, `"nôn khan"`, `"muốn ói"` về `buon_non` (chưa nôn ra chất nôn); tách `"khó chịu trong người"` khỏi `met_moi` sang `vague_descriptions`; chỉ chạy `difflib` trên n-gram cùng số từ `1–3`, mỗi từ `>= 4` ký tự, tỷ lệ `>= 0.85`.

13. **Thêm Red Flag Đột quỵ (`RF_14`) từ trang chính thức NHS**:
    - Vấn đề: Bổ sung cảnh báo đột quỵ cho méo mặt, yếu tay chân, nói khó/líu lưỡi.
    - Quyết định & lý do: Đã mở trực tiếp `https://www.nhs.uk/conditions/stroke/symptoms/`, thêm triệu chứng `mat_meo` và `RF_14` kèm `evidence` nguyên văn FAST (`face weakness`, `arm weakness`, `speech problems`).

14. **Phân cấp cảnh báo 3 mức trên kết quả & tách `risk_groups`**:
    - Vấn đề: Tránh nhầm dấu hiệu bệnh chưa có với red flag đã kích hoạt, và tách nhóm đối tượng dễ trở nặng.
    - Quyết định & lý do: Khung đỏ + nút `tel:115` chỉ dùng cho Red Flag kích hoạt; `danger_signs_emergency` chưa gặp hiển thị dạng hộp trung tính thu gọn `"Gọi 115 nếu xuất hiện:"`; tách `risk_groups` thành mục `"Nhóm cần thận trọng hơn:"`.

15. **Token màu nút tối `#554EE8`, icon `icons.svg` tự vẽ và font Inter cục bộ cho giao diện mới**:
    - Vấn đề: Trong chế độ tối, chữ `#FFFFFF` trên nền nút `#6366F1` chỉ đạt tương phản `4.47:1` (dưới ngưỡng WCAG AA `4.5:1`), và giao diện cần chạy offline hoàn toàn không dùng CDN.
    - Quyết định & lý do: Tách `--primary-btn: #554EE8` (`5.77:1`) cho nền nút chính ở dark mode (giữ `#818CF8` cho nhấn mạnh trên `--primary-50`); tự vẽ sprite `frontend/icons.svg` và nạp cục bộ `Inter-vietnamese.woff2`/`Inter-latin.woff2` (giấy phép OFL trong `frontend/fonts/LICENSE.txt`) không cài thư viện ngoài.

16. **Tách `frontend/theme.js` dùng chung, hộp thoại `"Cách hoạt động"` và ngăn kéo chi tiết `/admin`**:
    - Vấn đề: Cần giữ một nguồn quản lý `data-theme` (`Sáng`/`Tối`/`Tự động`) giữa trang người dùng và trang quản trị, mở được `"Cách hoạt động"` ở mọi bước 1–4, và giữ bảng `/admin` gọn khi bổ sung đủ 8 cột.
    - Quyết định & lý do: Tách `frontend/theme.js` (`localStorage` bọc `try/catch`, mặc định theo hệ thống) nạp cho cả 2 trang; dùng `<dialog id="howItWorksDialog">` cho `"Cách hoạt động"`; chuyển thao tác duyệt/xóa từng luật vào ngăn kéo bên phải (`#ruleDrawer`) thay vì nhồi nút vào ô bảng.

17. **Bổ sung `short_name` vào schema `Symptom` và `/api/symptoms` + chọn màu nút tối `#5B52EC`**:
    - Vấn đề: Frontend cần hiển thị `short_name` (`<= 24` ký tự) từ `knowledge/symptoms.json` để chip cao đồng đều `48px`, trong khi `Symptom` và `/api/symptoms` chưa trả trường này; đồng thời chữ `#FFFFFF` trên `#6366F1` ở chế độ tối chỉ đạt `4.47:1` (dưới ngưỡng `4.5:1`).
    - Quyết định & lý do: Thêm trường tùy chọn `short_name: Optional[str] = None` vào `Symptom` và trả kèm trong `GET /api/symptoms` (tương thích ngược hoàn toàn); dùng `#5B52EC` (`5.44:1`) cho nền nút chính chế độ tối để đạt WCAG AA >= `4.5:1`.







