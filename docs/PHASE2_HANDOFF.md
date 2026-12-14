# PHASE2_HANDOFF — Task 14 Django Backend, Database & API Integration (Phase 3 Handoff Ready)

> **Trạng thái hiện tại:**
> - **Task 08–13:** **ĐÃ NGHIỆM THU MVP** (`cces_tbox.owl` v1.0.0, `src/extraction/`, `src/knowledge_graph/`, `src/reasoning/`, `src/cost_engine/`, `src/reporting/`, checkpoint `ccc3988`).
> - **Task 14 (Django Backend, Database & API Integration):** **ĐÃ NGHIỆM THU MVP** (checkpoint `53b1d79`).
> - **Phase 3 — Tasks 15–17 (UI/UX Design, Frontend Web Workspace, Cost Dashboard & KG Explorer):** **ĐÃ NGHIỆM THU MVP** (checkpoint `ba11c64`).
> - **Task 18 (System Integration & Final Web Workflow — P01–P05):** **HOÀN THÀNH**
>   - **P01 & P05 (Parameter Contract & Provenance):** Đồng bộ `fee_amount`, `events/year`, `available_default_parameters` và `parameter_units` trực tiếp từ Backend; giữ nguyên `WORKBOOK_REFERENCE`, hỗ trợ chọn `DefaultParameter` gửi `default_parameter_id` authoritative, và tự phân tách `USER_SCENARIO` khi Analyst sửa tay.
>   - **P02 & P03 (Knowledge Review Editing & XSS Security):** Hoàn thiện chỉnh sửa có cấu trúc (`subjects`, `actions`, `frequency`, `documents`, `submission_methods`, `deadline`, `legal_conditions`, `official_fee_vnd`, `actor_role`, `needs_context`) theo Controlled Vocabulary; ưu tiên tải `reviewed_corrections.reviewed_records` khi có hiệu chỉnh; cảnh báo thay đổi chưa lưu; escape 100% dữ liệu hiển thị qua `CCES.escapeHtml`.
>   - **P04 (Dashboard Semantic Integrity & Navigation):** Phân tách `legal_version_scopes` (`3`) và `document_version_records` (`4`); biểu đồ gắn đúng `unique_cost_components_active_scope` của revision hiện hành (không đếm trùng khi nhiều `CalculationRun`); workflow stepper bám sát đúng lineage `revision → configuration → calculation`; đọc nhanh từ stored summaries và báo cáo `artifact_errors` minh bạch; khóa tùy chọn `PRODUCTION` trên UI khi revision chưa `CONFIRMED`.
>   - **Kết quả kiểm thử xác minh:** `10/10` Django integration tests (`manage.py test cces_app`) **PASS**; `91/91` Task 09–13 regression tests **PASS** (`101/101` tổng cộng); `tests/e2e_browser_workflow.py` (Chrome CDP E2E + Actual Pilot V1/V2/V3 + 4 viewports `1920×1080`, `1440×900`, `1366×768`, `768×1024`, `10` screenshots tại `tmp/task18_ui_final_review/`) **PASS** (`0` console/JS errors). Đang dừng tại **Task 18 Review & Acceptance**.

---

## 1. Kiến trúc Backend & Database (Modular Monolith)
- **Django Project:** `manage.py`, `cces_backend/` (`settings.py`, `urls.py`, `wsgi.py`) — đọc `DJANGO_SECRET_KEY` từ môi trường, tách `CCES_ARTIFACT_ROOT` (`private_artifacts/`, đã gitignore, không public qua static/media) và `CCES_EXTRACTION_CACHE_DIR` (`private_artifacts/extraction_cache/`).
- **Official 8-Table Logical ERD (`cces_app/models.py`, migration `0001_initial.py`, 7 Business FKs với `models.PROTECT`):**
  1. `LegalDocument` (PK `document_version_id`, unique `(document_id, version_id)`, bất biến khi đã được `AnalysisRun` tham chiếu)
  2. `LegalProvision` (PK `provision_id`, FK `document_version_id`, bất biến khi đã được `AnalysisRun` tham chiếu)
  3. `AnalysisRun` (PK `analysis_run_id`, FK `document_version_id`, atomic status claim `RUNNING` chống double-execution)
  4. `KnowledgeRevision` (PK `revision_id`, FK `analysis_run_id`, bất biến hoàn toàn kể cả `analysis_run_id` sau khi `CONFIRMED`)
  5. `DefaultParameter` (PK `default_parameter_id`, chỉ `Admin` được tạo/sửa; Backend sao chép giá trị authoritative khi bind)
  6. `ParameterConfiguration` (PK `configuration_id`, FK `revision_id`, khóa bất biến sau khi có `CalculationRun`)
  7. `ParameterValue` (PK `parameter_value_id`, FK `configuration_id`, nullable FK `default_parameter_id`, `value` nullable giữ nguyên `Unknown`)
  8. `CalculationRun` (PK `calculation_run_id`, FK `configuration_id`, tách biệt `execution_status` và `result_status`)
- **Backend Workflow Hardening (P01–P07):**
  - **P01 (Real Extraction Integration):** `prepare_analysis_run()` gọi trực tiếp `ExtractionService`, `create_extraction_client()` và `ExtractionCache` ở phía Backend với 4 chế độ rõ ràng: `CACHE_ONLY` (mặc định, trả lỗi `400` nếu cache miss, không âm thầm gọi Gemini), `LIVE_EXTRACTION` (chỉ khi yêu cầu tường minh), `IMPORTED_ACTUAL_PILOT`, và `MOCK_TEST` (chỉ dành cho kiểm thử).
  - **P02 (Mandatory Actual Pellet Reasoning):** `run_pellet=True` mặc định và bắt buộc trên mọi HTTP `/prepare/` và `/review/`. Snapshot chưa chạy Pellet không bao giờ được gắn `READY` (chỉ ở trạng thái `PENDING` trong diagnostic mode) và bị từ chối khi `/confirm/`. Nếu Pellet thất bại, `AnalysisRun` chuyển `FAILED` và không tạo revision khả dụng.
  - **P03 (Structured Analyst Review Confirmation):** `/confirm/` bắt buộc danh sách `review_decisions[]` (`CONFIRMED_COST`, `CONFIRMED_NO_COST`, `EXCLUDED_OUT_OF_SCOPE`, `NEEDS_MORE_INFO`) bao phủ toàn bộ `provision_ids` trong scope, lấy `reviewer_username` từ `request.user`, ghi artifact bất biến `review_decisions.json`, và chặn `explicit_no_cost_verified=True` nếu thiếu căn cứ `CONFIRMED_NO_COST`.
  - **P04 (Scope & Provenance Validation):** Đối chiếu nghiêm ngặt `analysis_run_id`, `version_id`, tập `provision_ids` đầy đủ, `source_text_hash`; bảo toàn `extraction_records.json` gốc tách biệt với `reviewed_corrections.json`.
  - **P05–P06 (Parameter Binding & Recommendations):** Kiểm tra membership mọi `target_uri` (kể cả khi `value=None`) trên KG của revision, chặn số thực/âm cho `affected_entities`, ép giá trị authoritative từ `DefaultParameter`, và cung cấp `/parameter-recommendations/`.
  - **P06 (Pilot Import/Repair):** `python manage.py import_pilot_artifacts` chạy trong `transaction.atomic()`, nạp đầy đủ `extraction_records.json` từ `tmp/task09_pilot_gemini_04/` và đặt `reasoned_with_pellet: true` cho cả 3 pilot revisions (`V1_ND135`: `320,000 VND`, `Partial`, `ALLOCATION_REQUIRED`; `V2_ND58_PRE`: `Insufficient Data`; `V3_ND58_POST243`: `180,000` & `480,000 VND` riêng biệt) trong khi giữ nguyên `DRAFT_PENDING_REVIEW` / `PREVIEW_UNCONFIRMED`.

---

## 2. Phase 3 Frontend Handoff — REST API Contract
Toàn bộ `/api/*` (trừ `/api/health/` và `/api/auth/login/`) yêu cầu **Django Session Auth** (anonymous → `401`), **RBAC** (`Analyst` / `Admin` groups → sai quyền `403`), và **CSRF token** trên mọi `POST` (Frontend đọc `csrf_token` từ `/api/auth/login/` hoặc `/api/auth/me/`). Không truyền đường dẫn file cục bộ từ Frontend.

| Màn hình Phase 3 | Endpoint | Method | Ghi chú Request / Response / Error |
|---|---|---|---|
| Health | `/api/health/` | `GET` | `200 {"service":"CCES Backend","status":"ok"}` |
| Auth Login / Me / Logout | `/api/auth/login/`, `/api/auth/me/`, `/api/auth/logout/` | `POST`, `GET`, `POST` | Login `{username, password}` → `{username, roles[], is_admin, csrf_token}` (`401` nếu sai) |
| Legal Document Selection | `/api/documents/` | `GET` | Danh sách `LegalDocument` theo version scope |
| Legal Provisions | `/api/documents/{document_version_id}/provisions/` | `GET` | Danh sách `LegalProvision` thuộc 1 version (`404`) |
| Analysis Preparation | `/api/analysis-runs/` | `GET`, `POST` | `POST {document_version_id, provision_ids[], source_mode?}` (mặc định `CACHE_ONLY`) → `201` (`400` nếu trộn version) |
| Analysis Detail & Prepare | `/api/analysis-runs/{id}/`, `/prepare/` | `GET`, `POST` | `POST {extraction_mode?}` (luôn chạy Actual Pellet) → `revision_id`, `DRAFT_PENDING_REVIEW` (`400` nếu cache miss / Pellet fail) |
| Knowledge Review (UC03) | `/api/analysis-runs/{id}/revisions/` | `GET` | Lịch sử các `KnowledgeRevision` |
| Revision Obligations | `/api/knowledge-revisions/{id}/obligations/` | `GET` | `reasoned_with_pellet`, `extraction_records`, `reviewed_corrections`, `obligations_sidecar`, `diagnostics` |
| Apply Review Edits | `/api/knowledge-revisions/{id}/review/` | `POST` | `{updated_records[], review_notes?}` (luôn chạy lại Actual Pellet) → `{previous_revision_id, new_revision_id, review_status, snapshot_hash}` (`201`) |
| Confirm Revision | `/api/knowledge-revisions/{id}/confirm/` | `POST` | `{review_decisions[{provision_id, decision, notes?}], scope_complete, explicit_no_cost_verified?, review_notes?}` → `CONFIRMED` (`400` nếu thiếu decision / chưa chạy Pellet / `SUPERSEDED`) |
| Parameter Recommendations | `/api/knowledge-revisions/{id}/parameter-recommendations/` | `GET` | `components[]` (kèm `inferred_cost_class`, `required_unit_parameters`, `optional_scaling_parameters`, `workbook_reference_values`, `warnings`) & `default_parameters[]` |
| Parameter Defaults (Admin) | `/api/default-parameters/` | `GET`, `POST` | `POST` chỉ dành cho `Admin` (`403` cho Analyst) |
| Parameter Config Create/Get | `/api/parameter-configurations/`, `/{id}/` | `POST`, `GET` | `{revision_id, scenario_name, values[{target_uri, parameter_key, value, unit, source, default_parameter_id?}]}` → `201` (`400` nếu URI/số nguyên/default không hợp lệ) |
| Calculation Runs (UC05/08) | `/api/calculation-runs/`, `/{id}/` | `GET`, `POST` | `POST {configuration_id, mode, requested_basis}` → `201` (`409 REVIEW_GATE_BLOCKED` nếu `PRODUCTION` trên Draft) |
| Report & Dashboard (UC06/07) | `/api/calculation-runs/{id}/report/`, `/dashboard/` | `GET` | Full report JSON & `dashboard_data` cho Chart.js |
| Cost Trace & KG Explorer | `/api/calculation-runs/{id}/trace/?estimate_uri=...`, `/graph/?root_uri=...` | `GET` | Traceability chain đầy đủ & Cytoscape.js `{nodes, edges, metadata, warnings}` |
| Export (JSON / CSV) | `/api/calculation-runs/{id}/export/?format=csv\|json` | `GET` | UTF-8 CSV (chống formula injection, gồm `mode`, `CONFIRMED`/`PREVIEW_UNCONFIRMED`, `missing_parameters`) |

---

## 3. Lệnh khởi động & kiểm thử Backend cục bộ
```bash
pip install -r requirements-cces.txt
python manage.py check
python manage.py migrate
python manage.py import_cces_dataset
python manage.py import_pilot_artifacts
python manage.py test cces_app --verbosity=2
python manage.py runserver 127.0.0.1:8000
```
> **Lưu ý môi trường:** Đảm bảo OpenJDK 11 (`java`) có trên `PATH` khi chạy Actual Pellet (`prepare`, `review`, `test_task11_reasoning.py`, `manage.py test cces_app`).
