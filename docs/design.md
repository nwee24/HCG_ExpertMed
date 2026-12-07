# Tài liệu thiết kế hệ chuyên gia chẩn đoán bệnh (`ExpertMed`)

> **Lưu ý y khoa:** Mọi kết quả suy diễn từ hệ thống chỉ mang tính chất **tham khảo**, **không thay thế** chẩn đoán của bác sĩ. Hệ thống **không kê liều thuốc**, chỉ cung cấp hướng chăm sóc ban đầu, chuyên khoa nên khám và cảnh báo dấu hiệu cần cấp cứu.

---

## 1. Mục tiêu, phạm vi và lộ trình mở rộng

Hệ thống là **Hệ chuyên gia dựa trên tri thức** hỗ trợ gợi ý chẩn đoán tham khảo theo lộ trình mở rộng nhiều đợt trên **14 nhóm bệnh**:
- `ho_hap` (Hô hấp), `tieu_hoa` (Tiêu hóa), `than_kinh` (Thần kinh), `da` (Da), `tim_mach` (Tim mạch), `co_xuong_khop` (Cơ xương khớp), `tiet_nieu` (Tiết niệu), `noi_tiet` (Nội tiết), `tai_mui_hong` (Tai mũi họng), `mat` (Mắt), `truyen_nhiem` (Truyền nhiễm), `tam_than` (Tâm thần), `san_phu_khoa` (Sản phụ khoa), `nhi` (Nhi).

**Lộ trình dữ liệu:**
- **Đợt 1:** **15 bệnh lõi** thuộc 4 nhóm (`ho_hap`, `tieu_hoa`, `than_kinh`, `da`) được kiểm duyệt kỹ nguồn y khoa và bộ test.
- **Đợt 2 (danh sách chờ):** Dự kiến mở rộng thêm theo các nhóm còn lại (chưa cam kết hoàn thành trong hạn nộp đồ án).
- **Nguyên tắc chất lượng:** Không đánh đổi độ tin cậy lấy số lượng. Mọi luật/bệnh bắt buộc có `source` (`title` + `url`); không có nguồn thì không viết. Luật mới mặc định là `draft`; chỉ người quản trị đổi sang `verified`.

**Nguyên tắc mở rộng theo dữ liệu:**
- **Nhóm bệnh và khoa khám là dữ liệu**, không viết cứng trong code Python.
- Thêm nhóm bệnh mới chỉ cần tạo thư mục `knowledge/<nhom>/` chứa `diseases.json` và `rules.json` (triệu chứng dùng chung `knowledge/symptoms.json`, không trùng `id`).

**Ràng buộc phương pháp:** Chỉ sử dụng **Luật sản xuất (Production Rules)**, **Khung tri thức (Disease Frame)**, **Suy diễn tiến / Suy diễn lùi (Forward / Backward Chaining)** và **Hệ số tin cậy (Certainty Factor - CF ∈ [-1, 1])**. Không dùng LLM, không dùng học máy, không dùng đồ thị ngữ nghĩa hay vector tương đồng.

Thiết kế khắc phục toàn bộ 5 lỗi ở module cũ ([`docs/phan_tich_module_cu.md`](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/docs/phan_tich_module_cu.md)): xử lý phủ định, khớp ranh giới từ/cụm từ, hỗ trợ tiếng Việt không dấu, đánh giá chặt điều kiện `all`/`any`/`not`, và tách tri thức ra file JSON.

---

## 2. Kiến trúc hệ thống

### 2.1. Sơ đồ kiến trúc

```mermaid
flowchart TD
    UI["Giao diện người dùng (HTML/CSS/JS thuần)"]
    AdminUI["Trang quản trị luật (HTML/CSS/JS thuần - có mật khẩu)"]
    API["FastAPI Backend"]
    SessionStore["Kho Session RAM (session_id + TTL)"]
    Extractor["Bộ trích xuất triệu chứng (SymptomExtractor)"]
    WM["Bộ nhớ làm việc (WorkingMemory)"]
    KB["Cơ sở tri thức: config, symptoms, red_flags, base_frames + knowledge/&lt;nhom&gt;/"]
    Engine["Động cơ suy diễn (Tiến / Lùi + CF + Frame)"]
    Explainer["Bộ giải thích (ExplanationEngine)"]

    UI -->|"Mô tả triệu chứng / Trả lời câu hỏi"| API
    AdminUI -->|"Đăng nhập env password / CRUD / Verify / Test"| API
    API <--> SessionStore
    API --> Extractor
    Extractor -->|"Fact ban đầu (symptom_id, CF)"| WM
    KB -->|"Nạp động tất cả nhóm & ngưỡng cấu hình"| Engine
    WM <-->|"Đọc / Ghi fact trung gian & giả thuyết"| Engine
    Engine -->|"Vết suy diễn & kế thừa Frame"| Explainer
    Engine -->|"Kết quả + Câu hỏi suy diễn lùi"| API
    Explainer -->|"Lý giải từng bước"| API
    API -->|"JSON + Cảnh báo y khoa (+ nhãn chưa kiểm duyệt nếu dùng draft)"| UI
```

### 2.2. Vai trò từng thành phần

1. **Giao diện người dùng (`frontend/index.html`, `app.js`, `style.css`)**:
   - Nhập mô tả triệu chứng tự nhiên (có dấu hoặc không dấu) hoặc chọn nhanh triệu chứng từ danh mục chung.
   - Hiển thị hộp hỏi đáp suy diễn lùi (*Có / Không / Không rõ*), mỗi câu chỉ hỏi đúng **1 triệu chứng**.
   - Hiển thị kết quả: cảnh báo `red_flag` (nếu có — kèm nhãn **`"chưa kiểm duyệt"`** nếu `red_flag` đó đang ở trạng thái `draft`), danh sách bệnh nghi ngờ kèm `CF (%)`, khoa khám, hướng chăm sóc (`care_advice`), hiển thị **riêng 2 mức dấu hiệu cảnh báo**: **`danger_signs_urgent`** *(đi khám sớm — tương ứng Urgent advice / See a GP)* và **`danger_signs_emergency`** *(gọi cấp cứu 115 ngay — tương ứng Call 999 / A&E)*, phần giải thích, thông báo *"Không đủ cơ sở"* nếu triệu chứng ngoài phạm vi hoặc CF quá thấp, nhãn **`"chưa kiểm duyệt"`** nếu có bật chế độ dùng luật `draft`, và cảnh báo *"chỉ tham khảo, không thay thế bác sĩ"*.
2. **Bộ trích xuất triệu chứng (`SymptomExtractor`)**:
   - Nạp toàn bộ từ khóa từ `knowledge/symptoms.json`.
   - Chuẩn hóa văn bản: chữ thường, chuẩn hóa khoảng trắng/dấu câu, tạo song song bản **có dấu** và **không dấu**.
   - **Tách mệnh đề theo ranh giới câu:** tách thành từng mệnh đề độc lập tại dấu phẩy (`,`), dấu chấm (`.`), chấm phẩy (`;`), chấm than/hỏi và các liên từ chuyển ý (`nhưng`, `mà`, `tuy nhiên`, `song`, `còn`) thay vì dùng cửa sổ cố định 3–4 từ.
   - **Ngoại lệ trước khi xét phủ định:** khớp cụm dài và danh sách ngoại lệ trước; đặc biệt các cụm `"không ngủ được"`, `"không thể ngủ"`, `"khó ngủ"` (và bản không dấu) ánh xạ thẳng sang `mat_ngu` (`CF = +1.0`), **không** coi là phủ định của `"ngủ"`.
   - **Liên kết kéo theo (`implies`):** khi triệu chứng có `implies` (ví dụ `ho_khan -> ho`, `co_dom -> ho`, `sot_cao_dot_ngot -> sot`) đạt `CF > 0`, các triệu chứng kéo theo được đặt CF tương ứng nếu CF hiện tại đang thấp hơn; khi phủ định (`"không"`), **không** suy ra phủ định cho triệu chứng rộng hơn. Triệu chứng đã được `implies` không bị hỏi lại ở suy diễn lùi.
   - **Khớp ranh giới từ/cụm từ & phủ định trong phạm vi mệnh đề:** ưu tiên cụm dài trước, không khớp chuỗi con thô. Nếu trong cùng mệnh đề ngay trước cụm triệu chứng có từ phủ định (`không`, `không bị`, `không có`, `chưa`, `chả`, `chẳng`, `hết`, `hết bị` và bản không dấu; **không** dùng từ `"đỡ"` làm từ phủ định) thì gán `CF = -1.0`, ngược lại gán `+1.0`. Ví dụ: `"tôi không sốt nhưng ho"` → tách thành `["tôi không sốt", "ho"]` → `sot = -1.0`, `ho = +1.0`.
3. **Bộ nhớ làm việc (`WorkingMemory`) & Kho Session RAM**:
   - `WorkingMemory` lưu: `facts` (`fact_id -> cf, source_type, trace`), `asked_symptoms`, `fired_rules` (chống lặp mỗi lần chạy).
   - Trước mỗi lần chạy lại suy diễn tiến, hệ thống xóa toàn bộ fact suy ra (`intermediate`, `disease`), xóa `fired_rules` và `trace`, chỉ giữ lại fact do người dùng cung cấp (`source_type == "user"`) để tính lại từ đầu, chống cộng điểm hai lần.
   - Mỗi phiên suy diễn lùi được lưu trong RAM theo `session_id` với thời gian hết hạn `session_ttl_seconds` (tự động dọn các session quá hạn).
4. **Cơ sở tri thức (`knowledge/`)**:
   - Nạp tự động từ `knowledge/config.json`, `knowledge/symptoms.json`, `knowledge/red_flags.json`, `knowledge/base_frames.json` và quét mọi thư mục con `knowledge/<nhom>/` (`diseases.json`, `rules.json`).
   - Mặc định chỉ suy diễn chẩn đoán trên luật `verified`. Chế độ thử nghiệm có thể bật thêm `draft` nhưng phải gắn nhãn `"chưa kiểm duyệt"` lên kết quả. Riêng `red_flags.json` luôn được kiểm tra bất kể trạng thái.
5. **Động cơ suy diễn (`InferenceEngine`)**:
   - **Kiểm tra Red Flag toàn cục:** Luôn kiểm tra `red_flags.json` cho mọi nhóm ngay khi có dữ liệu triệu chứng (không phụ thuộc `include_draft`). Nếu một `red_flag` kích hoạt có `status != "verified"`, vẫn hiển thị cảnh báo khẩn cấp nhưng gắn rõ nhãn **`"chưa kiểm duyệt"`**.
   - **Suy diễn tiến:** Xóa các fact suy ra cũ, sau đó bắn các luật hợp lệ **theo thứ tự tầng phụ thuộc (DAG)**, mỗi luật bắn **tối đa 1 lần** trong một lượt chạy khi `cf_premise > premise_cf_threshold` (`0.2`), giải quyết xung đột và kết hợp CF.
   - **Suy diễn lùi:** Chỉ xét các **bệnh ứng viên liên quan đến triệu chứng đã có**; ưu tiên hỏi triệu chứng giúp phân biệt 2 bệnh đứng đầu; dừng khi đạt điều kiện dừng (xem mục 4.4); hỏi tối đa `max_questions` (`10`) câu từ `symptom.question`.
   - **Xử lý ngoài phạm vi / CF thấp:** Nếu không nhận diện được triệu chứng hoặc không có bệnh nào đạt `min_conclusion_cf`, trả về thông báo *không đủ cơ sở để gợi ý bệnh cụ thể* và khuyên đi khám.
6. **Bộ giải thích (`ExplanationEngine`)**:
   - Diễn giải vết suy diễn: triệu chứng xác nhận/phủ nhận, luật nào đã bắn, CF thay đổi ra sao, vì sao hỏi câu suy diễn lùi, và thông tin nào được gộp/kế thừa từ Frame nhóm.
7. **Trang quản trị luật (`frontend/admin.html`, `admin.js`)**:
   - Yêu cầu **mật khẩu cấu hình qua biến môi trường** (`EXPERTMED_ADMIN_PASSWORD`, không hardcode).
   - Lọc theo nhóm (`<nhom>`), trạng thái (`draft` / `verified`).
   - Thêm/sửa/xóa luật trong `knowledge/<nhom>/rules.json`: luôn chạy **validate toàn bộ tri thức** trước; nếu hợp lệ mới tạo bản sao lưu `rules.json.bak` rồi ghi file; **nếu lỗi thì từ chối ghi**.
   - Chỉ quản trị viên mới đổi được trạng thái `draft` ↔ `verified`. Cho phép chạy sandbox với tùy chọn `include_draft = true`.

---

## 3. Schema JSON cho cơ sở tri thức

### 3.1. `knowledge/config.json` (Cấu hình ngưỡng suy diễn)

```json
{
  "version": "1.0",
  "premise_cf_threshold": 0.2,
  "stop_cf_threshold": 0.8,
  "stop_margin_threshold": 0.2,
  "min_conclusion_cf": 0.35,
  "max_questions": 10,
  "session_ttl_seconds": 1800
}
```

> **Ghi chú về `min_conclusion_cf = 0.35`:** Đây là **ngưỡng tự chọn (heuristic)**, không phải hằng số y khoa cố định. Lý do chọn `0.35`: theo công thức `CF_đóng_góp = CF_tiền_đề * CF_luật`, nếu một luật có độ tin cậy trung bình `0.70` được kích hoạt với tiền đề mức trung bình `0.50` thì `0.50 * 0.70 = 0.35`. Ngưỡng này giúp loại các trùng hợp yếu (`0.21–0.34`), buộc hệ thống báo *"không đủ cơ sở"* và khuyên đi khám thay vì đoán gượng ép; đồng thời vẫn giữ khả năng gợi ý thận trọng khi hết 10 câu hỏi mà chưa bệnh nào chạm ngưỡng dừng `0.80`. Giá trị này có thể tinh chỉnh trong `knowledge/config.json` khi kiểm thử thực tế.

### 3.2. `knowledge/symptoms.json` (Danh mục triệu chứng dùng chung)

Mọi nhóm dùng chung danh mục này, không trùng `id`.

```json
{
  "version": "1.0",
  "symptoms": [
    {
      "id": "sot",
      "name": "Sốt",
      "synonyms": ["sốt", "người nóng", "thân nhiệt cao", "cảm thấy nóng sốt", "sốt nhẹ"],
      "question": "Bạn có đang bị sốt (thân nhiệt từ 37.5°C trở lên) hoặc cảm thấy người nóng bất thường không?",
      "implies": []
    },
    {
      "id": "sot_cao_dot_ngot",
      "name": "Sốt cao đột ngột",
      "synonyms": ["sốt cao đột ngột", "đột ngột sốt cao"],
      "question": "Bạn có bị sốt cao xuất hiện đột ngột không?",
      "implies": ["sot"]
    }
  ]
}
```

### 3.3. `knowledge/base_frames.json` và `knowledge/<nhom>/diseases.json` (Disease Frame)

- `knowledge/base_frames.json` chứa khối `defaults` và Frame gốc `benh_tong_quat`.
- Mỗi `knowledge/<nhom>/diseases.json` chứa **1 Frame nhóm** (vd `nhom_ho_hap`, `is_a: "benh_tong_quat"`) và **danh sách Frame bệnh** trong nhóm đó (`is_a: "nhom_ho_hap"`).

```json
{
  "version": "1.0",
  "group_id": "ho_hap",
  "group_name": "Hô hấp",
  "frames": [
    {
      "id": "nhom_ho_hap",
      "is_frame_class": true,
      "name": "Nhóm bệnh hô hấp",
      "group": "ho_hap",
      "is_a": "benh_tong_quat",
      "typical_symptoms": ["ho", "kho_tho", "sot"],
      "risk_level": "trung_binh",
      "department": "Khoa Hô hấp",
      "care_advice": [
        "Uống nhiều nước ấm, giữ ấm vùng cổ ngực",
        "Đeo khẩu trang, tránh khói bụi và môi trường lạnh"
      ],
      "danger_signs_urgent": [
        "Sốt cao kéo dài hoặc khó thở tăng dần",
        "Đau ngực khi hít thở hoặc ho"
      ],
      "danger_signs_emergency": [
        "Vật lộn để thở, thở dốc hoặc không nói thành câu",
        "Ho ra máu hoặc môi, da tím tái / nhợt nhạt"
      ],
      "source": {
        "title": "NHS - Respiratory conditions",
        "url": "https://www.nhs.uk/conditions/bronchitis/"
      }
    },
    {
      "id": "viem_phe_quan_cap",
      "is_frame_class": false,
      "name": "Viêm phế quản cấp",
      "group": "ho_hap",
      "is_a": "nhom_ho_hap",
      "typical_symptoms": ["ho", "co_dom", "met_moi"],
      "risk_level": null,
      "department": null,
      "care_advice": [
        "Uống đủ nước ấm để làm loãng đờm",
        "Nghỉ ngơi nhiều, tránh khói thuốc lá"
      ],
      "danger_signs_urgent": [
        "Ho kéo dài hơn 3 tuần không giảm",
        "Ho đờm lẫn máu hoặc quá mệt không sinh hoạt bình thường"
      ],
      "danger_signs_emergency": [
        "Khó thở dữ dội, nghẹt thở, không nói được",
        "Không đánh thức được trẻ nhỏ hoặc trẻ mềm nhũn"
      ],
      "source": {
        "title": "Bronchitis - NHS",
        "url": "https://www.nhs.uk/conditions/bronchitis/"
      }
    }
  ]
}
```

**Quy tắc mặc định & kế thừa Frame (cập nhật):**
1. Các slot đơn (`group`, `department`, `risk_level`, `source`): nếu ở frame con là `null` (hoặc thiếu), lấy giá trị từ frame cha theo chuỗi `is_a`, cuối cùng fallback về `defaults` trong `base_frames.json`.
2. Ba slot **`danger_signs_urgent`** *(khám sớm — Urgent advice / See a GP)*, **`danger_signs_emergency`** *(gọi 115 — Call 999)* và **`care_advice`**: **gộp cả danh sách của Frame cha lẫn Frame con**, loại bỏ các mục trùng lặp (giữ thứ tự từ Frame gốc → Frame nhóm → Frame bệnh con). Giao diện hiển thị riêng 2 mức cảnh báo `urgent` và `emergency`.
3. Slot `typical_symptoms`: lấy ở frame bệnh; dùng để xác định các bệnh ứng viên liên quan trong suy diễn lùi.

### 3.4. `knowledge/<nhom>/rules.json` (Luật sản xuất)

> **Quy ước `role` và sử dụng `not` / luật `CF` âm:**
> - Mỗi luật chẩn đoán bệnh (`then.type == "disease"`) **bắt buộc** khai báo `"role": "core" | "support" | "negative"` (luật `intermediate` không cần `role`). Một bệnh chỉ được đưa vào kết quả khi có **ít nhất 1 luật `core`** đã bắn dương; luật `support` chỉ cộng thêm CF khi bệnh đã có luật `core` bắn; luật `negative` luôn áp dụng khi bắn.
> - **Loại trừ / giảm niềm tin bệnh bằng luật có `cf` âm** (`cf ∈ [-1, 0)`), gán `"role": "negative"`, ví dụ có triệu chứng nặng đối nghịch (`tho_nhanh_nang`) thì gán `cf = -0.6` vào bệnh nhẹ tương ứng; khi đó `COMBINE_CF` sẽ áp dụng công thức kết hợp hai giá trị trái dấu.
> - **Không dùng `"not"` trong các luật thông thường.** Trường `"not"` vẫn được giữ trong schema cho các trường hợp thật sự cần thiết, nhưng phải hiểu chặt rằng: **luật có `"not"` chỉ bắn khi người dùng đã trả lời rõ `"Không"`** (`CF < -0.2`, tức `-CF > 0.2`), tuyệt đối không bắn khi triệu chứng chưa hỏi (`CF = 0.0`) hay trả lời `"Không rõ"` (`CF = 0.0`).

```json
{
  "version": "1.0",
  "group": "ho_hap",
  "rules": [
    {
      "id": "R_HH_INT_001",
      "name": "Hội chứng nhiễm trùng hô hấp (tầng trung gian)",
      "if": {
        "all": ["ho", "sot"],
        "any": [],
        "not": []
      },
      "then": {
        "type": "intermediate",
        "fact_id": "hoi_chung_nhiem_trung_ho_hap"
      },
      "cf": 0.65,
      "priority": 5,
      "source": {
        "title": "Bronchitis - NHS",
        "url": "https://www.nhs.uk/conditions/bronchitis/"
      },
      "status": "draft"
    },
    {
      "id": "R_HH_001",
      "name": "Gợi ý ban đầu Viêm phế quản cấp từ hội chứng hô hấp",
      "if": {
        "all": ["hoi_chung_nhiem_trung_ho_hap"],
        "any": [],
        "not": []
      },
      "then": {
        "type": "disease",
        "fact_id": "viem_phe_quan_cap"
      },
      "cf": 0.70,
      "priority": 6,
      "source": {
        "title": "Bronchitis - NHS",
        "url": "https://www.nhs.uk/conditions/bronchitis/"
      },
      "status": "draft"
    },
    {
      "id": "R_HH_NEG_001",
      "name": "Loại trừ giảm CF Viêm phế quản cấp khi có thở nhanh nặng",
      "if": {
        "all": ["tho_nhanh_nang"],
        "any": [],
        "not": []
      },
      "then": {
        "type": "disease",
        "fact_id": "viem_phe_quan_cap"
      },
      "cf": -0.60,
      "priority": 8,
      "source": {
        "title": "Pneumonia - NHS",
        "url": "https://www.nhs.uk/conditions/pneumonia/"
      },
      "status": "draft"
    }
  ]
}
```

### 3.5. `knowledge/red_flags.json` (Dấu hiệu cấp cứu cho mọi nhóm)

```json
{
  "version": "1.0",
  "red_flags": [
    {
      "id": "RF_001",
      "name": "Cảnh báo suy hô hấp hoặc tim mạch cấp",
      "if": {
        "all": ["kho_tho"],
        "any": ["dau_nguc", "tim_tai", "ngat"],
        "not": []
      },
      "message": "CẢNH BÁO KHẨN CẤP: Có dấu hiệu nguy hiểm đe dọa tính mạng. Hãy gọi cấp cứu 115 hoặc đến cơ sở y tế gần nhất ngay.",
      "department": "Khoa Cấp cứu",
      "source": {
        "title": "Heart attack - NHS",
        "url": "https://www.nhs.uk/conditions/heart-attack/"
      },
      "status": "draft"
    }
  ]
}
```

> **Quy tắc kiểm tra hợp lệ (`validate`) cho `rules.json` và `red_flags.json`:**
> - Mọi luật và `red_flag` mới/mẫu đều phải mang `"status": "draft"`; chỉ quản trị viên mới được đổi sang `"verified"`.
> - Bắt buộc có `source.title` và `source.url` hợp lệ.
> - **Cấm luật chỉ có `not` (error):** Trình kiểm tra tri thức (`validate`) **phải báo lỗi** nếu cả `if.all` và `if.any` đều rỗng (`len(all) == 0 && len(any) == 0`), vì triệu chứng chưa hỏi không được tính là bằng chứng kích hoạt bệnh.
> - **Cảnh báo dùng `not` (warning):** Trình `validate` **phát cảnh báo (`warning`)** nếu một luật chẩn đoán có sử dụng `if.not` khác rỗng, nhắc người biên soạn ưu tiên tách thành **luật có `cf < 0`** (trừ trường hợp thật sự cần `not` và chấp nhận luật chỉ bắn khi người dùng trả lời rõ `"Không"`).
> - **Cấm vòng lặp phụ thuộc:** Đồ thị phụ thuộc từ điều kiện `if` đến `then.fact_id` phải là đồ thị có hướng không chu trình (DAG).
> - Riêng `red_flags` luôn được kiểm tra ở mọi phiên; nếu `red_flag` đang là `draft` mà kích hoạt thì vẫn hiển thị cảnh báo nhưng gắn nhãn `"chưa kiểm duyệt"`.

---

## 4. Thuật toán bằng giả mã

### 4.1. Đánh giá điều kiện luật (`CF > 0.2`) và kết hợp CF (`[-1, 1]`)

```text
HÀM EVALUATE_RULE_PREMISE(rule, WM, threshold = config.premise_cf_threshold):
    // Mặc định threshold = 0.2; điều kiện kích hoạt chặt: phải LỚN HƠN threshold (> 0.2)
    // Validator đã cấm rule có cả all và any cùng rỗng; kiểm tra phòng thủ ở runtime:
    Nếu rule.if.all rỗng VÀ rule.if.any rỗng:
        Trả về (KHÔNG_THỎA, 0.0)

    các_cf_nhánh = []

    // 1. Mệnh đề ALL (AND -> lấy min)
    Nếu rule.if.all không rỗng:
        cf_all = +∞
        Với mỗi f trong rule.if.all:
            cf_f = WM.get_cf(f, mặc_định = 0.0)
            Nếu cf_f <= threshold:
                Trả về (KHÔNG_THỎA, 0.0)
            cf_all = min(cf_all, cf_f)
        thêm cf_all vào các_cf_nhánh

    // 2. Mệnh đề ANY (OR -> lấy max)
    Nếu rule.if.any không rỗng:
        cf_any = -∞
        Với mỗi f trong rule.if.any:
            cf_f = WM.get_cf(f, mặc_định = 0.0)
            Nếu cf_f > cf_any:
                cf_any = cf_f
        Nếu cf_any <= threshold:
            Trả về (KHÔNG_THỎA, 0.0)
        thêm cf_any vào các_cf_nhánh

    // 3. Mệnh đề NOT (chỉ dùng cho trường hợp thật cần; ưu tiên loại trừ bằng luật có cf < 0)
    // Theo bài giảng: cf_not = -CF(f), chỉ thỏa khi người dùng trả lời rõ "Không" (cf_not > threshold).
    // Triệu chứng chưa hỏi hoặc trả lời "Không rõ" có CF = 0.0 => cf_not = 0.0 <= 0.2 => KHÔNG thỏa.
    Nếu rule.if.not không rỗng:
        cf_not = +∞
        Với mỗi f trong rule.if.not:
            cf_f = WM.get_cf(f, mặc_định = 0.0)
            cf_not_item = -cf_f
            Nếu cf_not_item <= threshold:
                Trả về (KHÔNG_THỎA, 0.0)
            cf_not = min(cf_not, cf_not_item)
        thêm cf_not vào các_cf_nhánh

    cf_premise = min(các_cf_nhánh)
    Nếu cf_premise <= threshold:
        Trả về (KHÔNG_THỎA, 0.0)
    Trả về (THỎA, cf_premise)
```

```text
HÀM COMBINE_CF(cf1, cf2):
    Nếu cf1 == 0.0: Trả về cf2
    Nếu cf2 == 0.0: Trả về cf1
    Nếu cf1 > 0.0 VÀ cf2 > 0.0:
        Trả về cf1 + cf2 * (1.0 - cf1)
    Nếu cf1 < 0.0 VÀ cf2 < 0.0:
        Trả về cf1 + cf2 * (1.0 + cf1)
    mẫu = 1.0 - min(abs(cf1), abs(cf2))
    Nếu mẫu == 0.0:
        Trả về 0.0
    Trả về (cf1 + cf2) / mẫu
```

### 4.2. Giải quyết xung đột (Conflict Resolution)

```text
HÀM RESOLVE_CONFLICT(conflict_set, WM):
    // Mỗi luật chỉ được bắn tối đa 1 lần trong một lượt chạy suy diễn tiến
    ứng_viên = [item trong conflict_set nếu item.rule.id chưa có trong WM.fired_rules]
    // specificity = len(all) + len(not) + (1 nếu any khác rỗng)
    Sắp xếp ứng_viên giảm dần theo:
        1. item.rule.priority
        2. specificity(item.rule)
        3. abs(item.rule.cf)
        4. item.rule.id tăng dần (tất định)
    Trả về ứng_viên[0] nếu khác rỗng, ngược lại NULL
```

### 4.3. Suy diễn tiến (Forward Chaining — chống cộng điểm hai lần theo DAG)

```text
HÀM COMPUTE_DEPENDENCY_LEVELS(rules):
    // Tiền đề là đồ thị phụ thuộc giữa các luật không có chu trình (đã kiểm tra ở validate)
    // Quy ước: mọi symptom có level = 0
    level_fact = {}   // mặc định 0 cho symptom hoặc fact không có luật sinh
    Lặp tới khi hội tụ:
        đổi = False
        Với mỗi rule trong rules:
            tiền_đề = rule.if.all + rule.if.any + rule.if.not
            lv_rule = 1 + max([level_fact.get(f, 0) cho f trong tiền_đề], mặc_định = 0)
            đích = rule.then.fact_id
            Nếu lv_rule > level_fact.get(đích, 0):
                level_fact[đích] = lv_rule
                đổi = True
        Nếu không đổi:
            Thoát vòng lặp

    // Sau khi đã hội tụ, tính level cho từng luật và gom nhóm đúng một lần
    rules_by_level = {}
    max_level = 0
    Với mỗi rule trong rules:
        tiền_đề = rule.if.all + rule.if.any + rule.if.not
        lv_rule = 1 + max([level_fact.get(f, 0) cho f trong tiền_đề], mặc_định = 0)
        thêm rule vào rules_by_level[lv_rule]
        Nếu lv_rule > max_level:
            max_level = lv_rule
    Trả về (rules_by_level, max_level)

HÀM FORWARD_CHAIN(WM, all_rules, red_flags, include_draft = False):
    // 0. Chống cộng điểm hai lần: xóa toàn bộ fact suy ra & vết cũ, chỉ giữ fact người dùng cung cấp
    WM.reset_inferred()   // giữ source_type == "user", xóa intermediate/disease, xóa fired_rules & trace

    // 1. Kiểm tra Red Flag cho mọi nhóm (LUÔN kiểm tra cả draft và verified)
    cảnh_báo_đỏ = []
    Với mỗi rf trong red_flags:
        (ok, _) = EVALUATE_RULE_PREMISE(rf, WM)
        Nếu ok:
            chưa_kiểm_duyệt = (rf.status != "verified")
            thêm {
                "red_flag": rf,
                "unverified": chưa_kiểm_duyệt,
                "label": "chưa kiểm duyệt" nếu chưa_kiểm_duyệt ngược lại NULL
            } vào cảnh_báo_đỏ

    // 2. Lọc luật chẩn đoán theo trạng thái và phân tầng phụ thuộc (DAG)
    luật_hoạt_động = [r trong all_rules nếu r.status == "verified" HOẶC include_draft]
    (rules_by_level, max_level) = COMPUTE_DEPENDENCY_LEVELS(luật_hoạt_động)

    // 3. Bắn từng tầng phụ thuộc từ thấp lên cao; mỗi luật chỉ bắn tối đa 1 lần
    đã_dùng_draft = False
    Với lv từ 1 đến max_level:
        Lặp vô hạn:
            conflict_set = []
            Với mỗi rule trong rules_by_level[lv]:
                Nếu rule.id đã có trong WM.fired_rules: Tiếp tục
                (ok, cf_premise) = EVALUATE_RULE_PREMISE(rule, WM)
                Nếu ok:
                    thêm (rule, cf_premise) vào conflict_set

            chọn = RESOLVE_CONFLICT(conflict_set, WM)
            Nếu chọn == NULL: Thoát vòng lặp tầng lv

            (rule, cf_premise) = chọn
            WM.fired_rules.add(rule.id)
            Nếu rule.status == "draft":
                đã_dùng_draft = True

            cf_đóng_góp = cf_premise * rule.cf
            fact_đích = rule.then.fact_id
            Nếu rule.then.type == "disease" VÀ rule.role == "core" VÀ cf_đóng_góp > 0:
                đánh_dấu fact_đích vào tập_bệnh_có_core
            cf_cũ = WM.get_cf(fact_đích, mặc_định = 0.0)
            cf_mới = COMBINE_CF(cf_cũ, cf_đóng_góp)

            WM.set_fact(fact_đích, cf_mới, type = rule.then.type, source_type = "inferred")
            WM.ghi_vết(rule, cf_premise, cf_đóng_góp, cf_cũ, cf_mới)   // ghi kèm rule.role ("luật lõi" / "luật phụ" / "luật loại trừ")

    kết_quả_bệnh = Sắp xếp các disease fact trong WM (cf > 0 VÀ thuộc tập_bệnh_có_core) theo CF giảm dần
    Trả về (cảnh_báo_đỏ, kết_quả_bệnh, đã_dùng_draft)
```

### 4.4. Suy diễn lùi (Backward Chaining — chỉ xét bệnh liên quan)

```text
HÀM SHOULD_STOP_ASKING(WM, kết_quả_bệnh, config):
    Nếu len(WM.asked_symptoms) >= config.max_questions:   // mặc định 10
        Trả về TRUE
    Nếu kết_quả_bệnh không rỗng:
        cf1 = kết_quả_bệnh[0].cf
        cf2 = kết_quả_bệnh[1].cf nếu len(kết_quả_bệnh) > 1 ngược lại 0.0
        Nếu cf1 >= config.stop_cf_threshold VÀ (cf1 - cf2) >= config.stop_margin_threshold:
            // Mặc định: CF1 >= 0.8 và hơn bệnh thứ 2 >= 0.2
            Trả về TRUE
    Trả về FALSE

HÀM SELECT_RELATED_CANDIDATE_GOALS(WM, rules, frames):
    triệu_chứng_đã_có = {f cho f, st trong WM.facts.items() nếu st.cf > config.premise_cf_threshold}
    Nếu triệu_chứng_đã_có rỗng:
        Trả về []   // Không đoán mò khi không có triệu chứng liên quan

    ứng_viên = []
    Với mỗi disease_frame trong frames (chỉ lấy is_frame_class == False):
        cf_hiện_tại = WM.get_cf(disease_frame.id, 0.0)
        Nếu cf_hiện_tại <= -0.5: Tiếp tục
        liên_quan = (cf_hiện_tại > 0) HOẶC (có triệu chứng trong triệu_chứng_đã_có thuộc typical_symptoms hoặc cây luật của bệnh)
        Nếu liên_quan:
            thêm (disease_frame.id, cf_hiện_tại, số_triệu_chứng_khớp) vào ứng_viên
    Sắp xếp ứng_viên theo (cf_hiện_tại, số_triệu_chứng_khớp) giảm dần
    Trả về danh sách goal_id theo thứ tự đã sắp xếp

HÀM RULE_IS_BLOCKED(rule, WM, threshold = config.premise_cf_threshold):
    // Luật chỉ bị khóa khi người dùng đã xác nhận giá trị MÂU THUẪN TRỰC TIẾP:
    // - Điều kiện ALL: khóa nếu người dùng trả lời rõ "Không" (CF < -threshold)
    // - Điều kiện NOT: khóa nếu người dùng trả lời rõ "Có" (CF > threshold).
    //   Câu trả lời "Không rõ" (CF = 0.0) KHÔNG làm luật bị khóa vĩnh viễn đối với điều kiện "not".
    Với mỗi f trong rule.if.all:
        Nếu WM.get_source(f) == "user" VÀ WM.get_cf(f, 0.0) < -threshold:
            Trả về TRUE
    Với mỗi f trong rule.if.not:
        Nếu WM.get_source(f) == "user" VÀ WM.get_cf(f, 0.0) > threshold:
            Trả về TRUE
    Trả về FALSE

HÀM COLLECT_RULE_SYMPTOMS(goal_id, WM, rules, symptoms, visited, threshold):
    // Thu thập triệu chứng còn thiếu (chưa hỏi & chưa do user nhập) trong cây luật của goal_id
    Nếu goal_id đã có trong visited: Trả về {}
    visited_mới = visited ∪ {goal_id}

    kết_quả = {}   // sym_id -> {polarities: set, rule_count: int, max_priority: int}
    Với mỗi rule trong rules có rule.then.fact_id == goal_id:
        Nếu RULE_IS_BLOCKED(rule, WM, threshold): Tiếp tục
        Với mỗi (danh_sách, hướng) trong [(rule.if.all, "+"), (rule.if.any, "+"), (rule.if.not, "-")]:
            Với mỗi f trong danh_sách:
                Nếu f thuộc symptoms:
                    chưa_hỏi = (f chưa có trong WM.asked_symptoms) VÀ (WM.get_source(f) != "user")
                    Nếu chưa_hỏi:
                        cập nhật kết_quả[f]: thêm hướng, rule_count += 1, max_priority = max(..., rule.priority)
                Ngược lại (f là intermediate fact):
                    sub = COLLECT_RULE_SYMPTOMS(f, WM, rules, symptoms, visited_mới, threshold)
                    gộp sub vào kết_quả
    Trả về kết_quả

// Định nghĩa "điểm_ưu_tiên" của một triệu chứng ứng viên:
// score = (phân_biệt_top2, rule_count, max_priority)
//   1. phân_biệt_top2 ∈ {0, 1}: bằng 1 nếu triệu chứng chỉ thuộc cây luật của 1 trong 2 bệnh đứng đầu,
//      hoặc có chiều tác động khác nhau giữa 2 bệnh đứng đầu (một bên +, một bên -); ngược lại bằng 0.
//   2. rule_count: số luật chưa bị chặn của goal đang xét có chứa triệu chứng này.
//   3. max_priority: giá trị rule.priority lớn nhất trong các luật chưa bị chặn liên quan.
// So sánh hai score theo thứ tự từ điển giảm dần (1 -> 2 -> 3); nếu hòa, chọn sym_id nhỏ hơn (tất định).

HÀM FIND_MISSING_SYMPTOM_FOR_GOAL(goal_id, WM, rules, symptoms, visited, top_two_goals, config):
    ứng_viên = COLLECT_RULE_SYMPTOMS(goal_id, WM, rules, symptoms, visited, config.premise_cf_threshold)
    Nếu ứng_viên rỗng:
        Trả về NULL

    // Tập triệu chứng của 2 bệnh đứng đầu để ưu tiên triệu chứng phân biệt
    map_top1 = COLLECT_RULE_SYMPTOMS(top_two_goals[0], WM, rules, symptoms, {}, config.premise_cf_threshold) nếu len(top_two_goals) >= 1 ngược lại {}
    map_top2 = COLLECT_RULE_SYMPTOMS(top_two_goals[1], WM, rules, symptoms, {}, config.premise_cf_threshold) nếu len(top_two_goals) >= 2 ngược lại {}

    ứng_viên_xếp_hạng = []
    Với mỗi (sym_id, info) trong ứng_viên.items():
        ở_top1 = sym_id thuộc map_top1
        ở_top2 = sym_id thuộc map_top2
        phân_biệt_top2 = 0
        Nếu len(top_two_goals) >= 2:
            Nếu ở_top1 != ở_top2:
                phân_biệt_top2 = 1     // Chỉ xuất hiện ở 1 trong 2 bệnh đứng đầu
            Ngược lại nếu ở_top1 VÀ ở_top2 VÀ (map_top1[sym_id].polarities != map_top2[sym_id].polarities):
                phân_biệt_top2 = 1     // Một bên khẳng định (+), một bên phủ định (-)

        score = (phân_biệt_top2, info.rule_count, info.max_priority)
        thêm { "sym_id": sym_id, "score": score } vào ứng_viên_xếp_hạng

    Sắp xếp ứng_viên_xếp_hạng theo:
        1. item.score giảm dần (phân_biệt_top2 -> rule_count -> max_priority)
        2. item.sym_id tăng dần (tất định)
    Trả về ứng_viên_xếp_hạng[0]   // { "sym_id": ..., "score": (phân_biệt_top2, rule_count, max_priority) }

HÀM BACKWARD_NEXT_QUESTION(WM, rules, frames, symptoms, kết_quả_bệnh, config, include_draft = False):
    Nếu SHOULD_STOP_ASKING(WM, kết_quả_bệnh, config):
        Trả về NULL

    luật_hoạt_động = [r trong rules nếu r.status == "verified" HOẶC include_draft]
    goals = SELECT_RELATED_CANDIDATE_GOALS(WM, luật_hoạt_động, frames)
    Nếu goals rỗng:
        Trả về NULL

    // Xác định 2 bệnh đứng đầu (ưu tiên kết quả suy diễn tiến nếu đã có >= 2 bệnh, ngược lại lấy từ goals)
    top_two = [b.fact_id cho b trong kết_quả_bệnh[:2]] nếu len(kết_quả_bệnh) >= 2 ngược lại goals[:2]

    // Ưu tiên tìm câu hỏi phân biệt giữa 2 bệnh đứng đầu dựa trên trường score
    ứng_viên_top2 = []
    Với thứ_tự, g trong enumerate(top_two):
        kq = FIND_MISSING_SYMPTOM_FOR_GOAL(g, WM, luật_hoạt_động, symptoms, {}, top_two, config)
        Nếu kq != NULL:
            thêm { "goal_id": g, "sym_id": kq.sym_id, "score": kq.score, "rank": thứ_tự } vào ứng_viên_top2
    Nếu ứng_viên_top2 không rỗng:
        Sắp xếp ứng_viên_top2 theo:
            1. item.score giảm dần
            2. item.sym_id tăng dần
            3. item.rank tăng dần (ưu tiên bệnh đứng cao hơn nếu bằng điểm)
        chọn = ứng_viên_top2[0]
        Trả về {
            "symptom_id": chọn.sym_id,
            "question": symptoms[chọn.sym_id].question,
            "goal_disease": chọn.goal_id,
            "why": "Phân biệt / kiểm chứng khả năng " + frames[chọn.goal_id].name
        }

    // Fallback: duyệt các bệnh ứng viên còn lại
    Với mỗi goal_id trong goals:
        kq = FIND_MISSING_SYMPTOM_FOR_GOAL(goal_id, WM, luật_hoạt_động, symptoms, {}, top_two, config)
        Nếu kq != NULL:
            Trả về {
                "symptom_id": kq.sym_id,
                "question": symptoms[kq.sym_id].question,
                "goal_disease": goal_id,
                "why": "Kiểm chứng khả năng " + frames[goal_id].name
            }
    Trả về NULL   // Hết câu hỏi

// Khi người dùng trả lời câu hỏi suy diễn lùi:
// - "yes"     -> WM.set_fact(sym_id, cf = +1.0, source_type = "user"); thêm sym_id vào WM.asked_symptoms;
//                lan truyền dương qua danh sách sym.implies (đặt CF = +1.0 nếu hiện đang thấp hơn; KHÔNG hỏi lại triệu chứng đã implied)
// - "no"      -> WM.set_fact(sym_id, cf = -1.0, source_type = "user"); thêm sym_id vào WM.asked_symptoms
//                (KHÔNG suy ra phủ định cho triệu chứng rộng hơn trong implies)
// - "unknown" -> WM.set_fact(sym_id, cf =  0.0, source_type = "user"); thêm sym_id vào WM.asked_symptoms (không hỏi lại)
```

---

## 5. Cấu trúc thư mục & Thiết kế API

### 5.1. Cấu trúc thư mục

```text
ExpertMed/
├── _reference/                       # Chỉ đọc, bỏ qua trong git
├── docs/
│   ├── phan_tich_module_cu.md
│   └── design.md
├── knowledge/                        # Toàn bộ tri thức & cấu hình (JSON)
│   ├── config.json                   # Các ngưỡng suy diễn & TTL session
│   ├── symptoms.json                 # Danh mục triệu chứng dùng chung toàn hệ thống
│   ├── base_frames.json              # defaults & Frame gốc benh_tong_quat
│   ├── red_flags.json                # Dấu hiệu cấp cứu cho mọi nhóm
│   ├── ho_hap/
│   │   ├── diseases.json
│   │   └── rules.json
│   ├── tieu_hoa/
│   │   ├── diseases.json
│   │   └── rules.json
│   ├── than_kinh/
│   │   ├── diseases.json
│   │   └── rules.json
│   ├── da/
│   │   ├── diseases.json
│   │   └── rules.json
│   └── ... (<nhom>/ thêm dần ở đợt 2)
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── schemas.py
│   ├── knowledge_loader.py           # Quét động knowledge/<nhom>/, gộp kế thừa Frame, validate
│   ├── session_store.py              # Lưu session trong RAM + dọn theo TTL
│   ├── symptom_extractor.py          # Tách mệnh đề phủ định, ngoại lệ mất ngủ, word-boundary, không dấu
│   ├── working_memory.py
│   ├── inference_engine.py           # Forward/Backward Chaining, Conflict Resolution, CF
│   ├── explainer.py
│   └── routers/
│       ├── diagnose.py
│       └── admin.py                  # Bảo vệ bằng env password; backup .bak trước khi ghi
├── frontend/
│   ├── index.html
│   ├── app.js
│   ├── style.css
│   ├── admin.html
│   └── admin.js
├── tests/
└── requirements.txt
```

### 5.2. API chính

- **Người dùng**:
  - `GET /api/health`: thống kê số nhóm, bệnh, triệu chứng, luật `verified`, `red_flags`.
  - `GET /api/symptoms`: trả danh mục triệu chứng chung.
  - `GET /api/groups`: trả danh sách nhóm bệnh và khoa khám nạp động từ `knowledge/*/diseases.json`.
  - `POST /api/diagnose`: input `{text, selected_symptoms[], include_draft?}`. Trả về `session_id`, `extracted`, `red_flags` (luôn kiểm tra mọi `red_flag`, nếu đang `draft` thì gắn nhãn `"chưa kiểm duyệt"`), `diseases` (nếu đủ `CF >= min_conclusion_cf`), `insufficient_evidence: bool` (khi ngoài phạm vi / CF quá thấp, kèm lời khuyên đi khám), `next_question` (từ suy diễn lùi), `uses_unverified_rules: bool` (ghi rõ `"chưa kiểm duyệt"` nếu `include_draft` có luật `draft`), `explanation`, `disclaimer`.
  - `POST /api/session/{session_id}/answer`: input `{symptom_id, answer: "yes" | "no" | "unknown"}`. Kiểm tra TTL, cập nhật `WorkingMemory`, xóa fact suy ra cũ và chạy lại suy diễn tiến/lùi.
- **Quản trị (bắt buộc header `X-Admin-Password` khớp `EXPERTMED_ADMIN_PASSWORD`)**:
  - `POST /api/admin/login`: kiểm tra mật khẩu quản trị.
  - `GET /api/admin/rules?group=&status=`: xem danh sách luật theo nhóm/trạng thái.
  - `POST /api/admin/rules`: thêm luật mới vào `knowledge/<nhom>/rules.json` (mặc định `draft`, bắt buộc có `source`, validate trước, sao lưu `.bak`, lỗi không ghi).
  - `PUT /api/admin/rules/{rule_id}`: sửa luật (validate + `.bak`).
  - `PATCH /api/admin/rules/{rule_id}/status`: chỉ quản trị viên đổi `draft` ↔ `verified` (validate + `.bak`).
  - `DELETE /api/admin/rules/{rule_id}`: xóa luật `draft` (validate + `.bak`).
  - `GET /api/admin/knowledge/validate`: kiểm tra toàn bộ tri thức (trả `errors` cho trùng `id`, vòng lặp DAG, luật có cả `all` và `any` rỗng, thiếu `source`, tham chiếu lỗi; và trả `warnings` nếu có luật chẩn đoán dùng `not`).
  - `POST /api/admin/test-infer`: chạy thử trong sandbox (cho phép bật `include_draft: true`).

---

## 6. Kịch bản Demo

1. **Kịch bản 1 — Kiểm thử 5 câu bẫy từ module cũ & phủ định theo mệnh đề**:
   - `"tôi không bị sốt, không ho"` → `sot (-1.0)`, `ho (-1.0)` → không kích hoạt luật sốt/ho.
   - `"tôi không sốt nhưng ho"` → tách 2 mệnh đề → `sot (-1.0)`, `ho (+1.0)`.
   - `"tôi không ngủ được"` / `"tôi khó ngủ"` → ngoại lệ cụm triệu chứng → `mat_ngu (+1.0)` (không coi là phủ định).
   - `"tôi đang đói"` → `[]` → trả lời *không đủ cơ sở* và khuyên đi khám nếu có triệu chứng bất thường.
   - `"tôi hay giật mình"` → không nhận nhầm `"co_giat"`.
   - `"toi bi dau dau"` → nhận diện `dau_dau (+1.0)` → suy diễn lùi hỏi thêm triệu chứng liên quan (nhóm thần kinh).
   - `"tôi chỉ bị chóng mặt"` → không kích hoạt nhầm luật đòi hỏi cả `dau_dau + chong_mat`; hỏi thêm để làm rõ.
2. **Kịch bản 2 — Suy diễn tiến ngay lượt đầu + Luật CF âm + Suy diễn lùi + Gộp Frame**:
   - Nhập `"tôi bị sốt và ho"` → ngay lượt suy diễn tiến đầu tiên: tầng 1 bắn `R_HH_INT_001` (`all: ["ho", "sot"]`, không dùng `not`) suy ra `hoi_chung_nhiem_trung_ho_hap (CF = 0.65)`, tầng 2 bắn `R_HH_001` cho ra gợi ý ban đầu `viem_phe_quan_cap (CF = 0.455 >= min_conclusion_cf)`. Sau đó suy diễn lùi hỏi tối đa theo cấu hình (mỗi câu hỏi 1 triệu chứng, ưu tiên phân biệt 2 bệnh đứng đầu; dừng sớm nếu bệnh đầu `CF >= 0.8` và hơn bệnh thứ 2 `>= 0.2`); nếu người dùng xác nhận có triệu chứng loại trừ (`tho_nhanh_nang`), luật CF âm `R_HH_NEG_001 (cf = -0.6)` làm giảm mạnh CF của `viem_phe_quan_cap` qua `COMBINE_CF` trái dấu. Kết luận kèm `care_advice`, `danger_signs_urgent` (đi khám sớm) và `danger_signs_emergency` (gọi 115) gộp từ Frame cha + con, không trùng lặp.
3. **Kịch bản 3 — Cờ đỏ cấp cứu toàn cục & Ngoài phạm vi**:
   - Nhập triệu chứng nguy hiểm → luôn kiểm tra và hiển thị cảnh báo `red_flag` ngay (nếu `red_flag` đó đang ở trạng thái `draft`, gắn nhãn `"chưa kiểm duyệt"`).
   - Nhập `"tôi bị đau móng chân lạ"` (ngoài phạm vi) → trả lời không đủ cơ sở, khuyên đi khám.
4. **Kịch bản 4 — Trang quản trị có mật khẩu**:
   - Đăng nhập bằng mật khẩu từ biến môi trường, tạo luật mới (`draft`), chạy thử chế độ sandbox (`include_draft=true`, kết quả hiện nhãn `"chưa kiểm duyệt"`), kiểm tra validate & tạo `.bak`, duyệt lên `verified`, sau đó kiểm tra chế độ người dùng mặc định.

---

## 7. Đề xuất danh sách bệnh và nguồn tài liệu (Chờ duyệt)

> Các trang nguồn trong bảng 7.1 dưới đây đều đã được mở đọc trực tiếp trong ngày kiểm tra `2026-12-06` (trạng thái kiểm tra ghi rõ ở cột **Đã mở được trang** và **Ngày kiểm tra**). Triệu chứng và dấu hiệu cảnh báo 2 mức chỉ lấy từ trang nguồn: tách riêng **`Khám sớm (danger_signs_urgent)`** *(tương ứng `[See a GP if]` / `[Urgent advice: NHS 111]`)* và **`Cấp cứu 115 (danger_signs_emergency)`** *(tương ứng `[Call 999 / A&E]`)*; **Nhóm nguy cơ** tách thành cột riêng. Đối với nguồn Bộ Y tế Việt Nam (`kcb.vn`), trang Da liễu PDF đã tải và đọc trực tiếp mục lục nên ghi rõ tên tài liệu thật và Quyết định `75/QĐ-BYT`; riêng liên kết Hô hấp trên `kcb.vn` chỉ dẫn tới tệp nén `.rar` chưa giải nén/xác minh được từng bệnh nên ghi **"chưa có"** kèm giải thích, không đoán URL.

### 7.1. Bảng 15 bệnh Đợt 1 (4 nhóm: Hô hấp, Tiêu hóa, Thần kinh, Da)

| STT | Tên bệnh | Nhóm | 4–8 triệu chứng chính (từ trang nguồn) | Nhóm nguy cơ (tách riêng từ nguồn) | Dấu hiệu cảnh báo 2 mức (`danger_signs_urgent` vs `danger_signs_emergency`, kèm tên mục nguồn) | URL nguồn (NHS & Bộ Y tế VN) | Đã mở được trang | Ngày kiểm tra | Câu trích nguyên văn từ trang chứng minh triệu chứng | Ghi chú phân biệt qua hỏi đáp / xét nghiệm |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Cảm lạnh thông thường | `ho_hap` | Khởi phát từ từ trong 2–3 ngày; nghẹt/chảy mũi; hắt hơi; đau họng; khàn tiếng; ho; mệt mỏi và khó chịu; có thể sốt, đau mỏi cơ, mất vị/khứu giác, tức tai và mặt | Trẻ nhỏ; người có bệnh nền mạn tính (tiểu đường, tim, phổi, thận); người suy giảm miễn dịch (đang hóa trị) *(mục Symptoms & See a GP if)* | **Khám sớm (`danger_signs_urgent` — `[Non-urgent advice: See a GP if:]`):** Sốt > 3 ngày; triệu chứng nặng lên; sốt rất cao hoặc nóng/lạnh/rét run; khó thở hoặc đau ngực; không đỡ sau 10 ngày; ho > 3 tuần. <br> **Cấp cứu 115 (`danger_signs_emergency`):** Trang nguồn không có mục Call 999. | **NHS:** https://www.nhs.uk/conditions/common-cold/ <br> **Bộ Y tế VN:** chưa có | Có (NHS: HTTP 200) | 2026-12-06 | *"Cold symptoms come on gradually over 2 to 3 days. The main symptoms include: a blocked or runny nose, sneezing, a sore throat, a hoarse voice, a cough, feeling tired and unwell. You may also have: a high temperature, aching muscles, a loss of taste and smell, a feeling of pressure in your ears and face."* | Phân biệt tốt qua hỏi đáp (khởi phát từ từ, tập trung mũi họng, thường vẫn sinh hoạt bình thường). |
| 2 | Cúm mùa | `ho_hap` | Khởi phát rất nhanh trong vài giờ; sốt cao đột ngột; đau nhức cơ thể; mệt mỏi hoặc kiệt sức; ho khan; đau họng; đau đầu; khó ngủ; chán ăn | Trẻ sơ sinh / trẻ nhỏ; người ≥ 65 tuổi; phụ nữ mang thai hoặc mới sinh; người có bệnh nền mạn tính; người suy giảm miễn dịch *(mục Urgent advice 111)* | **Khám sớm (`danger_signs_urgent` — `[Urgent advice: NHS 111 if:]`):** Cảm thấy rất mệt/nặng; khó thở; không cải thiện sau 7 ngày. <br> **Cấp cứu 115 (`danger_signs_emergency` — `[Immediate action required: Call 999 or go to A&E if:]`):** Đau ngực đột ngột; khó thở nặng (thở dốc, nghẹt, không nói thành lời); ho ra máu. | **NHS:** https://www.nhs.uk/conditions/flu/ <br> **Bộ Y tế VN:** chưa có | Có (NHS: HTTP 200) | 2026-12-06 | *"Flu symptoms come on very quickly and can include: a sudden high temperature, an aching body, feeling tired or exhausted, a dry cough, a sore throat, a headache, difficulty sleeping, loss of appetite."* | Phân biệt với cảm lạnh qua hỏi đáp (khởi phát đột ngột, kiệt sức); **cần test nhanh/RT-PCR** nếu muốn khẳng định virus cúm. |
| 3 | Viêm phế quản cấp | `ho_hap` | Ho – có thể khạc đờm; đau ngực khi ho; khó thở; đau họng; chảy nước mũi; sốt | Người > 65 tuổi; phụ nữ mang thai; người có bệnh mạn tính; suy giảm miễn dịch; trẻ ≤ 4 tuổi *(mục Urgent advice 111)* | **Khám sớm (`danger_signs_urgent` — `[Urgent advice: NHS 111 if:]`):** Ho > 3 tuần không đỡ; ho ra máu hoặc đờm lẫn máu; đau ngực lúc có lúc không hoặc khi thở/ho; quá mệt không sinh hoạt nổi; khó thở. <br> **Cấp cứu 115 (`danger_signs_emergency` — `[Immediate action required: Call 999 if:]`):** Vật lộn để thở (nghẹt, thở dốc, không nói được); môi/da rất nhợt, xanh tím hoặc xám; lú lẫn đột ngột; không đánh thức được trẻ nhỏ hoặc trẻ mềm nhũn. | **NHS:** https://www.nhs.uk/conditions/bronchitis/ <br> **Bộ Y tế VN:** chưa có *(đã mở https://kcb.vn/phac-do/huong-dan-chan-doan-va-dieu-tri-benh-ho-hap.html — "Hướng dẫn chẩn đoán và điều trị bệnh Hô Hấp, ban hành kèm theo Quyết định số 4235 ngày 31/12/2012", nhưng trang chỉ cung cấp tệp `.rar` nên chưa kiểm chứng được mục bệnh)* | Có (NHS: HTTP 200; `kcb.vn`: HTML mở được nhưng file là `.rar` chưa giải nén) | 2026-12-06 | *"Symptoms include: a cough – you may cough up mucus, chest pain when coughing, shortness of breath, a sore throat, a runny nose, a high temperature."* | Chồng lấp với viêm phổi; **cần bác sĩ nghe phổi / chụp X-quang ngực** khi sốt cao hoặc khó thở để loại trừ viêm phổi. |
| 4 | Viêm phổi | `ho_hap` | Ho *(mục Urgent ghi thêm khạc đờm vàng/xanh)*; khó thở; sốt; đau ngực; đau nhức cơ thể; rất mệt mỏi; chán ăn; thở khò khè *(trẻ nhỏ có thể rên)*; lú lẫn *(hay gặp ở người già)* | Người > 65 tuổi; người có bệnh tim mạch hoặc phổi mạn tính; trẻ sơ sinh hoặc trẻ nhỏ *(mở đầu & mục Treatment)* | **Khám sớm (`danger_signs_urgent` — `[Urgent advice: NHS 111 if:]`):** Ho tới 3 tuần; khạc đờm vàng hoặc xanh; đau ngực lúc có lúc không hoặc khi thở/ho; khó thở. <br> **Cấp cứu 115 (`danger_signs_emergency` — `[Immediate action required: Call 999 or go to A&E if:]`):** Vật lộn để thở; da/môi/lưỡi nhợt, xanh tím hoặc nổi vân; ho ra máu; lú lẫn đột ngột; không đánh thức được trẻ hoặc trẻ mềm nhũn. | **NHS:** https://www.nhs.uk/conditions/pneumonia/ <br> **Bộ Y tế VN:** chưa có *(tài liệu QĐ 4235 trên `kcb.vn` ở dạng `.rar`, chưa kiểm chứng được mục bệnh)* | Có (NHS: HTTP 200) | 2026-12-06 | *"Symptoms of pneumonia can start suddenly or gradually over a few days. They can include: a cough, shortness of breath, a high temperature, chest pain, an aching body, feeling very tired, loss of appetite, making wheezing noises when you breathe – babies may also make grunting noises, feeling confused – this is common in older people."* | Hỏi đáp chỉ giúp nghi ngờ mức độ nặng; **cần chụp X-quang ngực và xét nghiệm máu/đờm** để chẩn đoán xác định và phân biệt với viêm phế quản cấp. |
| 5 | Trào ngược dạ dày thực quản (GERD) | `tieu_hoa` | Ợ nóng (nóng rát giữa ngực); vị chua khó chịu trong miệng do acid; có thể kèm ho hoặc nấc tái diễn, khàn tiếng, hôi miệng, đầy bụng và buồn nôn; thường nặng hơn sau ăn, khi nằm và khi cúi người | Người thừa cân; phụ nữ mang thai; hút thuốc lá; dùng thuốc kháng viêm NSAID *(mục Causes)* | **Khám sớm (`danger_signs_urgent` — `[Non-urgent advice: See a GP if:]`):** Thay đổi lối sống & thuốc nhà thuốc không đỡ; ợ nóng hầu hết các ngày; kèm thức ăn mắc nghẹn ở họng, nôn thường xuyên, hoặc sụt cân không rõ nguyên nhân *(cuối mục ghi nếu nặng lên gọi GP/NHS 111)*. <br> **Cấp cứu 115 (`danger_signs_emergency`):** Trang nguồn không có mục Call 999. | **NHS:** https://www.nhs.uk/conditions/heartburn-and-acid-reflux/ <br> **Bộ Y tế VN:** chưa có | Có (NHS: HTTP 200) | 2026-12-06 | *"The main symptoms of acid reflux are: heartburn – a burning sensation in the middle of your chest, an unpleasant sour taste in your mouth, caused by stomach acid. You may also have: a cough or hiccups that keep coming back, a hoarse voice, bad breath, bloating and feeling sick. Symptoms are often worse after eating, when lying down and when bending over."* | Phân biệt tốt qua hỏi đáp (liên quan tư thế nằm/cúi và bữa ăn); nếu kéo dài hoặc có dấu hiệu cảnh báo **cần nội soi thực quản–dạ dày**. |
| 6 | Viêm dạ dày | `tieu_hoa` | Đau bụng (*tummy pain*); khó tiêu; cảm giác no và đầy chướng bụng; buồn nôn; nôn; không thấy đói như bình thường | Người nhiễm *H. pylori*; dùng NSAID/aspirin; uống nhiều rượu bia; stress nặng; tiền sử phẫu thuật dạ dày *(mục Causes)* | **Khám sớm (`danger_signs_urgent` — `[See a GP if:]` & `[Urgent advice: NHS 111 if:]`):** Đau bụng/khó tiêu > 1 tuần hoặc tái diễn; mất cảm giác thèm ăn; nhanh no sau bữa rất nhỏ; sụt cân; cảm giác có khối ở bụng; nuốt đau/khó; nôn liên tục. <br> **Cấp cứu 115 (`danger_signs_emergency` — `[Immediate action required: Call 999 or go to A&E if:]`):** Nôn máu đỏ tươi hoặc như bã cà phê; phân đen dính rất hôi; đau bụng hoặc đau ngực dữ dội đột ngột. | **NHS:** https://www.nhs.uk/conditions/gastritis/ <br> **Bộ Y tế VN:** chưa có | Có (NHS: HTTP 200) | 2026-12-06 | *"Symptoms of gastritis include: tummy pain, indigestion, feeling full and bloated, feeling sick (nausea), being sick (vomiting), not feeling as hungry as usual."* | Hỏi đáp phân biệt tương đối với GERD; **cần nội soi dạ dày và xét nghiệm *H. pylori*** để khẳng định viêm hay loét dạ dày. |
| 7 | Viêm dạ dày ruột cấp | `tieu_hoa` | Khởi phát thường đột ngột; buồn nôn (*feeling sick*); nôn mửa; tiêu chảy; có thể kèm sốt, đau đầu, đau bụng, đau nhức cơ thể | Trẻ < 12 tháng; trẻ < 5 tuổi; người cao tuổi; người suy giảm miễn dịch hoặc có bệnh nền tăng nguy cơ mất nước *(mục Pharmacist & Urgent 111)* | **Khám sớm (`danger_signs_urgent` — `[Urgent advice: Call 111 now if:]`):** Trẻ < 12 tháng; trẻ ngừng bú; trẻ < 5 tuổi mất nước (ít tã ướt); ≥ 5 tuổi còn mất nước sau uống oresol; nôn liên tục không giữ được nước; tiêu chảy ra máu/chảy máu hậu môn; tiêu chảy > 7 ngày hoặc nôn > 2 ngày. <br> **Cấp cứu 115 (`danger_signs_emergency` — `[Immediate action required: Call 999 or go to A&E if:]`):** Nôn máu/bã cà phê; nôn dịch xanh; nghi ngộ độc; cứng cổ + sợ sáng; đau đầu/đau bụng dữ dội đột ngột; da/môi/lưỡi xanh/xám/nhợt; khó thở nặng; lú lẫn/lơ mơ. | **NHS:** https://www.nhs.uk/conditions/norovirus/ *(norovirus là một nguyên nhân phổ biến gây viêm dạ dày ruột cấp; kèm trang hướng dẫn chung: https://www.nhs.uk/symptoms/diarrhoea-and-vomiting/)* <br> **Bộ Y tế VN:** chưa có | Có (NHS: cả 2 URL HTTP 200) | 2026-12-06 | *"The main symptoms of norovirus usually start suddenly and may include: feeling sick, being sick (vomiting), diarrhoea. You may also have: a high temperature, a headache, tummy pain, body aches and pains."* | Phân biệt với IBS qua khởi phát đột ngột, nôn và sốt; **cần xét nghiệm phân** nếu tiêu chảy ra máu, sốt cao hoặc kéo dài để tìm tác nhân cụ thể. |
| 8 | Hội chứng ruột kích thích (IBS) | `tieu_hoa` | Đau hoặc co thắt bụng (nặng hơn sau ăn, đỡ hơn sau đi tiêu); đầy bụng căng tức/sưng chướng; tiêu chảy phân lỏng (đôi khi buồn đi tiêu đột ngột); táo bón (rặn, đi không hết phân); có thể kèm xì hơi, đi nhầy, mệt mỏi, buồn nôn | Không tách mục nhóm nguy cơ cấp tính; yếu tố kích phát gồm stress, rượu, caffeine, đồ cay/béo, dùng kháng sinh thường xuyên *(mục Triggers)* | **Khám sớm (`danger_signs_urgent` — `[See a GP if:]` & `[Urgent advice: NHS 111 if:]`):** Triệu chứng nghi IBS > 4 tuần; sụt cân nhiều không rõ nguyên nhân; chảy máu hậu môn hoặc tiêu chảy ra máu; sờ thấy khối cứng/sưng bụng; khó thở kèm hồi hộp và da xanh nhợt hơn bình thường. <br> **Cấp cứu 115 (`danger_signs_emergency`):** Trang nguồn không có mục Call 999. | **NHS:** https://www.nhs.uk/conditions/irritable-bowel-syndrome-ibs/symptoms/ <br> **Bộ Y tế VN:** chưa có | Có (NHS: HTTP 200) | 2026-12-06 | *"The main symptoms of IBS (irritable bowel syndrome) are: stomach pain or cramps – usually worse after eating and better after doing a poo, bloating – your tummy may feel uncomfortably full and swollen, diarrhoea – you may have watery poo and sometimes need to poo suddenly, constipation – you may strain when pooing and feel like you cannot empty your bowels fully."* | Phân biệt qua hỏi đáp (kéo dài > 4 tuần, đỡ đau sau đi tiêu). Theo NHS không có test đặc hiệu cho IBS; **cần xét nghiệm máu/phân hoặc nội soi loại trừ bệnh lý thực thể**. |
| 9 | Đau nửa đầu (Migraine) | `than_kinh` | Đau đầu kiểu mạch đập (có thể dữ dội, thường 1 bên đầu, nặng hơn khi cử động); buồn nôn hoặc nôn; rất nhạy cảm ánh sáng và âm thanh; có thể có dấu hiệu báo trước (mệt/ngáp, thèm ăn, cứng cổ) hoặc tiền triệu aura ≤ 1 giờ (rối loạn nhìn, tê/kiến bò, chóng mặt, nói khó) | Phụ nữ có thai hoặc mới sinh *(mục Urgent 111)*; phụ nữ và người có tiền sử gia đình *(mục Causes)* | **Khám sớm (`danger_signs_urgent` — `[See a GP if:]` & `[Urgent advice: NHS 111 if:]`):** Đau dữ dội/tăng dần, > 1 lần/tuần hoặc khó kiểm soát; cơn > 72 giờ; aura > 1 giờ; đang mang thai/mới sinh. <br> **Cấp cứu 115 (`danger_signs_emergency` — `[Immediate action required: Call 999 if:]`):** Đau đầu khởi phát đột ngột cực kỳ dữ dội; khó nói/khó nhớ; mất thị lực/nhìn mờ/nhìn đôi; lơ mơ/lú lẫn; co giật; sốt rất cao + dấu hiệu viêm màng não; yếu liệt tay/chân 1 bên hoặc 1 bên mặt; mới chấn thương đầu. | **NHS:** https://www.nhs.uk/conditions/migraine/ <br> **Bộ Y tế VN:** chưa có | Có (NHS: HTTP 200) | 2026-12-06 | *"The main symptoms of a migraine attack are: a throbbing headache – this can be severe, often on 1 side of the head and can be worse when you move around, feeling or being sick (nausea and vomiting), being very sensitive to light and sounds."* | Phân biệt rất rõ với đau đầu căng thẳng qua hỏi đáp (đau 1 bên kiểu mạch đập, buồn nôn, sợ sáng/ồn). |
| 10 | Đau đầu căng thẳng | `than_kinh` | Đau cả hai bên đầu, mặt hoặc cổ; cảm giác như có vật đè hoặc siết chặt quanh đầu; vùng đau có thể nhạy cảm và đau hơn khi chạm vào; vẫn tiếp tục sinh hoạt hằng ngày mà không làm đau nặng lên | Trẻ em dưới 12 tuổi *(mục Urgent 111 & Call 999)*; phụ nữ mang thai *(lưu ý chọn thuốc)* | **Khám sớm (`danger_signs_urgent` — `[See a GP if:]` & `[Urgent advice: Call 111 if:]`):** Đau nhiều lần/tuần, dữ dội hoặc không đáp ứng tự chăm sóc; đau đầu dữ dội kèm đau hàm khi ăn, nhìn mờ/nhìn đôi, đau da đầu, tê/yếu tay chân; trẻ < 12 tuổi có dấu hiệu cảnh báo. <br> **Cấp cứu 115 (`danger_signs_emergency` — `[Immediate action required: Call 999 or go to A&E if:]`):** Chấn thương đầu; đau đầu cực độ đột ngột; kèm khó nói/nhớ, mất thị lực, lơ mơ/lú lẫn, sốt rất cao + dấu hiệu viêm màng não, đỏ mắt. | **NHS:** https://www.nhs.uk/conditions/tension-headaches/ <br> **Bộ Y tế VN:** chưa có | Có (NHS: HTTP 200) | 2026-12-06 | *"Common symptoms of tension headaches include: pain on both sides of your head, face or neck, feeling like something is pressing on your head or being tightened around it, the affected area may feel tender and your head may hurt more when touched. You should be able to continue doing daily activities without making the headache worse."* | Phân biệt rõ với Migraine qua hỏi đáp (hai bên đầu, cảm giác siết chặt, không buồn nôn, không sợ sáng/ồn). |
| 11 | Chóng mặt / Rối loạn tiền đình | `than_kinh` | Cảm giác bản thân hoặc mọi thứ xung quanh quay cuồng đủ làm mất thăng bằng (khác choáng váng nhẹ); *(mục Causes ghi thể BPPV tăng khi cử động đầu cụ thể, bệnh Ménière có thể ù tai/giảm thính lực; mục Urgent ghi có thể buồn nôn/nôn)* | Không tách nhóm nguy cơ theo tuổi/bệnh nền *(lưu ý người lái xe phải báo DVLA)* | **Khám sớm (`danger_signs_urgent` — `[See a GP if:]` & `[Urgent advice: NHS 111 if:]`):** Vertigo không hết hoặc tái phát; kèm đau đầu dữ dội; nôn hoặc rất buồn nôn; sốt rất cao hoặc nóng/lạnh/rét run. <br> **Cấp cứu 115 (`danger_signs_emergency` — `[Immediate action required: Call 999 or go to A&E if:]`):** Kèm nhìn đôi hoặc mất thị lực; mất thính lực; nói khó; yếu/tê/châm chích tay chân; hoặc không đánh thức được người bệnh. | **NHS:** https://www.nhs.uk/conditions/vertigo/ <br> **Bộ Y tế VN:** chưa có | Có (NHS: HTTP 200) | 2026-12-06 | *"Vertigo feels like you or everything around you is spinning – enough to affect your balance. It's more than just feeling dizzy."* | Nhận diện cơn quay cuồng qua hỏi đáp; bác sĩ **cần làm nghiệm pháp vận động (ví dụ chuyển tư thế ngồi–nằm) hoặc khám chuyên khoa** để tìm nguyên nhân. |
| 12 | Mất ngủ | `than_kinh` | Khó đi vào giấc ngủ; thức giấc nhiều lần ban đêm; nằm thao thức ban đêm; thức dậy sớm không ngủ lại được; vẫn mệt sau thức dậy; khó ngủ ngày dù mệt; mệt và cáu gắt ban ngày; khó tập trung ban ngày vì mệt | Không tách nhóm nguy cơ cấp cứu; nhóm dễ gặp ở mục *Causes*: stress/lo âu/trầm cảm, làm ca kíp, mãn kinh, đau mạn tính, cường giáp, Parkinson/Alzheimer | **Khám sớm (`danger_signs_urgent` — `[Non-urgent advice: See a GP if:]` & `[Treatment from a GP:]`):** Đổi thói quen ngủ không đỡ; khó ngủ kéo dài nhiều tháng; ảnh hưởng sinh hoạt hằng ngày tới mức khó xoay xở; hoặc nghi ngưng thở khi ngủ (ngáy/ngừng thở lúc ngủ). <br> **Cấp cứu 115 (`danger_signs_emergency`):** Trang nguồn không có mục Call 999. | **NHS:** https://www.nhs.uk/conditions/insomnia/ <br> **Bộ Y tế VN:** chưa có | Có (NHS: HTTP 200) | 2026-12-06 | *"You have insomnia if you regularly: find it hard to go to sleep, wake up several times during the night, lie awake at night, wake up early and cannot go back to sleep, still feel tired after waking up, find it hard to nap during the day even though you're tired, feel tired and irritable during the day, find it difficult to concentrate during the day because you're tired."* | Phân biệt tốt qua hỏi đáp; nếu nghi ngưng thở khi ngủ **cần khám chuyên khoa giấc ngủ**. |
| 13 | Viêm da cơ địa (Chàm) | `da` | Da ngứa; da khô, nứt nẻ, đóng vảy tiết, bong vảy hoặc dày da; đổi màu đỏ, trắng, tím, xám hoặc nhạt/sẫm hơn da xung quanh; phồng rộp hoặc chảy máu; hay gặp ở khuỷu tay, đầu gối, bàn tay (trẻ nhỏ hay ở mặt) | Trẻ sơ sinh và trẻ nhỏ *(phổ biến nhất)*; người có tiền sử bản thân hoặc gia đình bị chàm, hen phế quản, viêm mũi dị ứng *(mục Causes)* | **Khám sớm (`danger_signs_urgent` — `[See a GP if:]` & `[Urgent advice: NHS 111 if:]`):** Điều trị không đỡ; vùng da bị phồng rộp, đóng vảy tiết, rỉ dịch hoặc có nốt mủ; đau, sưng hoặc ấm nóng; đột ngột nặng lên hoặc lan rộng; kèm sốt hoặc mệt mỏi toàn thân *(cảnh báo bội nhiễm / eczema herpeticum)*. <br> **Cấp cứu 115 (`danger_signs_emergency`):** Trang nguồn không có mục Call 999. | **NHS:** https://www.nhs.uk/conditions/atopic-eczema/ <br> **Bộ Y tế VN:** https://kcb.vn/upload/2005611/20210723/Huong-dan-chan-doan-dieu-tri-Da-lieu.pdf — *"HƯỚNG DẪN CHẨN ĐOÁN VÀ ĐIỀU TRỊ CÁC BỆNH DA LIỄU"* (`75/QĐ-BYT` ngày `13/01/2015`, mục `24. VIÊM DA CƠ ĐỊA`, tr. 114) | Có (NHS: HTTP 200; PDF Bộ Y tế VN: tải & đọc trực tiếp) | 2026-12-06 | *"Atopic eczema can appear in different areas of the body, but it's common on the elbows, knees and hands. In babies and toddlers, it's also common on the face. Atopic eczema can make your skin: itchy; dry, cracked, crusty, scaly or thickened; red, white, purple or grey, or lighter or darker than the skin around it (depending on your skin tone); blister or bleed."* | Phân biệt rõ qua hỏi đáp (da khô bong vảy, vị trí khuỷu tay/đầu gối/bàn tay, diễn biến tái phát theo đợt). |
| 14 | Mề đay (Dị ứng da) | `da` | Phát ban ngứa; nốt hoặc mảng sẩn phù nổi gồ nhiều hình dạng, kích thước; xuất hiện ở 1 vùng hoặc lan khắp cơ thể; cảm giác ngứa, châm chích hoặc nóng rát; hồng/đỏ trên da sáng màu | Trẻ nhỏ và người có bệnh mạn tính *(thận trọng thuốc kháng histamine ở mục Pharmacist; trẻ em có mục dấu hiệu riêng ở Call 999)* | **Khám sớm (`danger_signs_urgent` — `[Non-urgent advice: Ask for an urgent GP appointment or get help from NHS 111 if:]`):** Không đỡ sau 2 ngày; lo lắng mề đay ở trẻ; phát ban lan rộng; tái phát nhiều lần; kèm sốt & mệt; kèm sưng dưới da (nghi phù mạch). <br> **Cấp cứu 115 (`danger_signs_emergency` — `[Immediate action required: Call 999 if:]`):** Môi, miệng, họng, lưỡi sưng đột ngột; thở rất nhanh hoặc vật lộn để thở/thở rít/nghẹt; cổ họng thít chặt/nuốt khó; da/lưỡi/môi xanh/xám/nhợt; đột ngột rất lú lẫn/lơ mơ/chóng mặt; ngất không tỉnh; trẻ mềm nhũn/không đáp ứng. | **NHS:** https://www.nhs.uk/conditions/hives/ <br> **Bộ Y tế VN:** https://kcb.vn/upload/2005611/20210723/Huong-dan-chan-doan-dieu-tri-Da-lieu.pdf — *"HƯỚNG DẪN CHẨN ĐOÁN VÀ ĐIỀU TRỊ CÁC BỆNH DA LIỄU"* (`75/QĐ-BYT` ngày `13/01/2015`, mục `31. BỆNH MÀY ĐAY`, tr. 149) | Có (NHS: HTTP 200; PDF Bộ Y tế VN: tải & đọc trực tiếp) | 2026-12-06 | *"The main symptom of hives is an itchy rash. The rash can: be raised bumps or patches in many shapes and sizes; appear anywhere on the body; be on 1 area or spread across the body; feel itchy, sting or burn; look pink or red when affecting someone with white skin; the colour of the rash can be harder to see on brown and black skin."* | Phân biệt rõ với viêm da cơ địa qua hỏi đáp (sẩn phù nổi gồ, châm chích/nóng rát, không bong vảy khô mãn tính). |
| 15 | Mụn trứng cá | `da` | Da dầu hoặc nhờn; nổi các nốt mụn trên da (thường ở mặt, ngực, lưng); cục/u lớn dưới da, đôi khi đau; thay đổi màu/kết cấu da hoặc sẹo nơi từng nổi mụn; da có thể nóng hoặc đau khi chạm | Không tách nhóm nguy cơ cấp cứu; mục *Causes* nêu liên quan thay đổi nội tiết tố (dậy thì, kinh nguyệt, mãn kinh, mang thai), PMOS, rosacea | **Khám sớm (`danger_signs_urgent` — `[Non-urgent advice: See a GP if:]`):** Tự chăm sóc không cải thiện; có nhiều nốt mụn hoặc mụn sâu, đau, gây sẹo; có dấu hiệu nhiễm trùng da (da nóng, sưng và đỏ); mụn ảnh hưởng tới sức khỏe tâm thần. <br> **Cấp cứu 115 (`danger_signs_emergency`):** Trang nguồn không có mục Call 999. | **NHS:** https://www.nhs.uk/conditions/acne/ <br> **Bộ Y tế VN:** https://kcb.vn/upload/2005611/20210723/Huong-dan-chan-doan-dieu-tri-Da-lieu.pdf — *"HƯỚNG DẪN CHẨN ĐOÁN VÀ ĐIỀU TRỊ CÁC BỆNH DA LIỄU"* (`75/QĐ-BYT` ngày `13/01/2015`, mục `5. TRỨNG CÁ`, tr. 23) | Có (NHS: HTTP 200; PDF Bộ Y tế VN: tải & đọc trực tiếp) | 2026-12-06 | *"Acne can range from mild, with a few spots, to severe, with deep, painful lumps under your skin. It usually affects your face, chest and back. Symptoms of acne can include: oily or greasy skin, spots on your skin, large, sometimes painful lumps under your skin, changes to your skin colour and texture, or scars where you've had spots, skin that may feel hot or painful to touch."* | Phân biệt rất rõ qua hỏi đáp (da nhờn + nốt mụn/cục sưng ở mặt, ngực, lưng). |

---

### 7.2. Các cặp bệnh dễ nhầm và câu hỏi đơn giúp phân biệt trong Đợt 1

> **Quy tắc suy diễn lùi:** Mỗi câu hỏi dưới đây chỉ hỏi đúng **1 triệu chứng (`1 symptom_id`)**, tách biệt hoàn toàn khỏi câu ghép để tránh người dùng bối rối khi chỉ có 1 trong nhiều triệu chứng.

| Cặp bệnh dễ nhầm | Triệu chứng chồng lấp | Câu hỏi phân biệt trong suy diễn lùi (`1 câu = 1 symptom_id`) | Giới hạn hỏi đáp / Khi nào cần xét nghiệm |
|---|---|---|---|
| **Cảm lạnh** vs **Cúm mùa** | Ho, đau họng, mệt mỏi, có thể sốt | 1. `[khoi_phat_dot_ngot]` *"Triệu chứng của bạn có xuất hiện đột ngột chỉ trong vài giờ không?"* <br> 2. `[dau_nhuc_co_the]` *"Bạn có bị đau nhức cơ thể nhiều không?"* <br> 3. `[nghet_chay_mui]` *"Bạn có bị nghẹt mũi hoặc chảy nước mũi không?"* <br> 4. `[hat_hoi]` *"Bạn có bị hắt hơi nhiều không?"* | Khẳng định tác nhân virus cúm **cần test nhanh hoặc RT-PCR**. |
| **Viêm phế quản cấp** vs **Viêm phổi** | Ho, khạc đờm, sốt, đau ngực khi ho, khó thở | 1. `[tho_kho_khe]` *"Bạn có nghe tiếng thở khò khè khi hít thở không?"* <br> 2. `[chan_an]` *"Bạn có bị chán ăn hoặc ăn không ngon miệng không?"* <br> 3. `[lu_lan]` *"Người bệnh có biểu hiện lú lẫn hoặc mất phương hướng không?"* <br> 4. `[co_dom]` *"Bạn có ho khạc ra đờm (đặc biệt đờm màu vàng hoặc xanh) không?"* | **Bắt buộc cần bác sĩ nghe phổi / chụp X-quang ngực / xét nghiệm máu** để phân biệt chắc chắn. |
| **GERD** vs **Viêm dạ dày** | Đau/khó chịu vùng thượng vị hoặc ngực, đầy bụng, buồn nôn | 1. `[o_nong]` *"Bạn có cảm giác nóng rát ở vùng giữa ngực (ợ nóng) không?"* <br> 2. `[vi_chua_mieng]` *"Bạn có cảm thấy vị chua trào lên trong miệng không?"* <br> 3. `[nang_hon_khi_nam]` *"Triệu chứng của bạn có nặng hơn khi nằm hoặc cúi gập người sau ăn không?"* <br> 4. `[nhanh_no]` *"Bạn có cảm giác nhanh no dù chỉ ăn một lượng thức ăn rất nhỏ không?"* | Xác định viêm/loét hay nhiễm *H. pylori* **cần nội soi dạ dày và test H. pylori**. |
| **Viêm dạ dày ruột cấp** vs **IBS** | Tiêu chảy, đau bụng, buồn nôn | 1. `[trieu_chung_tren_4_tuan]` *"Các triệu chứng tiêu hóa này có kéo dài hoặc tái đi tái lại trên 4 tuần không?"* <br> 2. `[dau_giam_sau_di_tieu]` *"Cơn đau bụng của bạn có dịu bớt sau khi đi tiêu không?"* <br> 3. `[tao_bon]` *"Bạn có bị táo bón hoặc phải rặn khó khi đi tiêu không?"* <br> 4. `[non_mua]` *"Bạn có đang bị nôn mửa không?"* | **IBS cần xét nghiệm máu/phân hoặc nội soi loại trừ** các bệnh lý thực thể khác. |
| **Migraine** vs **Đau đầu căng thẳng** | Đau đầu | 1. `[dau_mot_ben_dau]` *"Cơn đau đầu của bạn có tập trung chủ yếu ở một bên đầu không?"* <br> 2. `[dau_kieu_mach_dap]` *"Bạn có cảm giác đau giật nhói theo nhịp mạch đập ở vùng đầu không?"* <br> 3. `[so_anh_sang]` *"Bạn có thấy khó chịu hoặc chói mắt với ánh sáng bình thường không?"* <br> 4. `[dau_hai_ben_dau]` *"Bạn có cảm giác đau âm ỉ như bị siết chặt ở cả hai bên đầu không?"* | Phân biệt tốt bằng hỏi đáp lâm sàng. |
| **Viêm da cơ địa** vs **Mề đay** | Ngứa da, nổi đỏ da | 1. `[da_kho_bong_vay]` *"Vùng da tổn thương của bạn có bị khô, nứt nẻ hoặc bong vảy không?"* <br> 2. `[ton_thuong_nep_gap]` *"Tổn thương da có xuất hiện ở các nếp gấp như khuỷu tay, khoeo chân hoặc cổ tay không?"* <br> 3. `[san_phu_noi_go]` *"Trên da có xuất hiện các nốt hoặc mảng nổi gồ lên (sẩn phù) nhiều kích thước không?"* <br> 4. `[da_cham_chich_rat]` *"Vùng da phát ban có cảm giác châm chích hoặc nóng rát không?"* | Phân biệt tốt bằng hỏi đáp hình thái tổn thương. |

---

### 7.3. Đợt 2 — Danh sách chờ mở rộng (không cam kết trong hạn nộp)

> Danh sách dưới đây là **backlog dự kiến mở rộng** cho giai đoạn sau (64 bệnh trên 14 nhóm; từng liên kết sẽ được mở kiểm tra trực tiếp và trích dẫn chi tiết khi triển khai Đợt 2), **không nằm trong cam kết của hạn nộp Đợt 1**.

1. **`ho_hap` (+4)**:
   - Hen phế quản ([Asthma - NHS](https://www.nhs.uk/conditions/asthma/))
   - Bệnh phổi tắc nghẽn mạn tính COPD ([COPD - NHS](https://www.nhs.uk/conditions/chronic-obstructive-pulmonary-disease-copd/))
   - COVID-19 ([COVID-19 - NHS](https://www.nhs.uk/conditions/covid-19/))
   - Lao phổi ([Tuberculosis (TB) - NHS](https://www.nhs.uk/conditions/tuberculosis-tb/))
2. **`tieu_hoa` (+5)**:
   - Loét dạ dày ([Stomach ulcer - NHS](https://www.nhs.uk/conditions/stomach-ulcer/))
   - Sỏi mật ([Gallstones - NHS](https://www.nhs.uk/conditions/gallstones/))
   - Trĩ ([Piles (haemorrhoids) - NHS](https://www.nhs.uk/conditions/piles-haemorrhoids/))
   - Táo bón ([Constipation - NHS](https://www.nhs.uk/conditions/constipation/))
   - Viêm ruột thừa ([Appendicitis - NHS](https://www.nhs.uk/conditions/appendicitis/))
3. **`than_kinh` (+4)**:
   - Động kinh ([Epilepsy - NHS](https://www.nhs.uk/conditions/epilepsy/))
   - Đột quỵ ([Stroke - NHS](https://www.nhs.uk/conditions/stroke/))
   - Liệt dây thần kinh mặt Bell ([Bell's palsy - NHS](https://www.nhs.uk/conditions/bells-palsy/))
   - Bệnh thần kinh ngoại biên ([Peripheral neuropathy - NHS](https://www.nhs.uk/conditions/peripheral-neuropathy/))
4. **`da` (+5)**:
   - Vảy nến ([Psoriasis - NHS](https://www.nhs.uk/conditions/psoriasis/))
   - Zona thần kinh ([Shingles - NHS](https://www.nhs.uk/conditions/shingles/))
   - Nấm móng ([Fungal nail infection - NHS](https://www.nhs.uk/conditions/fungal-nail-infection/))
   - Hắc lào / Nấm da ([Ringworm - NHS](https://www.nhs.uk/conditions/ringworm/))
   - Chốc lở ([Impetigo - NHS](https://www.nhs.uk/conditions/impetigo/))
5. **`tim_mach` (5)**:
   - Tăng huyết áp ([High blood pressure - NHS](https://www.nhs.uk/conditions/high-blood-pressure/))
   - Đau thắt ngực ([Angina - NHS](https://www.nhs.uk/conditions/angina/))
   - Suy tim ([Heart failure - NHS](https://www.nhs.uk/conditions/heart-failure/))
   - Rung nhĩ ([Atrial fibrillation - NHS](https://www.nhs.uk/conditions/atrial-fibrillation/))
   - Nhồi máu cơ tim ([Heart attack - NHS](https://www.nhs.uk/conditions/heart-attack/))
6. **`co_xuong_khop` (5)**:
   - Thoái hóa khớp ([Osteoarthritis - NHS](https://www.nhs.uk/conditions/osteoarthritis/))
   - Viêm khớp dạng thấp ([Rheumatoid arthritis - NHS](https://www.nhs.uk/conditions/rheumatoid-arthritis/))
   - Bệnh Gout ([Gout - NHS](https://www.nhs.uk/conditions/gout/))
   - Đau thần kinh tọa ([Sciatica - NHS](https://www.nhs.uk/conditions/sciatica/))
   - Loãng xương ([Osteoporosis - NHS](https://www.nhs.uk/conditions/osteoporosis/))
7. **`tiet_nieu` (4)**:
   - Nhiễm trùng đường tiết niệu ([Urinary tract infections (UTIs) - NHS](https://www.nhs.uk/conditions/urinary-tract-infections-utis/))
   - Sỏi thận ([Kidney stones - NHS](https://www.nhs.uk/conditions/kidney-stones/))
   - Viêm đài bể thận ([Kidney infection - NHS](https://www.nhs.uk/conditions/kidney-infection/))
   - Phì đại tuyến tiền liệt ([Enlarged prostate - NHS](https://www.nhs.uk/conditions/enlarged-prostate/))
8. **`noi_tiet` (4)**:
   - Đái tháo đường tuýp 2 ([Type 2 diabetes - NHS](https://www.nhs.uk/conditions/type-2-diabetes/))
   - Đái tháo đường tuýp 1 ([Type 1 diabetes - NHS](https://www.nhs.uk/conditions/type-1-diabetes/))
   - Suy giáp ([Underactive thyroid (hypothyroidism) - NHS](https://www.nhs.uk/conditions/underactive-thyroid-hypothyroidism/))
   - Cường giáp ([Overactive thyroid (hyperthyroidism) - NHS](https://www.nhs.uk/conditions/overactive-thyroid-hyperthyroidism/))
9. **`tai_mui_hong` (5)**:
   - Viêm xoang ([Sinusitis (sinus infection) - NHS](https://www.nhs.uk/conditions/sinusitis-sinus-infection/))
   - Viêm amidan ([Tonsillitis - NHS](https://www.nhs.uk/conditions/tonsillitis/))
   - Viêm tai ([Ear infections - NHS](https://www.nhs.uk/conditions/ear-infections/))
   - Viêm mũi dị ứng ([Allergic rhinitis - NHS](https://www.nhs.uk/conditions/allergic-rhinitis/))
   - Viêm thanh quản ([Laryngitis - NHS](https://www.nhs.uk/conditions/laryngitis/))
10. **`mat` (5)**:
    - Viêm kết mạc / Đau mắt đỏ ([Conjunctivitis - NHS](https://www.nhs.uk/conditions/conjunctivitis/))
    - Chắp / Lẹo mắt ([Stye - NHS](https://www.nhs.uk/conditions/stye/))
    - Khô mắt ([Dry eyes - NHS](https://www.nhs.uk/symptoms/dry-eyes/))
    - Tăng nhãn áp Glaucoma ([Glaucoma - NHS](https://www.nhs.uk/conditions/glaucoma/))
    - Đục thủy tinh thể ([Cataracts in adults - NHS](https://www.nhs.uk/conditions/cataracts/))
11. **`truyen_nhiem` (5)**:
    - Sốt xuất huyết Dengue ([Dengue - NHS](https://www.nhs.uk/conditions/dengue/))
    - Thủy đậu ([Chickenpox - NHS](https://www.nhs.uk/conditions/chickenpox/))
    - Sởi ([Measles - NHS](https://www.nhs.uk/conditions/measles/))
    - Viêm gan B ([Hepatitis B - NHS](https://www.nhs.uk/conditions/hepatitis-b/))
    - Tay chân miệng ([Hand, foot and mouth disease - NHS](https://www.nhs.uk/conditions/hand-foot-mouth-disease/))
12. **`tam_than` (5)**:
    - Trầm cảm ở người lớn ([Depression in adults - NHS](https://www.nhs.uk/mental-health/conditions/depression-in-adults/))
    - Rối loạn lo âu lan tỏa ([Generalised anxiety disorder (GAD) - NHS](https://www.nhs.uk/mental-health/conditions/generalised-anxiety-disorder-gad/))
    - Rối loạn hoảng sợ ([Panic disorder - NHS](https://www.nhs.uk/mental-health/conditions/panic-disorder/))
    - Rối loạn lưỡng cực ([Bipolar disorder - NHS](https://www.nhs.uk/mental-health/conditions/bipolar-disorder/))
    - Rối loạn ám ảnh cưỡng chế OCD ([Obsessive compulsive disorder (OCD) - NHS](https://www.nhs.uk/mental-health/conditions/obsessive-compulsive-disorder-ocd/))
13. **`san_phu_khoa` (4)**:
    - Nhiễm nấm âm đạo ([Thrush in men and women - NHS](https://www.nhs.uk/conditions/thrush-in-men-and-women/))
    - Viêm âm đạo do vi khuẩn ([Bacterial vaginosis - NHS](https://www.nhs.uk/conditions/bacterial-vaginosis/))
    - Đau bụng kinh ([Period pain - NHS](https://www.nhs.uk/symptoms/period-pain/))
    - Hội chứng buồng trứng đa nang ([Polyendocrine metabolic ovarian syndrome (PMOS) - NHS](https://www.nhs.uk/conditions/polyendocrine-metabolic-ovarian-syndrome-pmos/))
14. **`nhi` (4)**:
    - Viêm thanh khí phế quản cấp ở trẻ (Croup) ([Croup - NHS](https://www.nhs.uk/conditions/croup/))
    - Viêm tiểu phế quản ở trẻ ([Bronchiolitis - NHS](https://www.nhs.uk/conditions/bronchiolitis/))
    - Tinh hồng nhiệt ([Scarlet fever - NHS](https://www.nhs.uk/conditions/scarlet-fever/))
    - Hăm tã ([Nappy rash - NHS](https://www.nhs.uk/baby/caring-for-a-newborn/nappy-rash/))
