# PHASE2_HANDOFF — Task 14 Django Backend, Database & API Integration (Phase 3 Handoff Ready)

> **Trạng thái hiện tại:**
> - **Task 08–13:** **ĐÃ NGHIỆM THU MVP** (`cces_tbox.owl` v1.0.0, `src/extraction/`, `src/knowledge_graph/`, `src/reasoning/`, `src/cost_engine/`, `src/reporting/`, checkpoint `ccc3988`).
> - **Task 14 (Django Backend, Database & API Integration):** **HOÀN THÀNH MILESTONES A–E** (`Django 5.2.20` LTS + SQLite 8 bảng ERD / 7 FK, Private Artifact Storage, Workflow Orchestration, Analyst Review, Parameter Config, CalculationRun, Reporting API, RBAC/CSRF, `5/5` Django integration tests PASS, `6/6` Task 13 regression tests PASS, live `runserver` probe PASS). Đang dừng tại **Task 14 Review & Acceptance**.
> - **Phase 3 (Frontend UI — Bootstrap, Chart.js, Cytoscape.js):** Chưa bắt đầu.

---

## 1. Kiến trúc Backend & Database (Modular Monolith)
- **Django Project:** `manage.py`, `cces_backend/` (`settings.py`, `urls.py`, `wsgi.py`) — đọc `DJANGO_SECRET_KEY` từ môi trường, tách `CCES_ARTIFACT_ROOT` (`private_artifacts/`, đã gitignore, không public qua static/media).
- **Official 8-Table Logical ERD (`cces_app/models.py`, migration `0001_initial.py`, 7 Business FKs với `models.PROTECT`):**
  1. `LegalDocument` (PK `document_version_id`, unique `(document_id, version_id)`)
  2. `LegalProvision` (PK `provision_id`, FK `document_version_id`)
  3. `AnalysisRun` (PK `analysis_run_id`, FK `document_version_id`)
  4. `KnowledgeRevision` (PK `revision_id`, FK `analysis_run_id`, bất biến sau khi `CONFIRMED`)
  5. `DefaultParameter` (PK `default_parameter_id`)
  6. `ParameterConfiguration` (PK `configuration_id`, FK `revision_id`, khóa bất biến sau khi có `CalculationRun`)
  7. `ParameterValue` (PK `parameter_value_id`, FK `configuration_id`, nullable FK `default_parameter_id`, `value` nullable giữ nguyên `Unknown`)
  8. `CalculationRun` (PK `calculation_run_id`, FK `configuration_id`, tách biệt `execution_status` và `result_status`)
- **Dataset & Pilot Management Commands:**
  - `python manage.py import_cces_dataset` — Idempotent (`4` `LegalDocument` version scopes, `159` `LegalProvision`, SHA-256 verified, không ghi đè dữ liệu đang gắn với `AnalysisRun`).
  - `python manage.py import_pilot_artifacts` — Import 3 actual pilot scopes (`V1_ND135`: `320,000 VND`, `Partial`, `ALLOCATION_REQUIRED`; `V2_ND58_PRE`: `Insufficient Data`; `V3_ND58_POST243`: `180,000` & `480,000 VND` riêng biệt, không cộng `660,000`) với trạng thái trung thực `DRAFT_PENDING_REVIEW` / `PREVIEW_UNCONFIRMED`.
- **Task 13 Fixes tích hợp sẵn (`src/reporting/service.py`, `sparql_queries.py`):** Kiểm tra `knowledge_revision_id`, xác minh hash `classification_diagnostics`, đối chiếu OWL vs summary estimates, xuất `missing_parameters` và `PREVIEW_UNCONFIRMED` trong CSV, và kiểm tra `provenance_warnings` trong `trace_complete`.

---

## 2. Phase 3 Frontend Handoff — REST API Contract
Toàn bộ `/api/*` (trừ `/api/health/`) yêu cầu **Django Session Auth** (anonymous → `401`), **RBAC** (`Analyst` / `Admin` groups → sai quyền `403`), và **CSRF token** trên mọi `POST`. Không truyền đường dẫn file cục bộ từ Frontend.

| Màn hình Phase 3 | Endpoint | Method | Ghi chú Request / Response / Error |
|---|---|---|---|
| Health | `/api/health/` | `GET` | `200 {"service":"CCES Backend","status":"ok"}` |
| Legal Document Selection | `/api/documents/` | `GET` | Danh sách `LegalDocument` theo version scope |
| Legal Provisions | `/api/documents/{document_version_id}/provisions/` | `GET` | Danh sách `LegalProvision` thuộc 1 version (`404`) |
| Analysis Preparation | `/api/analysis-runs/` | `GET`, `POST` | `POST {document_version_id, provision_ids[], source_mode}` → `201` (`400` nếu trộn version) |
| Analysis Detail & Prepare | `/api/analysis-runs/{id}/`, `/prepare/` | `GET`, `POST` | `POST {extracted_records?, run_pellet?}` → `revision_id`, `DRAFT_PENDING_REVIEW` |
| Knowledge Review (UC03) | `/api/analysis-runs/{id}/revisions/` | `GET` | Lịch sử các `KnowledgeRevision` |
| Revision Obligations | `/api/knowledge-revisions/{id}/obligations/` | `GET` | Obligations, evidence, sidecar flags, classification diagnostics |
| Apply Review Edits | `/api/knowledge-revisions/{id}/review/` | `POST` | `{updated_records[], run_pellet?}` → tạo **revision mới** (`201`), bản cũ thành `SUPERSEDED` |
| Confirm Revision | `/api/knowledge-revisions/{id}/confirm/` | `POST` | `{scope_complete, explicit_no_cost_verified, review_notes}` → `CONFIRMED` (`400` nếu còn lỗi/blocked) |
| Parameter Config (UC04) | `/api/default-parameters/` | `GET`, `POST` | `POST` chỉ dành cho `Admin` (`403` cho Analyst) |
| Parameter Config Create/Get | `/api/parameter-configurations/`, `/{id}/` | `POST`, `GET` | `{revision_id, scenario_name, values[{target_uri, parameter_key, value, unit, source}]}` → `201` |
| Calculation Runs (UC05/08) | `/api/calculation-runs/`, `/{id}/` | `GET`, `POST` | `POST {configuration_id, mode, requested_basis}` → `201` (`409 REVIEW_GATE_BLOCKED` nếu `PRODUCTION` trên Draft) |
| Report & Dashboard (UC06/07) | `/api/calculation-runs/{id}/report/`, `/dashboard/` | `GET` | Full report JSON & `dashboard_data` cho Chart.js |
| Cost Trace & KG Explorer | `/api/calculation-runs/{id}/trace/?estimate_uri=...`, `/graph/?root_uri=...` | `GET` | Traceability chain đầy đủ & Cytoscape.js `{nodes, edges, metadata, warnings}` |
| Export (JSON / CSV) | `/api/calculation-runs/{id}/export/?format=csv\|json` | `GET` | UTF-8 CSV (chống formula injection, gồm `mode`, `PREVIEW_UNCONFIRMED`, `missing_parameters`) |

---

## 3. Lệnh khởi động Backend cục bộ
```bash
pip install -r requirements-cces.txt
python manage.py check
python manage.py migrate
python manage.py import_cces_dataset
python manage.py import_pilot_artifacts
python manage.py test cces_app --verbosity=2
python manage.py runserver 127.0.0.1:8000
```
