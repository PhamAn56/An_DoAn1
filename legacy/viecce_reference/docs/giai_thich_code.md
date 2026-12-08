> [!NOTE]
> **LEGACY_REFERENCE (VieCCE gốc):** Tài liệu này được kế thừa nguyên bản từ repository nguồn VieCCE (`CygnuS2610/Doan_1`, commit `a4849ac`) chỉ nhằm mục đích tham khảo đối chiếu mã nguồn cũ trong `src/`. Một số chi tiết trong tài liệu này không phản ánh cấu trúc hoặc quy chuẩn hiện hành của **CCES** (xem [README.md](../README.md) và [docs/audit/VIECCE_REPOSITORY_AUDIT.md](audit/VIECCE_REPOSITORY_AUDIT.md)).

# HƯỚNG DẪN CHI TIẾT VÀ GIẢI THÍCH MÃ NGUỒN HỆ THỐNG VIECCE

Tài liệu này giải thích chi tiết toàn bộ mã nguồn của hệ thống **VieCCE (Vietnam Compliance Cost Estimation)**. Hệ thống kết hợp giữa Mô hình ngôn ngữ lớn (LLM), Đồ thị tri thức (Knowledge Graph - Ontology) và các luật lập luận SWRL để tự động trích xuất và lượng hóa chi phí tuân thủ pháp luật từ văn bản quy phạm pháp luật tiếng Việt.

---

## 1. TỔNG QUAN KIẾN TRÚC HỆ THỐNG (PIPELINE)

Hệ thống được thiết kế dưới dạng pipeline tuần tự gồm 8 bước chính được điều phối bởi tệp điều phối `run_all.py`:

```mermaid
graph TD
    A[dataset.xlsx - Văn bản gốc] -->|Step 2: extract.py| B[output.xlsx - Dữ liệu trích xuất]
    B -->|Step 2.5: split_data.py| C[ontology_data.json]
    B -->|Step 2.5: split_data.py| D[evaluation_data.json]
    C -->|Step 3: map_data.py| E[step3_raw_kg.owl]
    E -->|Step 4: labeling.py + HermiT| F[step4_labeled_kg.owl]
    F -->|Step 5: store.py| G[step5_stored_kg.owl]
    G -->|Step 6: calculate.py| H[step6_calculated_kg.owl]
    H -->|Step 7_8: report_traceability.py| I[Traceable_Report.md]
    H -->|Step 7_8: report_traceability.py| J[Model_Comparison.md]
    D -->|Step 4.5: run_baselines.py| K[baselines_results.json]
    K -->|So sánh hiệu năng| J
```

---

## 2. GIẢI THÍCH CHI TIẾT TỪNG TỆP MÃ NGUỒN

### 2.1. Tệp điều phối toàn hệ thống: `run_all.py`
* **Vị trí:** Thư mục gốc (`run_all.py`)
* **Vai trò:** Đóng vai trò là "nhạc trưởng" điều phối toàn bộ các bước trong hệ thống. Nó kiểm tra môi trường ảo (Virtual Environment), kích hoạt mã hóa ký tự UTF-8 cho console Windows và chạy tuần tự từng script con thông qua tiến trình con (`subprocess`).
* **Các tham số đầu vào:**
  * `--skip-extract`: Cờ bỏ qua Bước 2 (Trích xuất LLM) để tiết kiệm chi phí API và thời gian chạy khi tệp dữ liệu trung gian `data/output/output.xlsx` đã tồn tại sẵn.
* **Các hàm quan trọng:**
  * `run_step(step_name, command_args)`: Sử dụng `subprocess.run` để thực thi câu lệnh python của từng bước một cách độc lập. Hàm cấu hình `PYTHONIOENCODING = "utf-8"` để đảm bảo log ghi ra không bị lỗi ký tự tiếng Việt.
  * `main()`: Quản lý luồng chạy chính và danh sách các bước cần thực hiện.

---

### 2.2. Bước 2: Trích xuất thông tin bằng LLM (`src/core/step2_extract.py`)
* **Vị trí:** `src/core/step2_extract.py`
* **Đầu vào:** Tệp Excel văn bản gốc `data/input/dataset.xlsx` (chứa nội dung các điều khoản luật điện lực).
* **Đầu ra:** Tệp Excel trung gian `data/output/output.xlsx` (chứa văn bản gốc kèm các trường thông tin trích xuất phi cấu trúc dưới định dạng chuỗi JSON).
* **Thư viện chính:** `openai` (giao tiếp API), `pandas` (xử lý tệp Excel), `concurrent.futures.ThreadPoolExecutor` (chạy đa luồng tăng tốc).
* **Nguyên lý hoạt động:**
  1. Khởi tạo một OpenAI client kết nối tới API của DeepSeek (`https://api.deepseek.com`) và cấu hình mô hình `deepseek-v4-flash` với `temperature = 0.1` để tăng độ ổn định của dữ liệu đầu ra.
  2. Định nghĩa hệ thống hướng dẫn (`SYSTEM_PROMPT`) quy định chặt chẽ cấu trúc JSON phản hồi, định nghĩa 5 loại chi phí theo Bộ Tư pháp, các ràng buộc chuẩn hóa thực thể và hành động theo từ vựng kiểm soát (Controlled Vocabulary - ví dụ: *Enterprise*, *FilingAction*, *ReportingAction*,...).
  3. Sử dụng `ThreadPoolExecutor` với tối đa 10 luồng chạy đồng thời (`max_workers=10`) để gửi không đồng bộ nội dung các điều khoản luật lên API, tăng tốc độ xử lý gấp nhiều lần so với chạy tuần tự.
* **Các hàm quan trọng:**
  * `call_deepseek(text)`: Thực hiện gọi API kèm cơ chế thử lại (`retry`) tối đa 3 lần nếu mạng bị ngắt kết nối hoặc API bị quá tải. Hàm ép buộc kết quả trả về phải là một JSON object hợp lệ thông qua `response_format={"type": "json_object"}`.
  * `jaccard_similarity(gt_str, pred_list)`: Tính toán độ tương đồng Jaccard giữa nhãn trích xuất của chuyên gia (Ground Truth) và nhãn trích xuất từ mô hình để đánh giá tức thời độ chính xác.
  * `process_single_row(idx, row)`: Hàm xử lý cho từng dòng dữ liệu trong Excel. Thực hiện gọi API trích xuất và tính điểm tương đồng.

---

### 2.3. Bước 2.5: Tách luồng dữ liệu JSON (`src/utils/step2_5_split_data.py`)
* **Vị trí:** `src/utils/step2_5_split_data.py`
* **Đầu vào:** `data/output/output.xlsx` (kết quả từ Bước 2).
* **Đầu ra:** 
  * `data/output/evaluation_data.json` (Dành cho việc so khớp độ chính xác và đánh giá chỉ số).
  * `data/output/ontology_data.json` (Dành cho việc tạo các cá thể trong đồ thị tri thức Ontology).
* **Nguyên lý hoạt động:**
  * Đọc tệp Excel và lọc các dòng được gán nhãn có phát sinh chi phí (`predicted_is_compliance_cost = True`).
  * Thực hiện phân tách dữ liệu thành 2 luồng rõ rệt:
    * Luồng đánh giá (`evaluation_data.json`): Giữ nguyên các chuỗi thô nguyên bản (`raw`) từ văn bản để kiểm tra khả năng trích xuất thông tin.
    * Luồng bản đồ hóa tri thức (`ontology_data.json`): Chỉ giữ lại các nhãn chuẩn hóa (`standard`) phù hợp với lớp (Class) trong Ontology của hệ thống nhằm phục vụ cho việc ánh xạ dữ liệu tự động.

---

### 2.4. Bước 3: Ánh xạ dữ liệu vào đồ thị tri thức (`src/core/step3_map_data.py`)
* **Vị trí:** `src/core/step3_map_data.py`
* **Đầu vào:** Tệp JSON chuẩn hóa `data/output/ontology_data.json`.
* **Đầu ra:** Đồ thị tri thức dạng thô `data/output/step3_raw_kg.owl`.
* **Thư viện chính:** `owlready2` (thư viện thao tác trực tiếp với Ontology dạng OWL/RDF bằng Python).
* **Nguyên lý hoạt động:**
  1. Định nghĩa cấu trúc lớp (T-Box) của Ontology **VieCCE** bằng các Class trong Python kế thừa từ lớp `Thing`.
  2. Thiết lập các thuộc tính quan hệ (ObjectProperty) như `hasSubject`, `hasAction`, `usesDocument` và các thuộc tính dữ liệu (DataProperty) như `annualCostAmount`, `frequencyPerYear`.
  3. Lọc qua danh sách các nghĩa vụ pháp lý từ tệp JSON đầu vào. Với mỗi nghĩa vụ, nó tạo ra các cá thể cụ thể (A-Box) như các Procedure (`Obl_QD_13_2020_TTg_3_9_1_0`), các Subject (`Subj_Doanh_nghiep`), các Action (`Act_QD_13_2020_TTg_3_9_1_0_0`).
  4. Tạo các quan hệ liên kết (ví dụ: gán thuộc tính `hasAction` liên kết cá thể Procedure tới cá thể Action tương ứng).
* **Hàm quan trọng:**
  * `create_ontology()`: Xây dựng cấu trúc rỗng cho mô hình tri thức, định nghĩa các quan hệ không giao nhau giữa các loại chi phí (`AllDisjoint`).
  * `build_instances(onto)`: Đọc tệp JSON và khởi tạo toàn bộ cá thể thực tế cho đồ thị tri thức.

---

### 2.5. Bước 4: Lập luận gán nhãn tự động bằng luật SWRL (`src/core/step4_labeling.py`)
* **Vị trí:** `src/core/step4_labeling.py`
* **Đầu vào:** Đồ thị tri thức thô `data/output/step3_raw_kg.owl`.
* **Đầu ra:** Đồ thị tri thức đã gán nhãn loại chi phí `data/output/step4_labeled_kg.owl`.
* **Thư viện chính:** `owlready2` và bộ suy luận **HermiT Reasoner** (tích hợp sẵn trong owlready2 dạng tệp `.jar` chạy trên nền Java).
* **Nguyên lý hoạt động:**
  1. Khai báo các luật ngữ nghĩa **SWRL (Semantic Web Rule Language)** mô tả logic nghiệp vụ của Bộ Tư pháp Việt Nam. Ví dụ: *Nếu một thủ tục (Procedure) có hành động gửi báo cáo (ReportingAction) thì đó là một nghĩa vụ hành chính (AdministrativeObligation), từ đó suy luận ra nó phát sinh chi phí hành chính (AdministrativeCost).*
  2. Gọi phương thức `sync_reasoner()` để kích hoạt công cụ lập luận **HermiT**. Bộ suy luận sẽ quét qua toàn bộ cấu trúc tri thức OWL và tự động gán các lớp phân loại nghĩa vụ cho các Procedure.
  3. Do bộ suy luận HermiT chỉ suy luận ra các lớp phân loại (Class Assertion) mà không trực tiếp điền giá trị thuộc tính liên kết ABox (`hasCostComponent`), script thực hiện một bước đồng bộ hóa: Duyệt qua các Procedure đã được gán nhãn lớp bởi bộ lập luận và gán cá thể chi phí tương ứng (`AdminCostComp`, `FeeCostComp`, `InvestCostComp`,...) vào thuộc tính `hasCostComponent`.
  4. Tính toán độ chính xác phân loại của bộ suy luận SWRL so với nhãn gán thủ công của chuyên gia pháp lý.
* **Hàm quan trọng:**
  * `run_labeling()`: Định nghĩa luật SWRL, kích hoạt HermiT reasoner và đồng bộ thuộc tính.
  * `calculate_accuracy(onto)`: Đọc tệp Excel gốc để đối chiếu hiệu năng và in ra bảng Precision, Recall, F1 chi tiết cho từng lớp chi phí.

---

### 2.6. Bước 5: Gắn tham số kinh tế (`src/core/step5_store.py`)
* **Vị trí:** `src/core/step5_store.py`
* **Đầu vào:** 
  * Đồ thị tri thức đã gán nhãn `data/output/step4_labeled_kg.owl`.
  * Tệp cấu hình tham số kinh tế mặc định `data/config/cost_params.json` (chứa mức lương giờ, thời gian đi lại, thời gian tự chuẩn bị của từng hành động).
* **Đầu ra:** Đồ thị tri thức chứa tham số kinh tế `data/output/step5_stored_kg.owl`.
* **Nguyên lý hoạt động:**
  * Tạo cá thể `GlobalParam_2026` kế thừa lớp `CostParameter` để lưu trữ các tham số chung như mức lương giờ mặc định, thời gian đi lại, chi phí dịch vụ mặc định,...
  * Tạo các cá thể `CostParameter` riêng cho từng hành động để lưu trữ thời gian chuẩn bị đặc thù (ví dụ: hành động xin cấp phép `PermitApplicationAction` cần thời gian chuẩn bị lớn hơn nhiều so với hành động báo cáo `ReportingAction`).
  * Khởi tạo cá thể `CostEstimate` gán cho mỗi Procedure để làm chỗ chứa cho kết quả tính toán chi phí ở bước sau.

---

### 2.7. Bước 6: Tính toán lượng hóa chi phí tuân thủ (`src/core/step6_calculate.py`)
* **Vị trí:** `src/core/step6_calculate.py`
* **Đầu vào:**
  * Đồ thị tri thức chứa tham số `data/output/step5_stored_kg.owl`.
  * Cấu hình quy mô thực thể `data/config/affected_entities.json` (số lượng đối tượng chịu tác động của luật).
  * Cấu hình tham số kinh tế `data/config/cost_params.json`.
* **Đầu ra:** Đồ thị tri thức hoàn chỉnh chứa kết quả tính toán `data/output/step6_calculated_kg.owl`.
* **Nguyên lý hoạt động:**
  * Script thực thi giải thuật lượng hóa chi phí tuân thủ theo mô hình chi phí chuẩn SCM.
  * Với mỗi thủ tục pháp lý (`Procedure`) hoạt động, script thực hiện:
    1. Đọc danh sách các loại chi phí cần tính được suy luận từ thuộc tính `hasCostComponent` (hành chính, đầu tư, phí lệ phí,...).
    2. Nếu có chi phí hành chính (`AdministrativeCost`), script sẽ duyệt qua toàn bộ các hành động con (`hasAction`) thuộc thủ tục đó, lấy tham số thời gian chuẩn bị tương ứng để cộng dồn chi phí thời gian.
    3. Tra cứu quy mô đối tượng chịu tác động ($N_i$) từ tệp `affected_entities.json` dựa trên tên hoặc phân loại lớp của chủ thể nghĩa vụ (`hasSubject`).
    4. Thực hiện các phép tính nhân với tần suất thực hiện trong năm ($f_i$) để cho ra tổng chi phí hàng năm.
    5. Ghi các giá trị chi phí đã tính (`annualCostAmount`, `onceCostAmount`) và **chuỗi công thức tính toán chi tiết** (`calculationFormula`) trực tiếp vào Ontology để đảm bảo tính minh bạch và khả năng truy vết.
* **Hàm quan trọng:**
  * `get_entity_count(subject_inst, onto, config)`: Tra cứu quy mô thực thể chịu tác động. Nếu thực thể có cấu hình cụ thể (ví dụ: *Tập đoàn Điện lực Việt Nam* = 1), hàm sẽ trả về giá trị đó. Ngược lại, hàm trả về giá trị mặc định của lớp đối tượng tương ứng (ví dụ: *Doanh nghiệp* = 5,000).
  * `compute_cost(proc, onto, entity_config, cost_params)`: Thực thi toàn bộ phép tính số học của thuật toán lượng hóa chi phí cho một thủ tục pháp lý.

---

### 2.8. Bước 7 & 8: Xuất báo cáo và truy vết ngược (`src/core/step7_8_report_traceability.py`)
* **Vị trí:** `src/core/step7_8_report_traceability.py`
* **Đầu vào:** Đồ thị tri thức hoàn chỉnh chứa kết quả `data/output/step6_calculated_kg.owl`.
* **Đầu ra:** 
  * Báo cáo chi tiết hệ thống `result/Traceable_Report.md`.
  * Bảng so sánh so khớp mô hình `result/Model_Comparison.md`.
* **Nguyên lý hoạt động:**
  * Duyệt qua toàn bộ cơ sở tri thức đã tính toán để tổng hợp chi phí toàn xã hội.
  * Xuất ra báo cáo dạng Markdown trình bày tổng quan chi phí theo từng văn bản, bảng tổng hợp toàn bộ các điều khoản.
  * Với mỗi điều khoản phát sinh chi phí, hệ thống thực hiện **truy vết ngược 6 bước** từ kết quả cuối cùng ngược lại văn bản luật gốc.
* **Hàm quan trọng:**
  * `generate_accuracy_section(onto)`: Thực hiện tính toán lại toàn bộ độ chính xác phân loại của Reasoner và so sánh với các tệp baselines, ghi ra bảng phân tích so sánh chi tiết.
  * `generate_report()`: Hàm sinh báo cáo Markdown chính, gom dữ liệu từ đồ thị tri thức, cấu hình tham số và thông tin trích xuất thô để vẽ lên sơ đồ truy vết hình cây cho từng điều khoản.

---

### 2.9. Tệp đánh giá mô hình so sánh: `src/baselines/run_baselines.py`
* **Vị trí:** `src/baselines/run_baselines.py`
* **Đầu vào:** `data/input/dataset.xlsx` và cấu hình hệ thống.
* **Đầu ra:** Tệp dữ liệu kết quả so sánh dạng JSON `data/output/baselines_results.json`.
* **Thư viện chính:** `torch` (PyTorch), `transformers` (hỗ trợ mô hình PhoBERT), `pyvi` (tách từ tiếng Việt), `scikit-learn` (huấn luyện SVM).
* **Nguyên lý hoạt động:**
  * Script này chịu trách nhiệm chạy các mô hình cơ sở (baselines) để chứng minh hiệu năng của đề xuất VieCCE:
    1. **Keyword-Based (Dựa trên từ khóa):** Quét các từ khóa cơ bản để nhận diện và phân loại chi phí.
    2. **TF-IDF + SVM:** Sử dụng đặc trưng tần suất từ ngữ truyền thống để huấn luyện máy vectơ hỗ trợ phân loại qua 5-Fold Cross Validation.
    3. **LLM-Direct (Zero-shot):** Hỏi trực tiếp mô hình ngôn ngữ lớn DeepSeek mà không cho qua hệ thống Ontology và SWRL rules của VieCCE.
    4. **PhoBERT + SVM:** Tách từ tiếng Việt bằng `pyvi`, đưa qua mô hình học sâu `vinai/phobert-base` của VinAI để lấy biểu diễn ngữ nghĩa dạng vectơ (Mean Pooling), sau đó dùng thuật toán SVM phân loại qua 5-Fold Cross Validation.
* **Hàm quan trọng:**
  * `get_phobert_embeddings(texts)`: Trích xuất vectơ đặc trưng ngữ nghĩa cho văn bản tiếng Việt bằng PhoBERT.
  * `run_evaluation()`: Luồng chạy chính thực hiện phân tích chéo hiệu năng của 5 mô hình trên 2 tác vụ nhận diện và phân loại chi phí.

---

### 2.10. Các tệp chạy demo truy vấn tri thức (`demo_chay_query.py` và `demo_sparql.py`)
* **Vị trí:** Thư mục gốc.
* **Đầu vào:** `data/output/step6_calculated_kg.owl`.
* **Vai trò:** Minh chứng khả năng truy vấn tri thức thông qua giao thức ngữ nghĩa chuẩn.
  * `demo_sparql.py` chạy một câu lệnh truy vấn cấu trúc **SPARQL** chuẩn để liệt kê trực tiếp mã điều khoản, loại chi phí và số tiền tương ứng từ đồ thị tri thức.
  * `demo_chay_query.py` là ứng dụng console tương tác cho phép người dùng lựa chọn chạy 3 loại truy vấn khác nhau: (1) Top 10 thủ tục tốn kém nhất, (2) Thống kê chi phí theo từng nhóm Cost Component, (3) Truy vấn tài liệu yêu cầu và phương thức nộp hồ sơ tương ứng của từng thủ tục.

---

## 3. CÁC CÔNG THỨC TOÁN HỌC VÀ LOGIC NGHIỆP VỤ

### 3.1. Mô hình toán học lượng hóa chi phí (SCM - Standard Cost Model)
Chi phí tuân thủ hàng năm của một điều khoản được lượng hóa theo công thức sau:

1. **Chi phí thực hiện thủ tục 1 lần đối với 1 đối tượng ($C_{\text{1 lần}}$):**
   $$C_{\text{1 lần}} = C_{\text{HC}} + C_{\text{PLP}}$$
   Trong đó:
   * $C_{\text{HC}}$ (Chi phí hành chính): 
     $$C_{\text{HC}} = (t_{\text{prep}} + t_{\text{travel}}) \times w + c_{\text{service}}$$
     * $t_{\text{prep}}$: Thời gian chuẩn bị hồ sơ (giờ).
     * $t_{\text{travel}}$: Thời gian đi lại thực hiện thủ tục (giờ).
     * $w$: Mức lương giờ của nhân sự thực hiện (VND/giờ).
     * $c_{\text{service}}$: Chi phí thuê ngoài hoặc chuẩn bị giấy tờ dịch vụ (VND).
   * $C_{\text{PLP}}$ (Phí, lệ phí nộp Nhà nước): Số tiền phí lệ phí chính thức nộp ngân sách.

2. **Chi phí năm đối với 1 đối tượng ($C_{\text{năm}}$):**
   $$C_{\text{năm}} = C_{\text{1 lần}} \times f_i + C_{\text{khác}}$$
   Trong đó:
   * $f_i$: Tần suất thực hiện thủ tục trong năm (ví dụ: định kỳ hàng tháng $f_i=12$, hàng năm $f_i=1$, một lần $f_i=1$).
   * $C_{\text{khác}}$: Cộng dồn các thành phần chi phí đặc thù phát sinh một lần không theo tần suất:
     $$C_{\text{khác}} = C_{\text{ĐT}} + C_{\text{RR}} + C_{\text{KCT}}$$
     * $C_{\text{ĐT}}$: Chi phí đầu tư hạ tầng, thiết bị, vận hành bảo dưỡng ban đầu (InvestmentCost).
     * $C_{\text{RR}}$: Chi phí giảm thiểu rủi ro pháp lý (LegalRiskCost).
     * $C_{\text{KCT}}$: Chi phí không chính thức phát sinh (InformalCost).

3. **Tổng chi phí toàn xã hội hàng năm của điều khoản ($C_{\text{annual}}$):**
   $$C_{\text{annual}} = C_{\text{năm}} \times N_i$$
   Trong đó:
   * $N_i$: Quy mô tổng số đối tượng chịu sự điều chỉnh của điều luật trên toàn quốc.

---

### 3.2. Logic gán nhãn loại chi phí bằng luật SWRL
Dưới đây là một số luật SWRL cốt lõi được định nghĩa trong `step4_labeling.py` để tự động hóa gán nhãn:

* **Luật 1 (ReportingAction → ReportingObligation):**
  $$Procedure(?p) \wedge hasAction(?p, ?a) \wedge ReportingAction(?a) \rightarrow ReportingObligation(?p)$$
* **Luật 6 (ReportingAction → AdministrativeCost):**
  $$Procedure(?p) \wedge hasAction(?p, ?a) \wedge ReportingAction(?a) \rightarrow AdministrativeObligation(?p)$$
  *(Khi là AdministrativeObligation, hệ thống sẽ tự động gán cá thể AdminCostComp vào thuộc tính hasCostComponent ở bước đồng bộ hóa)*.
* **Luật 16 (FeePaymentAction → FeeCost):**
  $$Procedure(?p) \wedge hasAction(?p, ?a) \wedge FeePaymentAction(?a) \rightarrow FeeObligation(?p)$$
* **Luật 17 (InvestmentAction → InvestmentCost):**
  $$Procedure(?p) \wedge hasAction(?p, ?a) \wedge InvestmentAction(?a) \rightarrow InvestmentObligation(?p)$$
* **Luật bổ sung dựa trên tài liệu (Có tài liệu biểu mẫu bắt buộc hành chính):**
  $$Procedure(?p) \wedge usesDocument(?p, ?d) \wedge Document(?d) \rightarrow AdministrativeObligation(?p)$$

---

## 4. HƯỚNG DẪN VẬN HÀNH PIPELINE VÀ KIỂM TRA

Để chạy lại toàn bộ hệ thống từ đầu và tự động cập nhật mọi báo cáo, bạn mở terminal và thực hiện:

### Chạy toàn bộ luồng (bao gồm gọi API LLM trích xuất):
```bash
python run_all.py
```

### Chạy nhanh (bỏ qua bước trích xuất LLM, sử dụng lại dữ liệu trích xuất sẵn có):
```bash
python run_all.py --skip-extract
```

Sau khi chạy xong, kết quả tính toán chi phí tuân thủ pháp luật sẽ tự động được ghi đè và đồng bộ vào:
1. Đồ thị tri thức Ontology: [step6_calculated_kg.owl](file:///d:/Do%20an/data/output/step6_calculated_kg.owl)
2. Báo cáo chi tiết truy vết: [Traceable_Report.md](file:///d:/Do%20an/result/Traceable_Report.md)
3. Bảng đối chiếu so sánh mô hình: [Model_Comparison.md](file:///d:/Do%20an/result/Model_Comparison.md)
