# Tài liệu giảng giải bảo vệ đồ án — Phần Thành viên B (ExpertMed)

> **Lưu ý trung thực:** Tài liệu này chỉ dựa trên mã nguồn, file tri thức JSON, test và kết quả chạy thử **có thật** trong dự án. Hiện trong kho mã nguồn không có tệp riêng chứa "bảng phân công của nhóm", nên phần ánh xạ tên từng thành viên ở bảng ngoài repo là **chưa chắc, cần tự kiểm tra lại** theo bảng của nhóm bạn; toàn bộ nội dung kỹ thuật dưới đây khớp 100% với code đang chạy.

---

## CHƯƠNG 1. NLP theo luật (`app/symptom_extractor.py` + `knowledge/nlp.json`)

**NLP theo luật** (xử lý ngôn ngữ tự nhiên dựa trên quy tắc) giống như một **cuốn sổ tay dò câu**: máy không "hiểu" bằng trí tuệ nhân tạo (AI/LLM — mô hình học từ hàng tỷ chữ trên mạng), mà đọc câu tiếng Việt rồi đối chiếu lần lượt theo các quy tắc do nhóm viết sẵn trong file dữ liệu `knowledge/nlp.json` và `knowledge/symptoms.json`.

### Tại sao chỉ "tìm thấy từ khóa là tính" lại sai?
Nếu chỉ kiểm tra xem một từ có nằm trong câu hay không (như kiểu bấm `Ctrl+F`), máy sẽ mắc rất nhiều lỗi ngớ ngẩn:
- Thấy chữ `"đá"` trong `"đá bóng"` hoặc `"chườm đá"` lại tưởng người dùng có triệu chứng liên quan tới lạnh/sốt hoặc ghép nhầm từ.
- Thấy chữ `"sốt"` trong `"không sốt"` lại tưởng người dùng đang **bị sốt**.
- Thấy chữ `"sốt"` trong `"sốt ruột"` hoặc `"nước sốt"` lại tưởng bị sốt bệnh.

Vì vậy, lớp `SymptomExtractor` trong `app/symptom_extractor.py` dùng **6 cơ chế** phối hợp nhau:

### Cơ chế 1: Tách mệnh đề tại dấu câu và từ nối (`"nhưng"`, `"mà"`)
1. **Nó là gì:** Giống như khi bạn đọc một câu dài, bạn ngắt hơi ở dấu phẩy, dấu chấm hoặc chữ `"nhưng"`, `"mà"` để hiểu riêng từng vế.
2. **Tại sao cần:** Nếu không ngắt ở `"nhưng"`, chữ `"không"` ở vế trước sẽ lan sang phủ định nhầm vế sau. Ví dụ `"không sốt nhưng ho"` sẽ bị hiểu nhầm thành `"không sốt"` và `"không ho"`.
3. **Chạy thế nào:** Trong hàm `SymptomExtractor.analyze` (`app/symptom_extractor.py`), máy dùng biểu thức chính quy `CLAUSE_SPLIT_ACCENTED_RE` (hoặc `CLAUSE_SPLIT_ASCII_RE` nếu câu không dấu) để cắt câu tại dấu phẩy, chấm, chấm phẩy, chấm hỏi, xuống dòng, và các từ chuyển ý (`"nhưng mà"`, `"nhưng"`, `"mà"`, `"tuy nhiên"`, `"song"`). Lưu ý dấu thập phân kiểu `38.5` không bị cắt đôi, còn chữ `"và"` không ngắt mệnh đề để giữ trạng thái chung khi người dùng liệt kê `"không ho và sốt"`.
4. **Ví dụ chạy thật:**
   - Đầu vào: `"không sốt nhưng ho"`
   - Từng bước: Cắt thành 2 mệnh đề `"không sốt"` và `"ho"`. Vế 1 gặp từ phủ định `"không"` nên gán `sot = -1.0`. Vế 2 độc lập nên không kế thừa chữ `"không"`, gán `ho = 1.0`.
   - Đầu ra thật: `confirmed_symptoms = {'sot': -1.0, 'ho': 1.0}`.

### Cơ chế 2: Ngoại lệ phủ định (`"không ngủ được"` → mất ngủ `+1.0`)
1. **Nó là gì:** Giống như quy tắc đặc biệt trong sổ tay: bình thường `"không + [X]"` là không có `[X]`, nhưng riêng `"không ngủ được"` lại chính là dấu hiệu **có** bệnh mất ngủ.
2. **Tại sao cần:** Nếu không có ngoại lệ này, máy thấy chữ `"không"` đứng trước chữ `"ngủ"` sẽ hiểu người dùng `"không bị mất ngủ"` (`-1.0`), hoàn toàn ngược nghĩa thật.
3. **Chạy thế nào:** Bảng `positive_exception_phrases` trong `knowledge/nlp.json` (và `POSITIVE_EXCEPTION_PHRASES` trong `app/symptom_extractor.py`) liệt kê các cụm như `"không ngủ được"`, `"không thể ngủ"`, `"ngủ không được"`, `"khó ngủ"` với cờ `self_positive = True` gắn trực tiếp vào `mat_ngu`. Trong hàm `SymptomExtractor._analyze_clause`, khi `self_positive` là đúng, máy bỏ qua bước đếm từ `"không"` và gán thẳng `cf = 1.0` (hoặc `0.5` nếu câu có từ không chắc).
4. **Ví dụ chạy thật:**
   - Đầu vào: `"tôi không ngủ được"`
   - Từng bước: Khớp nguyên cụm `"không ngủ được"` (`self_positive = True`) → gán `mat_ngu` trạng thái `certain`, `cf = 1.0`.
   - Đầu ra thật: `confirmed_symptoms = {'mat_ngu': 1.0}`.

### Cơ chế 3: Chặn thành ngữ và cụm nhiễu qua `exclude_phrases`
1. **Nó là gì:** Giống như danh sách "cấm nhận nhầm" — những cụm từ đời thường giống tên triệu chứng nhưng không phải bệnh.
2. **Tại sao cần:** Tiếng Việt rất nhiều từ ghép: `"sốt ruột"`, `"nước sốt"`, `"nôn nóng"`, `"đầu bếp"`, `"họ nói"`, `"tiêu tiền"`, `"đá bóng"`, `"chườm đá"`. Không chặn thì máy bắt nhầm liên tục.
3. **Chạy thế nào:** Trong `knowledge/nlp.json`, mục `global_exclude_phrases` chặn các cụm nhiễu toàn cục (như `"đá bóng"`, `"chườm đá"`, `"nước đá"`, `"sốt ruột"`, `"nước sốt"`, `"nôn nóng"`, `"đầu bếp"`, `"họ nói"`, `"tiêu tiền"`). Ngoài ra, từng triệu chứng trong `knowledge/symptoms.json` còn có trường `exclude_phrases` riêng (ví dụ chặn chữ `"buồn"` đứng một mình, chỉ nhận `"buồn nôn"`). Trong `SymptomExtractor._analyze_clause`, máy đánh dấu các đoạn `ignored_patterns` vào danh sách vùng đã chiếm `occupied` trước, đồng thời kiểm tra `excl_pats` để bỏ qua triệu chứng nếu cụm loại trừ xuất hiện. Riêng `"tôi đá bóng bị bầm tím diện rộng"` còn khớp `knowledge/out_of_scope.json` (ngoài phạm vi chấn thương) nếu không có triệu chứng nào khác.
4. **Ví dụ chạy thật:**
   - `"tôi sốt ruột chờ kết quả"` → `items = []`, `confirmed_symptoms = {}`.
   - `"chườm đá lên chỗ sưng"` → `items = []`, `confirmed_symptoms = {}`.
   - `"tôi đá bóng bị bầm tím diện rộng"` → `confirmed_symptoms = {}`, kèm thông báo ngoài phạm vi: `"Hệ thống chưa hỗ trợ chấn thương hoặc vết thương..."`.

### Cơ chế 4: Chỉ khớp không dấu khi toàn câu không có dấu
1. **Nó là gì:** Giống như việc chuyển sang đọc kiểu tin nhắn không dấu chỉ khi người viết hoàn toàn không gõ dấu tiếng Việt.
2. **Tại sao cần:** Nếu câu đã có dấu tiếng Việt như `"họ nói chuyện ngoài sân"`, mà máy lại bỏ dấu cả câu thành `"ho noi chuyen..."` để dò thì chữ `"họ"` biến thành `"ho"` (triệu chứng ho!).
3. **Chạy thế nào:** Ngay đầu hàm `SymptomExtractor.analyze` (`app/symptom_extractor.py`), máy gọi `has_vietnamese_diacritics(text)`. Nếu có ít nhất 1 ký tự có dấu tiếng Việt (`use_accented = True`), máy **chỉ** so khớp trên bảng từ khóa có dấu (`_accented_patterns`) sau khi chuẩn hóa viết tắt có dấu (`teencode_accented` như `ko -> không`, `đc -> được`). Chỉ khi cả câu hoàn toàn không có dấu (`use_accented = False`), máy mới gọi `strip_vietnamese_accents` và dùng bảng không dấu (`_ascii_patterns`).
4. **Ví dụ chạy thật:**
   - `"họ nói chuyện ngoài sân"` (có dấu) → `use_accented = True` → giữ nguyên chữ `"họ"`, lại nằm trong `global_exclude_phrases` (`"họ nói"`) → `confirmed_symptoms = {}` (không ra `ho`).
   - `"toi bi sot cao dot ngot, dau nhuc nguoi, ho khan"` (toàn bộ không dấu) → `use_accented = False` → khớp đúng 5 triệu chứng `sot_cao_dot_ngot`, `sot`, `dau_nhuc_co_the`, `ho_khan`, `ho`.

### Cơ chế 5: Độ chắc chắn `0.5`, quá khứ/giả định, từ đệm (`filler_words`) và `implies`
1. **Nó là gì:**
   - **Độ chắc chắn `0.5`:** Khi người dùng nói ngập ngừng (`"hơi"`, `"hình như"`, `"có vẻ"`, `"không chắc"`, `"chắc là"`), máy chỉ tin một nửa (`cf = 0.5`).
   - **Quá khứ / giả định:** Chuyện đã qua (`"năm ngoái"`, `"hồi nhỏ"`, `"đã khỏi"`) hoặc lo xa (`"sợ bị"`, `"nếu bị"`) thì xếp vào `"đã bỏ qua"` (`status = "ignored"`, `cf = 0.0`).
   - **Từ đệm (`filler_words`):** Người Việt hay nói chen chữ nối như `"thì"`, `"là"`, `"cũng"`, `"cứ"`, `"rồi"`, `"lên"` (ví dụ `"ăn thì chán"`, `"nóng ran lên"`). Máy cho phép chen tối đa `0..2` từ đệm giữa các từ của một cụm từ khóa (`SymptomExtractor._compile_phrase_with_filler`).
   - **Quan hệ `implies` (suy ra tự động):** Có triệu chứng cụ thể thì suy ra luôn triệu chứng tổng quát, giống như nói `"tôi ho khan"` thì chắc chắn là `"có ho"`.
2. **Tại sao cần:** Nếu thiếu các bước này: câu `"hơi sốt"` bị chấm quá cao như sốt nặng; câu `"năm ngoái tôi từng bị sốt"` bị tính thành đang sốt hiện tại; câu người lớn tuổi `"ăn thì chán"` bị bỏ sót; câu `"ho khan"` không kích hoạt được các luật hỏi chữ `"ho"`.
3. **Chạy thế nào:** Trong `_analyze_clause`, hàm phụ `_has_cue_outside_symptoms` chỉ kiểm tra từ khóa quá khứ (`past_res`), giả định (`hypo_res`) và ngập ngừng (`uncert_res`) nằm **ngoài** phần chữ đã khớp triệu chứng (tránh nhầm chữ `"hơi"` trong `"đầy hơi"` hoặc `"hắt hơi"`). Trong `analyze`, nếu triệu chứng dương (`cf > 0`), hàm `_expand_positive_implies` lan truyền theo danh sách `implies` của `knowledge/symptoms.json` (ví dụ `ho_khan` → `ho`).
4. **Ví dụ chạy thật:**
   - `"hơi sốt"` → `sot` có `status = 'uncertain'`, `cf = 0.5`.
   - `"năm ngoái tôi từng bị sốt"` → `sot` có `status = 'ignored'`, `cf = 0.0`, `confirmed_symptoms = {}`.
   - `"ho khan"` → khớp `ho_khan = 1.0`, sau đó `_expand_positive_implies` thêm `ho = 1.0`.

### Cơ chế 6: Gợi ý sửa lỗi chính tả (`difflib`) & Vì sao Bước 2 bắt buộc
1. **Nó là gì:** **Gợi ý lỗi chính tả** giống như người bán hàng thấy bạn viết nhầm `"quay cuồngg"` thì hỏi lại: *"Ý bạn là 'quay cuồng' phải không?"* nhưng **không tự ghi vào đơn** nếu bạn chưa gật đầu.
2. **Tại sao cần:** Thuật toán so khớp gần đúng (`SequenceMatcher` trong thư viện chuẩn Python `difflib`) có thể gợi ý nhầm từ gần âm nếu ghép cả câu dài. Nếu tự động đưa gợi ý vào chẩn đoán sẽ rất nguy hiểm. Do đó **Bước 2 ("Xác nhận triệu chứng")** bắt buộc người dùng nhìn lại toàn bộ danh sách hiểu được (bấm `Bỏ` cái hiểu nhầm, bấm `Thêm` gợi ý đúng) trước khi chạy suy diễn.
3. **Chạy thế nào:** Trong `_analyze_clause`, phần chữ còn dư chưa khớp triệu chứng được lọc qua `_collect_leftover_spans` và bỏ `stopwords` (`knowledge/nlp.json`). Sau đó `_find_typo_suggestion` **chỉ** xét cụm `1–3` từ có **cùng số từ** với từ khóa mẫu, mỗi từ dài `>= 4` ký tự, độ lệch độ dài `<= 2`, và độ giống `SequenceMatcher.ratio() >= 0.85` (`typo_config`). Kết quả trả về có `status = "suggested"`, `cf = 0.0` (không nằm trong `confirmed_symptoms`). Riêng ở API `/api/extract`, nếu gợi ý chính tả rơi vào triệu chứng thuộc nhóm **Cờ đỏ cấp cứu** (ví dụ `"lệch miệngg"`), hệ thống ưu tiên an toàn bất đối xứng (`_collect_red_flag_symptom_ids` trong `app/routers/diagnose.py`) kiểm tra ngay cờ đỏ từ pha 1.
4. **Ví dụ chạy thật:**
   - `"quay cuồngg"` → `confirmed_symptoms = {}` (chưa tính bệnh), trả về item `chong_mat_quay_cuong` với `status = 'suggested'`, `cf = 0.0`.
   - `"lệch miệngg"` → `confirmed_symptoms = {}`, nhưng pha `/api/extract` bật ngay cờ đỏ `RF_14` để cảnh báo an toàn.

---

### Thực hành chạy thật 3 câu người lớn tuổi (`tests/nlp_elderly_cases.json`)

| Mã test & Câu nhập thật | Các bước máy xử lý (chạy qua `SymptomExtractor.analyze` + `POST /api/diagnose`) | Kết quả thật |
|---|---|---|
| **`C1_FLU_ELDERLY`**: *"Mấy hôm nay tui thấy trong người nó cứ làm sao ấy con, hôm kia đang ngồi coi tivi thì bỗng nhiên ớn lạnh rồi nóng ran lên, nhức mình mẩy hết cả, ho khan khan mà không có đờm, chắc là do hôm trước đi chợ bị dầm mưa. Ăn thì chán, uống nước còn thấy đắng miệng. Hồi năm ngoái tui cũng bị cảm một lần nhưng đỡ rồi."* | 1) Nhận `"trong người nó cứ làm sao ấy"` là `vague_descriptions` → bật `vague_notice`, không gán triệu chứng.<br>2) Khớp `"bỗng nhiên"` (`khoi_phat_dot_ngot`), `"ớn lạnh"` + `"nóng ran lên"` (`sot`), `"nhức mình"` (`dau_nhuc_co_the`), `"ho khan khan"` (`ho_khan` → implies `ho`).<br>3) Vế `"mà không có đờm"` tách mệnh đề riêng → `co_dom = -1.0`.<br>4) Cụm có từ đệm `"ăn thì chán"` → `chan_an = 1.0`.<br>5) Vế `"Hồi năm ngoái..."` có `past_cues` → không tính; phần dư không gợi ý sai `"Sốt"`. | `confirmed`: `khoi_phat_dot_ngot`, `sot`, `dau_nhuc_co_the`, `ho_khan`, `ho`, `chan_an` (`1.0`); `co_dom` (`-1.0`).<br>Bệnh: `cum_mua (0.835)`, `viem_phoi (0.6401)`, `viem_phe_quan_cap (0.4462)`. Red flag: `[]`. |
| **`C2_GERD_ELDERLY`**: *"Bà nhà tui hay bị nóng rát ở giữa ngực, nhất là sau khi ăn no rồi nằm xuống, có lúc ợ lên chua chua trong miệng. Không có đau bụng gì đâu, cũng không nôn, đi ngoài vẫn bình thường. Mà dạo này tui lo lắm, sợ bị đau tim, nhưng mà đâu có khó thở."* | 1) Nhận `"bà nhà tui"` → bật `third_person_notice`.<br>2) Khớp `"nóng rát ở giữa ngực"` (`o_nong`), `"ăn no rồi nằm xuống"` (`nang_hon_khi_nam`), `"chua chua trong miệng"` (`vi_chua_mieng`).<br>3) Phủ định `"Không có đau bụng gì đâu"` (`-1.0`), `"cũng không nôn"` (`-1.0`), `"đâu có khó thở"` (`-1.0`).<br>4) Cụm `"sợ bị đau tim"` không nằm trong từ khóa bệnh tim (chỉ có cụm `"lo lắm, sợ bị"` bị bỏ qua phần giả định). | `confirmed`: `o_nong`, `nang_hon_khi_nam`, `vi_chua_mieng` (`1.0`); `dau_bung`, `non_mua`, `kho_tho` (`-1.0`).<br>Bệnh: `trao_nguoc_da_day (0.835)`. Red flag: `[]`. |
| **`C3_VERTIGO_STROKE_RF_ELDERLY`**: *"Sáng nay ông tui ngồi dậy khỏi giường thì thấy cái nhà nó quay tròn, phải vịn tường mới đứng được, buồn nôn muốn ói mà ói không ra. Mấy bữa trước cũng bị vậy một lần rồi tự hết. Hôm nay thì thấy nói chuyện hơi líu lưỡi, tay trái hơi tê tê."* | 1) Nhận `"ông tui"` → bật `third_person_notice`.<br>2) Khớp từ đệm `"cái nhà nó quay tròn"` (`chong_mat_quay_cuong`), `"buồn nôn muốn ói"` + `"ói không ra"` (`buon_non`, không gán nhầm `non_mua`).<br>3) Vế `"Mấy bữa trước... tự hết"` có từ quá khứ.<br>4) Khớp `"nói chuyện hơi líu lưỡi"` (`noi_kho`), `"hơi tê tê"` → `te_bi` có `cf = 0.5` (`uncertain`).<br>5) Không có `dau_dau` nên `migraine` bị chặn hoàn toàn. | `confirmed`: `chong_mat_quay_cuong: 1.0`, `buon_non: 1.0`, `noi_kho: 1.0`, `te_bi: 0.5`.<br>**Red flags:** `RF_08`, `RF_14` (kích hoạt ngay!).<br>Bệnh: `chong_mat_tien_dinh (0.7)`. |

### Giới hạn thật của phần NLP theo luật
- **Không tự hiểu cách nói mới:** Nếu người dùng dùng tiếng địa phương hoặc cách ví von chưa có trong `synonyms` hoặc `filler_words`, hệ thống sẽ đẩy vào `unrecognized_phrases` (ví dụ `"uống nước còn thấy đắng miệng"` trong câu C1).
- **Phạm vi quá khứ áp dụng theo cả mệnh đề:** Nếu người dùng viết chung một mệnh đề vừa chuyện năm ngoái vừa chuyện hôm nay mà không dùng dấu phẩy/từ nối `"nhưng"`, cả mệnh đề đó có thể bị bỏ qua (`ignore_reason`).
- **Tách lỗi chính tả chỉ ở mức từ đơn/cụm ngắn 1–3 từ (`>= 4` ký tự/từ):** Những từ ngắn `2–3` ký tự gõ sai (như `"sô"` thay vì `"sốt"`, `"hô"` thay vì `"ho"`) cố tình không gợi ý để tránh gợi ý bừa, nên cần người dùng tự chọn thêm trong danh sách.

---

## CHƯƠNG 2. Luồng dữ liệu và API (`app/routers/diagnose.py` + `app/session_store.py`)

### API là gì?
**API** giống như **cửa sổ gọi món giữa khách hàng (Giao diện web `frontend/`) và nhà bếp (Bộ não suy diễn `app/`)**: giao diện không tự mở tủ lạnh lấy tri thức hay tự tính bệnh, mà chỉ gửi phiếu yêu cầu vào đúng ô cửa quy định, rồi nhận đĩa kết quả trả ra theo đúng khuôn mẫu.

### Tại sao tách luồng chẩn đoán thành 2 pha (`/api/extract` rồi `/api/diagnose`)?
- Nếu gộp 1 pha (nhập câu → ra bệnh luôn), khi máy hiểu nhầm một từ lóng hay bỏ sót triệu chứng, người dùng không biết máy đã hiểu gì nên kết quả sẽ lệch mà không sửa được.
- Tách 2 pha giúp người dùng **duyệt lại danh sách triệu chứng ở Bước 2** (bỏ cái sai, xác nhận gợi ý chính tả). Riêng **Cờ đỏ cấp cứu** vẫn được kiểm tra ngay ở Pha 1 (`/api/extract`) để người đang nguy kịch thấy nút `Gọi 115` ngay lập tức, không phải chờ.

### 3 ô cửa API chính (trong `app/routers/diagnose.py`)

1. **Cửa 1: `POST /api/extract` (hàm `extract_symptoms`)**
   - **Gửi vào (`ExtractRequest`):** `text` (tối đa 2000 ký tự) và `selected_symptoms` (tối đa 50 ID chọn tay).
   - **Trả ra (`ExtractResponse`):** danh sách từng mục đã phân tích (`items` với trạng thái `certain`/`uncertain`/`ignored`/`suggested`), bản đồ triệu chứng đã chốt (`confirmed_symptoms`), các cụm chưa hiểu (`unrecognized_phrases`), cảnh báo ngoài phạm vi/mơ hồ/người thứ ba, và **`red_flags`** (kiểm tra cả gợi ý chính tả thuộc nhóm cờ đỏ).
   - **JSON chạy thật** (với `text = "tôi bị sốt cao đột ngột, đau nhức người, ho khan"`):
     ```json
     {
       "items": [
         {"symptom_id": "sot_cao_dot_ngot", "status": "certain", "cf": 1.0, "matched_phrase": "sốt cao đột ngột"},
         {"symptom_id": "dau_nhuc_co_the", "status": "certain", "cf": 1.0, "matched_phrase": "đau nhức người"},
         {"symptom_id": "ho_khan", "status": "certain", "cf": 1.0, "matched_phrase": "ho khan"}
       ],
       "confirmed_symptoms": {
         "sot_cao_dot_ngot": 1.0, "sot": 1.0,
         "dau_nhuc_co_the": 1.0, "ho_khan": 1.0, "ho": 1.0
       },
       "red_flags": []
     }
     ```

2. **Cửa 2: `POST /api/diagnose` (hàm `diagnose`)**
   - **Gửi vào (`DiagnoseRequest`):** `confirmed_symptoms` đã được người dùng chỉnh ở Bước 2 (hoặc vẫn cho phép gửi `text` trực tiếp để không hỏng kịch bản test cũ).
   - **Xử lý:** Nạp triệu chứng vào **Working Memory** (`WorkingMemory` — giống như **bảng nháp tạm** của một ca hỏi bệnh), gọi `SessionStore.create_session` tạo `session_id`, rồi gọi `build_diagnose_response` (suy diễn tiến `forward_chain` → kết luận `conclude` → kiểm tra điều kiện dừng `should_stop_asking` → chọn câu hỏi tiếp `backward_next_question` → tạo giải thích `build_explanation`).
   - **Trả ra (`DiagnoseResponse`):** `session_id`, `red_flags`, `diseases`, `next_question` (nếu cần hỏi thêm), `should_stop`, `uses_unverified_rules`, `explanation`, `disclaimer`.
   - **Ví dụ chạy thật tiếp theo:** Trả ra `session_id: "uh2OBo-2gPwJxvZFW6H6HNALz_gciUTn"`, câu hỏi tiếp là `co_dom` (*"Bạn có ho khạc ra đờm (đặc biệt đờm màu vàng hoặc xanh) không?"* để phân biệt Viêm phổi), bệnh tạm tính: `cum_mua (0.78)`, `viem_phoi (0.6401)`, `viem_phe_quan_cap (0.4462)`.

3. **Cửa 3: `POST /api/session/{session_id}/answer` (hàm `answer_question`)**
   - **Gửi vào (`AnswerRequest`):** `{ "symptom_id": "co_dom", "answer": "yes" | "no" | "unknown", "finish": false }` (hoặc `finish: true` khi người dùng bấm `"Xem kết quả ngay"`).
   - **Xử lý:** Lấy lại phiên từ `SessionStore.get_session(session_id)`, cập nhật câu trả lời vào `WorkingMemory` (`apply_user_answer`), lưu lại (`save_session`), rồi chạy lại suy diễn tiến + chọn câu hỏi tiếp theo.
   - **Ví dụ chạy thật tiếp theo:** Khi gửi `{"symptom_id": "co_dom", "answer": "no", "finish": false}`, hệ thống chuyển sang hỏi câu tiếp theo là `dau_nguc` (*"Bạn có bị đau hoặc tức ngực..."*).

### Bộ nhớ phiên `SessionStore` trong RAM (`app/session_store.py`)
1. **Nó là gì:** **RAM** (bộ nhớ làm việc tức thời của máy tính) giống như **bàn làm việc**: chỉ đặt hồ sơ của người đang nói chuyện lên đó; tắt máy chủ hoặc hết giờ là dọn sạch, không ghi vào sổ sách hay ổ cứng.
2. **Tại sao cần:** Giao thức web (HTTP) không tự nhớ câu trước bạn vừa hỏi gì. Không có `SessionStore` lưu `WorkingMemory` theo `session_id`, hệ thống sẽ quên hết câu trả lời ở Bước 3. Ngược lại, nếu lưu hết câu nói người dùng ra file log hay cơ sở dữ liệu lâu dài thì dễ lộ thông tin sức khỏe cá nhân.
3. **Chạy thế nào:**
   - **Mã phiên ngẫu nhiên:** Hàm `_generate_unique_id` dùng `secrets.token_urlsafe(24)` sinh mã dài khó đoán, tránh người khác đoán mò `session_id` để xem phiên người khác.
   - **TTL 1800 giây (30 phút):** Mỗi phiên `SessionData` ghi nhớ mốc hết hạn `expires_at = now + 1800` (dùng `time.monotonic` để không bị lỗi khi chỉnh giờ đồng hồ hệ thống). Mỗi lần người dùng trả lời trong `get_session`, TTL được **gia hạn thêm 1800 giây**. Nếu quá 1800 giây, `get_session` xóa phiên và ném `SessionExpiredError` (trả mã `404`).
   - **Tự dọn & giới hạn tràn RAM:** Khi tạo phiên mới (`create_session`), `cleanup_expired` dọn sạch toàn bộ phiên hết hạn. Nếu vẫn chạm trần `max_sessions = 1000`, máy tự xóa phiên ít được đụng tới nhất (`oldest_id`) để không làm sập RAM máy chủ.
   - **Riêng tư:** Toàn bộ `app/` không ghi nội dung `text` người dùng nhập ra file log hay database.

### Sơ đồ luồng đầy đủ

```text
[Người dùng gõ câu ở Bước 1]
         │
         ▼
  POST /api/extract  ──► SymptomExtractor.analyze() ──► Check Red Flags ngay!
         │                                                   │
         ▼                                            (Nếu có: hiện khung đỏ 115
[Bước 2: Người dùng xem lại, Bỏ/Thêm]                  NGAY ở Bước 2)
         │
         ▼
  POST /api/diagnose ──► SessionStore.create_session() (lưu WorkingMemory vào RAM, TTL 1800s)
         │                      │
         │                      ▼
         │               forward_chain() ──► should_stop_asking()?
         │                                       │
         ▼                                 ┌─────┴─────┐
   [Bước 3: Hỏi đáp] ◄── Chưa dừng ────────┤           ├──── Đã đủ / Tối đa 10 câu
         │                                 └───────────┘            │
         ▼                                                          ▼
  POST /api/session/{id}/answer                              [Bước 4: Kết quả]
         │                                                   • Bệnh xếp hạng + %
         └──► SessionStore.get_session() ──► lặp lại ──────► • Giải thích luật
              (gia hạn TTL 1800s)                            • Khoa khám + chăm sóc
```

---

## CHƯƠNG 3. Bảo mật (`app/routers/admin.py`, `frontend/app.js`, `frontend/admin.js`)

### 1. Mật khẩu quản trị từ biến môi trường (`EXPERTMED_ADMIN_PASSWORD`)
- **Nó là gì & tại sao cần:** Biến môi trường giống như **mảnh giấy mật khẩu dán riêng trên máy đang chạy**, tách khỏi tập tin mã nguồn đẩy lên GitHub. Nếu viết cứng mật khẩu vào code (hardcode), bất kỳ ai xem kho Git hoặc đồng đội kéo code về đều thấy mật khẩu thật.
- **Chạy thế nào:** Hàm `require_admin` (`app/routers/admin.py`) đọc `expected = os.getenv("EXPERTMED_ADMIN_PASSWORD", "")`. Nếu máy chủ chưa đặt biến này, hệ thống từ chối luôn với lỗi `503`.

### 2. So sánh mật khẩu bằng `secrets.compare_digest`
- **Nó là gì:** Phép so sánh `==` thông thường kiểm tra từng chữ cái từ trái sang phải; thấy chữ đầu sai là dừng ngay, nên kẻ tấn công đo thời gian phản hồi cực nhỏ (timing attack) có thể đoán dần từng chữ cái. `secrets.compare_digest` giống như **cân đồng thời cả hai phong bì từ đầu tới cuối với thời gian bằng nhau**, sai ở chữ đầu hay chữ cuối đều mất thời gian như nhau.
- **Chạy thế nào:** Trong hàm `require_admin` (`app/routers/admin.py`), hệ thống chuyển cả mật khẩu người gửi (`x_admin_password`) và `expected` sang `utf-8` rồi so sánh bằng `secrets.compare_digest(...)`.

### 3. Khóa 5 phút khi đăng nhập sai `>= 5` lần
- **Nó là gì:** Giống như cây ATM: bấm sai mã PIN liên tiếp 5 lần thì tạm nuốt/khóa thẻ để chống kẻ xấu thử tự động hàng nghìn mật khẩu (brute-force).
- **Chạy thế nào:** Lớp `_LoginRateLimiter` (`app/routers/admin.py`) giữ một bộ đếm theo địa chỉ IP (`client_key`) trong RAM với `MAX_LOGIN_FAILS = 5` và `LOCK_WINDOW_SECONDS = 300.0` (5 phút):
  - Trước khi kiểm tra mật khẩu, `require_admin` gọi `_LOGIN_LIMITER.check_blocked(client_key)`. Nếu trong 300 giây gần nhất đã có `>= 5` lần sai, máy chủ trả ngay mã `429` (*"Bạn đã nhập sai mật khẩu quá 5 lần. Vui lòng thử lại sau 5 phút."*).
  - Nếu sai mật khẩu, gọi `record_failure`; nếu đúng, gọi `reset` để xóa lịch sử lỗi của IP đó.

### 4. Lưu file "atomic" + sao lưu `.bak`
- **Nó là gì:** **Ghi atomic** (nguyên tử — một là xong trọn vẹn, hai là còn nguyên bản cũ) giống như việc **chép bài ra tờ nháp, kiểm tra không sai chính tả rồi mới đánh tráo lên tờ chính trong tích tắc; lỡ mất điện giữa chừng thì tờ chính vẫn còn nguyên, không bị rách dở dang**.
- **Tại sao cần:** Khi quản trị viên bấm duyệt hay sửa luật trên `/admin`, nếu ghi trực tiếp đè lên `knowledge/<nhom>/rules.json` mà giữa chừng hỏng dữ liệu hoặc mất điện, file tri thức bị cắt cụt là cả hệ thống sập.
- **Chạy thế nào:** Hàm `_atomic_update_group_rules` (`app/routers/admin.py`) dùng khóa luồng `_WRITE_LOCK` (tránh hai người ghi đè nhau cùng lúc) và đi đúng 5 bước:
  1. `_validate_group_name` kiểm tra tên nhóm khớp `^[a-z_]+$` và thư mục thật nằm trong `knowledge_dir` (chặn tấn công path traversal kiểu `../app`).
  2. Chép toàn bộ thư mục tri thức sang thư mục tạm (`tempfile.TemporaryDirectory`), áp thay đổi rồi chạy `load_and_validate(temp_kb, strict=True)`. Nếu có lỗi JSON hoặc luật lỗi, dừng ngay và trả mã `400`, file thật không hề bị đụng tới.
  3. Sao lưu file hiện tại sang `rules.json.bak` bằng `shutil.copy2`.
  4. Tạo file tạm `.rules_*.tmp` cùng thư mục (`tempfile.mkstemp`), ghi nội dung JSON hoàn chỉnh vào đó.
  5. Gọi `os.replace(tmp_file, rules_path)` để đổi tên thay thế tức thời, rồi gọi `runtime.reload_kb()`.

### 5. Chống XSS bằng `textContent` (không dùng `innerHTML`)
- **Nó là gì:** **XSS** (Cross-Site Scripting) giống như kẻ xấu **lén viết chữ `<script>alert('hack')</script>` lên tờ phiếu khám bệnh**, khiến trình duyệt tưởng đó là lệnh chạy chứ không phải chữ bình thường và tự động chạy mã độc.
- **Tại sao cần:** Giao diện hiển thị lại chính câu người dùng nhập (các cụm không hiểu ở Bước 2) và nội dung đọc từ file JSON tri thức. Nếu dùng `innerHTML`, trình duyệt sẽ biến thẻ `<script>` hoặc `<img onerror=...>` thành mã thực thi.
- **Chạy thế nào & Ví dụ thật:** Toàn bộ `frontend/app.js`, `frontend/admin.js` và `frontend/theme.js` dùng `document.createElement(...)` kết hợp `.textContent = ...` (tuyệt đối **0** lần gọi `innerHTML`, được kiểm chứng tự động mỗi lần chạy `pytest` trong `tests/test_frontend_layout.py::test_frontend_js_avoids_innerhtml`).
  - Ví dụ thật: Nếu ai nhập `<img src=x onerror=alert(1)>`, phần `unrecognizedText.textContent = unrec.join(", ")` (`frontend/app.js`) chỉ in ra đúng chuỗi ký tự `<img src=x onerror=alert(1)>` trên màn hình như văn bản thường, không kích hoạt mã độc.

### 6. Khung `"Gọi 115"` chỉ hiện khi có cờ đỏ
- **Nó là gì & tại sao cần:** Tránh hù dọa người dùng. Nếu bệnh nhẹ (như cảm lạnh, GERD) mà thẻ nào cũng treo biển đỏ `"Gọi 115 ngay"`, người dùng sẽ hoảng loạn hoặc quen mắt dẫn đến chủ quan khi gặp cấp cứu thật.
- **Chạy thế nào (trỏ đúng hàm):**
  - Trong `frontend/app.js`, hàm `renderRedFlags(redFlags)` chỉ mở khung đỏ `#redFlagSection` kèm nút đỏ `Gọi 115` (`href="tel:115"`) **khi và chỉ khi** danh sách `red_flags` trả về từ backend khác rỗng.
  - Ngược lại, danh sách dấu hiệu nguy hiểm đính kèm theo từng bệnh ở Bước 4 được hàm `buildDiseaseCard` hiển thị trong mục thu gọn màu xám trung tính `"Gọi 115 nếu xuất hiện:"` (`alert-neutral`), không màu đỏ và không có nút gọi.

### 7. Những phần bảo mật mà dự án CHƯA làm (nói trung thực khi bảo vệ)
1. **Chưa bật HTTPS/TLS sẵn trong code:** Server đang chạy HTTP nội bộ (`127.0.0.1`); nếu triển khai lên mạng thật cần đứng sau Nginx/Cloudflare có HTTPS để không lộ mật khẩu quản trị trên đường truyền.
2. **Chưa có phiên đăng nhập (JWT/Cookie) phía server cho `/admin`:** `frontend/admin.js` giữ `adminPassword` trong biến RAM trình duyệt và gửi kèm header `X-Admin-Password` ở mỗi thao tác; F5 lại trang là phải đăng nhập lại.
3. **Bộ đếm khóa đăng nhập sai lưu trong RAM 1 tiến trình:** Khởi động lại server là bộ đếm quay về 0; nếu dùng nhiều worker hoặc đi qua reverse proxy thì cần lưu ngoài (như Redis) và xử lý IP thật.
4. **Chưa phân quyền nhiều tài khoản quản trị:** Mọi thao tác quản trị dùng chung một mật khẩu môi trường duy nhất.
5. **Chưa có rate-limit chống spam cho API người dùng công khai (`/api/extract`, `/api/diagnose`):** Mới giới hạn độ dài `text <= 2000`, `selected_symptoms <= 50` và trần RAM `max_sessions = 1000`.
6. **Chưa cấu hình HTTP Security Headers (`Content-Security-Policy`, `X-Frame-Options`):** Chống XSS hiện dựa vào `textContent` và tắt wildcard `*` ở CORS (`app/main.py`).

---

## CHƯƠNG 4. Tiêu hóa, Thần kinh và Cờ đỏ đột quỵ

### 1. Phân biệt các cặp bệnh dễ nhầm bằng luật lõi / phụ / loại trừ

**Suy diễn tiến (Forward Chaining)** giống như trò **xếp domino từ triệu chứng**: có triệu chứng nào thì đẩy đổ các luật thỏa mãn điều kiện của nó, cộng điểm vào bệnh tương ứng. Nhưng trong ExpertMed, một bệnh **chỉ được lọt vào kết quả khi có ít nhất 1 luật lõi (`role: "core"`) bắn** (kiểm tra bởi biến `fired_core_diseases` trong `forward_chain`, file `app/inference_engine.py`). Luật phụ (`role: "support"`) chỉ giúp tăng thêm độ tin cậy khi bệnh đó đã có luật lõi.

#### Nhóm Tiêu hóa (`knowledge/tieu_hoa/rules.json`): Trào ngược dạ dày (GERD) vs Viêm dạ dày
- **Trào ngược dạ dày (`trao_nguoc_da_day`):**
  - Luật lõi **`R_TH_GERD_01`** (`core`, `cf = 0.7`, `priority = 6`): `ANY = ["o_nong", "vi_chua_mieng"]` (ợ nóng hoặc vị chua trong miệng).
  - Luật phụ **`R_TH_GERD_02`** (`support`, `cf = 0.45`, `priority = 5`): `ALL = ["nang_hon_khi_nam"]` (nặng hơn sau ăn, khi nằm hoặc cúi người).
- **Viêm dạ dày (`viem_da_day`):**
  - Luật lõi **`R_TH_VDD_01`** (`core`, `cf = 0.65`, `priority = 6`): `ALL = ["dau_bung"]`, `ANY = ["kho_tieu", "nhanh_no"]` (bắt buộc đau bụng kèm khó tiêu hoặc nhanh no).
  - Luật phụ **`R_TH_VDD_02`** (`support`, `cf = 0.4`): `ANY = ["day_chuong_bung", "chan_an"]`.
  - Luật phụ **`R_TH_VDD_03`** (`support`, `cf = 0.35`): `ANY = ["buon_non", "non_mua"]`.
- **Cách phân biệt:** Người chỉ có `"nặng hơn khi nằm"` hoặc `"buồn nôn"` (triệu chứng phụ/chung) sẽ **không** kích hoạt bệnh vì thiếu luật lõi. Người bị `"tiêu chảy, nôn, sốt, bắt đầu đột ngột"` không có `"đau bụng + khó tiêu/nhanh no"` nên Viêm dạ dày không lọt vào kết quả (`TH_02`), chỉ ra Viêm dạ dày ruột cấp (`R_TH_VDDR_01`, `cf = 0.75`).

#### Nhóm Thần kinh (`knowledge/than_kinh/rules.json`): Migraine vs Đau đầu căng thẳng
- **Đau nửa đầu Migraine (`migraine`):**
  - Luật lõi **`R_TK_MIG_01`** (`core`, `cf = 0.7`, `priority = 6`): `ALL = ["dau_dau"]`, `ANY = ["dau_mot_ben_dau", "dau_kieu_mach_dap", "dau_nang_khi_van_dong"]`.
  - Luật phụ **`R_TK_MIG_02`** (`support`, `cf = 0.5`, `priority = 5`): `ANY = ["so_anh_sang", "so_tieng_on", "buon_non", "non_mua", "hoa_mat_tien_trieu"]`.
  - Luật loại trừ **`R_TK_MIG_NEG_01`** (`negative`, **`cf = -0.5`**, `priority = 7`): `ALL = ["dau_hai_ben_dau", "van_sinh_hoat_binh_thuong"]` — giảm khả năng Migraine nếu đau cả hai bên đầu mà vẫn sinh hoạt bình thường.
- **Đau đầu căng thẳng (`dau_dau_cang_thang`):**
  - Luật lõi **`R_TK_TH_01`** (`core`, `cf = 0.7`, `priority = 6`): `ALL = ["dau_dau"]`, `ANY = ["dau_hai_ben_dau", "dau_ep_siet_dau"]`.
  - Luật phụ **`R_TK_TH_02`** (`support`, `cf = 0.45`, `priority = 5`): `ANY = ["dau_cham_da_dau", "van_sinh_hoat_binh_thuong"]`.
  - Luật loại trừ **`R_TK_TH_NEG_01`** (`negative`, **`cf = -0.5`**, `priority = 7`): `ALL = ["dau_mot_ben_dau"]`, `ANY = ["buon_non", "so_anh_sang"]` — giảm khả năng Đau đầu căng thẳng nếu đau một bên kèm buồn nôn hoặc sợ ánh sáng.

### 2. Công thức tính Hệ số tin cậy (Certainty Factor - CF) và ví dụ tính từng bước

**CF** giống như **thước đo độ tự tin** của hệ thống từ `-1.0` (chắc chắn KHÔNG phải) đến `+1.0` (chắc chắn ĐÚNG). Trong hàm `evaluate_rule_premise`, `forward_chain` và `combine_cf` (`app/inference_engine.py`):
- **AND (`ALL`):** lấy giá trị nhỏ nhất, $\text{CF}_{\text{all}} = \min(\text{CF}(f_1), \text{CF}(f_2), \dots)$ (mắt xích yếu nhất quyết định cả chuỗi; mọi phần tử phải `> threshold = 0.2`).
- **OR (`ANY`):** lấy giá trị lớn nhất, $\text{CF}_{\text{any}} = \max(\text{CF}(g_1), \text{CF}(g_2), \dots)$ (chỉ cần dấu hiệu mạnh nhất đạt `> 0.2`).
- **Điều kiện tổng của luật:** $\text{CF}_{\text{điều kiện}} = \min(\text{CF}_{\text{all}}, \text{CF}_{\text{any}}, \text{CF}_{\text{not}})$.
- **Đóng góp của 1 luật:** $\text{CF}_{\text{kết luận}} = \text{CF}_{\text{luật}} \times \text{CF}_{\text{điều kiện}}$.
- **Gộp 2 bằng chứng cùng dấu dương** ($a > 0, b > 0$):
  $$\text{CF}_{\text{gộp}} = a + b \cdot (1 - a) = a + b - a \cdot b$$
  (với $a$ là CF hiện có của bệnh, $b$ là CF đóng góp thêm từ luật mới).
- **Gộp 2 bằng chứng trái dấu** ($a$ và $b$ ngược dấu nhau):
  $$\text{CF}_{\text{gộp}} = \frac{a + b}{1 - \min(|a|, |b|)}$$

#### Ví dụ tính số thật 1 (Cùng dấu dương — Viêm dạ dày `TH_04`):
- **Đầu vào:** `"đau bụng, khó tiêu, đầy chướng bụng, nhanh no, buồn nôn"` (mỗi triệu chứng có `CF = 1.0`).
- **Bước 1 — Luật `R_TH_VDD_01` (`core`, `cf = 0.65`):**
  - `ALL = [dau_bung (1.0)]` → $\min = 1.0$.
  - `ANY = [kho_tieu (1.0), nhanh_no (1.0)]` → $\max = 1.0$.
  - $\text{CF}_{\text{điều kiện}} = \min(1.0, 1.0) = 1.0$.
  - Đóng góp: $0.65 \times 1.0 = 0.65$. Kết quả tạm: `0.65`.
- **Bước 2 — Luật `R_TH_VDD_02` (`support`, `cf = 0.4`):**
  - `ANY = [day_chuong_bung (1.0), chan_an (0.0)]` → $\max = 1.0$.
  - Đóng góp: $0.4 \times 1.0 = 0.4$.
  - Gộp cùng dương ($a = 0.65, b = 0.4$): $0.65 + 0.4 - 0.65 \times 0.4 = 1.05 - 0.26 = 0.79$.
- **Bước 3 — Luật `R_TH_VDD_03` (`support`, `cf = 0.35`):**
  - `ANY = [buon_non (1.0), non_mua (0.0)]` → $\max = 1.0$.
  - Đóng góp: $0.35 \times 1.0 = 0.35$.
  - Gộp cùng dương ($a = 0.79, b = 0.35$): $0.79 + 0.35 - 0.79 \times 0.35 = 1.14 - 0.2765 = \mathbf{0.8635}$ (làm tròn **`86%`** — khớp 100% kết quả chạy thật).

#### Ví dụ tính số thật 2 (Có luật CF âm — Đối chiếu Migraine vs Đau đầu căng thẳng):
- **Đầu vào:** `"đau một bên đầu kiểu mạch đập, đau hai bên đầu, vẫn sinh hoạt bình thường"` (mỗi triệu chứng đều có `CF = 1.0`, `dau_mot_ben_dau` và `dau_hai_ben_dau` đều `implies` ra `dau_dau = 1.0`).
- **Cho bệnh `migraine`:**
  1. Luật `R_TK_MIG_NEG_01` (`priority = 7`, `cf = -0.5`) bắn trước vì `priority = 7 > 6`: `ALL = [dau_hai_ben_dau (1.0), van_sinh_hoat_binh_thuong (1.0)]` → $\min = 1.0$ → đóng góp $1.0 \times (-0.5) = -0.5$.
  2. Luật `R_TK_MIG_01` (`priority = 6`, `cf = 0.7`) bắn sau: $\text{CF}_{\text{điều kiện}} = 1.0$ → đóng góp $1.0 \times 0.7 = +0.7$.
  3. Gộp trái dấu ($a = -0.5, b = 0.7$):
     $$\frac{-0.5 + 0.7}{1 - \min(|-0.5|, |0.7|)} = \frac{0.2}{1 - 0.5} = \frac{0.2}{0.5} = \mathbf{0.40}\;(40\%)$$
- **Cho bệnh `dau_dau_cang_thang`:**
  1. `R_TK_TH_01` (`0.7`) + `R_TK_TH_02` (`0.45`) → $0.7 + 0.45 - 0.7 \times 0.45 = 1.15 - 0.315 = \mathbf{0.835}$ (`84%`).
- **Đầu ra thật:** `dau_dau_cang_thang (0.835 / 84%)` xếp hạng 1, `migraine (0.4 / 40%)` tụt xuống hạng 2.

### 3. Cờ đỏ đột quỵ FAST (`RF_14`) và Chóng mặt nguy hiểm (`RF_08`)
- **`RF_08`** (`knowledge/red_flags.json`): `ALL = ["chong_mat_quay_cuong"]`, `ANY = ["nhin_doi_mat_thi_luc", "giam_thinh_luc", "noi_kho", "yeu_liet_chi"]` (nguồn: *Vertigo - NHS*).
- **`RF_14`** (`knowledge/red_flags.json`): `ALL = []`, `ANY = ["mat_meo", "yeu_liet_chi", "noi_kho"]` — quy tắc FAST cảnh báo đột quỵ (méo mặt, yếu tay chân, nói khó; nguồn: *Symptoms of a stroke - NHS*).
- **Khác biệt giữa pha `/api/extract` và pha `/api/diagnose`:**
  - Ở pha `extract` (`app/routers/diagnose.py` hàm `extract_symptoms`), máy gom cả triệu chứng chắc chắn lẫn gợi ý chính tả thuộc danh sách cờ đỏ (`_collect_red_flag_symptom_ids`), đưa qua `_check_red_flags` để **hiện khung đỏ ngay ở Bước 2** (kể cả chưa bấm xác nhận hay chưa hỏi thêm). Không cần chờ đủ điều kiện kết luận bệnh, vì chậm một phút có thể nguy hiểm tính mạng.
  - Ở pha `diagnose`, `_check_red_flags` chạy đầu hàm `forward_chain`, bất kể cờ đỏ ở trạng thái `draft` hay `verified` (chỉ gắn thêm nhãn `"chưa kiểm duyệt"` nếu còn `draft`).
- **Kết quả chạy thật câu `"đau đầu dữ dội kèm chóng mặt, nói khó"`:**
  - Triệu chứng hiểu được: `dau_dau_du_doi: 1.0`, `dau_dau: 1.0`, `chong_mat_quay_cuong: 1.0`, `noi_kho: 1.0`.
  - **Pha `extract` kích hoạt ngay 3 cờ đỏ:** `RF_08` (chóng mặt + nói khó), `RF_10` (đau đầu dữ dội đột ngột), `RF_14` (nghi ngờ đột quỵ vì nói khó).
  - **Pha `diagnose`:** Vẫn giữ đủ 3 cờ đỏ `['RF_08', 'RF_10', 'RF_14']`; phía dưới hiển thị `chong_mat_tien_dinh (0.7)` kèm dòng nhắc ưu tiên cấp cứu 115 trước, kết quả bệnh bên dưới chỉ tham khảo.

### 4. Vì sao luật vẫn ở trạng thái `draft` và gắn nhãn `"chưa kiểm duyệt"`?
- Toàn bộ 39 luật sản xuất và 14 cờ đỏ hiện vẫn mang `status = "draft"`, vì **người phụ trách tri thức trong nhóm chưa hoàn tất rà soát, đối chiếu từng nguồn NHS gốc và bấm duyệt trên `/admin`**.
- Để phục vụ chạy thử khi học tập, nhóm bật biến `EXPERTMED_INCLUDE_DRAFT=1` (`is_draft_enabled()` trong `app/runtime.py`), nhưng hệ thống bắt buộc phải gắn chữ **`"chưa kiểm duyệt"`** (`uses_unverified_rules = True`) ở mọi kết quả để tuyệt đối trung thực, không bao giờ nói quá rằng hệ thống đã được bác sĩ hay hội đồng y khoa kiểm duyệt.

---

## CHƯƠNG 5. 12 câu hỏi vấn đáp thầy cô có thể hỏi (kèm đáp án mẫu)

1. **Tại sao không dùng AI/ChatGPT (LLM) để hiểu câu người dùng cho đỡ cực?**
   - Vì đây là đồ án môn Hệ chuyên gia: yêu cầu suy luận minh bạch, giải thích được từng bước và truy vết được nguồn y khoa. LLM dễ "bịa" triệu chứng hoặc tự đoán bệnh khó kiểm soát rủi ro y khoa. Dùng luật JSON giúp kết quả ổn định, chạy hoàn toàn offline, và lỗi hiểu nhầm ngôn ngữ có thể sửa trực tiếp trong file JSON mà không cần huấn luyện lại.
2. **Nếu người dùng gõ sai chính tả thì hệ thống xử lý thế nào?**
   - Hệ thống dùng `SequenceMatcher` trong thư viện chuẩn `difflib` so sánh cụm `1–3` từ (mỗi từ `>= 4` ký tự, độ giống `>= 0.85`). Nhưng gợi ý chỉ có trạng thái `suggested` (`CF = 0`), chưa được đưa vào suy diễn bệnh cho tới khi người dùng tự bấm `Thêm` ở Bước 2. Riêng nếu lỗi gõ rơi vào từ khóa Cờ đỏ cấp cứu (như `"lệch miệngg"`), hệ thống vẫn cảnh báo an toàn ngay ở Bước 2.
3. **Làm sao biết hệ thống không đoán bừa khi người dùng chỉ nói 1 triệu chứng chung chung như `"tôi đau đầu"` hay `"tôi mệt"`?**
   - Nhờ luật lõi (`role: "core"`) và kiểm toán đơn-triệu-chứng: triệu chứng chung hoặc điều chỉnh chỉ nằm ở luật phụ (`support`) hoặc cần kết hợp thêm triệu chứng khác mới bắn được luật lõi. Nếu chưa có luật lõi nào bắn hoặc điểm tổng dưới ngưỡng kết luận `min_conclusion_cf = 0.35`, hệ thống trả về `"Chưa đủ cơ sở"` và khuyên đi khám chứ không đoán đại.
4. **Hệ thống có thay thế được bác sĩ hoặc kê đơn thuốc không?**
   - Tuyệt đối không. Hệ thống chỉ đưa ra gợi ý tham khảo ban đầu, khoa nên khám, hướng chăm sóc không dùng thuốc (như nghỉ ngơi, uống đủ nước) và dấu hiệu cảnh báo cần đi khám/cấp cứu 115. Toàn bộ giao diện và API đều kèm dòng cảnh báo `"chỉ tham khảo, không thay thế bác sĩ, không kê thuốc"`.
5. **Các con số CF (`0.7`, `0.65`, `-0.5`...) lấy ở đâu ra? Có phải số liệu y khoa không?**
   - Không phải số liệu dịch tễ học hay thống kê bệnh viện. Toàn bộ giá trị CF do nhóm tự ước lượng theo quy ước thực hành ghi trong `docs/cf_convention.md` (ví dụ triệu chứng chính đặc trưng đặt mức `0.6–0.75`, triệu chứng phụ `0.35–0.5`, triệu chứng chung chỉ dựa một mình bị chặn `<= 0.35`, luật đối chiếu phân biệt dùng CF âm `-0.5`).
6. **Vì sao lại có luật CF âm? Cho ví dụ cụ thể?**
   - Trong thực tế nhiều cặp bệnh có triệu chứng giống nhau (như Migraine và Đau đầu căng thẳng đều gây đau đầu). Luật CF âm (`negative`) giúp **giảm điểm** một bệnh khi có dấu hiệu đặc trưng của bệnh đối lập: ví dụ `R_TK_MIG_NEG_01` có `cf = -0.5` để kéo điểm Migraine từ `0.7` xuống còn `0.4` nếu người bệnh đau hai bên đầu và vẫn sinh hoạt bình thường.
7. **Dữ liệu triệu chứng người dùng nhập vào có bị lưu lại hay lộ ra ngoài không?**
   - Không lưu lâu dài và không ghi vào file log. Thông tin phiên hỏi đáp chỉ lưu tạm trong RAM (`SessionStore`), tự động xóa sau `1800` giây không tương tác hoặc khi vượt trần `1000` phiên, và sử dụng `session_id` ngẫu nhiên 24 byte từ thư viện `secrets`.
8. **Mật khẩu trang quản trị `/admin` được bảo vệ thế nào?**
   - Không ghi cứng trong code mà đọc từ biến môi trường `EXPERTMED_ADMIN_PASSWORD`. Khi kiểm tra dùng `secrets.compare_digest` để tránh dò thời gian, và khóa tạm 5 phút (mã `429`) nếu nhập sai liên tiếp 5 lần.
9. **Khi sửa hoặc duyệt luật trên `/admin`, làm sao tránh làm hỏng file JSON đang chạy?**
   - Hàm `_atomic_update_group_rules` sao chép toàn bộ tri thức ra thư mục tạm để chạy kiểm tra `load_and_validate(strict=True)` trước. Nếu hợp lệ mới sao lưu bản cũ ra `.json.bak`, ghi sang file `.tmp`, rồi đổi tên thay thế tức thời bằng `os.replace` dưới khóa `_WRITE_LOCK`.
10. **Thế nào là lỗ hổng XSS và nhóm đã chặn ra sao?**
    - XSS là khi kẻ xấu nhập mã HTML/JavaScript (ví dụ `<script>...</script>`) vào ô triệu chứng để trình duyệt chạy lệnh độc khi hiển thị lại. Nhóm chỉ dùng thuộc tính `textContent` và `document.createElement` trên toàn bộ `frontend/*.js`, không dùng `innerHTML`, nên mọi thẻ HTML nhập vào đều bị hiển thị thành chữ thường vô hại.
11. **Tại sao tách API thành 2 bước `/api/extract` và `/api/diagnose` thay vì 1 bước?**
    - Để người dùng kiểm tra, xác nhận lại những gì máy trích xuất (tránh hiểu sai khẩu ngữ hoặc bỏ qua phủ định) trước khi suy diễn, đồng thời vẫn kích hoạt kiểm tra Red Flag ngay từ bước `/api/extract` để đảm bảo an toàn cấp cứu.
12. **Theo bạn, điểm yếu lớn nhất hiện tại của hệ thống là gì?**
    - Có 3 hạn chế lớn nhất: (1) Toàn bộ 39 luật và 14 cờ đỏ vẫn đang ở trạng thái `draft`, chưa qua bác sĩ thật hay kiểm duyệt cuối sang `verified`; (2) Xử lý ngôn ngữ bằng luật JSON không thể hiểu hết mọi cách nói vùng miền ngoài từ điển nên vẫn phụ thuộc Bước 2 để người dùng xác nhận; (3) Mới hỗ trợ 15 bệnh phổ biến và không có chức năng xét nghiệm hay chụp chiếu nên các ca bệnh cùng triệu chứng (như Viêm phế quản và Viêm phổi) không thể phân biệt dứt điểm nếu chỉ hỏi bằng lời.

---

## CHƯƠNG 6. Bài nói 2 phút & Kịch bản demo 1 phút

### Bài nói 2 phút (~300 chữ, đọc tự nhiên)

> *"Em xin trình bày phần hệ thống xử lý câu tiếng Việt, luồng API an toàn và tri thức nhóm Tiêu hóa – Thần kinh.*
>
> *Đầu tiên, khi người dùng gõ một câu tự nhiên như người lớn tuổi hay nói, hệ thống không gọi ChatGPT hay AI mà đi qua bộ trích xuất theo luật `SymptomExtractor` đọc dữ liệu từ JSON. Để tránh hiểu nhầm kiểu thấy chữ 'đá bóng' hay 'sốt ruột' lại tưởng bị sốt, bọn em tách câu tại dấu câu và chữ 'nhưng', 'mà'; chặn thành ngữ nhiễu; xử lý ngoại lệ 'không ngủ được' là mất ngủ; chấm độ tin cậy `0.5` cho từ 'hơi', 'hình như'; và chỉ gợi ý lỗi gõ gần đúng chờ người dùng tự duyệt ở Bước 2.*
>
> *Về luồng dữ liệu, giao diện tách làm 2 pha: pha 1 gọi `/api/extract` để người dùng xác nhận lại triệu chứng và phát hiện ngay cờ đỏ cấp cứu nếu có; pha 2 gọi `/api/diagnose` tạo phiên làm việc lưu tạm trong RAM tối đa 30 phút (TTL 1800 giây), không ghi log dữ liệu người dùng, rồi hỏi thêm tối đa 10 câu qua `/api/session/{id}/answer`.*
>
> *Về bảo mật, giao diện tuyệt đối không dùng `innerHTML` mà dùng `textContent` để chống XSS. Trang quản trị đọc mật khẩu từ biến môi trường, so sánh bằng `secrets.compare_digest`, khóa 5 phút nếu sai 5 lần, và ghi file theo kiểu tạo bản nháp kiểm tra hợp lệ trước khi sao lưu `.bak` và đổi tên atomic.*
>
> *Cuối cùng ở nhóm Tiêu hóa và Thần kinh, bọn em dùng luật lõi, luật phụ và luật CF âm để phân biệt các bệnh dễ nhầm như Trào ngược dạ dày với Viêm dạ dày, hay Migraine với Đau đầu căng thẳng; đồng thời bổ sung cờ đỏ đột quỵ `RF_14` và `RF_08`. Toàn bộ luật hiện vẫn đang gắn nhãn 'chưa kiểm duyệt' (`draft`) và CF là quy ước học tập, không thay thế bác sĩ."*

### Kịch bản Demo 1 phút (2 câu thật đã chạy đạt)

1. **Demo NLP khẩu ngữ & suy diễn (40 giây):**
   - **Thao tác:** Ở Bước 1 (`http://127.0.0.1:8000`), nhập câu thật từ `tests/nlp_elderly_cases.json`:
     `Mấy hôm nay tui thấy trong người nó cứ làm sao ấy con, bỗng nhiên ớn lạnh rồi nóng ran lên, nhức mình mẩy hết cả, ho khan khan mà không có đờm. Ăn thì chán. Hồi năm ngoái tui cũng bị cảm một lần nhưng đỡ rồi.`
   - **Bấm:** Nút **Tiếp tục**.
   - **Chỉ cho thầy cô xem ở Bước 2:** Hệ thống tách đúng `Khởi phát đột ngột`, `Sốt`, `Đau nhức cơ thể`, `Ho khan`, `Chán ăn`; nhận `"không có đờm"` là **Phủ định** (`-1.0`); hiện dòng lưu ý mô tả mơ hồ; không gợi ý nhầm chữ Sốt.
   - **Bấm:** **Xác nhận và bắt đầu** → **Xem kết quả ngay**.
   - **Kết quả trên màn hình:** `Cúm mùa (84%)` đứng hạng 1, kèm nhãn vàng `"chưa kiểm duyệt"` và hộp xám `"Gọi 115 nếu xuất hiện:"` (không có nút đỏ gọi 115).
2. **Demo An toàn cấp cứu & Cờ đỏ đột quỵ (20 giây):**
   - **Thao tác:** Bấm **Tư vấn phiên mới**, nhập câu: `đau đầu dữ dội kèm chóng mặt, nói khó` → bấm **Tiếp tục**.
   - **Kết quả thầy cô thấy ngay ở Bước 2 (chưa cần qua Bước 4):** Khung đỏ nổi bật ở đầu cột chính kèm nút **`Gọi 115`**, hiển thị đủ 3 cờ đỏ: `RF_08` (chóng mặt + nói khó), `RF_10` (đau đầu cực dữ dội) và `RF_14` (nghi ngờ đột quỵ FAST).

---

## CHƯƠNG 7. Bảng tra nhanh 1 trang

| Khái niệm / Từ khóa | Nói đơn giản 1 câu | File & Hàm / ID liên quan |
|---|---|---|
| **NLP theo luật** | Dò triệu chứng bằng quy tắc viết sẵn trong JSON thay vì dùng AI. | [app/symptom_extractor.py](app/symptom_extractor.py) (`SymptomExtractor.analyze`), [knowledge/nlp.json](knowledge/nlp.json) |
| **Tách mệnh đề** | Cắt câu ở dấu phẩy, chấm, `"nhưng"`, `"mà"` để vế trước không phủ định nhầm vế sau. | `CLAUSE_SPLIT_ACCENTED_RE`, `SymptomExtractor._analyze_clause` |
| **Ngoại lệ phủ định** | Cụm `"không ngủ được"` vẫn hiểu là có mất ngủ (`+1.0`) chứ không phải phủ định. | `positive_exception_phrases` (`knowledge/nlp.json`), `_analyze_clause` |
| **Chặn thành ngữ nhiễu** | Bỏ qua cụm đời thường như `"sốt ruột"`, `"đá bóng"`, `"nước sốt"`. | `global_exclude_phrases`, `exclude_phrases` |
| **Khớp không dấu an toàn** | Chỉ bỏ dấu cả câu để khớp nếu toàn câu không có dấu tiếng Việt (tránh `"họ"` → `"ho"`). | `has_vietnamese_diacritics`, `strip_vietnamese_accents` |
| **Độ chắc chắn `0.5` & quá khứ** | `"hơi/hình như"` → `CF = 0.5`; `"năm ngoái/sợ bị"` → bỏ qua (`CF = 0`). | `_has_cue_outside_symptoms`, `uncertainty_cf` |
| **Gợi ý lỗi gõ (`difflib`)** | Đề xuất cụm `1–3` từ gần giống (`>= 0.85`), đặt `CF = 0` chờ người dùng bấm thêm ở Bước 2. | `_find_typo_suggestion` |
| **API 2 pha (`/extract`, `/diagnose`)** | Cửa gọi món giữa giao diện và bộ não: tách để người dùng xác nhận trước rồi mới suy diễn. | [app/routers/diagnose.py](app/routers/diagnose.py) (`extract_symptoms`, `diagnose`, `answer_question`) |
| **Working Memory & RAM** | Bảng nháp tạm trong bộ nhớ chạy của máy, hết giờ tự xóa chứ không lưu ổ cứng. | [app/working_memory.py](app/working_memory.py), [app/session_store.py](app/session_store.py) (`SessionStore`) |
| **TTL 1800 giây** | Thời gian sống 30 phút của một phiên hỏi đáp trước khi tự bị dọn sạch. | `SessionStore.create_session`, `get_session`, `cleanup_expired` |
| **Biến môi trường & `compare_digest`** | Đọc mật khẩu từ ngoài code và so sánh toàn chuỗi cùng thời gian để chống đoán mật khẩu. | [app/routers/admin.py](app/routers/admin.py) (`require_admin`) |
| **Rate-limit đăng nhập** | Sai mật khẩu 5 lần trong 5 phút thì khóa tạm IP đó và trả lỗi `429`. | `_LoginRateLimiter` (`app/routers/admin.py`) |
| **Ghi atomic + `.bak`** | Thử sửa & validate trên bản tạm, sao lưu `.bak`, rồi `os.replace` thay file chính trong tích tắc. | `_atomic_update_group_rules` (`app/routers/admin.py`) |
| **Chống XSS (`textContent`)** | Luôn in chữ bằng `textContent`, cấm `innerHTML` để thẻ `<script>` không chạy được. | [frontend/app.js](frontend/app.js), [frontend/admin.js](frontend/admin.js) |
| **Luật lõi / phụ / CF âm** | Bệnh phải có ít nhất 1 luật lõi (`core`), luật phụ (`support`) cộng thêm, luật âm (`negative`) trừ điểm. | [app/inference_engine.py](app/inference_engine.py) (`forward_chain`, `combine_cf`), `knowledge/*/rules.json` |
| **Cờ đỏ đột quỵ (`RF_08`, `RF_14`)** | Cảnh báo nguy hiểm kiểm tra ngay ở pha `/extract` để hiện nút `Gọi 115` kịp thời. | [knowledge/red_flags.json](knowledge/red_flags.json), `_check_red_flags` |
