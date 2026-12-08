# ONTOLOGY & SWRL SOURCE AUDIT (TASK 08)

> **Dự án:** Compliance Cost Estimation System (CCES)  
> **Trọng tâm:** Kiểm toán chi tiết cách khởi tạo Ontology (Owlready2), 16 luật SWRL, cơ chế HermiT Reasoner, so sánh 4 trạng thái KG trung gian và đánh giá khả năng kế thừa/điều chỉnh cho CCES.  
> **Lưu ý:** Chưa chỉnh sửa Ontology sản xuất hay bộ luật SWRL trong bước audit này.

---

## 1. Cách Ontology được khởi tạo bằng Python & Owlready2

Ontology không được tách thành file TBox `.owl` độc lập mà được khởi tạo động bằng mã Python trong `src/core/step3_map_data.py#L22-L104`, sau đó **bị mở rộng và khai báo lại một phần ngay trong các bước tiếp theo** (`step4_labeling.py#L266-L282`, `step5_store.py#L15-L34`, `step6_calculate.py#L182-L186`):

- **IRI gốc:** `https://example.org/viecce.owl` (`step3_map_data.py#L8`).
- **Định dạng lưu trữ:** RDF/XML (`onto.save(file=..., format="rdfxml")`).
- **TBox vs ABox:** Trộn lẫn hoàn toàn trong cùng một file `.owl` tại mọi giai đoạn.

### 1.1. Danh mục Classes & Class Hierarchy (Tổng 49 Classes ở trạng thái cuối)

| Nhóm | Lớp cha | Các lớp con (Subclasses) | Nguồn khai báo | Trạng thái trong KG (`step6`) |
|---|---|---|---|---|
| **Văn bản & Nghĩa vụ** | `Thing` | `RegulatoryDocument`, `LegalProvision`, `ComplianceObligation` → `Procedure` | `step3#L25-L28` | Đang dùng (`3` Docs, `98` Provs, `98` Procs). Lưu ý: `step5#L19` khai báo lại `Procedure(Thing)`. |
| **Chủ thể (`Subject`)** | `Thing` | `Enterprise`, `GovernmentAgency`, `Individual`, `Organization`, `Hybrid` | `step3#L30-L35` | `Enterprise` (21), `GovernmentAgency` (19), `Organization` (10), `Individual` (1), `Hybrid` (0). |
| **Hành động (`AdministrativeAction`)** | `Thing` | `ReportingAction`, `FilingAction`, `RegistrationAction`, `DisclosureAction`, `RecordKeepingAction`, `PermitApplicationAction`, `InspectionAction`, `TrainingAction`, `FeePaymentAction`, `InvestmentAction` | `step3#L37-L47` | Đang dùng toàn bộ 10 lớp con (tổng 175 hành động). Lưu ý: `InvestmentAction` và `FeePaymentAction` lại là lớp con của `AdministrativeAction` (lệch ngữ nghĩa), và `step4#L282` khai báo lại `InvestmentAction(Thing)`. |
| **Tài liệu & Nộp hồ sơ** | `Thing` | `Document`, `SubmissionMethod` | `step3#L49-L50` | `Document` (47), `SubmissionMethod` (10). |
| **Tần suất (`Frequency`)** | `Thing` | `AnnualFrequency`, `QuarterlyFrequency`, `MonthlyFrequency`, `OneTimeFrequency`, `AdHocFrequency` | `step3#L52-L57` | `OneTime` (79), `AdHoc` (10), `Annual` (8), `Monthly` (1), `Quarterly` (0). |
| **Thành phần chi phí (`CostComponent`)** | `Thing` | `AdministrativeCost`, `InvestmentCost`, `FeeCost`, `LegalRiskCost`, `InformalCost` | `step3#L59-L64` | 5 cá thể singleton (`1` mỗi lớp). Có `AllDisjoint` giữa 5 lớp con (`step3#L103`). |
| **Ước lượng & Tham số & Provenance** | `Thing` | `CostEstimate`, `CostParameter`, `ExtractionRecord` | `step3#L66-L68` | `CostEstimate` (98), `CostParameter` (12), **`ExtractionRecord` (0 — chưa dùng)**. |
| **Loại nghĩa vụ suy luận (`ComplianceActivityType`)** | `Thing` | Nhóm 1: `ReportingObligation`, `FilingObligation`, `RegistrationObligation`, `InspectionObligation`, `PermitObligation`. Nhóm 2: `AdministrativeObligation`, `FeeObligation`, `InvestmentObligation`, `LegalRiskObligation`, `InformalObligation`. | `step4#L268-L280` | **0 cá thể được lưu trong OWL** (bị mất sau `sync_reasoner()` do chỉ nằm trong đồ thị tạm `http://inferrences/`). |

### 1.2. Object Properties (13 thuộc tính)

| Property | Domain | Range | Khai báo tại | Số liên kết thực tế (`step6`) |
|---|---|---|---|---|
| `containsProvision` | `RegulatoryDocument` | `LegalProvision` | `step3#L80` | 98 |
| `createsObligation` | `LegalProvision` | `ComplianceObligation` | `step3#L81` | 98 |
| `derivedFromProvision` | `ComplianceObligation` | `LegalProvision` | `step3#L79` | 98 |
| `hasSubject` | `ComplianceObligation` | `Subject` | `step3#L70` | 111 (21 Procedure có 0 subject) |
| `hasAction` | `ComplianceObligation` | `AdministrativeAction` | `step3#L71` | 175 |
| `hasFrequency` | `ComplianceObligation` | `Frequency` | `step3#L72` | 98 |
| `usesDocument` | `ComplianceObligation` | `Document` | `step3#L74` | 60 |
| `hasSubmissionMethod` | `ComplianceObligation` | `SubmissionMethod` | `step3#L75` | 13 |
| `hasCostComponent` | `ComplianceObligation` | `CostComponent` | `step3#L73` | 114 (tạo ở Step 4 bằng Python) |
| `hasCostEstimate` | `ComplianceObligation` **+ `Procedure`** (lỗi trùng ở Step 5) | `CostEstimate` | `step3#L76`, `step5#L31` | 98 |
| `usesCostParameter` | `CostEstimate` | `CostParameter` | `step3#L77`, `step5#L30` | 238 |
| `extractedBy` | `ComplianceObligation` | `ExtractionRecord` | `step3#L78` | **0 (chưa dùng)** |
| `managedBy` | `ComplianceObligation` | `GovernmentAgency` | `step3#L82` | **0 (chưa dùng)** |

### 1.3. Data Properties (20 thuộc tính ở trạng thái cuối)

- **18 thuộc tính khai báo từ `step3_map_data.py#L84-L101`:**
  - `provisionCode` (`LegalProvision -> str`, 98), `documentNumber` (`RegulatoryDocument -> str`, 3), `documentTitle` (`RegulatoryDocument -> str`, 3).
  - `isImpactful` (`ComplianceObligation -> bool`, 98).
  - `frequencyPerYear` (`Frequency -> float`, 98).
  - `annualCostAmount` (`CostEstimate -> float`, 98), `onceCostAmount` (`CostEstimate -> float`, 98), `currency` (`CostEstimate -> str`, 98), `calculationFormula` (`CostEstimate -> str`, 98), **`costAmount` (`CostEstimate -> float`, 0 — chưa dùng)**.
  - `preparationTimeHours` (`CostParameter -> float`, 11), `travelTimeHours` (`CostParameter -> float`, 12), `hourlyWage` (`CostParameter -> float`, 12), `serviceCost` (`CostParameter -> float`, 12), `feeAmount` (`CostParameter -> float`, 1), `investmentAmount` (`CostParameter -> float`, 2).
  - **`justificationText` (`ExtractionRecord -> str`, 0 — chưa dùng)**, **`modelName` (`ExtractionRecord -> str`, 0 — chưa dùng)**.
- **2 thuộc tính bổ sung muộn ở `step5_store.py#L27-L28`:**
  - `riskAmount` (`CostParameter -> float`, 1), `informalAmount` (`CostParameter -> float`, 1).
- **Disjointness:** Chỉ có duy nhất 1 axiom `AllDisjoint([AdministrativeCost, InvestmentCost, FeeCost, LegalRiskCost, InformalCost])` (`step3#L103`). Không có `AllDisjoint` giữa các lớp `Subject`, `Action`, hay `Frequency`.

---

## 2. Cách tạo Individuals & Ánh xạ JSON sang Ontology (`step3_map_data.py#L106-L191`)

1. **Khởi tạo 5 Singleton `CostComponent`** (`#L111-L115`): `AdminCostComp`, `FeeCostComp`, `InvestCostComp`, `RiskCostComp`, `InformalCostComp`.
2. **Lọc đầu vào** (`#L119-L123`): Bỏ qua mọi bản ghi thiếu `provision_id` hoặc `is_compliance_cost` là falsy. (Lưu ý: nếu `step2_extract.py` ghi chuỗi `"ERROR"` vào cột này, điều kiện `if not is_cost:` vẫn coi là True!).
3. **Tạo `RegulatoryDocument` & `LegalProvision` & `Procedure`** (`#L125-L143`):
   - `RegulatoryDocument`: IRI = `safe_name(doc_id)`, tái sử dụng qua dict `created_docs`.
   - `LegalProvision`: IRI = `Prov_{safe_doc_id}_{safe_prov}`.
   - `Procedure`: IRI = `Obl_{safe_doc_id}_{safe_prov}`, gắn cứng tỷ lệ **1–1** với `LegalProvision` qua `createsObligation` và `derivedFromProvision`, đồng thời đặt `isImpactful = [True]`.
4. **Tạo `Subject`** (`#L146-L156`): IRI = `Subj_{safe_name(subj_raw)}`.
   - **Lỗi đã xác minh:** Vì IRI chỉ phụ thuộc `raw`, khi `"Chủ đầu tư"` được gán `Enterprise` ở một điều khoản và `Organization` ở điều khoản khác, Owlready2 gộp chung vào 1 cá thể `Subj_Chủ_đầu_tư` mang 2 `rdf:type` (`['Enterprise', 'Organization']`).
   - **Khuyết dữ liệu đã xác minh:** 21/98 `Procedure` không có bất kỳ `Subject` nào trong `step3_raw_kg.owl`.
5. **Tạo `Action`** (`#L159-L167`): IRI = `Act_{safe_doc_id}_{safe_prov}_{i}` (riêng theo từng điều khoản và chỉ số `i`).
6. **Tạo `Frequency`** (`#L170-L178`): Nếu thiếu `frequency_standard`, mặc định gán `"OneTimeFrequency"`. IRI = `Freq_{safe_doc_id}_{safe_prov}`, gắn `frequencyPerYear` từ `FREQ_PER_YEAR` (`Annual=1.0`, `Quarterly=4.0`, `Monthly=12.0`, `OneTime=1.0`, `AdHoc=1.0`).
7. **Tạo `Document` & `SubmissionMethod`** (`#L180-L188`): IRI = `Doc_{safe_name(doc_name)}` và `SM_{safe_name(sm)}` (chia sẻ giữa các thủ tục có cùng tên tài liệu/phương thức nộp).

---

## 3. Kiểm toán toàn bộ Bộ luật SWRL & Cơ chế HermiT Reasoner (`step4_labeling.py`)

### 3.1. Danh sách đầy đủ 16 luật SWRL đang hoạt động (+ 1 luật bị comment + 1 luật Python chết)

| Mã luật trong code | Vị trí | Biểu thức SWRL thực tế | Nhóm | Trạng thái |
|---|---|---|---|---|
| `r1` | `#L294-L295` | `Procedure(?p), hasAction(?p, ?a), ReportingAction(?a) -> ReportingObligation(?p)` | Nhóm 1 | Hoạt động (nhưng kết quả không được lưu vào OWL) |
| `r2` | `#L296-L297` | `Procedure(?p), hasAction(?p, ?a), FilingAction(?a) -> FilingObligation(?p)` | Nhóm 1 | Hoạt động (không lưu vào OWL) |
| `r3` | `#L298-L299` | `Procedure(?p), hasAction(?p, ?a), RegistrationAction(?a) -> RegistrationObligation(?p)` | Nhóm 1 | Hoạt động (không lưu vào OWL) |
| `r4` | `#L300-L301` | `Procedure(?p), hasAction(?p, ?a), InspectionAction(?a) -> InspectionObligation(?p)` | Nhóm 1 | Hoạt động (không lưu vào OWL) |
| `r5` | `#L302-L303` | `Procedure(?p), hasAction(?p, ?a), PermitApplicationAction(?a) -> PermitObligation(?p)` | Nhóm 1 | Hoạt động (không lưu vào OWL) |
| `r6` | `#L309-L310` | `Procedure(?p), hasAction(?p, ?a), ReportingAction(?a) -> AdministrativeObligation(?p)` | Nhóm 2 (Admin) | Hoạt động → đồng bộ `AdminCostComp` |
| `r7` | `#L311-L312` | `Procedure(?p), hasAction(?p, ?a), FilingAction(?a) -> AdministrativeObligation(?p)` | Nhóm 2 (Admin) | Hoạt động → đồng bộ `AdminCostComp` |
| `r8` | `#L313-L314` | `Procedure(?p), hasAction(?p, ?a), RegistrationAction(?a) -> AdministrativeObligation(?p)` | Nhóm 2 (Admin) | Hoạt động → đồng bộ `AdminCostComp` |
| `r9` | `#L315-L316` | `Procedure(?p), hasAction(?p, ?a), DisclosureAction(?a) -> AdministrativeObligation(?p)` | Nhóm 2 (Admin) | Hoạt động → đồng bộ `AdminCostComp` |
| `r10` | `#L317-L318` | `Procedure(?p), hasAction(?p, ?a), RecordKeepingAction(?a) -> AdministrativeObligation(?p)` | Nhóm 2 (Admin) | Hoạt động → đồng bộ `AdminCostComp` |
| `r11` | `#L319-L320` | `Procedure(?p), hasAction(?p, ?a), PermitApplicationAction(?a) -> AdministrativeObligation(?p)` | Nhóm 2 (Admin) | Hoạt động → đồng bộ `AdminCostComp` |
| `r13` | `#L321-L322` | `Procedure(?p), hasAction(?p, ?a), InspectionAction(?a) -> AdministrativeObligation(?p)` | Nhóm 2 (Admin) | Hoạt động → đồng bộ `AdminCostComp` |
| `r15` | `#L323-L324` | `Procedure(?p), hasAction(?p, ?a), TrainingAction(?a) -> AdministrativeObligation(?p)` | Nhóm 2 (Admin) | Hoạt động → đồng bộ `AdminCostComp` |
| `r16` | `#L329-L330` | `Procedure(?p), hasAction(?p, ?a), FeePaymentAction(?a) -> FeeObligation(?p)` | Nhóm 2 (Fee) | Hoạt động → đồng bộ `FeeCostComp` |
| `r17` | `#L333-L334` | `Procedure(?p), hasAction(?p, ?a), InvestmentAction(?a) -> InvestmentObligation(?p)` | Nhóm 2 (Invest) | Hoạt động → đồng bộ `InvestCostComp` |
| `r_teacher_doc` | `#L337-L338` | `Procedure(?p), usesDocument(?p, ?d), Document(?d) -> AdministrativeObligation(?p)` | Nhóm 2 (Bổ sung) | Hoạt động → đồng bộ `AdminCostComp` (gây phân loại chéo) |
| *`r12` (commented)* | `#L327-L328` | `Procedure(?p), hasAction(?p, ?a), PermitApplicationAction(?a) -> FeeObligation(?p)` | Bị tắt | **Bị comment bỏ**, nhưng `step7_8` vẫn in nhầm `Rule 12`! |
| *Python check (chết)* | `#L354-L362` | `proc.feeAmount > 0 -> proc.is_a.append(FeeObligation)` | Đồng bộ Python | **Dead code** (không thể chạy vì `feeAmount` chỉ có ở Step 5 trên `CostParameter`). |

*(Lưu ý: Không có luật SWRL nào suy luận `LegalRiskObligation` hay `InformalObligation`, và không có luật `r14`.)*

### 3.2. Cách HermiT được gọi & Vấn đề đồng bộ Asserted vs Inferred Knowledge
1. **Gọi Reasoner (`step4_labeling.py#L341-L347`):** Gọi `sync_reasoner()` (mặc định là HermiT chạy qua JVM, `infer_property_values=False`). Toàn bộ `sys.stderr` bị chặn vào `io.StringIO()`.
2. **Đồng bộ sang ABox (`step4_labeling.py#L351-L378`):** Vì SWRL chỉ suy luận gán lớp (`AdministrativeObligation(?p)`...) vào ontology suy luận tạm `http://inferrences/` trong bộ nhớ, mã Python duyệt từng `proc` bằng `isinstance(proc, onto.AdministrativeObligation)` (kiểm tra cả asserted + inferred trong bộ nhớ) rồi ghi tường minh `proc.hasCostComponent.append(AdminCostComp)` vào `onto`.
3. **Mất mát tri thức khi lưu (`step4_labeling.py#L407`):** Khi gọi `onto.save(file=str(OUTPUT_OWL), format="rdfxml")`, Owlready2 **chỉ ghi các triple thuộc `onto`**, không ghi đồ thị `http://inferrences/`. Hệ quả đã xác minh bằng XML parser:
   - Toàn bộ 10 lớp `*Obligation` (cả Nhóm 1 và Nhóm 2) có **0 cá thể** trong `step4_labeled_kg.owl`, `step5_stored_kg.owl` và `step6_calculated_kg.owl`.
   - Chỉ duy nhất 114 liên kết `hasCostComponent` (và 16 định nghĩa luật `<swrl:Imp>`) được lưu bền vững.

---

## 4. So sánh 4 file KG trung gian (Đã xác minh trực tiếp từ XML)

| Chỉ số / Thành phần | `step3_raw_kg.owl` | `step4_labeled_kg.owl` | `step5_stored_kg.owl` | `step6_calculated_kg.owl` |
|---|---:|---:|---:|---:|
| **Kích thước (bytes)** | 180,677 | 213,259 | 273,019 | 326,762 |
| **Số Classes** | 38 | **49** (+11 `ComplianceActivityType` & `*Obligation`) | 49 | 49 |
| **Số Object Properties** | 13 | 13 | 13 *(lỗi thêm domain thứ 2 cho `hasCostEstimate`)* | 13 |
| **Số Data Properties** | 18 | 18 | **20** (+`riskAmount`, +`informalAmount`) | 20 |
| **Số luật SWRL (`Imp`)** | 0 | **16** (+3 `Variable`) | 16 | 16 |
| **Số `NamedIndividual`** | 584 | 584 | **694** (+12 `CostParameter`, +98 `CostEstimate`) | 694 |
| **`hasCostComponent`** | 0 | **114** (`Admin`: 81, `Invest`: 29, `Fee`: 4) | 114 | 114 |
| **`hasCostEstimate`** | 0 | 0 | **98** | 98 |
| **`usesCostParameter`** | 0 | 0 | **238** | 238 |
| **`currency`** | 0 | 0 | **98** (`"VND"`) | 98 |
| **`annualCostAmount`** | 0 | 0 | **98** (placeholder `0.0`) | **98** (giá trị tính thực tế) |
| **`onceCostAmount`** | 0 | 0 | 0 | **98** |
| **`calculationFormula`** | 0 | 0 | 0 | **98** |

**Tóm tắt delta theo từng Stage:**
- **Step 3 → Step 4:** Thêm 11 lớp `*Obligation`, 16 luật SWRL, và 114 liên kết `hasCostComponent` (trên 98 thủ tục; trong đó **16 thủ tục đa nhãn**).
- **Step 4 → Step 5:** Thêm 2 Data Properties (`riskAmount`, `informalAmount`), 12 cá thể `CostParameter` (`GlobalParam_2026` + 11 `Param_*`), 98 cá thể `CostEstimate` (placeholder `0.0`), 238 liên kết `usesCostParameter`. Phát sinh lỗi TBox: `hasCostEstimate` bị gắn 2 `rdfs:domain`.
- **Step 5 → Step 6:** Cập nhật giá trị thật cho 98 `annualCostAmount`, bổ sung 98 `onceCostAmount` và 98 chuỗi `calculationFormula`.

---

## 5. Phân tích Chuyên sâu 6 Vấn đề Trọng tâm cho CCES

### 5.1. CostComponent Singleton đang dùng trong VieCCE
- **Thực trạng đã xác minh:** VieCCE tạo duy nhất 5 cá thể cố định (`AdminCostComp`, `FeeCostComp`, `InvestCostComp`, `RiskCostComp`, `InformalCostComp`). Cả 81 thủ tục có chi phí hành chính đều trỏ vào cùng 1 cá thể `AdminCostComp`.
- **Hạn chế:**
  1. Không thể gắn thuộc tính riêng cho từng thành phần chi phí của từng thủ tục (ví dụ: căn cứ tính, trạng thái thiếu tham số, chu kỳ `OneTime`/`Recurring`/`EventDriven`, hay `CostEstimate` riêng của từng loại chi phí).
  2. Gây ra lỗi **tính trùng (double-counting)** khi truy vấn SPARQL tổng hợp theo loại chi phí (`demo_chay_query.py#L103-L117`) trên các thủ tục đa nhãn.

### 5.2. Khả năng tạo CostComponent riêng theo từng căn cứ chi phí
- **Đánh giá:** Hoàn toàn khả thi và **đáp ứng trực tiếp yêu cầu CCES** ("`CostComponent` và `CostEstimate` là hai thực thể khác nhau").
- **Hướng tiếp cận (đề xuất, chưa triển khai):** Thay vì 5 singleton dùng chung toàn cục, mỗi `Procedure` sẽ tạo cá thể `CostComponent` riêng cho từng loại/căn cứ chi phí phát sinh (ví dụ `CC_{proc_id}_Admin`, `CC_{proc_id}_Invest`, `CC_{proc_id}_Fee`), và mỗi `CostComponent` liên kết với `CostEstimate` tương ứng (theo `runId`), lưu rõ nguồn kích hoạt (`triggeredByAction` / `triggeredByDocument`) và nhóm chu kỳ (`costCadence`).

### 5.3. Phân loại Multi-label
- **Thực trạng đã xác minh:** Cơ chế SWRL + đồng bộ Python của VieCCE **hỗ trợ tự nhiên multi-label**: một `Procedure` có thể đồng thời thuộc nhiều lớp `*Obligation` (vì các lớp `*Obligation` không `AllDisjoint`) và liên kết tới nhiều `CostComponent`. Trong `step4_labeled_kg.owl`, có **16/98 thủ tục** mang nhiều hơn 1 nhãn chi phí (ví dụ: `InvestmentCost + AdministrativeCost` hoặc `InvestmentCost + FeeCost`).
- **Điểm cần lưu ý cho CCES:** Vì giữ `AllDisjoint` giữa 5 lớp con của `CostComponent`, một cá thể `CostComponent` chỉ thuộc đúng 1 loại chi phí — hoàn toàn hợp lệ khi mỗi `Procedure` có nhiều cá thể `CostComponent` riêng biệt.

### 5.4. Nguy cơ phân loại chéo giữa các CostComponent
- **Minh chứng đã xác minh trong VieCCE:**
  1. **Luật `r_teacher_doc` (`usesDocument -> AdministrativeObligation`):** Điều khoản `16/2017/TT-BCT 2.10.1.0` chỉ có 1 hành động là `InvestmentAction` nhưng có kèm `Document`. Luật `r_teacher_doc` kích hoạt gán thêm `AdministrativeCost`, nhưng sang Step 6 (`step6_calculate.py#L98-L99`), `InvestmentAction` bị lọc khỏi `ADMIN_ACTION_TYPES`, dẫn đến `AdministrativeCost` được gán nhãn nhưng có **chi phí hành chính = 0 VND** (`Traceable_Report.md#L31`).
  2. **Phân cấp lớp `Action`:** `InvestmentAction` và `FeePaymentAction` đang khai báo là lớp con của `AdministrativeAction` (`step3#L46-L47`). Hiện tại các luật SWRL chỉ khớp lớp con cụ thể nên chưa gây lỗi suy luận chéo, nhưng nếu có bất kỳ luật hay truy vấn SPARQL nào viết theo lớp cha `AdministrativeAction(?a)`, toàn bộ hành động đầu tư và nộp phí sẽ bị phân loại nhầm sang chi phí hành chính!
- **Khuyến nghị cho CCES:** Đổi lớp cha chung thành `ComplianceAction` (tách `AdministrativeAction`, `InvestmentAction`, `FeePaymentAction` ngang hàng); và rà soát điều kiện áp dụng của `r_teacher_doc` (xem mục `CONFIRM-03`).

### 5.5. Khả năng giữ lại hoặc điều chỉnh 16 luật SWRL kế thừa
- **Đánh giá:**
  - **15 luật dựa trên `Action` (`r1..r11, r13, r15, r16, r17`)**: Có thể **giữ lại** lõi ngữ nghĩa vì thuần túy suy luận từ cấu trúc nghiệp vụ (`Procedure + Action`), **hoàn toàn không sử dụng nhãn Ground Truth** (đáp ứng yêu cầu CCES).
  - **Luật `r_teacher_doc`**: Cần xác nhận giữ có điều kiện hay tách thành cảnh báo/ngữ cảnh để tránh tạo `AdministrativeCost` rỗng (`C_admin = 0`).
  - **Luật `r12` (`PermitApplicationAction -> FeeObligation`)**: Đang bị tắt trong code; cần xác nhận tiếp tục tắt (chỉ sinh `FeeCost` khi có hành động nộp phí hoặc bằng chứng lệ phí thực tế) và sửa `SWRL_RULE_MAP` trong báo cáo cho khớp.
  - **Mở rộng cho MVP CCES:** Chỉ định lượng 3 nhóm `AdministrativeCost`, `InvestmentCost`, `FeeCost` (giữ `LegalRiskCost` và `InformalCost` trong TBox nếu cần tương thích học thuật, hoặc loại khỏi bước lượng hóa MVP).

### 5.6. Khả năng tách TBox và ABox (cùng `versionId` và `runId`)
- **Đánh giá:** Rất thuận lợi và nên làm ngay khi thiết kế Ontology CCES ở giai đoạn tiếp theo:
  - **TBox tĩnh (`cces_tbox.owl`):** Chứa toàn bộ Classes, Object Properties, Data Properties (bao gồm `versionId` dạng Data Property trên `RegulatoryDocument`/`LegalProvision`/`Procedure`, chưa tạo class `LegalVersion`), `AllDisjoint`, và bộ luật SWRL chuẩn. Không cho phép các script downstream tự ý khai báo lại TBox.
  - **ABox động theo phiên (`cces_abox_<run_id>.owl`):** Import TBox, chỉ chứa các cá thể dữ liệu, kết quả suy luận (vật chất hóa đầy đủ cả `*Obligation` và `CostComponent` riêng), `CostParameter` đã dùng (gồm cả quy mô đối tượng `N_i`), `CostEstimate`, và `analysisRunId` / `calculationRunId` trỏ về Application Database.

---

## 6. Đối chiếu Khác biệt giữa Bài báo gốc và Mã nguồn

- **Bài báo VieCCE gốc:** **Chưa tìm thấy trong workspace** nên chưa thể đối chiếu trực tiếp từng công thức, ký hiệu và số liệu trong bài báo.
- **Đối chiếu giữa tài liệu mô tả nội bộ (`README.md`, `docs/giai_thich_code.md`, `Demo_Chay_Query.md`) và mã nguồn thực tế:**
  - Đã xác minh 7 điểm sai lệch cụ thể (trình bày chi tiết tại Mục 4 của `VIECCE_REPOSITORY_AUDIT.md`), nổi bật nhất là: `step4` không lưu inferred `*Obligation` vào file OWL; `step7_8` báo cáo nhầm `Rule 12` và tham số external cost; `demo_chay_query.py` Query 2 tính trùng chi phí của thủ tục đa nhãn; `traceability_audit_notes.md` còn số liệu snapshot cũ (`101` vs `98` thủ tục).
