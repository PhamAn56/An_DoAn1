# TASK 08 — DANH SÁCH VẤN ĐỀ CẦN XÁC NHẬN (CONFIRMATION)

> Tài liệu này tổng hợp các điểm chưa đủ căn cứ hoặc có nhiều phương án thiết kế ảnh hưởng trực tiếp tới Task 09 và các giai đoạn triển khai tiếp theo của **CCES**. Hệ thống sẽ **dừng tại bước Review & Approval** cho đến khi bạn xác nhận.

---

## CONFIRM-01: Vị trí & Phiên bản chính thức của Dataset 4-Sheet và Bài báo VieCCE gốc

- **Hiện trạng đã xác minh:** Thư mục workspace hiện tại (`D:\Đồ án 1\REPO CCES`) trước khi clone hoàn toàn trống; trong repository `VieCCE_Original` chỉ có `data/input/dataset.xlsx` (1 Sheet cũ, 179 bản ghi) và **không có** file `Legal_Compliance_Dataset_v2(1).xlsx` hay toàn văn bài báo VieCCE gốc.
- **Vấn đề cần xác nhận:**
  1. Đường dẫn / vị trí tệp workbook `Legal_Compliance_Dataset_v2(1).xlsx` (hoặc tên phiên bản chính thức nếu có nhiều bản) để đưa vào `CCES/data/input/` (hoặc tham chiếu read-only).
  2. Bạn có bản PDF/LaTeX của bài báo VieCCE gốc để đối chiếu bổ sung hay không (nếu không, phần đối chiếu sẽ giữ nguyên phạm vi đối chiếu mã nguồn và tài liệu nội bộ trong repo).
  3. Tài liệu thiết kế Giai đoạn 1 (BPM, yêu cầu chức năng, lựa chọn stack Backend/Frontend như Django/DRF hay FastAPI/React) hiện đặt ở đâu để đối chiếu trước khi thiết kế DB Schema và API?

---

## CONFIRM-02: Kiến trúc `CostComponent` trong Ontology CCES (Thay thế Singleton của VieCCE)

- **Bối cảnh:** VieCCE dùng 5 cá thể singleton toàn cục (`AdminCostComp`, `FeeCostComp`, `InvestCostComp`, `RiskCostComp`, `InformalCostComp`), dẫn tới không thể lưu thuộc tính riêng từng khoản chi phí và gây lỗi tính trùng (double-counting) trong SPARQL Query 2 trên 16 thủ tục đa nhãn.
- **Các phương án lựa chọn:**
  - **Phương án A (Đề xuất):** Tạo cá thể `CostComponent` **riêng theo từng `Procedure` và từng căn cứ/loại chi phí** (ví dụ: `CC_{proc_id}_Admin`, `CC_{proc_id}_Invest`, `CC_{proc_id}_Fee`), đồng thời liên kết từng `CostComponent` với `CostEstimate` tương ứng theo `calculationRunId` (bảo đảm `CostComponent` và `CostEstimate` là 2 thực thể tách biệt).
    - *Ưu điểm:* Chấm dứt hoàn toàn lỗi double-counting khi truy vấn SPARQL tổng hợp theo loại chi phí; lưu được chi tiết nguồn kích hoạt (`Action`/`Document`), chu kỳ (`OneTime`/`Recurring`/`EventDriven`) và trạng thái thiếu tham số riêng cho từng loại chi phí.
    - *Hạn chế:* Số lượng cá thể trong ABox tăng nhẹ (~1–3 cá thể `CostComponent` trên mỗi `Procedure`), cần cập nhật lại bước đồng bộ sau HermiT ở Step 4 và công thức ở Step 6.
  - **Phương án B:** Giữ 5 singleton `CostComponent` của VieCCE nhưng tạo nhiều `CostEstimate` (mỗi `CostEstimate` trỏ tới 1 singleton `CostComponent`).
    - *Ưu điểm:* Ít sửa Step 4 hơn.
    - *Hạn chế:* Không tách biệt được căn cứ phát sinh chi phí giữa các thủ tục trên chính thực thể `CostComponent`; kém minh bạch hơn về mặt ngữ nghĩa OWL khi mở rộng truy vết.
- **Đề xuất:** Chọn **Phương án A**.

---

## CONFIRM-03: Xử lý 16 luật SWRL kế thừa — đặc biệt `r_teacher_doc`, `r12` và phân cấp `AdministrativeAction`

- **Hiện trạng đã xác minh:**
  - 15 luật ánh xạ từ `Action` (`r1..r11, r13, r15, r16, r17`) hoạt động sạch, không dùng Ground Truth.
  - Luật `r_teacher_doc` (`usesDocument(?p, ?d), Document(?d) -> AdministrativeObligation(?p)`) gây hiện tượng phân loại chéo trên thủ tục chỉ có `InvestmentAction` (gắn `AdministrativeCost` nhưng `C_admin = 0`, ví dụ `16/2017/TT-BCT 2.10.1.0`).
  - Luật `r12` (`PermitApplicationAction -> FeeObligation`) đang bị comment bỏ trong `step4_labeling.py#L327-L328` nhưng vẫn xuất hiện nhầm trong `SWRL_RULE_MAP` của `step7_8_report_traceability.py#L27`.
  - `InvestmentAction` và `FeePaymentAction` đang khai báo là lớp con của `AdministrativeAction` (`step3_map_data.py#L46-L47`).
- **Các phương án lựa chọn:**
  - **Phương án A (Đề xuất):**
    1. Đổi lớp cha chung thành `ComplianceAction`, đặt `AdministrativeAction`, `InvestmentAction`, `FeePaymentAction` ngang hàng để triệt tiêu nguy cơ phân loại chéo theo phân cấp lớp.
    2. Giữ 15 luật `Action -> Obligation` kế thừa; tiếp tục **tắt `r12`** (chỉ gán `FeeObligation` khi có `FeePaymentAction` hoặc căn cứ lệ phí tường minh) và sửa bảng truy vết cho đồng nhất.
    3. Với `r_teacher_doc`: **Giữ luật** nhưng chỉ tính `C_admin` hoặc gắn cờ cảnh báo `"Document-only AdministrativeCost (cần tham số chuẩn bị tài liệu)"` thay vì âm thầm cho `C_admin = 0`, HOẶC chỉ kích hoạt `r_teacher_doc` khi không có `AdministrativeAction` cụ thể nhưng có tham số chuẩn bị hồ sơ tương ứng.
  - **Phương án B:** Bỏ hoàn toàn `r_teacher_doc` (chỉ suy luận chi phí dựa trên `Action`).
    - *Ưu điểm:* Tránh tuyệt đối `AdministrativeCost` rỗng khi chỉ có `InvestmentAction + Document`.
    - *Hạn chế:* Có thể bỏ sót nghĩa vụ lập/lưu giữ hồ sơ nếu trích xuất thiếu hành động hành chính nhưng có trích xuất `Document`.
- **Đề xuất:** Chọn **Phương án A** (kèm làm rõ quy tắc xử lý `r_teacher_doc` khi đối chiếu với dữ liệu thực tế trong `Data_Annotation` của dataset 4-Sheet).

---

## CONFIRM-04: Xử lý tham số thiếu và phân tách chu kỳ chi phí (One-time / Recurring / Event-driven)

- **Bối cảnh:** `step6_calculate.py` hiện mặc định `N_entities = 1`, `f_i = 1.0`, `fee/service = 0`, và gán chung `frequencyPerYear = 1.0` cho cả `AnnualFrequency`, `OneTimeFrequency` và `AdHocFrequency`, sau đó cộng chung vào `annualCostAmount`. Điều này trái với 2 yêu cầu đã thống nhất của CCES: *"Không mặc định tham số thiếu bằng 0"* và *"Phân biệt chi phí một lần, định kỳ và theo sự kiện"*.
- **Các phương án lựa chọn:**
  - **Phương án A (Đề xuất):**
    1. Phân loại mỗi khoản chi phí theo đúng 3 nhóm chu kỳ: `ONE_TIME` (chi phí một lần, gồm `OneTimeFrequency` và `InvestmentCost`), `RECURRING` (định kỳ theo năm: `Annual`/`Quarterly`/`Monthly`), và `EVENT_DRIVEN` (theo sự kiện / `AdHocFrequency`). Không cộng gộp mù quáng `ONE_TIME` và `EVENT_DRIVEN` vào `RECURRING` thành một số duy nhất; báo cáo tách riêng 3 nhóm chi phí (có thể hiển thị thêm chỉ số tổng theo kịch bản/năm đầu nếu người dùng chọn).
    2. Khi thiếu bất kỳ tham số bắt buộc nào (`w`, `t_prep`, `N_entities`, `feeAmount`, `investmentAmount`, `frequency` cho chi phí định kỳ): **không gán bằng 0**, đánh dấu `estimationStatus = "INCOMPLETE_PARAMETERS"` cùng danh sách `missingParameters`, giữ giá trị số là `null` và loại khỏi phép cộng tổng (hoặc hiển thị tách biệt số khoản chưa đủ tham số).
  - **Phương án B:** Vẫn cho phép ước lượng một phần (partial sum) cho các thành phần đủ tham số và chỉ đánh dấu thiếu ở thành phần bị khuyết.
- **Đề xuất:** Chọn **Phương án A** ở mức từng `CostEstimate` (mỗi `CostComponent` tính độc lập: thành phần nào đủ tham số thì có số tiền, thành phần nào thiếu tham số thì `null` + `INCOMPLETE_PARAMETERS`, không mặc định `0` — thực chất kết hợp ưu điểm của cả A và B mà vẫn tuyệt đối không gán `0`).

---

## CONFIRM-05: Tách TBox/ABox và vật chất hóa Inferred Knowledge vào KG

- **Bối cảnh:** Trong VieCCE, 10 lớp `*Obligation` suy luận bởi HermiT bị mất khi lưu `step4_labeled_kg.owl`, và TBox bị khai báo lại ở Step 4/5/6 gây lỗi trùng `rdfs:domain` cho `hasCostEstimate`.
- **Các phương án lựa chọn:**
  - **Phương án A (Đề xuất):** Tách hoàn toàn thành `cces_tbox.owl` (chỉ đọc, chứa toàn bộ Classes, Properties gồm `versionId` và `runId` reference, `AllDisjoint`, SWRL rules) và `cces_abox_<run_id>.owl` (import TBox, vật chất hóa đầy đủ cả inferred `*Obligation` lẫn `CostComponent` riêng, `CostParameter` gồm cả `N_i`, `CostEstimate`).
  - **Phương án B:** Giữ kiểu gộp 1 file `.owl` nhưng chỉ định nghĩa TBox tại 1 module duy nhất và bổ sung vòng lặp vật chất hóa `*Obligation`.
- **Đề xuất:** Chọn **Phương án A** (tách TBox và ABox giúp quản lý phiên bản KG sạch sẽ, phù hợp kiến trúc Web App có nhiều Run).

---

## CONFIRM-06: Phạm vi giữ lại `src/baselines/` cho Đồ án 1

- **Bối cảnh:** Thư mục `src/baselines/` phụ thuộc nặng vào `torch`, `transformers`, `pyvi`, `scikit-learn` và hard-code dataset cũ 179 dòng.
- **Các phương án lựa chọn:**
  - **Phương án A (Đề xuất):** `EXCLUDE` khỏi hệ thống Web Application MVP (và tách khỏi `requirements-core.txt`), chỉ giữ mã tham khảo trong `VieCCE_Original/src/baselines/`. Nếu giai đoạn cuối Đồ án 1 cần bảng so sánh thực nghiệm trên dataset mới 159 đơn vị, sẽ lập một script đánh giá độc lập trong `CCES/experiments/`.
  - **Phương án B:** Refactor ngay `src/baselines/` trong giai đoạn phát triển MVP để chạy song song trên dataset mới.
- **Đề xuất:** Chọn **Phương án A** để tập trung tiến độ vào mục tiêu cốt lõi CCES Web Application + Ontology/KG trước deadline 28/12/2026.
