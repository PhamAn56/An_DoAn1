# PHASE2_HANDOFF — Task 08 Final Acceptance (CCES TBox v1.0.0)

**Status: READY FOR TASK 08 FINAL ACCEPTANCE — 14/14 RDF structural/matching tests PASS; 14/14 Actual Pellet Reasoner tests PASS trên namespace sản xuất `https://example.org/cces/ontology#`. Dừng tại Task 08 Final Acceptance; Task 09 chưa bắt đầu.**

## 1. Định danh Ontology & Phiên bản
| Hạng mục | Giá trị đã khóa |
|---|---|
| **Ontology IRI** | `https://example.org/cces/ontology` |
| **Namespace** | `https://example.org/cces/ontology#` (`cces:`) |
| **Schema Version** | `1.0.0` (`owl:versionInfo "1.0.0"`) |
| **File TBox sản xuất** | `CCES/ontology/cces_tbox_v1/generated/cces_tbox.owl` (SHA-256: `fbc98063017195aa6729044ef90aa8c11477ba72e08dddf199ee200c95cf7051`, `433` triples) |
| **Archive VieCCE bảo toàn riêng** | `CCES/ontology/cces_tbox_v1/generated/inherited_schema_rules_archive.owl` (SHA-256: `4793e029f5d848d2570ef3da7172299b96182dcb2e8e0ca9c1f1f007af9314cf`, `598` triples, 16 luật SWRL gốc) |
| **Bản thử nghiệm v0.3 bảo toàn** | `CCES/ontology/task08_experimental/` (nguyên trạng) |
| **Kiểm tra legacy IRI** | **0** tham chiếu `viecce.owl` trong `cces_tbox.owl`, toàn bộ 15 fixtures, 4 trace snapshots và 13 file `*_inferred.owl` |

## 2. Cấu trúc Schema & Quyết định Property
- **49 Classes** (giữ nguyên từ VieCCE; không thêm `LegalVersion`, `AnalysisRun`, `CalculationRun`, hay BPM classes).
- **16 Object Properties** (13 gốc + 3 bổ sung: `costBasisDocument`, `costBasisAction`, `estimatesComponent`; `hasCostEstimate` chỉ giữ domain `ComplianceObligation`).
- **46 Data Properties** (20 gốc + 26 bổ sung; mọi ObjectProperty và DataProperty đều có đúng 1 `rdfs:domain` và 1 `rdfs:range`).
- **Disjointness:** 1 `owl:AllDisjointClasses` trên 5 lớp con của `CostComponent` (`AdministrativeCost`, `InvestmentCost`, `FeeCost`, `LegalRiskCost`, `InformalCost`).
- **0 Named Individuals** nghiệp vụ trong TBox.
- **Quyết định tạm giữ `extractionRunId` và `extractionDecision` (không tạo class/bảng mới):**
  - `extractionRunId` (`ExtractionRecord -> xsd:string`): định danh lần trích xuất (extraction attempt).
  - `analysisRunId` (`ExtractionRecord -> xsd:string`): định danh lần phân tích (`AnalysisRun` trong SQLite).
  - `extractionDecision` (`ExtractionRecord -> xsd:boolean`): quyết định trích xuất ban đầu của LLM (bất biến).
  - `isImpactful` (`ComplianceObligation -> xsd:boolean`): dữ kiện nhận diện chi phí hiện hành sau rà soát của Analyst.

## 3. Môi trường đã kiểm chứng (Không thay đổi Python/Java toàn hệ thống)
- **Python:** `3.12.7` trong môi trường ảo cô lập `CCES\.venv`
- **RDFLib:** `7.6.0` | **Owlready2:** `0.47` | **PyParsing:** `3.3.3` (xem `requirements-ontology.txt`)
- **Reasoner:** `Pellet 2.3.1` (tích hợp trong `owlready2==0.47`)
- **Java:** `OpenJDK 11.0.25+9` (Temurin, chạy từ `D:\Protege-5.6.9\jre\bin\java.exe` qua `PATH` cục bộ tiến trình)

## 4. Kết quả kiểm thử sau chuyển đổi Namespace
1. **14 / 14 RDF Structural & Rule-Matching Tests PASS** (`generated/structural_results.json`):
   - Xác minh 49 Classes, 16 ObjectProperties, 46 DatatypeProperties, 3 active SWRL rules (`C01`–`C03`), 16 archived SWRL rules đẳng cấu với bản gốc, 1 `AllDisjointClasses`, 0 legacy `viecce.owl` IRIs, 1–N `LegalProvision → Procedure` (`multiple_obligations_scope`), revision & trace roundtrip.
2. **14 / 14 Actual Pellet Reasoner Tests PASS** (`reasoner_validation/reasoner_results.json`, log thực tế `reasoner_validation/pellet_reasoner_log.txt`, 13 tệp `reasoner_validation/*_inferred.owl`):
   - `admin`, `investment`, `fee` (xác nhận `swrlb:greaterThan` trên `xsd:decimal`), `multi`, `missing` (`UNRESOLVED`), `insufficient` (`UNRESOLVED`), `cross_component`, `wrong_procedure` (`UNRESOLVED`), `conflict` (`OwlReadyInconsistentOntologyError` → `REJECTED_INCONSISTENT`), `revision_removed` (`UNRESOLVED`), `run1_trace` (`w=60000`, `amount=240000`), `run2_trace` (`w=80000`, `amount=320000`), `revision_before` (`InvestmentCost`), `revision_after` (`UNRESOLVED`).
   - Toàn bộ 13 case nhất quán đã xác minh **inference persistence** sau khi serialize ra đĩa và mở lại trong Owlready2 World mới mà không chạy lại Reasoner.

## 5. Phạm vi & Giới hạn bộ luật SWRL (C01–C03)
- Giữ đúng 3 luật `C01`–`C03` trong Task 08; chưa bổ sung luật mới.
- **Giới hạn độ phủ đã biết (sẽ xử lý dựa trên dữ liệu thực tế `Legal_Compliance_Dataset_v2(3).xlsx` trong Task 09–11):**
  - `C01` yêu cầu có `Document` gắn qua `costBasisDocument` → các nghĩa vụ hành chính không kèm tài liệu/hồ sơ vẫn được đánh dấu `UNRESOLVED`.
  - `C03` yêu cầu `officialFeeVND > 0` (`xsd:decimal`) → các nghĩa vụ phí chưa xác định được mức phí chính thức (`fee_amount = Unknown`) vẫn được đánh dấu `UNRESOLVED` (không gán mức phí giả định).
  - **Quy tắc bất biến:** `UNRESOLVED` là trạng thái chẩn đoán chưa đủ căn cứ phân loại, **tuyệt đối không coi là `No Cost`**.

## 6. Trạng thái nghiệm thu Task 08
- Task 08 đã được nghiệm thu trong phạm vi MVP; toàn bộ sản phẩm nguồn (`cces_tbox.owl`, `inherited_schema_rules_archive.owl`, fixtures, scripts, `reasoner_results.json` và logs) được quản lý trực tiếp qua GitHub tại `ontology/cces_tbox_v1/`. *(Gói ZIP đóng gói trùng lặp đã được loại bỏ theo chính sách quản lý phiên bản qua GitHub.)*
