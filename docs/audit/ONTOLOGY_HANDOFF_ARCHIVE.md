# PHASE 2 HANDOFF — KẾT THÚC TASK 08 (SOURCE CODE AUDIT & REUSE PLANNING)

> **Dự án:** Compliance Cost Estimation System (CCES)  
> **Trạng thái hiện tại:** Hoàn thành Task 08 — **ĐANG DỪNG TẠI BƯỚC REVIEW & APPROVAL** (chưa sửa mã nguồn nghiệp vụ, chưa tạo Ontology sản xuất, chưa chuyển sang Task 09).

---

## 1. Công việc đã thực hiện

1. **Kiểm tra workspace & tạo bản sao an toàn:**
   - Kiểm tra `D:\Đồ án 1\REPO CCES` (ban đầu trống, không làm ảnh hưởng dữ liệu sẵn có).
   - Clone chỉ đọc repository nguồn `https://github.com/CygnuS2610/Doan_1` (nhánh `main`, commit `a4849ac476a8fb05737529daacae94b085c606b2`) vào `VieCCE_Original/`.
   - Tạo bản sao độc lập `CCES/` (52 file, bảo toàn `LICENSE`), khởi tạo Git cục bộ nhánh `main` (commit khởi điểm chuẩn hóa `46e213e`), **không cấu hình remote** (`git remote -v` rỗng).
2. **Kiểm toán trực tiếp toàn bộ mã nguồn VieCCE:**
   - Đọc trực tiếp toàn bộ script lõi (`step2_extract.py`, `step2_5_split_data.py`, `step3_map_data.py`, `step4_labeling.py`, `step5_store.py`, `step6_calculate.py`, `step7_8_report_traceability.py`), tiện ích (`audit_traceability.py`), điều phối (`run_all.py`, `.bat`, `.sh`), demo SPARQL (`demo_chay_query.py`, `demo_sparql.py`), 5 script baselines, 2 file config và các tài liệu `docs/`, `result/`.
3. **Kiểm toán chuyên sâu Ontology, SWRL & 4 file KG trung gian:**
   - Phân tích cấu trúc XML trực tiếp của `step3_raw_kg.owl`, `step4_labeled_kg.owl`, `step5_stored_kg.owl`, `step6_calculated_kg.owl` (không chạy lại pipeline, không gọi LLM API).
   - Phát hiện và chứng minh bằng file/dòng code các lỗi cấu trúc và nguy cơ sai lệch kết quả (singleton CostComponent, mất inferred `*Obligation`, trùng domain `hasCostEstimate`, multi-typed Subject `Subj_Chủ_đầu_tư`, 21 Procedure khuyết Subject, dead code `feeAmount`, lệch `Rule 12` và số liệu Section 5, lỗi double-counting ở SPARQL Query 2).
4. **Lập bảng tái sử dụng mã nguồn & danh sách xác nhận** cho toàn bộ các module.

---

## 2. Danh sách File đã tạo (trong `CCES/docs/audit/`)

1. `CCES/docs/audit/VIECCE_REPOSITORY_AUDIT.md` — Báo cáo kiểm toán toàn diện repository, từng module và pipeline 8 Stage.
2. `CCES/docs/audit/ONTOLOGY_SOURCE_AUDIT.md` — Báo cáo kiểm toán Ontology Owlready2, 16 luật SWRL, HermiT và so sánh 4 file KG.
3. `CCES/docs/audit/CODE_REUSE_MAPPING.csv` — Bảng quyết định tái sử dụng (`KEEP` / `MODIFY` / `ADD` / `EXCLUDE` / `VERIFY`) cho toàn bộ file cũ và module mới.
4. `CCES/docs/audit/TASK08_CONFIRMATION.md` — 6 mục `CONFIRM-01` đến `CONFIRM-06` kèm phương án và đề xuất chờ duyệt.
5. `CCES/docs/audit/PHASE2_HANDOFF.md` — Tài liệu bàn giao sang Task 09 (tệp này).

*(Toàn bộ mã nguồn nghiệp vụ kế thừa trong `CCES/src/` và toàn bộ `VieCCE_Original/` được giữ nguyên trạng 100%.)*

---

## 3. Quyết định kỹ thuật

### 3.1. Các nguyên tắc đã khóa (từ yêu cầu CCES)
- Kế thừa tối đa lõi phương pháp và mã nguồn VieCCE (Structured Extraction → OWL/SWRL + HermiT → SCM Calculation → Traceability Audit), không viết lại từ đầu.
- Phạm vi MVP chỉ định lượng 3 nhóm chi phí: `AdministrativeCost`, `InvestmentCost`, `FeeCost`.
- Không mặc định 1 điều khoản chỉ có 1 `Procedure`; bảo toàn quan hệ `(Subject, Action, Frequency, Condition)`.
- `CostComponent` và `CostEstimate` là 2 thực thể độc lập.
- Không sử dụng nhãn Ground Truth làm đầu vào phân loại SWRL.
- Không mặc định tham số thiếu bằng `0`.
- Phân biệt chi phí một lần (`ONE_TIME`), định kỳ (`RECURRING`) và theo sự kiện (`EVENT_DRIVEN`).
- Không cộng gộp chi phí giữa các trạng thái pháp luật thay thế nhau (`V1`, `V2`, `V3`); dùng Data Property `versionId` (chưa tạo class `LegalVersion`).
- Quản lý `AnalysisRun` và `CalculationRun` chủ yếu trong Application Database; KG lưu kết quả, tham số đã sử dụng và Run ID Reference.
- Không triển khai Legal Change-aware BPM, Legal Change Detection, Selective Cost Recalculation, Business Process Simulation hay Enterprise Compliance Checking.

### 3.2. Các quyết định đang chờ duyệt
- Xem chi tiết `CONFIRM-01` → `CONFIRM-06` trong `CCES/docs/audit/TASK08_CONFIRMATION.md`.

---

## 4. Input / Output Contract sơ bộ giữa các Stage CCES

*(Lưu ý: Chỉ là hợp đồng dữ liệu mức logic ở bước audit; **chưa cố định** Django/FastAPI Models, REST API schema hay Database Schema trước khi đối chiếu thiết kế Giai đoạn 1.)*

| Stage CCES | Input Contract sơ bộ | Output Contract sơ bộ |
|---|---|---|
| **Stage 1: Ingestion (4-Sheet)** | Workbook `Legal_Compliance_Dataset_v2(1).xlsx` (`Legal_Documents`, `Legal_Provisions`, `Data_Annotation`, `Cost_Parameters`) | Bản ghi chuẩn hóa theo `versionId` (`V1`/`V2`/`V3`), `document_id`, `provision_id`, văn bản điều khoản và bảng tham số chi phí |
| **Stage 2: Extraction / Structuring** | Điều khoản nguồn + `analysisRunId` (+ tùy chọn cấu hình LLM hoặc dữ liệu annotation đã chuẩn hóa) | Danh sách `Procedure` (0..N trên mỗi `LegalProvision`), mỗi `Procedure` bảo toàn cấu trúc `(subject, action, frequency, applicability_condition, document, submission_method, justification)` |
| **Stage 3: Ontology Mapping (ABox)** | TBox tĩnh (`cces_tbox.owl`) + cấu trúc `Procedure` đã trích xuất + `versionId` + `analysisRunId` | `cces_abox_raw_<analysisRunId>.owl` (chứa đầy đủ `RegulatoryDocument`, `LegalProvision`, `Procedure`, `Subject`, `Action`, `Frequency`, `Document`, `versionId`) |
| **Stage 4: SWRL Reasoning** | `cces_abox_raw_<analysisRunId>.owl` + HermiT Reasoner + bộ luật SWRL đã duyệt | `cces_abox_labeled_<analysisRunId>.owl` (vật chất hóa đầy đủ inferred `*Obligation` và các cá thể `CostComponent` riêng theo căn cứ chi phí) |
| **Stage 5 & 6: Parameter Binding & SCM Calculation** | `cces_abox_labeled_<analysisRunId>.owl` + tham số từ `Cost_Parameters`/App DB (gồm cả quy mô `N_i`) + `calculationRunId` | `cces_abox_calculated_<calculationRunId>.owl` (lưu `CostParameter`, `CostEstimate` gắn từng `CostComponent`, phân tách `ONE_TIME`/`RECURRING`/`EVENT_DRIVEN`, trạng thái `COMPLETE`/`INCOMPLETE_PARAMETERS`, `calculationFormula`, `calculationRunId`) |
| **Stage 7 & 8: Reporting, SPARQL & Traceability** | `cces_abox_calculated_<calculationRunId>.owl` + Application DB | Dữ liệu tổng hợp tách riêng theo `versionId` (không cộng gộp V1+V2+V3), chuỗi truy vết ngược 6 cấp về điều khoản nguồn, và kết quả kiểm toán tự động (kế thừa `audit_traceability.py`) |

---

## 5. Các giới hạn & Phụ thuộc với Giai đoạn 1

### Giới hạn hiện tại
- Chưa có tệp `Legal_Compliance_Dataset_v2(1).xlsx` trong workspace nên chưa kiểm tra trực tiếp tên cột, kiểu dữ liệu, giá trị thực tế của 159 đơn vị phân tích và các quy tắc gán tham số trong 4 Sheet.
- Chưa có toàn văn bài báo VieCCE gốc để đối chiếu trực tiếp công thức/mô hình trong bài báo.
- Chưa cài đặt môi trường ảo `.venv` hay chạy thử HermiT trên máy (đúng quy tắc không tự ý cài đặt thư viện và không chạy pipeline trong Task 08).

### Phụ thuộc với Giai đoạn 1 (cần cung cấp trước/khi bắt đầu Task 09)
1. **Workbook dataset 4-Sheet chính thức** (`Legal_Compliance_Dataset_v2(1).xlsx`).
2. **Tài liệu thiết kế Giai đoạn 1:** Mô hình BPM quy trình nghiệp vụ hệ thống thông tin CCES, đặc tả yêu cầu chức năng, kiến trúc tổng thể Web App (framework Backend/Frontend, DBMS) để làm căn cứ chốt DB Schema và API.
3. **Phê duyệt các mục `CONFIRM-01` → `CONFIRM-06`** trong `TASK08_CONFIRMATION.md`.

---

## 6. Công việc tiếp theo (Task 09 — Chỉ bắt đầu sau khi được duyệt)

1. Nạp và kiểm toán cấu trúc thực tế của workbook 4-Sheet chính thức (`Legal_Compliance_Dataset_v2(1).xlsx`).
2. Đối chiếu thiết kế Giai đoạn 1 để chốt kiến trúc Ontology CCES (`cces_tbox.owl` tách riêng TBox/ABox, bộ luật SWRL chuẩn hóa, mô hình `CostComponent` – `CostEstimate` – `versionId` – `runId`).
3. Thiết kế chi tiết lớp Data Adapter, Ontology/Reasoning Service, Calculation Engine và hợp đồng API/DB tương thích với thiết kế Giai đoạn 1.
