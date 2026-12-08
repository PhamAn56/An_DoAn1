# TASK 08 — TECHNICAL CHANGES, PROPERTY REVIEW, PHASE 1 CHECKS & PROTÉGÉ GUIDE

## 1. Môi trường kiểm thử thực tế (Đã xác minh)
- **OS:** Windows
- **Virtual Environment:** `CCES\.venv` (tách riêng, chỉ cài 3 gói tối thiểu: `rdflib==7.6.0`, `owlready2==0.47`, `pyparsing==3.3.3`; không cài `torch`, `transformers`, `pyvi`, `scikit-learn`).
- **Python:** `3.12.7` (MSYS2 UCRT64)
- **Java:** `OpenJDK 11.0.25+9` (Temurin, dùng trực tiếp JRE tích hợp tại `D:\Protege-5.6.9\jre\bin\java.exe` qua `PATH` cục bộ của tiến trình; không sửa Java toàn hệ thống).
- **Reasoner:** `Pellet 2.3.1` đi kèm `owlready2==0.47`.
- **Protégé:** Phát hiện bản cài đặt tại `D:\Protege-5.6.9\Protege.exe` (chưa mở GUI tự động; xem hướng dẫn kiểm tra thủ công tại Mục 5).

## 2. Danh sách thay đổi kỹ thuật tối thiểu (Step 4)
**Không có bất kỳ chỉnh sửa nào đối với `cces_tbox_experimental.owl`, `inherited_schema_rules_archive.owl`, 14 fixtures hay expected results.**

Chỉ sửa **2 lỗi kỹ thuật tương thích Windows** trong `CCES/ontology/task08_experimental/run_reasoner_tests.py` và **1 điều chỉnh phiên bản gói** trong `CCES\.venv`:

| # | Lỗi thực tế gặp phải | Nguyên nhân gốc | Sửa đổi kỹ thuật tối thiểu | Vị trí (File & dòng) |
|---|---|---|---|---|
| 1 | `OSError: [Errno 22] Invalid argument: '/D:/Đồ án 1/...'` | Trên Windows, `Path.as_uri()` sinh `file:///D:/...`; Owlready2 cắt `file://` để lại dấu `/` đầu khiến `open()` thất bại. | Thay `path.as_uri()` → `str(path)` và `output.as_uri()` → `str(output)` khi gọi `world.get_ontology(...).load()`. | `CCES/ontology/task08_experimental/run_reasoner_tests.py` (dòng 25, dòng 48) |
| 2 | `Error: Could not find or load main class pellet.Pellet` (`ClassNotFoundException`) | Đường dẫn tuyệt đối `-cp` chứa ký tự tiếng Việt (`Đồ án 1`); `java.exe` trên Windows không đọc được classpath tuyệt đối có Unicode. | Trên Windows (`os.name == 'nt'`), chuyển các đường dẫn JAR trong `owlready2.reasoning._PELLET_CLASSPATH` sang `os.path.relpath(p)` (thuần ASCII khi chạy từ `CCES`). | `CCES/ontology/task08_experimental/run_reasoner_tests.py` (dòng 19–21) |
| 3 | `UnsupportedClassVersionError: LangRDFXML ... class file version 69.0 ... up to 55.0` | `owlready2==0.51` đóng gói `jena-arq-fixed2.10.0.jar` biên dịch bằng Java 25 (v69.0), không tương thích với OpenJDK 11.0.25 (v55.0). | Hạ phiên bản trong `CCES\.venv` xuống `owlready2==0.47` (khớp `owlready2>=0.46` của VieCCE và tương thích Java 11). | `CCES\.venv` (`pip install owlready2==0.47`) |

**Kết quả sau khi áp dụng:** **14/14 test case Pellet thực tế PASS** (`exit code 0`), gồm kiểm chứng `swrlb:greaterThan` trên `xsd:decimal` (`fee`, `multi`, `cross_component`, `conflict`), phát hiện `OwlReadyInconsistentOntologyError` ở `conflict`, lưu & mở lại 13 file `*_inferred.owl` trong World mới không chạy lại Reasoner, kiểm chứng `revision_before`/`revision_after` và `run1_trace`/`run2_trace`.

## 3. Rà soát Property bổ sung (Step 5 — 3 Object Properties & 26 Data Properties)
Đối chiếu `property_review.csv` với Phase 1 (**BPM 3 Figures**, **Use Case UC01–UC09**, **System Architecture Only**, **SD01–SD06 trang 2–7**, **ERD 8 bảng/7 FK**). Không tự ý thêm/xóa property nào đã duyệt.

- **3 Object Properties (`costBasisDocument`, `costBasisAction`, `estimatesComponent`):** Đều **CẦN THIẾT (KEEP)**. `costBasisDocument` và `costBasisAction` là lõi của C01–C02 giúp tách căn cứ chi phí không phân loại chéo; `estimatesComponent` nối `CostEstimate` → `CostComponent` ổn định (đáp ứng SD05/SD06 và ngăn tính trùng multi-label).
- **24/26 Data Properties (`CORE` / `KEEP`):** Đều khớp rõ ràng với BPM/ERD/SD01–SD06:
  - Phiên bản & nguồn luật (`versionId`, `provisionText`, `legalReference`, `provisionStatus`, `sourceURL`): phục vụ SD01/SD02/SD06 và lọc theo `V1`/`V2`/`V3`.
  - Nghĩa vụ & căn cứ (`deadline`, `legalConditionText`, `actionText`, `subjectText`, `evidenceText`, `officialFeeVND`, `includeInCostCalculation`): bảo toàn quan hệ ngữ nghĩa và phục vụ C03 + SD03/SD05.
  - Snapshot tham số (`affectedEntities`, `parameterSource`, `parameterType`, `parameterNotes`, `frequencyUsed`): bảo toàn snapshot thực tế đã dùng ở Stage 6 (khắc phục lỗi VieCCE đọc `affected_entities.json` ngoài KG).
  - Tham chiếu Run & Revision (`calculationRunId`, `analysisRunId`, `knowledgeRevisionId`, `promptVersion`, `calculationStatus`, `calculationBasis`, `formulaVersion`): liên kết sạch với `DS-APP` (SQLite) mà không tạo class OWL mới.
- **2 Data Properties cần xác nhận (`KEEP_REVIEW` — dễ trùng trách nhiệm với SQLite `DS-APP`):**
  1. **`extractionRunId` (domain `ExtractionRecord`):** Dễ trùng với `analysisRunId` (`ERD: AnalysisRun.analysis_run_id`). Đề xuất: chỉ giữ nếu cần phân biệt nhiều lần retry LLM trong cùng 1 `AnalysisRun` (SD02 loop), ngược lại có thể hợp nhất về `analysisRunId` + `promptVersion` ở Task 09.
  2. **`extractionDecision` (domain `ExtractionRecord`, bool):** Dễ trùng/mâu thuẫn với `isImpactful` trên `ComplianceObligation` sau khi Analyst chỉnh sửa ở SD03. Đề xuất: quy ước rõ `extractionDecision` chỉ là quyết định thô bất biến của LLM (Stage 2), còn `isImpactful` là trạng thái nghiệp vụ sau review (SD03).

## 4. Kiểm tra tích hợp Phase 1 (Step 6)
| Yêu cầu tích hợp Phase 1 (BPM / ERD / SD01–SD06) | Đánh giá đáp ứng của Ontology thử nghiệm | Bằng chứng kiểm chứng |
|---|---|---|
| SQLite quản lý `AnalysisRun`, `KnowledgeRevision`, `ParameterConfiguration`, `ParameterValue`, `CalculationRun` | **Đạt** — Không tạo class OWL trùng lặp; KG chỉ giữ các Data Property tham chiếu (`analysisRunId`, `knowledgeRevisionId`, `calculationRunId`). | `cces_tbox_experimental.owl` (49 classes giữ nguyên) |
| KG quản lý nghĩa vụ, `CostComponent`, `CostEstimate` và căn cứ pháp luật | **Đạt** — Chuỗi truy vết `RegulatoryDocument → LegalProvision → Procedure → CostComponent ← CostEstimate → CostParameter` đầy đủ. | `run1_trace`, `run2_trace` PASS |
| `ParameterValue.target_uri` tham chiếu tới KG | **Đạt** — `CostComponent` có URI ổn định (`urn:cces:...`), không bị tạo lại khi đổi tham số. | `run1_trace` & `run2_trace` dùng chung `urn:cces:test:revision1:c0` |
| Không ghi đè parameter snapshot đã dùng | **Đạt** — Mỗi `CalculationRun` tạo node `CostEstimate` và `CostParameter` snapshot riêng. | `run1` (`w=60000`, `amount=240000`) & `run2` (`w=80000`, `amount=320000`) PASS |
| Không hợp nhất tùy tiện các `KnowledgeRevision` | **Đạt** — Mỗi revision lưu trong snapshot/World độc lập; `DS-APP` quản lý `kg_reference` và `snapshot_hash`. | `revision_before` & `revision_after` chạy trong World riêng |
| Làm mới suy luận khi dữ kiện thay đổi | **Đạt** — Khi bỏ căn cứ ở revision mới, Pellet không còn suy luận lớp chi phí cũ (`InvestmentCost` → `UNRESOLVED`). | `revision_before` → `revision_after` & `revision_removed` PASS |
| Không tạo lại `CostComponent` khi chỉ thay đổi tham số | **Đạt** — Đổi tham số giữa `run1` và `run2` giữ nguyên URI `CostComponent` và loại chi phí đã suy luận. | `run1_trace` & `run2_trace` PASS |
| Chỉ ghi `CostEstimate` khi thực sự định lượng được chi phí | **Đạt (mức schema)** — `CostComponent` tồn tại độc lập không bắt buộc có `CostEstimate`; khi `No Cost` / `Insufficient Data`, chỉ `DS-APP` ghi trạng thái `CalculationRun` (theo BPM Figure 3 & SD05). | Kiểm tra trực tiếp `missing`, `insufficient`, `wrong_procedure` (không có `CostEstimate`) |

## 5. Hướng dẫn kiểm tra thủ công trên Protégé 5.6.9 (Step 7)
*(Chưa mở GUI Protégé trong phiên tự động; không tuyên bố đã kiểm tra GUI Protégé.)*

Protégé đã có sẵn trên máy tại `D:\Protege-5.6.9\Protege.exe`. Bạn thực hiện 3 kiểm tra độc lập (mỗi lần mở **File → New/Open** riêng, **không** mở chung `archive` với `experimental`):
1. **Kiểm tra TBox (`cces_tbox_experimental.owl`):**
   - Mở `CCES\ontology\task08_experimental\generated\cces_tbox_experimental.owl`.
   - Tab **Classes**: xác nhận đủ 49 lớp, 5 lớp con của `CostComponent` có axiom `DisjointWith`.
   - Tab **Object Properties** (16) & **Data Properties** (46): xác nhận mỗi thuộc tính có đúng 1 Domain và 1 Range (`hasCostEstimate` chỉ còn Domain `ComplianceObligation`).
   - Tab **SWRLTab / Rules**: xác nhận đúng 3 luật hoạt động (C01–C03).
   - Menu **Reasoner → Pellet (hoặc Openllet)** → **Start reasoner**: xác nhận Ontology **consistent** (không báo đỏ).
2. **Kiểm tra phân loại đa nhãn (`fixtures/multi.owl`):**
   - Mở độc lập `CCES\ontology\task08_experimental\generated\fixtures\multi.owl`, bật Reasoner Pellet.
   - Kiểm tra `c0` → `AdministrativeCost`, `c1` → `InvestmentCost`, `c2` → `FeeCost`.
3. **Kiểm tra phát hiện mâu thuẫn (`fixtures/conflict.owl`):**
   - Mở độc lập `CCES\ontology\task08_experimental\generated\fixtures\conflict.owl`, bật Reasoner Pellet.
   - Xác nhận Protégé báo **Inconsistent Ontology** (do `c0` đồng thời thỏa C01 và C03 nhưng `AdministrativeCost` disjoint `FeeCost`).

## 6. Vấn đề chưa giải quyết & Điểm cần CONFIRM trước Task 09
1. **Độ phủ luật SWRL (Đã biết, không sửa ở Task 08):** C01–C03 chỉ là bộ luật thử nghiệm; chưa bao phủ hành chính không kèm `Document` và nghĩa vụ phí chưa rõ mức `officialFeeVND` chính thức (chưa có mức phí cụ thể trong nghị định — như đã thấy trong `Cost_Parameters` của `Legal_Compliance_Dataset_v2(3).xlsx` có nhiều dòng `fee_amount = Unknown`).
2. **File bài báo VieCCE tải lên bị dở dang:** Tệp tải lên là `.pdf.crdownload` (tệp tải xuống chưa hoàn tất của trình duyệt), chưa thể đọc trực tiếp toàn văn PDF nếu cần trích dẫn thêm.
3. **Điểm cần CONFIRM trước khi chốt schema sản xuất (Task 09):**
   - **CONFIRM-A (Namespace IRI sản xuất):** Giữ `https://example.org/viecce.owl` hay đổi sang namespace riêng của CCES?
   - **CONFIRM-B (2 property `KEEP_REVIEW`):** Giữ hay lược bỏ/quy ước lại `extractionRunId` và `extractionDecision`?
   - **CONFIRM-C (Phạm vi luật SWRL sản xuất Task 09):** Có mở rộng thêm luật cho hành chính không hồ sơ (`ReportingAction`/`InspectionAction`...) và xử lý `FeePaymentAction` khi `officialFeeVND` chưa xác định hay không?
   - **CONFIRM-D (Xác nhận Protégé GUI & Nghiệm thu Task 08):** Bạn thực hiện kiểm tra nhanh trên Protégé 5.6.9 (Mục 5) và xác nhận nghiệm thu Task 08 trước khi chuyển sang Task 09.
