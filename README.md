# VieCCE: Hệ Thống Phân Tích Và Lượng Hóa Chi Chi Phí Tuân Thủ Pháp Luật

## 1. Giới Thiệu
**VieCCE (Vietnam Compliance Cost Estimation)** là hệ thống kết hợp giữa Mô hình ngôn ngữ lớn (LLM), Đồ thị tri thức (Knowledge Graph - Ontology) và bộ lập luận luật SWRL nhằm tự động hóa việc trích xuất thông tin nghĩa vụ pháp lý và lượng hóa chi phí tuân thủ từ văn bản quy phạm pháp luật tiếng Việt.

Hệ thống lượng hóa chi phí dựa trên mô hình **SCM (Standard Cost Model)** chuẩn của Bộ Tư pháp Việt Nam, cho phép tính toán chi phí hành chính, chi phí đầu tư, phí lệ phí, chi phí rủi ro pháp lý và chi phí không chính thức phát sinh lên doanh nghiệp và người dân.

### Các tính năng chính:
- **Trích xuất phi cấu trúc sang cấu trúc:** Tự động nhận diện chủ thể, hành vi, tần suất, hồ sơ đính kèm, phương thức nộp và thời hạn thực hiện nghĩa vụ từ điều khoản luật sử dụng DeepSeek V3.
- **Xây dựng cơ sở tri thức:** Ánh xạ tự động các thực thể trích xuất vào đồ thị tri thức OWL.
- **Lập luận tự động bằng SWRL Rules:** Sử dụng luật ngữ nghĩa phân loại tự động loại chi phí và nghĩa vụ pháp lý thông qua bộ suy luận HermiT.
- **Lượng hóa chi phí tự động (SCM):** Tính toán chi phí thực tế cho từng điều khoản và tổng chi phí toàn xã hội dựa trên cấu hình quy mô đối tượng.
- **Truy vết minh bạch (Traceability):** Xuất báo cáo Markdown truy vết ngược 6 bước từ số tiền chi phí cuối cùng về lại văn bản luật gốc.

---

## 2. Cấu Trúc Thư Mục Dự Án
```text
Do_an_NguyenHoangHuy/
├── data/
│   ├── config/                     # Cấu hình tham số kinh tế và đối tượng tác động
│   │   ├── affected_entities.json  # Quy mô đối tượng chịu tác động (N)
│   │   └── cost_params.json        # Mức lương giờ (w), thời gian chuẩn bị (t_prep),...
│   ├── input/
│   │   └── dataset.xlsx            # File dữ liệu đầu vào chứa các điều khoản gốc
│   └── output/                     # Thư mục chứa kết quả trung gian và OWL Graph
│       ├── output.xlsx             # Kết quả trích xuất trung gian của LLM
│       ├── ontology_data.json      # Bản đồ hóa dữ liệu cá thể dạng JSON
│       └── step6_calculated_kg.owl # Đồ thị tri thức hoàn chỉnh sau tính toán
├── result/                         # Thư mục lưu kết quả báo cáo cuối cùng
│   ├── Traceable_Report.md         # Báo cáo truy vết 6 bước chi tiết
│   └── Model_Comparison.md         # So sánh hiệu năng các mô hình đối chứng (Baselines)
├── src/                            # Mã nguồn hệ thống
│   ├── baselines/
│   │   └── run_baselines.py        # Chạy kiểm thử đối chứng (PhoBERT + SVM, TF-IDF...)
│   ├── core/
│   │   ├── step2_extract.py        # Trích xuất thông tin nghĩa vụ bằng DeepSeek API
│   │   ├── step3_map_data.py       # Ánh xạ dữ liệu và xây dựng Ontology
│   │   ├── step4_labeling.py       # Lập luận phân loại chi phí bằng HermiT Reasoner
│   │   ├── step5_store.py          # Gắn tham số kinh tế vào Ontology
│   │   ├── step6_calculate.py      # Lượng hóa chi phí theo mô hình SCM
│   │   └── step7_8_report_traceability.py # Tạo báo cáo truy vết Markdown
│   └── utils/
│       └── step2_5_split_data.py   # Tách luồng dữ liệu trung gian JSON
├── demo_chay_query.py              # Ứng dụng console truy vấn SPARQL tương tác
├── run_all.py                      # Tệp điều phối chạy tự động toàn bộ Pipeline
├── run_all.bat                     # Script chạy tự động click-and-run trên Windows
├── requirements.txt                # Danh sách thư viện Python cần cài đặt
└── README.md                       # File tài liệu hướng dẫn này
```

---

## 3. Hướng Dẫn Cài Đặt

### Yêu cầu hệ thống:
* Python 3.8 hoặc mới hơn.
* Java JRE 8 hoặc mới hơn (yêu cầu bắt buộc để vận hành bộ suy luận HermiT Reasoner).

### Các bước cài đặt:
1. Mở cửa sổ dòng lệnh (Terminal/Command Prompt) tại thư mục dự án.
2. Tạo môi trường ảo và kích hoạt:
   ```bash
   # Trên Windows:
   python -m venv .venv
   .venv\Scripts\activate

   # Trên Linux/macOS:
   python3 -m venv .venv
   source .venv/bin/activate
   ```
3. Cài đặt các thư viện phụ thuộc:
   ```bash
   pip install -r requirements.txt
   ```
4. Cấu hình khóa API DeepSeek (Chỉ cần thiết khi chạy bước trích xuất trực tiếp LLM):
   Tạo tệp `.env` ở thư mục gốc của dự án và điền khóa API của bạn:
   ```env
   DEEPSEEK_API_KEY=sk-your-api-key-here
   ```

---

## 4. Hướng Dẫn Vận Hành

Hệ thống hỗ trợ chạy tự động thông qua tệp điều phối `run_all.py`.

### Cách 1: Chạy Offline nhanh không tốn phí API
Dự án đã được đóng gói kèm sẵn tệp bộ đệm trích xuất LLM tại `data/output/output.xlsx`. Người dùng có thể chạy tính toán và kiểm tra toàn bộ logic Ontology, HermiT lập luận và lượng hóa chi phí mà không cần nhập khóa API bằng cách chạy:
```bash
python run_all.py --skip-extract --skip-baselines
```
Hoặc kích hoạt nhanh trên Windows bằng cách click đúp chuột vào file:
```bash
run_all.bat --skip-extract --skip-baselines
```

### Cách 2: Chạy toàn bộ pipeline từ đầu (Yêu cầu có khóa API DeepSeek trong `.env`)

Lệnh demo ở trên bỏ qua baseline để không cần tải mô hình PhoBERT. Để kiểm tra kết quả baseline đã đóng gói, chạy `python src/baselines/validate_reviewed_results.py`. Chạy lại baseline cần có sẵn mô hình `vinai/phobert-base` trong cache Hugging Face; mã hiện tại tải mô hình bằng `local_files_only=True`. Cache phản hồi LLM nằm trong `result/baselines_reviewed/llm_zero_shot_responses.json`; nếu thay đổi đầu vào hoặc prompt, cần thêm `--allow-api` để gọi các yêu cầu chưa có trong cache.
Để hệ thống tự động quét lại toàn bộ dữ liệu Excel đầu vào, gọi API DeepSeek trích xuất mới và tính toán lại từ đầu:
```bash
python run_all.py
```

### Cách 3: Chạy Demo Truy Vấn Tương Tác SPARQL
Để tra cứu nhanh dữ liệu từ đồ thị tri thức (Knowledge Graph) một cách trực quan, chạy ứng dụng console tương tác sau:
```bash
python demo_chay_query.py
```
Ứng dụng cung cấp các tùy chọn tra cứu nhanh:
1. Top 10 thủ tục nghĩa vụ hành chính có chi phí tuân thủ lớn nhất.
2. Thống kê chi phí toàn xã hội theo từng nhóm loại chi phí (Administrative, Investment, Fee,...).
3. Tra cứu tài liệu bắt buộc và phương thức độp tương ứng của các thủ tục.

---

## 5. Mô Hình Toán Học Lượng Hóa Chi Phí
Hệ thống tính toán chi phí tuân thủ theo công thức Mô hình Chi phí Chuẩn (Standard Cost Model - SCM):

1. **Chi phí 1 lần của 1 đối tượng:**
   $$C_{\text{1 lần}} = C_{\text{HC}} + C_{\text{PLP}}$$
   Trong đó:
   * Chi phí hành chính: $C_{\text{HC}} = (t_{\text{prep}} + t_{\text{travel}}) \times w + c_{\text{service}}$
     * $t_{\text{prep}}$: Thời gian chuẩn bị hồ sơ (giờ).
     * $t_{\text{travel}}$: Thời gian đi lại thực hiện thủ tục (giờ).
     * $w$: Mức lương giờ trung bình của nhân sự (VND/giờ).
     * $c_{\text{service}}$: Chi phí thuê ngoài (nếu có).
   * Phí, lệ phí: $C_{\text{PLP}}$ nộp cho ngân sách nhà nước.

2. **Chi phí hàng năm của 1 đối tượng:**
   $$C_{\text{năm}} = C_{\text{1 lần}} \times f_i + C_{\text{khác}}$$
   Trong đó:
   * $f_i$: Tần suất thực hiện thủ tục trong năm.
   * $C_{\text{khác}}$: Các chi phí phát sinh một lần khác bao gồm Chi phí đầu tư ($C_{\text{ĐT}}$), Chi phí rủi ro pháp lý ($C_{\text{RR}}$) và Chi phí không chính thức ($C_{\text{KCT}}$).

3. **Tổng chi phí toàn xã hội hàng năm:**
   $$C_{\text{annual}} = C_{\text{năm}} \times N_i$$
   Trong đó:
   * $N_i$: Tổng quy mô số lượng đối tượng chịu tác động trên toàn quốc.
