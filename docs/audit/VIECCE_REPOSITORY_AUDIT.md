# VIECCE REPOSITORY AUDIT (TASK 08)

> **Dự án:** Compliance Cost Estimation System (CCES) — Đồ án 1, Hệ thống thông tin quản lý, ĐHBK Hà Nội  
> **Ngày thực hiện audit:** 07/12/2026  
> **Phạm vi:** Kiểm toán toàn bộ mã nguồn kế thừa từ VieCCE (`VieCCE_Original`), chưa chỉnh sửa mã nguồn nghiệp vụ, chưa chạy lại pipeline, chưa gọi LLM API.

---

## 1. Tổng quan Repository & Trạng thái Bản sao

### 1.1. Thông tin nguồn kế thừa (Đã xác minh)
| Thuộc tính | Giá trị đã xác minh |
|---|---|
| **Repository URL** | `https://github.com/CygnuS2610/Doan_1` |
| **Branch** | `main` |
| **Commit SHA** | `a4849ac476a8fb05737529daacae94b085c606b2` |
| **Commit message gần nhất** | `Prepare runnable VieCCE demo and reviewed evaluation artifacts` |
| **Giấy phép (LICENSE)** | MIT License (`VieCCE_Original/LICENSE#L1-L21`, Copyright 2026) |
| **Tổng số file theo dõi** | 52 file (không tính thư mục `.git`) |

### 1.2. Trạng thái bản sao trên workspace `D:\Đồ án 1\REPO CCES` (Đã xác minh)
- Trước khi thao tác, thư mục `D:\Đồ án 1\REPO CCES` hoàn toàn trống (0 tệp/thư mục).
- **`VieCCE_Original/`**: Clone trực tiếp từ `https://github.com/CygnuS2610/Doan_1` (branch `main`, commit `a4849ac476a8fb05737529daacae94b085c606b2`), chỉ dùng để đọc, tham khảo và đối chiếu (`git status` sạch).
- **`CCES/`**: Bản sao độc lập (sao chép toàn bộ 52 file từ `VieCCE_Original`, loại trừ `.git`), đã khởi tạo Git repository mới cục bộ trên nhánh `main` (commit khởi điểm chuẩn hóa `46e213e`), **không cấu hình bất kỳ remote nào** (`git remote -v` rỗng) nhằm loại trừ nguy cơ push nhầm lên repository gốc. Tệp `LICENSE` được bảo toàn nguyên vẹn.
- **Tài liệu chưa tìm thấy trong workspace:**
  - Không tìm thấy workbook `Legal_Compliance_Dataset_v2(1).xlsx` (hoặc các phiên bản dataset mới 4 Sheet / V1–V2–V3 / 159 đơn vị phân tích) trong `D:\Đồ án 1\REPO CCES`.
  - Không tìm thấy toàn văn bài báo VieCCE gốc (`.pdf`, `.docx`, `.tex`) trong workspace hay trong `VieCCE_Original` (chỉ có 1 trích đoạn bảng LaTeX tại `result/baselines_reviewed/baseline_section.tex` và ghi chú nhắc tới bản thảo `CSoNet_2026_Huy__Copy_ (1)` tại `result/traceability_audit_notes.md#L38`).

---

## 2. Cấu trúc Source Code thực tế

```text
VieCCE_Original/ (và bản sao nền CCES/)
├── .env.example                                # Mẫu biến môi trường DEEPSEEK_API_KEY
├── .gitignore
├── LICENSE                                     # MIT License
├── README.md                                   # Hướng dẫn cài đặt, vận hành và công thức SCM
├── Demo_Chay_Query.md                          # Tài liệu hướng dẫn 3 truy vấn SPARQL mẫu
├── requirements.txt                            # 14 gói phụ thuộc Python (core + ML + optional)
├── run_all.py                                  # Bộ điều phối CLI toàn pipeline
├── run_all.bat / run_all.sh                    # Wrapper gọi .venv + run_all.py
├── demo_chay_query.py                          # CLI tương tác 3 truy vấn SPARQL
├── demo_sparql.py                              # Script chạy nhanh 1 truy vấn SPARQL
├── docs/
│   ├── DEPLOYMENT.md                           # Tài liệu triển khai mẫu (lỗi thời so với code)
│   ├── giai_thich_code.md                      # Giải thích mã nguồn (có nhiều điểm lệch code)
│   ├── yeu_cau_do_an.md                        # Hướng dẫn viết báo cáo LaTeX Đồ án Toán ứng dụng
│   └── Pineline.png                            # Sơ đồ pipeline dạng ảnh
├── data/
│   ├── config/
│   │   ├── affected_entities.json              # Quy mô đối tượng tác động N_i (default + 6 specific)
│   │   └── cost_params.json                    # Tham số SCM chung và theo 11 loại Action
│   ├── input/
│   │   └── dataset.xlsx                        # 1 sheet ('Sheet 1'), 180 dòng / 179 bản ghi hợp lệ
│   └── output/
│       ├── output.xlsx                         # Kết quả trích xuất LLM lưu sẵn (179 dòng)
│       ├── evaluation_data.json                # 179 bản ghi raw cho đánh giá & báo cáo
│       ├── ontology_data.json                  # 179 bản ghi chuẩn hóa (98 is_compliance_cost=True)
│       ├── step3_raw_kg.owl                    # KG thô (38 classes, 584 individuals)
│       ├── step4_labeled_kg.owl                # KG sau SWRL + đồng bộ (49 classes, 16 Imp, 584 indivs)
│       ├── step5_stored_kg.owl                 # KG sau gắn tham số (20 DataProps, 694 indivs)
│       ├── step6_calculated_kg.owl             # KG sau tính chi phí (98 CostEstimates có kết quả)
│       ├── baselines_results.json              # Kết quả baseline cũ
│       └── llm_baseline_cache.json             # Cache LLM baseline cũ
├── result/
│   ├── Traceable_Report.md                     # Báo cáo truy vết 6 bước (tổng 2,551,892,680,000 VND)
│   ├── Model_Comparison.md                     # Bảng so sánh mô hình (định dạng cũ, 5 lớp)
│   ├── traceability_audit.json                 # Kết quả audit toán học & cấu trúc (98 procedures)
│   ├── traceability_audit_notes.md             # Ghi chú audit (còn số liệu cũ 101 procedures)
│   └── baselines_reviewed/                     # Bộ kết quả baseline đã rà soát (3 lớp hoạt động)
└── src/
    ├── core/
    │   ├── step2_extract.py                    # Trích xuất LLM đa luồng (DeepSeek API)
    │   ├── step3_map_data.py                   # Khởi tạo Ontology TBox & ABox từ JSON
    │   ├── step4_labeling.py                   # 16 luật SWRL + HermiT + đồng bộ CostComponent
    │   ├── step5_store.py                      # Nạp CostParameter và placeholder CostEstimate
    │   ├── step6_calculate.py                  # Tính chi phí SCM (Algorithm 1) và ghi vào KG
    │   └── step7_8_report_traceability.py      # Sinh báo cáo Markdown truy vết ngược 6 bước
    ├── utils/
    │   ├── step2_5_split_data.py               # Tách output.xlsx -> evaluation_data.json & ontology_data.json
    │   └── audit_traceability.py               # Kiểm toán độc lập (read-only) cấu trúc & số học KG
    └── baselines/
        ├── run_baselines.py                    # Wrapper chuyển tiếp sang run_reviewed_baselines.py
        ├── run_reviewed_baselines.py           # Đánh giá 5 phương pháp (Keyword, TF-IDF, PhoBERT, LLM, VieCCE)
        ├── run_ablation_trial.py               # Thử nghiệm ablation (bỏ luật r_teacher_doc & Python mapping)
        ├── validate_reviewed_results.py        # Kiểm tra chéo tính toàn vẹn kết quả baseline
        └── write_reviewed_section.py           # Xuất Model_Comparison.md và baseline_section.tex
```

---

## 3. Phân tích chi tiết từng Module

### 3.1. `run_all.py` (Điều phối pipeline)
1. **Chức năng:** Điều phối chạy tuần tự toàn bộ pipeline bằng `subprocess.run`, hỗ trợ cờ `--skip-extract`, `--skip-baselines`, `--allow-api`, `--baseline-model`, `--dry-run` (`run_all.py#L12-L71`).
2. **Input:** Tham số CLI; kiểm tra sự tồn tại của `data/input/dataset.xlsx` và (nếu `--skip-extract`) `data/output/output.xlsx` (`run_all.py#L49-L54`).
3. **Output:** Log tiến độ trên stdout/stderr và kích hoạt các file output của từng bước con.
4. **Hàm/lớp chính:** `build_steps(args)` (`#L12-L31`), `main()` (`#L34-L71`).
5. **Thư viện phụ thuộc:** Standard library (`argparse`, `os`, `pathlib`, `subprocess`, `sys`, `time`).
6. **Quan hệ:** Gọi lần lượt `step2_extract.py` → `step2_5_split_data.py` → `step3_map_data.py` → `step4_labeling.py` → `step5_store.py` → `step6_calculate.py` → `step7_8_report_traceability.py` → `audit_traceability.py` → `run_reviewed_baselines.py`.
7. **Hard-code:** Đường dẫn tương đối của 9 script (`#L15-L28`), `data/input/dataset.xlsx`, `data/output/output.xlsx`, mặc định `--baseline-model deepseek-chat` (`#L39`).
8. **Giả định dữ liệu:** Mọi bước dùng chung thư mục `data/output/` toàn cục, ghi đè trực tiếp không phân tách theo `run_id` hay `version_id`.
9. **Hạn chế / nguy cơ:** Nếu một bước giữa lỗi, các file của bước trước đã bị ghi đè (`#L66`); không phù hợp cho chạy đồng thời nhiều phiên trên Web App.
10. **Khả năng tái sử dụng trong CCES:** `MODIFY` — Chỉ giữ làm CLI dev/batch runner; trên Web App cần thay bằng tầng Service/Job Orchestrator quản lý theo `AnalysisRun` và `CalculationRun`.

---

### 3.2. `src/core/step2_extract.py` (Trích xuất thông tin bằng LLM)
1. **Chức năng:** Đọc từng điều khoản từ Excel, gọi DeepSeek API đa luồng (`ThreadPoolExecutor(max_workers=10)`) với `SYSTEM_PROMPT` chứa Controlled Vocabulary và 5 ví dụ few-shot, trích xuất `is_compliance_cost`, `subjects`, `actions`, `frequency`, `document`, `submission_methods`, `deadline`, `justification`, đồng thời đối chiếu sơ bộ với các cột Ground Truth (`step2_extract.py#L44-L392`).
2. **Input:** `data/input/dataset.xlsx` (sheet `Sheet 1`), biến môi trường `DEEPSEEK_API_KEY`.
3. **Output:** `data/output/output.xlsx` (giữ nguyên các cột đầu vào và bổ sung 15 cột `predicted_*` và `match_*`, `#L344-L355`).
4. **Hàm/lớp chính:** `build_user_prompt(text)` (`#L202`), `call_deepseek(text)` (`#L205-L230`), `jaccard_similarity(gt_str, pred_list)` (`#L232-L243`), `process_single_row(idx, row)` (`#L251-L324`), `main()` (`#L326-L392`).
5. **Thư viện phụ thuộc:** `pandas`, `openpyxl`, `python-dotenv`, `openai`, `concurrent.futures`, `threading`.
6. **Quan hệ:** Xuất `output.xlsx` làm đầu vào cho `step2_5_split_data.py`.
7. **Hard-code:**
   - File: `data/input/dataset.xlsx`, `data/output/output.xlsx`, `SHEET_NAME = "Sheet 1"` (`#L18-L20`).
   - Tên 10 cột tiếng Việt (`#L22-L32`).
   - API: `base_url="https://api.deepseek.com"`, `MODEL_NAME = "deepseek-chat"`, `TEMPERATURE = 0.1`, `max_workers = 10` (`#L39-L42, L357`). Lưu ý: `DELAY_SECONDS = 0.5` được khai báo ở `#L42` nhưng không hề được sử dụng.
   - `OpenAI` client được khởi tạo ngay tại module top-level (`#L34-L39`), gây lỗi `RuntimeError` nếu import module mà chưa có `DEEPSEEK_API_KEY`.
8. **Giả định dữ liệu:**
   - Mỗi dòng Excel trả về **một đối tượng JSON phẳng duy nhất** (tương ứng ngầm 1 `Procedure`), tách `subjects` và `actions` thành 2 mảng độc lập nên **mất quan hệ ghép cặp (subject, action, frequency, condition)** khi một điều khoản có nhiều nghĩa vụ khác nhau (`#L96-L130`).
   - Một `frequency_raw` / `frequency_standard` và một `document` duy nhất cho cả điều khoản (`#L105-L107`).
9. **Hạn chế / nguy cơ:**
   - Khi lỗi API, gán `predicted_is_compliance_cost = "ERROR"` (kiểu chuỗi, không phải bool) (`#L321`), có thể gây sai lệch downstream (trong `step3_map_data.py#L122-L123`, chuỗi `"ERROR"` là truthy trong Python!).
   - Ghi đè toàn bộ `output.xlsx` cuối cùng, không có checkpoint/cache theo từng dòng.
   - Không trích xuất điều kiện áp dụng (`applicability condition`) và không phân biệt rõ chi phí một lần vs định kỳ vs theo sự kiện.
10. **Khả năng tái sử dụng trong CCES:** `MODIFY` — Kế thừa ý tưởng Controlled Vocabulary, JSON mode, retry và đa luồng, nhưng phải refactor mạnh: bỏ khởi tạo client ở top-level, hỗ trợ schema nhiều `Procedure`/nghĩa vụ trên 1 điều khoản bảo toàn bộ `(subject, action, frequency, condition)`, tách adapter đọc dataset 4-Sheet mới (CCES).

---

### 3.3. `src/utils/step2_5_split_data.py` (Tách luồng JSON trung gian)
1. **Chức năng:** Đọc `output.xlsx` và tách thành 2 tệp JSON: `evaluation_data.json` (lưu văn bản gốc + raw fields + justification) và `ontology_data.json` (lưu các nhãn chuẩn hóa để ánh xạ sang Ontology) (`step2_5_split_data.py#L22-L80`).
2. **Input:** `data/output/output.xlsx`.
3. **Output:** `data/output/evaluation_data.json` (179 bản ghi) và `data/output/ontology_data.json` (179 bản ghi).
4. **Hàm/lớp chính:** `safe(val)` (`#L10-L13`), `parse_json_col(val)` (`#L15-L20`), `main()` (`#L22-L80`).
5. **Thư viện phụ thuộc:** `pandas`, `json`, `pathlib`.
6. **Quan hệ:** Nhận từ `step2_extract.py`, cấp dữ liệu cho `step3_map_data.py` (`ontology_data.json`), `step7_8_report_traceability.py` (cả 2 JSON), và `run_reviewed_baselines.py` (`evaluation_data.json`).
7. **Hard-code:** Đường dẫn 3 tệp (`#L6-L8`), tên cột tiếng Việt (`Mã_Điều_Khoản`, `Mã_Văn_Bản`, `Nội_Dung_Văn_Bản`, `#L32, L36, L46`), mã văn bản fallback `"QD_13_2020_TTg"` (`#L36`).
8. **Giả định dữ liệu:** Mặc định mỗi dòng có 1 `Mã_Điều_Khoản` duy nhất; không có trường `versionId` hay `runId`; không kiểm tra kiểu `bool` cho `is_compliance_cost` (`#L37`).
9. **Hạn chế / nguy cơ:** **Sai lệch với tài liệu `docs/giai_thich_code.md#L64`:** tài liệu nói bước này lọc `predicted_is_compliance_cost = True`, nhưng thực tế mã nguồn ghi **tất cả 179 bản ghi** (cả `True` và `False`) vào cả hai file JSON; việc lọc `is_cost` thực chất diễn ra ở `step3_map_data.py#L123`. Ngoài ra, `deadline` và `justification` bị loại khỏi `ontology_data.json`, khiến `ExtractionRecord` trong Ontology không có dữ liệu để nạp.
10. **Khả năng tái sử dụng trong CCES:** `MODIFY` — Chuyển thành tầng Data Adapter/Transformer đọc trực tiếp từ dataset 4-Sheet (`Legal_Documents`, `Legal_Provisions`, `Data_Annotation`) hoặc từ Application DB, truyền đầy đủ `versionId`, nhiều `Procedure`/điều khoản và metadata trích xuất.

---

### 3.4. `src/core/step3_map_data.py` (Xây dựng Ontology & ánh xạ ABox)
1. **Chức năng:** Khởi tạo toàn bộ TBox (38 Classes, 13 Object Properties, 18 Data Properties, 1 `AllDisjoint`) bằng `owlready2`, khởi tạo 5 cá thể singleton `CostComponent`, và ánh xạ từng bản ghi có `is_compliance_cost == True` từ `ontology_data.json` sang các cá thể `RegulatoryDocument`, `LegalProvision`, `Procedure`, `Subject`, `Action`, `Frequency`, `Document`, `SubmissionMethod` (`step3_map_data.py#L22-L195`).
2. **Input:** `data/output/ontology_data.json`.
3. **Output:** `data/output/step3_raw_kg.owl` (180,677 bytes; 584 NamedIndividuals trong snapshot hiện tại).
4. **Hàm/lớp chính:** `safe_name(s)` (`#L18-L20`), `create_ontology()` (`#L22-L104`), `build_instances(onto)` (`#L106-L191`), `main()` (`#L193-L195`).
5. **Thư viện phụ thuộc:** `owlready2`, `json`, `pathlib`.
6. **Quan hệ:** Nhận từ `step2_5_split_data.py`, truyền `step3_raw_kg.owl` sang `step4_labeling.py`.
7. **Hard-code:** `ONTOLOGY_IRI = "https://example.org/viecce.owl"` (`#L8`), `FREQ_PER_YEAR` (`#L10-L16`), fallback `doc_id = "QD_13_2020_TTg"` (`#L125`), 5 tên cá thể singleton (`#L111-L115`), tần suất mặc định `"OneTimeFrequency"` (`#L170`).
8. **Giả định dữ liệu:**
   - **1 `LegalProvision` ↔ đúng 1 `Procedure`** (`Obl_{safe_doc_id}_{safe_prov}`, `#L140`) — vi phạm yêu cầu CCES ("Không mặc định một điều khoản chỉ có một Procedure").
   - **`OneTimeFrequency` và `AdHocFrequency` đều gán `frequencyPerYear = 1.0`** (`#L14-L15`) — đồng nhất toán học với `AnnualFrequency`.
   - `Subject` IRI chỉ tạo từ chuỗi `raw` (`Subj_{name_str}`, `#L153`) không kèm class hay scope.
9. **Hạn chế / nguy cơ (Đã xác minh trên `step3_raw_kg.owl`):**
   - **Lỗi va chạm IRI tạo cá thể đa kiểu (multi-typed Subject):** `Subj_Chủ_đầu_tư` mang đồng thời 2 lớp `['Enterprise', 'Organization']` vì chuỗi `"Chủ đầu tư"` được LLM gán 2 nhãn khác nhau ở các điều khoản khác nhau.
   - **21/98 `Procedure` không có bất kỳ liên kết `hasSubject` nào** trong `step3_raw_kg.owl`.
   - TBox và ABox bị trộn chung trong cùng một file `.owl` và định nghĩa cứng trong hàm Python.
   - Một số thành phần TBox được khai báo nhưng không bao giờ nạp dữ liệu: `ExtractionRecord`, `extractedBy`, `managedBy`, `costAmount`, `justificationText`, `modelName`.
   - Không có `versionId` để phân biệt V1, V2, V3.
10. **Khả năng tái sử dụng trong CCES:** `MODIFY` — Giữ khung phân cấp lớp cốt lõi, nhưng phải tách riêng TBox/ABox, thêm `versionId`, hỗ trợ quan hệ 1-N `LegalProvision -> Procedure`, bảo toàn liên kết `(Subject, Action, Frequency, Condition)` và xử lý an toàn IRI.

---

### 3.5. `src/core/step4_labeling.py` (Suy luận SWRL + HermiT & đánh giá)
1. **Chức năng:** Nạp `step3_raw_kg.owl`, bổ sung 11 lớp `ComplianceActivityType` / `*Obligation`, khai báo 16 luật SWRL (`Imp`), chạy `sync_reasoner()` (HermiT), đồng bộ kết quả suy luận lớp `*Obligation` sang thuộc tính `hasCostComponent` bằng Python, tính điểm độ chính xác so với `dataset.xlsx` (chỉ để in console, không đưa vào SWRL), và lưu `step4_labeled_kg.owl` (`step4_labeling.py#L9-L409`).
2. **Input:** `data/output/step3_raw_kg.owl` và `data/input/dataset.xlsx` (cho hàm `calculate_accuracy` in console).
3. **Output:** `data/output/step4_labeled_kg.owl` (213,259 bytes).
4. **Hàm/lớp chính:** `calculate_accuracy(onto)` (`#L9-L260`), `run_labeling()` (`#L262-L408`).
5. **Thư viện phụ thuộc:** `owlready2` + Java JRE (HermiT Reasoner), `pandas`, `openpyxl`, `re`.
6. **Quan hệ:** Nhận từ `step3_map_data.py`, xuất cho `step5_store.py` và `run_reviewed_baselines.py`.
7. **Hard-code:** Đường dẫn input/output/dataset (`#L6-L7, L12`), tên cột Excel (`#L23-L26`), 16 chuỗi luật SWRL (`#L294-L338`), 5 singleton CostComponent (`#L285-L289`).
8. **Giả định dữ liệu:**
   - Gọi `sync_reasoner()` mặc định không bật `infer_property_values=True`; suy luận lớp lưu vào ontology tạm `http://inferrences/`.
   - **Đã xác minh:** Không sử dụng nhãn Ground Truth từ `dataset.xlsx` làm đầu vào cho bất kỳ luật SWRL nào (`calculate_accuracy` chỉ chạy sau bước suy luận để in metrics).
9. **Hạn chế / nguy cơ (Đã xác minh):**
   - **Mất toàn bộ inferred Obligation classes khi lưu file:** `onto.save()` ở `#L407` chỉ lưu asserted triples của `onto`, nên toàn bộ 5 lớp Nhóm 1 (`ReportingObligation`, `FilingObligation`,...) và 5 lớp Nhóm 2 (`AdministrativeObligation`,...) có **0 cá thể** trong `step4_labeled_kg.owl`! Chỉ có `hasCostComponent` (114 liên kết) được giữ lại nhờ đồng bộ thủ công ở `#L364-L378`.
   - **Đoạn mã chết (dead code) ở `#L354-L362`:** Kiểm tra `hasattr(proc, "feeAmount")` trên `Procedure`, nhưng `feeAmount` có domain `CostParameter` và chỉ được gán ở Step 5, nên không bao giờ kích hoạt ở Step 4.
   - **Lỗi chính tả tiền tố ở `#L127`:** `["tt", "qd", "qd"]` lặp `"qd"` (thiếu `"qđ"`).
   - **Khai báo lại lớp `InvestmentAction(Thing)` ở `#L282`** (dù ở Step 3 đã là lớp con của `AdministrativeAction`).
   - **Phân loại chéo từ luật `r_teacher_doc` (`#L337-L338`):** Thủ tục chỉ có `InvestmentAction` nhưng có `usesDocument` bị gán thêm `AdministrativeObligation` → `AdminCostComp`, nhưng sang Step 6 lại tính `C_admin = 0` (ví dụ đã xác minh: `16/2017/TT-BCT 2.10.1.0`).
   - Che giấu `stderr` của HermiT bằng `io.StringIO()` (`#L342-L347`) nên khó phát hiện lỗi JVM hoặc Ontology inconsistency.
10. **Khả năng tái sử dụng trong CCES:** `MODIFY` — Kế thừa lõi 16 luật SWRL và cơ chế gọi HermiT, nhưng phải tách riêng hàm đánh giá khỏi pipeline sản xuất, sửa lỗi mất inferred class assertions, rà soát `r_teacher_doc` và cơ chế tạo `CostComponent` không dùng singleton.

---

### 3.6. `src/core/step5_store.py` (Nạp tham số kinh tế vào KG)
1. **Chức năng:** Nạp `step4_labeled_kg.owl` và `data/config/cost_params.json`, tạo cá thể `GlobalParam_2026` và 11 cá thể `Param_<ActionType>`, đồng thời tạo 1 `CostEstimate` placeholder (`Est_<proc.name>`, `currency="VND"`, `annualCostAmount=0.0`) gắn với mỗi `Procedure` và liên kết `usesCostParameter` tới `GlobalParam_2026` cùng các `Param_<ActionType>` tương ứng (`step5_store.py#L10-L77`).
2. **Input:** `data/output/step4_labeled_kg.owl`, `data/config/cost_params.json`.
3. **Output:** `data/output/step5_stored_kg.owl` (273,019 bytes; 694 NamedIndividuals = 584 + 12 `CostParameter` + 98 `CostEstimate`).
4. **Hàm/lớp chính:** `store_parameters()` (`#L10-L77`).
5. **Thư viện phụ thuộc:** `owlready2`, `json`, `pathlib`.
6. **Quan hệ:** Nhận từ `step4_labeling.py`, truyền sang `step6_calculate.py`.
7. **Hard-code:** Đường dẫn 3 tệp (`#L6-L8`), tên cá thể `GlobalParam_2026` (`#L36`), đơn vị tiền tệ `"VND"` (`#L63`), placeholder `annualCostAmount = [0.0]` (`#L64`).
8. **Giả định dữ liệu:** Toàn bộ văn bản và mọi phiên bản pháp luật dùng chung một bộ tham số tĩnh từ `cost_params.json` (`GlobalParam_2026`).
9. **Hạn chế / nguy cơ (Đã xác minh):**
   - **Làm bẩn TBox trong `step5_stored_kg.owl`:** Khai báo lại `class hasCostEstimate(ObjectProperty): domain=[Procedure]` (`#L31`) khiến trong OWL sinh ra **2 `rdfs:domain`** (`ComplianceObligation` và `Procedure`), và khai báo lại `class Procedure(Thing)` (`#L19`).
   - Bổ sung muộn 2 Data Properties (`riskAmount`, `informalAmount`, `#L27-L28`) không có ở Step 3.
   - Không lưu tham số quy mô đối tượng `N_i` (`affected_entities.json`) vào KG, phá vỡ tính tự chứa của đồ thị tri thức.
   - Không lưu `runId` / `versionId` hay nguồn trích dẫn tham số từ Sheet `Cost_Parameters`.
10. **Khả năng tái sử dụng trong CCES:** `MODIFY` — Cần chuyển sang nạp tham số động từ Sheet `Cost_Parameters` / Application DB theo từng `CalculationRun`, lưu cả tham số quy mô `N_i`, gắn `runId`, và không khai báo lại TBox.

---

### 3.7. `src/core/step6_calculate.py` (Tính toán chi phí SCM)
1. **Chức năng:** Nạp `step5_stored_kg.owl` và `affected_entities.json`, thực thi Algorithm 1 (`compute_cost`) cho từng `Procedure` có `isImpactful == True`, tính `C_admin`, `C_fee`, `C_investment`, `C_risk`, `C_informal`, `C_per_entity`, `C_total_provision`, rồi ghi `annualCostAmount`, `onceCostAmount` và chuỗi giải thích `calculationFormula` vào `CostEstimate` (`step6_calculate.py#L59-L201`).
2. **Input:** `data/output/step5_stored_kg.owl`, `data/config/affected_entities.json`.
3. **Output:** `data/output/step6_calculated_kg.owl` (326,762 bytes; tổng chi phí trong snapshot hiện tại = **2,551,892,680,000 VND/năm** trên 98 thủ tục).
4. **Hàm/lớp chính:** `load_entity_config()` (`#L26-L28`), `get_numeric_value(...)` (`#L30-L38`), `get_entity_count(...)` (`#L40-L57`), `compute_cost(...)` (`#L59-L171`), `main()` (`#L173-L201`).
5. **Thư viện phụ thuộc:** `owlready2`, `json`, `pathlib`.
6. **Quan hệ:** Nhận từ `step5_store.py`, xuất `step6_calculated_kg.owl` cho `step7_8_report_traceability.py`, `audit_traceability.py`, `demo_chay_query.py`, `demo_sparql.py`.
7. **Hard-code:** `ADMIN_ACTION_TYPES` (`#L10-L20`), `INVESTMENT_ACTION_TYPES` (`#L22-L24`), tên `GlobalParam_2026` (`#L70`), mặc định `N_entities = 1` (`#L152`), `f_i = 1.0` (`#L138`), mặc định `0` cho `feeAmount`, `riskAmount`, `informalAmount`, `serviceCost` (`#L76-L78, L106`).
8. **Giả định dữ liệu:**
   - Công thức: `C_per_entity = (C_admin + C_fee) * f_i + C_investment + C_risk + C_informal` (`#L141`).
   - `C_total_provision = C_per_entity * sum(N_entities của mọi Subject)` (`#L147-L155`).
9. **Hạn chế / nguy cơ sai lệch kết quả (Nghiêm trọng — Đã xác minh):**
   - **Mặc định tham số thiếu bằng 0 hoặc 1:** Vi phạm yêu cầu CCES ("Không mặc định tham số thiếu bằng 0"). Cụ thể: 21/98 thủ tục khuyết Subject bị gán ngầm `N_entities = 1` (`#L151-L153`); thiếu `feeAmount`/`serviceCost` bị gán `0` (`#L76, L106`); thiếu `frequency` bị gán `1.0` (`#L138`).
   - **Trộn lẫn chi phí một lần, định kỳ và theo sự kiện:** `OneTimeFrequency` và `AdHocFrequency` đều có `f_i = 1.0`, nên bị cộng chung vào `annualCostAmount` cùng với `AnnualFrequency` và `C_investment` (một lần).
   - **Sai lệch khi có nhiều Subject hoặc nhiều InvestmentAction/FeePaymentAction:** Cộng tổng `N_entities` của mọi Subject rồi nhân chung với cùng một `C_per_entity` (phá vỡ quan hệ ai làm hành động gì); nếu có 2 `InvestmentAction` hay 2 `FeePaymentAction` cũng chỉ tính 1 lần (`#L117-L132`).
   - **Cộng dồn toàn bộ các văn bản trong KG thành một `C_total` duy nhất (`#L193`):** Nếu áp dụng nguyên trạng lên dataset CCES (gồm V1, V2, V3 thay thế nhau), sẽ **cộng gộp sai** chi phí của các trạng thái pháp luật thay thế nhau!
   - **Không tách kết quả theo từng `CostComponent`:** Chỉ lưu 1 `annualCostAmount` gộp trên `CostEstimate` của `Procedure`, không lưu chi tiết chi phí riêng cho `AdministrativeCost`, `InvestmentCost`, `FeeCost`.
   - Tính cả `LegalRiskCost` và `InformalCost` (dù bằng 0), trong khi MVP CCES chỉ định lượng 3 nhóm `AdministrativeCost`, `InvestmentCost`, `FeeCost`.
10. **Khả năng tái sử dụng trong CCES:** `MODIFY` — Kế thừa cấu trúc tính toán SCM theo từng thành phần, nhưng phải viết lại logic xử lý tham số thiếu (trạng thái `incomplete` / `missing_parameters` thay vì `= 0`), tách riêng `one_time_cost` / `recurring_annual_cost` / `event_driven_cost`, nhóm kết quả theo `versionId` (không cộng gộp V1+V2+V3), và tách ước lượng chi phí theo từng `CostComponent`.

---

### 3.8. `src/core/step7_8_report_traceability.py` (Báo cáo & Truy vết ngược 6 bước)
1. **Chức năng:** Đọc `step6_calculated_kg.owl`, 2 file JSON trung gian và 2 file config để sinh báo cáo `result/Traceable_Report.md` gồm: Tổng chi phí toàn xã hội, bảng chi phí theo điều khoản, mục đánh giá phân loại (trỏ sang `Model_Comparison.md`), chi tiết truy vết ngược 6 cấp cho từng điều khoản, và phần giải thích tham số (`step7_8_report_traceability.py#L109-L362`).
2. **Input:** `step6_calculated_kg.owl`, `evaluation_data.json`, `ontology_data.json`, `affected_entities.json`, `cost_params.json`.
3. **Output:** `result/Traceable_Report.md` (5,700 dòng, 369 KB trong snapshot hiện tại).
4. **Hàm/lớp chính:** `get_entity_count(...)` (`#L34-L49`), `generate_accuracy_section(onto)` (`#L51-L59`), `compute_traceability_metrics(onto)` (`#L62-L107`), `generate_report()` (`#L109-L362`).
5. **Thư viện phụ thuộc:** `owlready2`, `json`, `re`, `pathlib`.
6. **Quan hệ:** Đọc đầu ra từ `step6_calculate.py` và `step2_5_split_data.py`; không ghi lại vào KG.
7. **Hard-code:** 7 đường dẫn tệp (`#L12-L18`), bảng `SWRL_RULE_MAP` tĩnh (`#L21-L32`), các con số giải thích trong Section 5 viết cứng thành văn bản (`#L335-L354`).
8. **Giả định dữ liệu:** Khớp bản ghi KG với JSON bằng hàm chuẩn hóa `clean_doc_id` + `clean_prov_id`; giả định 1 `Procedure` / 1 `LegalProvision`.
9. **Hạn chế / nguy cơ sai lệch (Đã xác minh trong mã nguồn):**
   - **Truy vết luật SWRL sai sự thật (`#L27`):** `SWRL_RULE_MAP["PermitApplicationAction"]` vẫn ghi `("Rule 12", "PermitApplicationAction → FeeCostComp")` trong khi `r12` đã bị comment bỏ ở `step4_labeling.py#L327-L328`! Ngược lại, `r_teacher_doc` không có trong `SWRL_RULE_MAP`, nên không bao giờ được hiển thị trong truy vết.
   - **Số liệu Section 5 mâu thuẫn với `cost_params.json` (`#L348-L349`):** Báo cáo ghi cứng `PermitApplicationAction` external = `1,000,000 VND`, `InspectionAction` external = `2,000,000 VND`, trong khi `cost_params.json#L15-L16` thực tế là `800,000` và `1,500,000`!
   - **Hàm `compute_traceability_metrics(onto)` (`#L62-L107`) không bao giờ được gọi** trong `generate_report()`.
   - **Nguy cơ `UnboundLocalError` tại `#L336`:** Biến `t_travel` chỉ được gán bên trong vòng lặp `for p in provisions:` (`#L255`); nếu danh sách rỗng sẽ crash.
   - **Lỗi lặp tiền tố tại `#L115`:** `["tt_", "qd_", "qd_", "tt", "qd", "qd"]` (thiếu `"qđ_"` / `"qđ"`).
   - **Tổng hợp cộng dồn mọi văn bản (`grand_total`, `#L159`):** Không tách theo `versionId`.
10. **Khả năng tái sử dụng trong CCES:** `MODIFY` — Kế thừa ý tưởng truy vết ngược 6 cấp (`Result → Parameters → Rules → KG → Extraction → Source Provision`), nhưng cần sinh dữ liệu cấu trúc (JSON/API cho Frontend Web + xuất Markdown/Excel động từ KG/DB thay vì hard-code chuỗi).

---

### 3.9. `src/utils/audit_traceability.py` (Kiểm toán độc lập KG)
1. **Chức năng:** Kiểm toán read-only trực tiếp file RDF/XML `step6_calculated_kg.owl` (không cần `owlready2`, dùng `xml.etree.ElementTree` + `Decimal`) để xác minh độ đầy đủ cấu trúc liên kết 6 cấp, khớp tham số hành động, và tái tính độc lập kiểm tra sai số số học trong ngưỡng ±1 VND, kèm SHA-256 hash của file đầu vào (`audit_traceability.py#L23-L153`).
2. **Input:** `data/output/step6_calculated_kg.owl`, `data/config/affected_entities.json`.
3. **Output:** `result/traceability_audit.json`.
4. **Hàm/lớp chính:** `audit()` (`#L23-L146`).
5. **Thư viện phụ thuộc:** Standard library thuần (`hashlib`, `json`, `collections`, `decimal`, `pathlib`, `xml.etree.ElementTree`).
6. **Quan hệ:** Chạy sau `step7_8_report_traceability.py` trong `run_all.py#L23`.
7. **Hard-code:** Đường dẫn `GRAPH`, `CONFIG`, tên `GlobalParam_2026`, tập `ADMIN` (`#L14-L20, L89`), công thức tính SCM (`#L105-L120`).
8. **Giả định dữ liệu:** Giả định đúng 1 `CostEstimate` cho mỗi `Procedure` (`#L85`) và dùng đúng công thức SCM hiện tại.
9. **Hạn chế / nguy cơ:** Đã ghi nhận rõ trong chính `limitations` của script (`#L142-L144`): chỉ kiểm tra khớp phương trình đã lập trình và độ phủ nút, không chứng minh tính đúng đắn pháp lý hay kinh tế; vẫn phải đọc `affected_entities.json` bên ngoài KG.
10. **Khả năng tái sử dụng trong CCES:** `MODIFY` — Rất giá trị để kế thừa làm **Quality Gate / Verification Service** cho KG của CCES sau khi cập nhật theo schema mới (nhiều `CostComponent`, tách one-time/recurring, `versionId`, `runId`).

---

### 3.10. `src/baselines/*` (5 script đánh giá thực nghiệm đối chứng)
- **`run_baselines.py`** (`#L1-L7`): Wrapper gọi `run_reviewed_baselines.py`.
- **`run_reviewed_baselines.py`** (`#L1-L332`): Đánh giá 5 phương pháp (`keyword`, `tfidf_svm`, `phobert_svm`, `llm_direct`, `viecce`) trên 3 lớp hoạt động (`AdministrativeCost`, `InvestmentCost`, `FeeCost`) với 5-fold StratifiedKFold (binary), 2-fold (type), bootstrap 2000 lần, Leave-One-Document-Out check; hard-code `assert n==179 and b.sum()==84` (`#L259`) và tải `vinai/phobert-base` ở chế độ `local_files_only=True` (`#L130-L131`).
- **`run_ablation_trial.py`** (`#L1-L165`): Chạy ablation tách quy trình bằng `ast.NodeTransformer` bỏ `r_teacher_doc` khỏi `step4_labeling.py` và so sánh với Python mapping trực tiếp.
- **`validate_reviewed_results.py`** (`#L1-L59`): Kiểm tra chéo tính nhất quán giữa `results.json`, `folds.json`, `predictions.csv`, `dataset.xlsx` và `llm_zero_shot_responses.json`.
- **`write_reviewed_section.py`** (`#L1-L82`): Sinh `result/Model_Comparison.md` và `result/baselines_reviewed/baseline_section.tex`.
- **Đánh giá tái sử dụng cho CCES:** `EXCLUDE` khỏi hệ thống Web Application MVP (tránh kéo nặng `torch`, `transformers`, `pyvi`, `scikit-learn` vào Backend Web); có thể `VERIFY` giữ tách riêng trong nhánh `experiments/` nếu Đồ án 1 yêu cầu chạy thực nghiệm đối chứng trên dataset mới 159 đơn vị phân tích.

---

### 3.11. `demo_chay_query.py` và `demo_sparql.py` (Demo truy vấn SPARQL)
1. **Chức năng:** Nạp `step6_calculated_kg.owl` qua `owlready2` và chạy các truy vấn `default_world.sparql(...)` in ra console (`demo_chay_query.py#L64-L197`, `demo_sparql.py#L33-L66`).
2. **Input:** `data/output/step6_calculated_kg.owl`.
3. **Output:** Bảng văn bản in ra terminal.
4. **Hạn chế / nguy cơ (Đã xác minh):**
   - **Lỗi tính trùng (double-counting) nghiêm trọng trong Truy vấn 2 (`demo_chay_query.py#L103-L117`):** Cộng `SUM(?amount)` theo `?cost_class` trong khi `?amount` là tổng chi phí của toàn bộ `Procedure`. Với 16 thủ tục đa nhãn (ví dụ vừa `AdministrativeCost` vừa `InvestmentCost`), toàn bộ chi phí của thủ tục bị cộng vào **cả hai nhóm**! (Minh chứng ngay trong `Demo_Chay_Query.md#L75-L77`: tổng 3 dòng = `4,046 tỷ` > tổng thực tế `3,874 tỷ` của snapshot cũ!).
   - Tiền tố IRI hard-code `<https://example.org/viecce.owl#>`; hàm `clean_name` (`#L32-L56`) cắt chuỗi theo dấu `.` có thể làm hỏng tên chứa dấu chấm.
5. **Khả năng tái sử dụng trong CCES:** `MODIFY` — Chỉ dùng làm tham khảo mẫu cú pháp SPARQL trên `owlready2`; khi đưa vào Backend API của CCES phải sửa lại truy vấn theo mô hình `CostEstimate` gắn từng `CostComponent` riêng và lọc theo `versionId` / `runId`.

---

## 4. Phân tích Pipeline thực tế 8 Stage của VieCCE

| Stage | Tên Stage | Trạng thái triển khai thực tế | File thực thi | Dữ liệu vào → Dữ liệu ra | Ghi chú kiểm toán |
|---|---|---|---|---|---|
| **Stage 1** | **Chunking** | **THỦ CÔNG** (Chưa lập trình) | Không có code | Văn bản PDF/Word gốc → `data/input/dataset.xlsx` (180 dòng / 179 bản ghi) | Dữ liệu đã được cắt sẵn thành từng điều khoản và gán nhãn Ground Truth thủ công trong Excel. |
| **Stage 2** | **Extraction** | **ĐÃ LẬP TRÌNH** (+ bước tách trung gian 2.5) | `src/core/step2_extract.py` + `src/utils/step2_5_split_data.py` | `dataset.xlsx` → `output.xlsx` → `evaluation_data.json` & `ontology_data.json` | Gọi DeepSeek API (`deepseek-chat`, 10 luồng); có thể bỏ qua bằng `--skip-extract` để dùng cache `output.xlsx`. |
| **Stage 3** | **Mapping** | **ĐÃ LẬP TRÌNH** | `src/core/step3_map_data.py` | `ontology_data.json` → `step3_raw_kg.owl` | Khởi tạo TBox + ánh xạ 98/179 điều khoản (`is_compliance_cost=True`) sang 584 cá thể OWL. |
| **Stage 4** | **Reasoning** | **ĐÃ LẬP TRÌNH** (SWRL + đồng bộ Python) | `src/core/step4_labeling.py` | `step3_raw_kg.owl` → `step4_labeled_kg.owl` | 16 luật SWRL + HermiT suy luận lớp `*Obligation`, sau đó Python chép thủ công vào `hasCostComponent` (114 liên kết). Các lớp `*Obligation` suy luận không được lưu lại vào file OWL. |
| **Stage 5** | **Storage** | **ĐÃ LẬP TRÌNH** (lưu file OWL, chưa có Triple Store/DB) | `src/core/step5_store.py` | `step4_labeled_kg.owl` + `cost_params.json` → `step5_stored_kg.owl` | Chỉ nạp `CostParameter` vào file RDF/XML; chưa có cơ sở dữ liệu ứng dụng hay quản lý Run ID. |
| **Stage 6** | **Calculation** | **ĐÃ LẬP TRÌNH** | `src/core/step6_calculate.py` | `step5_stored_kg.owl` + `affected_entities.json` → `step6_calculated_kg.owl` | Tính SCM bằng Python, ghi `annualCostAmount`, `onceCostAmount`, `calculationFormula` vào 98 `CostEstimate`. |
| **Stage 7** | **Reporting** | **ĐÃ LẬP TRÌNH** (gộp chung với Stage 8) | `src/core/step7_8_report_traceability.py` | `step6_calculated_kg.owl` + 2 JSON + 2 config → `result/Traceable_Report.md` | Xuất Markdown tĩnh; phần so sánh mô hình tách sang `src/baselines/write_reviewed_section.py`. |
| **Stage 8** | **Traceability** | **ĐÃ LẬP TRÌNH** (báo cáo + audit độc lập) | `step7_8_report_traceability.py` + `src/utils/audit_traceability.py` | `step6_calculated_kg.owl` + `affected_entities.json` → `Traceable_Report.md` & `traceability_audit.json` | Truy vết 6 bước trong Markdown có lỗi lệch luật (`Rule 12`) và lệch tham số; `audit_traceability.py` kiểm chứng chính xác hơn nhưng vẫn phụ thuộc `affected_entities.json` ngoài KG. |

### Đối chiếu với bài báo VieCCE gốc và tài liệu nội bộ
- **Với bài báo VieCCE gốc:** **Chưa thể đối chiếu** vì không tìm thấy bản thảo/PDF bài báo trong workspace `D:\Đồ án 1\REPO CCES` hoặc trong repository `VieCCE_Original`.
- **Với tài liệu nội bộ trong repository (Đã xác minh nhiều sai lệch):**
  1. `docs/giai_thich_code.md#L47` ghi dùng mô hình `deepseek-v4-flash`, thực tế `step2_extract.py#L40` dùng `deepseek-chat`.
  2. `docs/giai_thich_code.md#L64` ghi `step2_5_split_data.py` lọc `predicted_is_compliance_cost = True`, thực tế không lọc (ghi cả 179 bản ghi).
  3. `docs/giai_thich_code.md#L132` ghi mặc định `Enterprise = 5,000`, thực tế `data/config/affected_entities.json#L3` là `1000`.
  4. `docs/giai_thich_code.md#L148` ghi `generate_accuracy_section` tính lại baseline, thực tế `step7_8_report_traceability.py#L51-L59` chỉ trả về văn bản tĩnh trỏ sang `Model_Comparison.md`.
  5. `docs/DEPLOYMENT.md` tham chiếu các tệp và thuộc tính cũ không tồn tại (`src/core/llm.py`, `build_ontology.py`, `proc.affects`, `compliance_cost_report.csv`).
  6. `result/traceability_audit_notes.md#L9, L20` ghi snapshot `101 procedures` và `3,874,709,920,000 VND`, nhưng các file hiện hành (`step6_calculated_kg.owl`, `traceability_audit.json`, `Traceable_Report.md`) là **98 procedures** và **2,551,892,680,000 VND**.
  7. `result/Model_Comparison.md` vẫn lưu bảng 5 lớp định dạng cũ, chưa khớp với kết quả rà soát 3 lớp tại `result/baselines_reviewed/README.md` (ví dụ: VieCCE Type macro-F1 = `92.49%`, E2E macro-F1 = `73.63%`).

---

## 5. Tổng hợp các Vấn đề Kỹ thuật & Phân loại Mức độ Chắc chắn

### 5.1. Kết quả đã xác minh (Verified Facts)
- Toàn bộ pipeline hiện hoạt động ở mức batch CLI đơn phiên, ghi đè file trong `data/output/`.
- 1 `LegalProvision` bị ép cứng thành 1 `Procedure` (`step3_map_data.py#L140`).
- 21/98 `Procedure` trong `step3_raw_kg.owl` không có `hasSubject` và bị gán ngầm `N_entities = 1` ở `step6_calculate.py#L151-L153`.
- Cá thể `Subj_Chủ_đầu_tư` bị hợp nhất nhầm thành 2 kiểu `['Enterprise', 'Organization']` trong `step3_raw_kg.owl`.
- 10 lớp `*Obligation` suy luận bởi HermiT không được lưu lại trong `step4_labeled_kg.owl` (0 cá thể).
- `step5_store.py#L31` tạo thêm domain thứ hai cho `hasCostEstimate` trong `step5_stored_kg.owl`.
- `step4_labeling.py#L354-L362` chứa đoạn kiểm tra `feeAmount` không thể kích hoạt.
- `step7_8_report_traceability.py` báo cáo nhầm `Rule 12` (đã bị comment bỏ) và in sai giá trị external cost ở Section 5.
- `demo_chay_query.py` Truy vấn 2 tính trùng chi phí trên 16 thủ tục đa nhãn.

### 5.2. Nhận định kỹ thuật (Technical Observations)
- Kiến trúc cốt lõi 3 lớp của VieCCE (**Structured Extraction → OWL/SWRL Reasoning → SCM Cost Calculation & Traceability**) hoàn toàn phù hợp làm nền tảng cho CCES, giúp tiết kiệm đáng kể công sức xây dựng lại từ đầu.
- Tuy nhiên, cấu trúc dữ liệu trung gian phẳng của VieCCE là nút thắt lớn nhất khi chuyển sang dataset CCES (4 Sheet, 3 trạng thái V1/V2/V3, nhiều `Procedure`/điều khoản, bảo toàn bộ tứ chủ thể–hành động–tần suất–điều kiện, không mặc định tham số thiếu = 0).

### 5.3. Đề xuất sơ bộ (Recommendations — Chờ xác nhận trước Task 09)
- Tái sử dụng lõi logic của `step3`–`step6` và `audit_traceability.py` dưới dạng các Python service module nhận tham số theo `run_id` và `version_id` (không dùng đường dẫn file hard-code toàn cục).
- Chưa cố định thiết kế Django/FastAPI Models hay Database Schema cho tới khi đối chiếu hoàn chỉnh tài liệu thiết kế Giai đoạn 1 và nhận được bản chính thức của workbook `Legal_Compliance_Dataset_v2(1).xlsx`.
