# Ánh xạ kiến thức môn Hệ chuyên gia sang mã nguồn ExpertMed

## 1. Bảng ánh xạ khái niệm môn học -> File / Hàm

| Khái niệm môn Hệ chuyên gia | Tệp / Hàm tương ứng trong dự án | Vai trò chính |
|---|---|---|
| **Cơ sở tri thức tách khỏi động cơ suy diễn** | Thư mục `knowledge/` (`config.json`, `symptoms.json`, `base_frames.json`, `red_flags.json`, `knowledge/<nhom>/*.json`) và [knowledge_loader.py](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/app/knowledge_loader.py) | Lưu 100% bệnh, triệu chứng, luật ngoài JSON; code không viết cứng bệnh hay luật. |
| **Bộ nhớ làm việc (Working Memory)** | [working_memory.py](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/app/working_memory.py) (`WorkingMemory`, `FactState`, `InferenceTraceStep`) | Lưu trạng thái `CF` của triệu chứng, fact trung gian, bệnh, danh sách câu đã hỏi và vết suy diễn. |
| **Luật sản xuất (Production Rules)** | [schemas.py](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/app/schemas.py) (`ProductionRule`) và `knowledge/<nhom>/rules.json` | Biểu diễn `IF (all, any, not) THEN (intermediate/disease)` kèm `cf`, `role` (`core`/`support`/`negative`), `priority`, `source`, `evidence`. |
| **Khung (Frame) & Kế thừa `is_a`** | [knowledge_loader.py](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/app/knowledge_loader.py) (`resolve_all_frames`), `base_frames.json`, `diseases.json` | Kế thừa giá trị mặc định/cha (`department`, `risk_level`, `source`) và gộp danh sách (`care_advice`, `danger_signs_urgent`, `danger_signs_emergency`). |
| **Suy diễn tiến (Forward Chaining)** | [inference_engine.py](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/app/inference_engine.py) (`compute_dependency_levels`, `forward_chain`) | Phân tầng DAG, `reset_inferred()` chống cộng đôi, mỗi luật bắn tối đa 1 lần, bắt buộc có luật `core` mới xuất bệnh. |
| **Suy diễn lùi (Backward Chaining)** | [inference_engine.py](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/app/inference_engine.py) (`backward_next_question`, `find_missing_symptom_for_goal`) | Chọn mỗi lần 1 triệu chứng chưa hỏi, ưu tiên triệu chứng phân biệt 2 bệnh đầu, dừng khi `CF1 >= 0.8` & `CF1 - CF2 >= 0.2` hoặc đủ 10 câu. |
| **Giải quyết xung đột (Conflict Resolution)** | [inference_engine.py](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/app/inference_engine.py) (`resolve_conflict`) | Xếp thứ tự tất định: `priority` -> `specificity` -> `|cf|` -> `id`. |
| **Hệ số tin cậy CF (Certainty Factor)** | [inference_engine.py](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/app/inference_engine.py) (`combine_cf`, `evaluate_rule_premise`) | Kết hợp hai CF cùng dấu / trái dấu (công thức Shortliffe-Buchanan), ngưỡng tiền đề `> 0.2`. |
| **Bộ giải thích (Explanation Engine)** | [explainer.py](file:///e:/CaNhan/VoNhatHuy_Namba/HECHUYENGIA/ExpertMed/app/explainer.py) (`build_explanation`) | Giải thích từng bước bắn luật theo vai trò (`luật lõi`, `luật phụ`, `luật loại trừ`, `luật trung gian`), kèm nguồn trích. |

## 2. Khác biệt so với dự án tham khảo `_reference/HealthMate` và 5 lỗi đã khắc phục
1. **Không viết cứng bệnh/luật trong code**: `HealthMate` gắn logic vào code; `ExpertMed` tách hoàn toàn sang `knowledge/*.json` và nạp động thư mục nhóm.
2. **Sửa lỗi phủ định theo mệnh đề**: tránh nhận nhầm `"tôi không sốt nhưng ho"` thành phủ định cả `"ho"`, và xử lý ngoại lệ `"không ngủ được"` -> `mat_ngu (+1.0)`.
3. **Sửa lỗi khớp từ con & không dấu**: chỉ dùng khớp không dấu khi đầu vào không có dấu tiếng Việt (tránh `"họ nói chuyện"` -> `ho`), dùng word-boundary và chặn thành ngữ `"sốt ruột"`.
4. **Chống cộng điểm lặp & phân biệt `core`/`support`**: `reset_inferred()` trước mỗi lượt chạy tiến, chia vai trò `core` / `support` / `negative` để triệu chứng chung (`sốt`, `buồn nôn`, `mệt mỏi`...) không tự kết luận bệnh nhóm khác.
5. **Tách cảnh báo 2 mức & kiểm toán tri thức**: tách `danger_signs_emergency` (115) và `danger_signs_urgent` (khám sớm), kiểm tra tự động `evidence`, chu trình DAG và đường kích hoạt `core`.
