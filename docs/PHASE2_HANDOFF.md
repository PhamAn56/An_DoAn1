# PHASE2_HANDOFF — Task 12 Compliance Cost Engine & Parameter Binding (Awaiting Task 12 Review & Acceptance)

> **Trạng thái hiện tại:**
> - **Task 08 (Ontology Engineering):** **ĐÃ NGHIỆM THU MVP** (`cces_tbox.owl` v1.0.0, SHA-256 `fbc98063017195aa6729044ef90aa8c11477ba72e08dddf199ee200c95cf7051`).
> - **Task 09 (LLM Extraction):** **ĐÃ NGHIỆM THU MVP** (`29/29` offline tests PASS; 8 điều khoản Gemini thực tế `gemini-3.6-flash`).
> - **Task 10 (KG Construction):** **ĐÃ NGHIỆM THU MVP** (`22/22` tests PASS; 3 isolated Draft KGs).
> - **Task 11 (SWRL Reasoning Integration):** **ĐÃ NGHIỆM THU MVP** (checkpoint `39f416e`; Actual Pellet 2.3.1 `3/3 CONSISTENT`, `5 AdministrativeCost`, `2 InvestmentCost`, `0 FeeCost`, `1 UNRESOLVED`, `20/20` tests PASS).
> - **Task 12 (Compliance Cost Engine & Parameter Binding):** **HOÀN THÀNH IMPLEMENTATION, TESTING & TECHNICAL PREVIEW**. Đang dừng tại **Task 12 Review & Acceptance**.
> - **Task 13 (Reporting & Traceability):** Chưa bắt đầu.

---

## 1. Công thức kế thừa VieCCE & Phạm vi định lượng MVP
Kế thừa **VieCCE — Section 3.5 (Rule-based Compliance Cost Calculation, Equations 7–10 & Algorithm 1)** cùng `src/core/step5_store.py` và `src/core/step6_calculate.py`:
- **Equation (7):** `C_admin = (t_prep + t_travel) * w + C_service`
- **Equation (8):** `C_unit = (C_admin + C_fee) * f + C_investment` *(phạm vi MVP: `AdministrativeCost`, `InvestmentCost`, `FeeCost`; giữ `LegalRiskCost` và `InformalCost` trong Ontology nhưng không định lượng và không tự tạo giá trị)*
- **Equation (9):** `C_annual = N * C_unit`
- **Equation (10):** `C_total = sum(C_annual)` *(chỉ cộng gộp trong cùng `version_id` và cùng `calculation_basis`/`time_basis`; tuyệt đối không cộng V1 + V2 + V3 và không nhân `InvestmentCost` một lần với tần suất hằng năm `f`)*
- **Chính sách số học:** Sử dụng `Decimal` cho mọi phép tính trung gian (không dùng `float` tiền tệ), làm tròn cuối kỳ bằng `ROUND_HALF_UP` về đồng nguyên (`Decimal('1')`), lưu `xsd:decimal` trong OWL.

---

## 2. Mã nguồn Task 12 (`src/cost_engine/`)
- `src/cost_engine/parameters.py` — `WorkbookParameterLoader` (đọc read-only 56 bản ghi `Cost_Parameters` từ `Legal_Compliance_Dataset_v2.xlsx`, giữ `Unknown` = `None` tách biệt với số `0`), `ParameterConfiguration` & `ParameterValueSpec` (binding theo `target_uri` và `parameter_key` khớp ERD Phase 1), `validate_parameter_configuration()` (kiểm tra đơn vị, tiền tệ, không âm, phát hiện xung đột tham số).
- `src/cost_engine/engine.py` — `CostEngineService`:
  - **Knowledge Review Gate:** Chế độ `PRODUCTION` từ chối mọi Draft KG chưa `CONFIRMED` / `analyst_confirmed=True` (`ReviewGateError`); chế độ `TECHNICAL_PREVIEW` gắn nhãn `PREVIEW_UNCONFIRMED` rõ ràng cho mọi output.
  - **Bốn trạng thái `result_status`:** `Complete`, `Partial`, `No Cost`, `Insufficient Data` (tách biệt khỏi `execution_status`; không tạo `CostEstimate` placeholder giá trị `0`).
  - **Snapshot tham số bất biến theo `CalculationRun`:** Tạo `ParamSnap_<version>_<run>_<hash>` và `Est_<version>_<run>_<hash>` riêng cho mỗi lần chạy (không dùng `GlobalParam_2026` mutable), truy vết đầy đủ `CostEstimate → CostComponent → Procedure → LegalProvision → RegulatoryDocument` và `CostEstimate → CostParameter`.
- `src/cost_engine/run_pilot_preview.py` — Runner chạy Technical Preview trên 3 Inferred KG Task 11 (`tmp/task11_inferred_kg_pilot_03/` → `tmp/task12_cost_engine_pilot_01/`).
- `tests/test_task12_cost_engine.py` — Bộ **8 hàm test (bao phủ toàn bộ 32 kịch bản bắt buộc) PASS** (`2.562s`).

---

## 3. Kết quả Actual Pilot Technical Preview (`PREVIEW_UNCONFIRMED` — KHÔNG phải kết quả chính thức)
Chạy tại `tmp/task12_cost_engine_pilot_01/` (đã gitignore, sử dụng tham số có căn cứ từ sheet `Cost_Parameters` cho các điều khoản có đúng 1 `CostComponent` đã phân loại):

| Phiên bản | Mode | `result_status` | Số `CostEstimate` | Tổng theo cơ sở tính (`VND`) | Các trường hợp chưa định lượng / cảnh báo |
|---|---|---|---:|---|---|
| `V1_ND135` | `TECHNICAL_PREVIEW` | `Partial` | 1 | `PER_EVENT_PER_ENTITY\|PER_EVENT`: `320,000` (`V1_ND135_2_7_6_0__OBL_01`) | `V1_ND135_2_7_6_0` gắn `ALLOCATION_REQUIRED` (`Mẫu số 04` dùng chung `OBL_01..03`) + thiếu `f, N`; `V1_ND135_2_7_4_0` thiếu `investment_amount` (`Unknown`); `V1_ND135_2_8_2_0` `UNRESOLVED`; `V1_ND135_1_3_1_0` `FAILED` |
| `V2_ND58_PRE` | `TECHNICAL_PREVIEW` | `Insufficient Data` | 0 | *(rỗng — không có `CostEstimate`)* | `V2_ND58_3_15_1_0` bị chặn thiếu context `Khoản 1 Điều 12` (không coi là `No Cost`) |
| `V3_ND58_POST243` | `TECHNICAL_PREVIEW` | `Partial` | 2 | `PER_EVENT_PER_ENTITY\|PER_EVENT`: `660,000` (`V3_ND58_3_17_0_0`: `480,000` + `V3_ND58_3_15_1_0`: `180,000`) | Thiếu `f, N`; `V3_ND58_3_10_5_c` thiếu `investment_amount` (`Unknown`); `V3_ND58_3_15_456_0` (`OBL_01`, `OBL_04`) thiếu dòng `Cost_Parameters`; `V3_ND58_5_34a_0_0` `NOT_EXECUTED` |

---

## 4. Hạn chế còn tồn tại & Chuẩn bị Input cho Task 13 (Reporting & Traceability)
1. **Dữ liệu đầu vào cho Task 13:** Mỗi `CalculationRun` xuất `calculated_kg_<version>_<run>.owl` (chứa `CostEstimate`, `CostParameter`, `calculationFormula`, `calculationRunId`, `knowledgeRevisionId`, `calculationStatus`, `calculationBasis`, `formulaVersion`) và `calculation_summary_<version>_<run>.json` (chứa `estimates[]`, `parameter_snapshots[]`, `aggregation`, `component_diagnostics[]`, `preserved_non_component_cases`).
2. **Hạn chế chưa giải quyết (giữ trung thực, không tự bịa số liệu):**
   - Toàn bộ 3 phiên bản pilot đều đang `DRAFT_PENDING_REVIEW` (`analyst_confirmed=false`).
   - Thiếu `frequency_per_year` (`Unknown`) và `affected_entities` (`Unknown`) trong `Cost_Parameters` → chỉ đạt mức `PER_EVENT_PER_ENTITY` cho 3 `AdministrativeCost`, chưa đạt `ANNUAL_POPULATION`.
   - Thiếu `investment_amount` (`Unknown`) cho 2 `InvestmentCost` (`V1_ND135_2_7_4_0`, `V3_ND58_3_10_5_c`) và thiếu hàng tham số cho `V3_ND58_3_15_456_0`.
   - Chưa có quy tắc phân bổ được phê duyệt cho `Mẫu số 04` dùng chung tại `V1_ND135_2_7_6_0` (`ALLOCATION_REQUIRED`).
