# PHASE2_HANDOFF — Task 13 KG Query, Traceability & Reporting (Awaiting Task 13 Review & Acceptance)

> **Trạng thái hiện tại:**
> - **Task 08 (Ontology Engineering):** **ĐÃ NGHIỆM THU MVP** (`cces_tbox.owl` v1.0.0, SHA-256 `fbc98063017195aa6729044ef90aa8c11477ba72e08dddf199ee200c95cf7051`).
> - **Task 09 (LLM Extraction):** **ĐÃ NGHIỆM THU MVP** (`29/29` offline tests PASS; 8 điều khoản Gemini thực tế `gemini-3.6-flash`).
> - **Task 10 (KG Construction):** **ĐÃ NGHIỆM THU MVP** (`22/22` tests PASS; 3 isolated Draft KGs).
> - **Task 11 (SWRL Reasoning):** **ĐÃ NGHIỆM THU MVP** (`39f416e`; Actual Pellet 2.3.1 `3/3 CONSISTENT`, `20/20` tests PASS).
> - **Task 12 (Cost Engine & Parameter Binding):** **ĐÃ NGHIỆM THU MVP** (`c3657e2`; `14/14` tests PASS; đã áp dụng thêm 3 chỉnh sửa tối thiểu Mục 4 cho Reporting: yêu cầu `scope_complete=True` cho `Complete`/`confirmed_population_aggregates` và gắn `ALLOCATION_NOT_IMPLEMENTED` khi rule đã duyệt nhưng chưa tách tham số).
> - **Task 13 (KG Query, Traceability & Reporting):** **HOÀN THÀNH IMPLEMENTATION, ACTUAL PILOT REPORTING & 6/6 TEST SUITE PASS**. Đang dừng tại **Task 13 Review & Acceptance**.
> - **Task 14 (Django Backend & SQLite Integration):** Chưa bắt đầu.

---

## 1. Mã nguồn Task 13 (`src/reporting/`) & Phần kế thừa VieCCE
- **Kế thừa từ `src/core/step7_8_report_traceability.py`, `demo_sparql.py`, `demo_chay_query.py`:** Tái sử dụng mẫu truy vấn SPARQL trên RDF Graph, duyệt chuỗi `CostEstimate → CostComponent ← Procedure → LegalProvision ← RegulatoryDocument`, trích xuất `calculationFormula` và tạo báo cáo truy vết; loại bỏ hoàn toàn legacy `viecce.owl`, mặc định `f=1`/`0 VND`, ground-truth annotation và báo cáo accuracy trong module nghiệp vụ.
- **Các module mới tại `src/reporting/`:**
  - `src/reporting/__init__.py` — Export công khai.
  - `src/reporting/sparql_queries.py` — `SPARQLQueryService` (RDFLib SPARQL với `PREFIX cces: <https://example.org/cces/ontology#>` và `initBindings` cố định an toàn; truy vấn `RegulatoryDocument`, `LegalProvision`, `CostComponent`, `CostEstimate`, và `trace_cost_estimate()` đầy đủ kèm `missing_links[]`).
  - `src/reporting/graph_explorer.py` — `GraphExplorerBuilder` (xuất Cytoscape.js JSON `{nodes, edges, metadata, warnings}`, lọc bỏ TBox/RDF list/SWRL atoms/blank nodes, đảm bảo unique node/edge IDs và 0 dangling edges).
  - `src/reporting/service.py` — `ReportingService` & `ReportInputRef` (kiểm tra tính toàn vẹn SHA-256 của calculated OWL, canonical `parameter_config_snapshot_sha256`, `version_id`, `calculation_run_id`, `analysis_run_id`, `formula_version`; xuất JSON report, Dashboard Data Contract cho Task 17, và UTF-8 CSV có chống CSV formula injection `sanitize_csv_cell()`).
  - `src/reporting/run_pilot_reporting.py` — Runner chạy Reporting, Traceability & Graph Explorer trên 3 kết quả Task 12 (`tmp/task12_cost_engine_pilot_02/` → `tmp/task13_reporting_pilot_01/`).
  - `tests/test_task13_reporting.py` — Bộ **6 hàm test (`unittest`) PASS** (`5.270s`, bao phủ toàn bộ 30 kịch bản yêu cầu).

---

## 2. Kết quả Actual Pilot Reporting (`tmp/task13_reporting_pilot_01/`, `PREVIEW_UNCONFIRMED`)
| Phiên bản | `result_status` | `CostEstimate` truy vết | Số tiền (`VND`, `PER_EVENT_PER_ENTITY`) | `comparable_subtotals` | Graph Explorer (`nodes` / `edges`) | Export |
|---|---|---:|---|---|---|---|
| `V1_ND135` | `Partial` | `1` (`trace_complete=True`) | `2.7.6.0`: `320,000` (`ALLOCATION_REQUIRED`) | `{}` | `36` / `51` | JSON, CSV, Graph JSON |
| `V2_ND58_PRE` | `Insufficient Data` | `0` | *(rỗng — thiếu context `Khoản 1 Điều 12`)* | `{}` | `3` / `1` | JSON, CSV, Graph JSON |
| `V3_ND58_POST243` | `Partial` | `2` (`trace_complete=True`) | `3.15.1.0`: `180,000`; `3.17.0.0`: `480,000` | `{}` *(không cộng `660,000`)* | `50` / `70` | JSON, CSV, Graph JSON |

---

## 3. Backend Handoff Contract cho Task 14 (Django Integration)
`ReportingService` trong `src/reporting/service.py` có thể gọi trực tiếp từ Django views/services thông qua `ReportInputRef` (được tạo từ các bản ghi SQLite `AnalysisRun`, `KnowledgeRevision`, `ParameterConfiguration`, `CalculationRun` — tuyệt đối không cho phép người dùng truyền đường dẫn file tùy ý):
- `generate_report(input_ref) -> dict` (bao gồm `report_metadata`, `cost_estimates[]`, `aggregation`, `dashboard_data`, `limitations`, warnings)
- `trace_cost_estimate(input_ref, estimate_uri) -> dict`
- `query_provisions(input_ref, provision_code=None) -> list[dict]`
- `query_cost_components(input_ref, cost_type=None, procedure_uri=None) -> list[dict]`
- `build_subgraph(input_ref, root_uri=None) -> dict` (Cytoscape.js `{nodes, edges, metadata, warnings}`)
- `export_report(report, output_dir, graph_payload=None) -> dict[str, Path]` (JSON + UTF-8 CSV + Graph JSON)
