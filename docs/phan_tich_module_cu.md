# Phân tích module tham khảo HealthMate

Tài liệu này phân tích các module cốt lõi trong `_reference/HealthMate` (`symptom_extractor.py`, `production_rules.py`, `semantic_graph.py`, `ontology.py`, `main.py`) để làm cơ sở thiết kế hệ chuyên gia mới (lưu tri thức trong `knowledge/*.json`, không dùng Supabase, không viết cứng bệnh/luật trong code).

---

## 1. Luồng xử lý hiện tại

Luồng xử lý chính tại endpoint `POST /consult` trong `main.py`:

1. **Nhận văn bản đầu vào**: Nhận `ConsultRequest.symptoms` (chuỗi 3–2000 ký tự).
2. **Trích xuất triệu chứng (`extract_symptom_ids`)**:
   - Chuyển chữ thường, loại bỏ dấu câu `[,\.!?;]+`.
   - Duyệt tuần tự `SYMPTOM_KEYWORD_MAP` và kiểm tra `kw in text_lower` (khớp chuỗi con, không tách từ, không xử lý phủ định, không hỗ trợ tiếng Việt không dấu).
   - Nếu không tìm thấy triệu chứng nào (`[]`): trả về ngay kết quả `Fallback` (`Khoa Nội tổng quát`, `confidence = 50`).
3. **Suy diễn bằng luật sản xuất (`_rule_engine.infer`)**:
   - Đưa danh sách `symptom_ids` vào `WorkingMemory`.
   - `fire()` duyệt toàn bộ 40 luật trong `ProductionRuleEngine.rules`. Với mỗi luật, đếm số điều kiện khớp (`require_all=False`, tức chỉ cần khớp ít nhất 1 triệu chứng trong `conditions`).
   - Tính `effective_confidence = int(rule.confidence * (matched / len(conditions)))`, loại bỏ nếu `< 20`.
   - Giải quyết xung đột (Conflict Resolution) bằng cách sắp xếp giảm dần theo: `(match_ratio, priority, effective_confidence)`, lấy top 3.
4. **Tìm kiếm trên đồ thị ngữ nghĩa (`_graph.semantic_search`)**:
   - Với mỗi `symptom_id`, tìm các cạnh `TREATED_BY` hướng tới node `DEPARTMENT`, cộng dồn `weight`.
   - Xếp hạng chuyên khoa theo tổng trọng số giảm dần, lấy tối đa 5 khoa kèm danh sách bác sĩ (`WORKS_IN`) và khoa liên quan (`RELATED_TO`).
5. **Hợp nhất kết quả (`_build_consult_response`)**:
   - Ưu tiên theo thứ tự: **Production Rules > Semantic Graph > Fallback**.
   - Ánh xạ tên khoa qua `_map_to_db_dept` để khớp với danh sách khoa trong DB/chuẩn.
   - Lấy tối đa 3 bác sĩ thuộc khoa đó (ưu tiên bác sĩ từ DB trước).

---

## 2. Cấu trúc dữ liệu

| Module | Cấu trúc dữ liệu chính | Mô tả |
|---|---|---|
| `symptom_extractor.py` | `SYMPTOM_KEYWORD_MAP: List[Tuple[List[str], str]]` | Danh sách cặp `(danh_sách_từ_khóa, symptom_id)` viết cứng trong code. |
| `production_rules.py` | `ProductionRule` | `id`, `name`, `conditions: List[str]`, `department`, `confidence`, `priority`, `advice`, `secondary`. |
| `production_rules.py` | `WorkingMemory` | `facts: List[str]` lưu danh sách `symptom_id` đã nhận dạng; có hàm `match_conditions(conditions, require_all=False)`. |
| `production_rules.py` | `RuleFiring` | Lưu luật được kích hoạt cùng `matched_count`, `total_conditions`, `effective_confidence`, `match_ratio`. |
| `semantic_graph.py` | `Node`, `Edge`, `SemanticGraph` | Đồ thị có hướng có trọng số. `NodeType` (`SYMPTOM`, `DEPARTMENT`, `DOCTOR`, `DISEASE`), `RelationType` (`HAS_SYMPTOM`, `TREATED_BY`, `WORKS_IN`, `SPECIALIZES_IN`, `RELATED_TO`, `INDICATES`, `MANAGED_BY`). Lưu danh sách kề `_adj` và nghịch `_radj`. |
| `ontology.py` | `BodySystem`, `Severity`, `SymptomCategory` (Enum); `SymptomEntity`, `DepartmentEntity`, `DoctorEntity`, `DiseaseEntity`; `MedicalOntology` | Định nghĩa mô hình thực thể y tế và phân cấp chuyên khoa (`DEPT_HIERARCHY`). **Lưu ý:** `ontology.py` hiện không được import hay sử dụng trong `main.py`. |
| `main.py` | `ConsultRequest`, `DoctorInfo`, `ConsultResponse`, `SymptomDebugResponse` | Các Pydantic schema cho API FastAPI. |

---

## 3. Thống kê số luật và số từ khóa (bản tĩnh trong code)

- **Số luật (`build_medical_rules()` trong `production_rules.py`)**: **40 luật** (từ `R001` đến `R201` / `R128`).
- **Số nhóm triệu chứng (`SYMPTOM_KEYWORD_MAP` trong `symptom_extractor.py`)**: **76 nhóm** (`76` `symptom_id` duy nhất).
- **Số từ khóa nhận dạng**: **631 từ khóa** (trong đó có **627 từ khóa duy nhất**, có một số từ khóa trùng như `"không ngủ được"`, `"đánh trống ngực"`, `"phát ban"`, `"ban đỏ khắp người"`).
- **Đồ thị ngữ nghĩa (`build_semantic_graph()` trong `semantic_graph.py`)**: **90 nodes** (14 khoa, 56 triệu chứng, 20 bác sĩ) và **200 edges**.

*(Ngoài ra hệ thống cũ có `load_dynamic_keywords`, `load_dynamic_rules`, `load_dynamic_graph_nodes` để nạp thêm từ Supabase, nhưng hệ mới sẽ bỏ Supabase và chuyển sang `knowledge/*.json`.)*

---

## 4. Kết quả chạy thử 5 câu mẫu trên module cũ

Chạy trực tiếp `extract_symptom_ids`, `ProductionRuleEngine.infer` và `SemanticGraph.semantic_search` trên code tham khảo (không sửa đổi code):

| STT | Câu đầu vào | Triệu chứng trích xuất (`extracted_symptoms`) | Kết quả Production Rules (`infer`) | Kết quả Semantic Graph (Top 3) | Nhận xét / Lỗi phát hiện |
|---|---|---|---|---|---|
| 1 | `"tôi không bị sốt, không ho"` | `["sot"]` | **Khoa Nhi** (`42%`), khớp 1/2 luật `"Sốt + quấy khóc → Nhi khoa"`, khuyên hạ sốt bằng paracetamol | `Khoa Nội tổng quát` (`0.7`) | **Lỗi phủ định**: bắt nhầm `"sốt"` dù người dùng nói `"không bị sốt"`. Từ `"ho"` không được nhận dạng vì thiếu từ khóa đơn lẻ. |
| 2 | `"tôi đang đói"` | `["non"]` | **Khoa Tiêu hóa** (`28%`), khớp 1/3 luật `"Đau bụng + buồn nôn + nôn → Tiêu hóa"`, khuyên nhịn ăn 4-6 tiếng | `Khoa Tiêu hóa` (`0.8`) | **Lỗi khớp chuỗi con (substring)**: từ khóa `"ói"` trong nhóm `non` khớp nhầm vào chữ `"ói"` bên trong từ `"đói"`. |
| 3 | `"tôi hay giật mình"` | `["co_giat"]` | **Khoa Thần kinh** (`95%`), khớp 1/1 luật `"Co giật → Thần kinh"`, cảnh báo `"GỌI CẤP CỨU NGAY (115)"` | `Khoa Thần kinh` (`0.98`) | **Lỗi khớp từ mơ hồ / chuỗi con**: từ khóa `"giật"` quá ngắn, khớp nhầm `"giật mình"` thành `"co giật"` và báo cấp cứu sai. |
| 4 | `"toi bi dau dau"` | `[]` | `None` (rơi về Fallback Nội tổng quát 50%) | `[]` | **Lỗi không hỗ trợ không dấu**: không chuẩn hóa/bỏ dấu tiếng Việt nên không nhận dạng được `"dau dau"`. |
| 5 | `"tôi chỉ bị chóng mặt"` | `["chong_mat"]` | **Khoa Thần kinh** (`42%`), khớp 1/2 luật `"Đau đầu + chóng mặt → Thần kinh"` | `Khoa Thần kinh` (`0.8`), `Khoa Tai Mũi Họng` (`0.5`) | **Lỗi suy diễn khớp thiếu điều kiện**: chỉ có 1 triệu chứng nhưng vẫn kích hoạt luật cần 2 điều kiện (`dau_dau` + `chong_mat`) vì `require_all=False`. |

---

## 5. Phần tái sử dụng và phần viết lại cho hệ mới

### Phần có thể tái sử dụng (ý tưởng / cấu trúc)
- **Khung API FastAPI** (`main.py`): Cách tổ chức endpoint `/consult`, `/consult/debug`, `/health`, CORS middleware và các Pydantic model đầu vào/ra.
- **Ý tưởng `WorkingMemory` & `RuleFiring`** (`production_rules.py`): Cách tách riêng bộ nhớ làm việc, kết quả kích hoạt luật và cơ chế giải quyết xung đột theo tỷ lệ khớp, độ ưu tiên, độ tin cậy.
- **Mô hình Ontology** (`ontology.py`): Các khái niệm `BodySystem`, `Severity`, `SymptomEntity`, `DiseaseEntity` làm gợi ý thiết kế schema dữ liệu y khoa chuẩn.
- **Một phần từ điển triệu chứng & chuyên khoa**: Có thể tham khảo danh mục ID triệu chứng và lời khuyên chăm sóc ban đầu (sau khi kiểm duyệt nguồn y khoa và loại bỏ kê liều thuốc).

### Phần cần viết lại hoàn toàn
1. **Tách tri thức khỏi code sang `knowledge/*.json`**:
   - Module cũ viết cứng toàn bộ từ khóa, luật, đồ thị trong Python (và phụ thuộc Supabase). Hệ mới phải đưa toàn bộ bệnh, triệu chứng, từ khóa, luật suy diễn, nguồn tài liệu (`source`, `status: draft | verified`) ra file JSON.
2. **Bộ trích xuất triệu chứng (`symptom_extractor`)**:
   - Khớp theo **ranh giới từ / cụm từ**, không dùng `kw in text` thô (tránh lỗi `"đói"` → `"ói"`, `"giật mình"` → `"giật"`).
   - Hỗ trợ **xử lý phủ định** (`không`, `không bị`, `chưa`, `hết`, `đỡ`...).
   - Hỗ trợ **tiếng Việt không dấu** (chuẩn hóa bỏ dấu hoặc đối chiếu song song có dấu / không dấu).
3. **Động cơ suy diễn (`inference engine`)**:
   - Đổi mục tiêu từ *ánh xạ chuyên khoa + gợi ý bác sĩ* sang *chẩn đoán bệnh tham khảo + mức độ khẩn cấp / dấu hiệu cấp cứu + khoa nên khám + hướng chăm sóc* (không kê liều thuốc, luôn kèm cảnh báo chỉ mang tính tham khảo).
   - Xử lý chặt chẽ điều kiện `AND` / ngưỡng tối thiểu, hỗ trợ **suy diễn tiến + suy diễn lùi (hỏi thêm triệu chứng)** và **giải thích đường suy diễn** rõ ràng thay vì chỉ lấy 1 luật khớp một phần.
   - Bỏ `supabase_loader.py` và phần gợi ý bác sĩ cụ thể.
