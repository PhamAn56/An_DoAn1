# PHASE2_HANDOFF — Task 08 — implementation v0.3 experimental (Updated after Actual Pellet Validation)

**Status: 14/14 RDF structural/matching checks PASS; 14/14 Actual Pellet Reasoner tests PASS (Owlready2 0.47 + OpenJDK 11.0.25); chờ kiểm tra GUI Protégé 5.6.9 và người dùng xác nhận nghiệm thu Task 08. Task 09 chưa bắt đầu.**

## 1. Căn cứ và phạm vi
- Quyết định của người dùng ngày 08/12/2026: dataset chính thức `Legal_Compliance_Dataset_v2(3).xlsx` (SHA-256 `00666de1721c65d73892851f0dc1da8c2bbd0e851ff3995ed840d2a05e0cf51b`, không sửa đổi); giữ 49 lớp; không tạo `LegalVersion` / `AnalysisRun` / `CalculationRun` / BPM class; chấp thuận 3 object properties + 26 datatype properties để thử nghiệm; C01–C03 là bộ luật thử nghiệm, chưa là bộ luật bao phủ toàn bộ dataset.
- Phase 1 đã đối chiếu trực tiếp: `CCES_Business_Process_Model_Final` (3 Figures), `CCES_Use_Case_Diagram` (UC01–UC09), `CCES_System_Architecture_Only`, `CCES_Architecture_Sequence_Final` (chỉ sử dụng trang 2–7: SD01–SD06, bỏ trang 1), và `CCES_ERD_Final` (8 bảng, 7 FK).
- `VieCCE_Original` (branch `main`, commit `a4849ac476a8fb05737529daacae94b085c606b2`) giữ nguyên chỉ đọc; mọi thao tác chỉ thực hiện trên `CCES` (commit khởi điểm chuẩn hóa `46e213e`, không có remote). Đã tạo `CCES/AGENTS.md` lưu quy tắc repository safety lâu dài.
- Lưu ý tài liệu đầu vào: tệp bài báo VieCCE đính kèm có đuôi `.pdf.crdownload` (tải chưa hoàn tất) nên không đọc trực tiếp được; `step6_calculated_kg.owl` đã được đối chiếu từ trước.

## 2. Sản phẩm và kết quả kiểm thử Pellet thực tế (08/12/2026)
- **Môi trường kiểm thử cô lập:** `CCES\.venv` (Python `3.12.7`, `rdflib==7.6.0`, `owlready2==0.47`, `pyparsing==3.3.3`) + `OpenJDK 11.0.25+9` từ `D:\Protege-5.6.9\jre\bin\java.exe` (không sửa Python/Java toàn hệ thống, không cài ML/baseline packages).
- **Schema thử nghiệm (giữ nguyên, không sửa OWL):**
  - `CCES/ontology/task08_experimental/generated/cces_tbox_experimental.owl`: 49 Classes, 16 ObjectProperties, 46 DatatypeProperties (tất cả có đúng 1 domain, 1 range), 0 NamedIndividuals, 1 `AllDisjointClasses` (5 lớp chi phí), 3 SWRL rules C01–C03.
  - `CCES/ontology/task08_experimental/generated/inherited_schema_rules_archive.owl`: 49 Classes, 13 ObjectProperties, 20 DatatypeProperties, 16 SWRL rules kế thừa (không nạp chung World với schema thử nghiệm do cùng IRI `https://example.org/viecce.owl`).
- **Sửa lỗi kỹ thuật tối thiểu trong `run_reasoner_tests.py` (không sửa OWL hay expected results):**
  1. Đổi `path.as_uri()` / `output.as_uri()` → `str(path)` / `str(output)` (dòng 25, 48) để khắc phục `OSError [Errno 22]` của Owlready2 trên Windows.
  2. Chuẩn hóa `owlready2.reasoning._PELLET_CLASSPATH` bằng `os.path.relpath(p)` trên Windows (dòng 19–21) để JVM tải được `pellet.Pellet` khi đường dẫn thư mục chứa ký tự tiếng Việt (`Đồ án 1`).
  3. Dùng `owlready2==0.47` thay cho `0.51` (do `0.51` đóng gói `jena-arq-fixed2.10.0.jar` biên dịch bằng Java 25 class v69.0, không tương thích OpenJDK 11 v55.0).
- **Kết quả Actual Pellet Validation (`reasoner_validation_04/`):**
  - **14 / 14 PASS** (`reasoner_results.json`, `reasoner_execution.log`, `reasoner_execution_log.txt`, và 13 tệp `*_inferred.owl`).
  - Xác nhận thành công `swrlb:greaterThan` với `xsd:decimal` (`fee`, `multi`, `cross_component`, `conflict`).
  - Xác nhận Pellet thực sự phát hiện mâu thuẫn disjointness (`OwlReadyInconsistentOntologyError` → `REJECTED_INCONSISTENT`) ở case `conflict`.
  - Xác nhận 13/13 case nhất quán lưu được inferred triples xuống đĩa và mở lại trong Owlready2 World mới mà không cần chạy lại Reasoner.
  - Xác nhận đầy đủ `revision_before`/`revision_after` (làm mới suy luận trên URI `CostComponent` ổn định) và `run1_trace`/`run2_trace` (truy vết `CostEstimate → CostComponent → Procedure → LegalProvision → RegulatoryDocument` và bảo toàn 2 Parameter Snapshot `60000/240000` và `80000/320000`).

## 3. Rà soát Property & Tích hợp Phase 1
- Xem chi tiết tại `CCES/ontology/task08_experimental/TASK08_VALIDATION_NOTES.md`:
  - 3 Object Properties và 24/26 Data Properties phù hợp trực tiếp với BPM, ERD (8 bảng/7 FK) và SD01–SD06.
  - 2 Data Properties cần xác nhận (`extractionRunId`, `extractionDecision`) để tránh chồng chéo trách nhiệm với SQLite `DS-APP` / `isImpactful`.
  - Toàn bộ 8 tiêu chí tích hợp Phase 1 (tách vai trò SQLite vs KG, `ParameterValue.target_uri`, bất biến Parameter Snapshot, không union tùy tiện Knowledge Revision, làm mới suy luận, giữ ổn định `CostComponent`, chỉ ghi `CostEstimate` khi định lượng được) đều được đáp ứng ở mức Ontology/Schema.

## 4. Giới hạn & Hạng mục còn lại trước khi nghiệm thu Task 08
1. **Kiểm tra GUI Protégé 5.6.9 (`D:\Protege-5.6.9\Protege.exe`):** Chưa thực hiện tự động; đã cung cấp hướng dẫn 3 bước kiểm tra thủ công trong `TASK08_VALIDATION_NOTES.md`.
2. **Độ phủ C01–C03 trên dataset thật (159 đơn vị phân tích):** C01–C03 mới là bộ luật thử nghiệm trên synthetic fixtures; chưa chạy LLM/SWRL trên toàn bộ dataset và chưa xử lý hành chính không hồ sơ hoặc phí chưa có mức `officialFeeVND` chính thức.
3. **Các quyết định cần người dùng CONFIRM trước Task 09:** Namespace URI sản xuất, xử lý 2 property `KEEP_REVIEW` (`extractionRunId`, `extractionDecision`), phạm vi mở rộng luật SWRL sản xuất, và xác nhận nghiệm thu Task 08 sau khi kiểm tra Protégé.
