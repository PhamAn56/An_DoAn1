# PHASE2_HANDOFF — Task 12 Compliance Cost Engine & Parameter Binding (Awaiting Task 12 Review & Acceptance)

> **Trạng thái hiện tại:**
> - **Task 08 (Ontology Engineering):** **ĐÃ NGHIỆM THU MVP** (`cces_tbox.owl` v1.0.0, SHA-256 `fbc98063017195aa6729044ef90aa8c11477ba72e08dddf199ee200c95cf7051`).
> - **Task 09 (LLM Extraction):** **ĐÃ NGHIỆM THU MVP** (`29/29` offline tests PASS; 8 điều khoản Gemini thực tế `gemini-3.6-flash`).
> - **Task 10 (KG Construction):** **ĐÃ NGHIỆM THU MVP** (`22/22` tests PASS; 3 isolated Draft KGs).
> - **Task 11 (SWRL Reasoning Integration):** **ĐÃ NGHIỆM THU MVP** (checkpoint `39f416e`; Actual Pellet 2.3.1 `3/3 CONSISTENT`, `5 AdministrativeCost`, `2 InvestmentCost`, `0 FeeCost`, `1 UNRESOLVED`, `20/20` tests PASS).
> - **Task 12 (Compliance Cost Engine & Parameter Binding):** **HOÀN THÀNH IMPLEMENTATION, AUDIT FIXES (P01–P09), 14/14 TESTS PASS & TECHNICAL PREVIEW (`pilot_02`)**. Đang dừng tại **Task 12 Final Acceptance**.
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
- `tests/test_task12_cost_engine.py` — Bộ **14 hàm test (`unittest`) PASS** (`3.894s`), bao phủ toàn bộ 32 kịch bản cốt lõi và các failure-case regression cho **P01–P06** (empty confirmed KG không trả `No Cost`, không cộng gộp per-entity khác phạm vi áp dụng, provenance & conflict check cho KG-native `officialFeeVND`/`frequencyPerYear`, validation `allocation_rules`, `ParameterConfiguration` deep-frozen + canonical SHA-256, cross-file `analysis_run_id`/hash/target_uri/disjoint-class/formula/currency integrity).
- `requirements-cces.txt` & `README.md` — Bổ sung manifest phụ thuộc tối thiểu đã kiểm chứng (`owlready2==0.47`, `rdflib==7.6.0`, `openpyxl==3.1.5`, `jsonschema==4.17.3`, `python-dotenv==1.2.4`) và hướng dẫn chạy test kèm điều kiện dữ liệu cục bộ.

---

## 3. Kết quả Actual Pilot Technical Preview (`tmp/task12_cost_engine_pilot_02/`, `PREVIEW_UNCONFIRMED` — KHÔNG phải kết quả chính thức)
*(Bảo toàn nguyên vẹn `tmp/task12_cost_engine_pilot_01/`; không chạy lại Gemini hay Pellet.)*

| Phiên bản | Mode | `result_status` | Số `CostEstimate` | Component-level estimates (`VND`) | Tổng hợp (`comparable_subtotals` / `non_aggregatable`) |
|---|---|---|---:|---|---|
| `V1_ND135` | `TECHNICAL_PREVIEW` | `Partial` | 1 | `V1_ND135_2_7_6_0__OBL_01`: `320,000` (`PER_EVENT_PER_ENTITY`, `ALLOCATION_REQUIRED`) | `comparable_subtotals = {}`; `1` khoản `non_aggregatable` (`320,000`) |
| `V2_ND58_PRE` | `TECHNICAL_PREVIEW` | `Insufficient Data` | 0 | *(rỗng — thiếu context `Khoản 1 Điều 12`, không phải `No Cost`)* | `comparable_subtotals = {}` |
| `V3_ND58_POST243` | `TECHNICAL_PREVIEW` | `Partial` | 2 | `V3_ND58_3_17_0_0__OBL_01`: `480,000`; `V3_ND58_3_15_1_0__OBL_01`: `180,000` (`PER_EVENT_PER_ENTITY`) | `comparable_subtotals = {}`; **không cộng thành `660,000 VND`** do khác điều kiện áp dụng (`2` khoản `non_aggregatable`) |

---

## 4. Hạn chế còn tồn tại & Chuẩn bị Input cho Task 13 (Reporting & Traceability)
1. **Dữ liệu đầu vào cho Task 13:** Mỗi `CalculationRun` xuất `calculated_kg_<version>_<run>.owl` (chứa `CostEstimate`, `CostParameter`, `calculationFormula`, `calculationRunId`, `knowledgeRevisionId`, `calculationStatus`, `calculationBasis`, `formulaVersion`) và `calculation_summary_<version>_<run>.json` (chứa `estimates[]`, `parameter_snapshots[]`, `aggregation`, `component_diagnostics[]`, `preserved_non_component_cases`).
2. **Hạn chế chưa giải quyết (giữ trung thực, không tự bịa số liệu):**
   - Toàn bộ 3 phiên bản pilot đều đang `DRAFT_PENDING_REVIEW` (`analyst_confirmed=false`).
   - Thiếu `frequency_per_year` (`Unknown`) và `affected_entities` (`Unknown`) trong `Cost_Parameters` → chỉ đạt mức `PER_EVENT_PER_ENTITY` cho 3 `AdministrativeCost`, chưa đạt `ANNUAL_POPULATION`.
   - Thiếu `investment_amount` (`Unknown`) cho 2 `InvestmentCost` (`V1_ND135_2_7_4_0`, `V3_ND58_3_10_5_c`) và thiếu hàng tham số cho `V3_ND58_3_15_456_0`.
   - Chưa có quy tắc phân bổ được phê duyệt cho `Mẫu số 04` dùng chung tại `V1_ND135_2_7_6_0` (`ALLOCATION_REQUIRED`).
