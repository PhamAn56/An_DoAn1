# PHASE2_HANDOFF — Task 11 SWRL Reasoning Integration (Awaiting Task 11 Review & Acceptance)

> **Trạng thái hiện tại:**
> - **Task 08 (Ontology Engineering & Reasoner Validation):** **ĐÃ NGHIỆM THU** trong phạm vi MVP (`ontology/cces_tbox_v1/generated/cces_tbox.owl`, `v1.0.0`, namespace `https://example.org/cces/ontology#`, SHA-256 `fbc98063017195aa6729044ef90aa8c11477ba72e08dddf199ee200c95cf7051`).
> - **Task 09 (LLM Information Extraction):** **ĐÃ NGHIỆM THU** trong phạm vi MVP (29/29 offline tests PASS; 8 điều khoản Gemini thực tế `gemini-3.6-flash`, 14 nghĩa vụ).
> - **Task 10 (Knowledge Graph Construction):** **ĐÃ NGHIỆM THU** trong phạm vi MVP (`CCES_Task10_Final_Review_v1.0.zip` đã kiểm tra độc lập bằng RDFLib; 22/22 tests PASS).
> - **Task 11 (SWRL Reasoning Integration):** **HOÀN THÀNH ACTUAL PELLET REASONING & 20/20 TESTS PASS**. Đang dừng tại **Task 11 Review & Acceptance**.
> - **Task 12 (Cost Engine & Parameter Binding):** Chưa bắt đầu.

---

## 1. Mã nguồn đã tạo & Tái sử dụng từ VieCCE (`src/core/step4_labeling.py`)
- **Kế thừa từ `src/core/step4_labeling.py` và `ontology/cces_tbox_v1/run_cces_reasoner_tests.py`:**
  - Nạp OWL vào `owlready2.World()` cô lập, gọi Reasoner trên `with onto:`, bắt `OwlReadyInconsistentOntologyError`, lưu RDF/XML và mở lại trong `World()` mới để xác nhận **inference persistence**, áp dụng chuẩn hóa `_PELLET_CLASSPATH` tương đối cho đường dẫn Unicode trên Windows.
  - **Không tái sử dụng** `CostComponent` singleton, 16 luật SWRL cũ, `sync_reasoner()` (HermiT) hay `calculate_accuracy()` đối chiếu `dataset.xlsx` cũ.
- **Module mới tại `src/reasoning/`:**
  - `src/reasoning/__init__.py`
  - `src/reasoning/service.py` — `ReasoningService` (gọi `sync_reasoner_pellet` thực tế, kiểm tra SHA-256 đầu vào/đầu ra, cấm preassigned cost types, phân tách `CLASSIFIED` / `UNRESOLVED` / `REJECTED_INCONSISTENT` / `FAILED`, xuất `inferred_kg_*.owl`, metadata, `classification_diagnostics_*.json`, `pellet_reasoner_*.log`).
  - `src/reasoning/run_pilot_reasoning.py` — Runner chạy Actual Pellet trên 3 Draft KG snapshots.
  - `tests/test_task11_reasoning.py` — Bộ **20 / 20 test PASS** (`12.995s`).
- **Sửa lỗi kỹ thuật tối thiểu phát hiện khi chạy Actual Pellet (trong `src/knowledge_graph/builder.py`):**
  - Đăng ký `AnyURI` (`xsd:anyURI`) cho `RegulatoryDocument.sourceURL` và `Decimal` (`xsd:decimal`) cho `officialFeeVND` / `frequencyPerYear` trong Owlready2 `0.47` (tránh lỗi Pellet inconsistency khi `sourceURL` bị serialize thành `xsd:string` và lỗi `ValueError` khi gán `Decimal`).
  - Đặt mặc định `ReasoningConfig.infer_data_property_values = False` (vì Owlready2 `0.47` lỗi parser `DATAPROPVAL` khi `provisionText` dài chứa dấu ngoặc/xuống dòng, trong khi C01–C03 chỉ suy luận `rdf:type` của `CostComponent`).

---

## 2. Kết quả Actual Pellet 2.3.1 trên 3 Draft KG Pilot (`tmp/task11_inferred_kg_pilot_03/`)
*(Chạy từ bản asserted đã sửa `xsd:anyURI` tại `tmp/task11_draft_kg_pilot_02/`, giữ nguyên `tmp/task10_draft_kg_pilot_01/` không ghi đè.)*

| Phiên bản (`version_id`) | Trạng thái Pellet | `CostComponent` | `AdministrativeCost` (C01) | `InvestmentCost` (C02) | `FeeCost` (C03) | `UNRESOLVED` | `inferred_graph_sha256` |
|---|---|---:|---:|---:|---:|---:|---|
| `V1_ND135` | `SUCCEEDED` (`CONSISTENT`) | 3 | 1 | 1 | 0 | 1 | `c94159b0...69574d7` |
| `V2_ND58_PRE` | `SUCCEEDED` (`CONSISTENT`) | 0 | 0 | 0 | 0 | 0 | `e92fb219...b72a817` |
| `V3_ND58_POST243` | `SUCCEEDED` (`CONSISTENT`) | 5 | 4 | 1 | 0 | 0 | `403c9f6f...0b98cf` |
| **Tổng Pilot thực tế** | **3/3 CONSISTENT** | **8** | **5** | **2** | **0** | **1** | — |

- **Khớp 100% với dự kiến trước Task 11**, xác nhận **bằng Actual Pellet 2.3.1** và **inference persistence** sau khi lưu/mở lại trong `World()` mới:
  - **`V1_ND135_2_8_2_0` (`UNRESOLVED`):** Thiếu `costBasisDocument`, `InvestmentAction` và `officialFeeVND` → không kích hoạt C01/C02/C03, không bịa mức phí giả định, không biến thành `No Cost`.
  - **`V1_ND135_2_7_6_0` (Shared `Mẫu số 04`):** Chỉ có `OBL_01` có `CostComponent` (`AdministrativeCost`); `OBL_02` và `OBL_03` không bị nhân bản và không bị coi là `No Cost`.
  - **`V2_ND58_PRE`:** `0` `CostComponent` do điều khoản `V2_ND58_3_15_1_0` thiếu context dẫn chiếu `Khoản 1 Điều 12` (bảo toàn trong diagnostics, không coi là `No Cost`).
  - **C03 (`FeeCost`) & Inconsistency (`REJECTED_INCONSISTENT`):** Pilot thực tế có `0` `FeeCost` vì chưa có `officialFeeVND`; luật `C03` (`officialFeeVND > 0`) và phát hiện xung đột disjointness (`REJECTED_INCONSISTENT`) đã được kiểm chứng bằng **Actual Pellet** trên fixture riêng tại `test_06` và `test_09`.

---

## 3. Giới hạn & Vấn đề chuyển sang Task 12 (Cost Engine & Parameter Binding)
1. **Trạng thái nháp (`DRAFT_PENDING_REVIEW`, `analyst_confirmed=false`):** Kết quả suy luận logic chưa thay thế xác nhận của Analyst (tách `Organization`/`Individual`, nhãn `Hybrid`, vai trò `Đơn vị quản lý lưới điện`, ngoại lệ PCCC/quy hoạch, `Khoản 1 Điều 12`, 2 điều khoản chưa trích xuất do HTTP 429).
2. **Phân bổ chi phí dùng chung (`V1_ND135_2_7_6_0`):** Cần xử lý quy tắc phân bổ chi phí chuẩn bị `Mẫu số 04` dùng chung và chi phí gửi thông báo tới 3 cơ quan ở Task 12.
3. **`UNRESOLVED` (`V1_ND135_2_8_2_0`):** Chưa có loại chi phí định lượng cho đến khi bổ sung căn cứ hồ sơ/phí hoặc quy tắc xử lý ở Task 12/14.
4. **Không tạo `CostEstimate` trong Task 11:** Toàn bộ 3 inferred OWL đều có `0` `CostEstimate` và `0` chi phí tính toán.
