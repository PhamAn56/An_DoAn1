> [!NOTE]
> **LEGACY_REFERENCE (VieCCE gốc — Không áp dụng cho CCES):** Tài liệu này là hướng dẫn biên soạn báo cáo LaTeX của đồ án Toán ứng dụng trước đó trong repository nguồn VieCCE (`CygnuS2610/Doan_1`). **Không áp dụng** các yêu cầu này cho dự án **CCES** (Đồ án 1 — Hệ thống thông tin quản lý, ĐHBK Hà Nội).

# YÊU CẦU BẮT BUỘC: HƯỚNG DẪN BIÊN SOẠN ĐỒ ÁN TOÁN ỨNG DỤNG

Tài liệu này quy định các tiêu chuẩn bắt buộc phải tuân thủ khi viết, chỉnh sửa và cấu trúc nội dung LaTeX cho Đồ án Toán ứng dụng. AI Coding Assistant phải tham chiếu tài liệu này trước mỗi lần sửa đổi file LaTeX (`main.tex`).

---

## I. YÊU CẦU BẮT BUỘC VỀ NỘI DUNG

### 1. Tính toán & Mô hình hóa Toán học
* **Mô hình toán học rõ ràng:** Phải định nghĩa đầy đủ các biến số, tham số, giả thiết, công thức tính toán và ràng buộc (nếu có).
* **Tránh lý thuyết suông:** Đồ án không được chỉ trình bày định lý, định nghĩa chung chung. Bắt buộc phải có bài toán thực tế đi kèm với các phép tính số học cụ thể từ dữ liệu đầu vào và cho ra kết quả đầu ra rõ ràng.
* **Ý nghĩa thành phần:** Mọi ký hiệu toán học trong công thức đều phải được giải thích rõ nghĩa ngay dưới công thức đó.

### 2. Phương pháp giải & Thực nghiệm
* **Phương pháp rõ ràng:** Phải nêu rõ và giải thích lý do lựa chọn phương pháp giải (ví dụ: mô hình thống kê, thuật toán tối ưu, học máy, phân tích dữ liệu) là phù hợp nhất cho bài toán.
* **Dữ liệu thực nghiệm:** Phải làm rõ nguồn gốc dữ liệu (thực tế hay mô phỏng), các biến số chính, quy trình tiền xử lý, thiết lập thực nghiệm và công cụ/phần mềm sử dụng.

### 3. Kết quả & Đánh giá khách quan
* **Minh chứng số liệu cụ thể:** Kết quả phải được trình bày thông qua bảng số liệu, biểu đồ, đồ thị, kết quả tính toán chi tiết. Tuyệt đối không viết nhận xét chung chung như "mô hình cho kết quả tốt".
* **Đánh giá và Đối chiếu:** Phải đánh giá sai số, độ chính xác, so sánh kết quả trực tiếp với các phương pháp cơ sở (baselines) khác và thẳng thắn chỉ ra các giới hạn/hạn chế của mô hình hiện tại.

---

## II. CẤU TRÚC BÁO CÁO CHUẨN

Báo cáo bắt buộc phải tuân theo cấu trúc phân cấp sau:
1. **Mở đầu**
2. **Giới thiệu**
   * Động cơ nghiên cứu
   * Các công trình nghiên cứu liên quan
   * Mục tiêu nghiên cứu
   * Đối tượng và phạm vi
   * Cấu trúc đồ án
3. **Phương pháp**
   * Cơ sở lý thuyết
   * Mô hình toán học
   * Phương pháp giải / thuật toán
4. **Kết quả và đánh giá**
   * Kết luận và hướng phát triển
5. **Tài liệu tham khảo**
6. **Phụ lục** (nếu cần)

---

## III. QUY TẮC TRÌNH BÀY & HÌNH THỨC (LATEX)

* **Ký hiệu toán học:** Sử dụng đúng môi trường toán học trong LaTeX (dùng `$...$` cho công thức thẳng hàng, `\[ ... \]` hoặc môi trường `equation` cho công thức khối).
* **Nhãn và Tiêu đề:** Tất cả các bảng biểu (`table`), hình ảnh/biểu đồ (`figure`) bắt buộc phải có nhãn (`\label{...}`) và chú thích tiêu đề (`\caption{...}`).
* **Trích dẫn khoa học:** Mọi tài liệu tham khảo phải được khai báo trong tệp bib và trích dẫn chuẩn xác bằng lệnh `\cite{...}` hoặc `~\cite{...}` (không để khoảng trắng trần trước lệnh cite).
* **Độ sạch của mã nguồn:** Code cài đặt (nếu có) phải được tổ chức gọn gàng, có chú thích giải thích và có khả năng chạy lại được để tái tạo kết quả.

---

## IV. BẢNG KIỂM TRA LỖI CẦN TRÁNH (CHECKLIST TRƯỚC KHI SUBMIT)

- [ ] Đề tài bị viết quá rộng hoặc chung chung mang tính tìm hiểu?
- [ ] Có phần nào chỉ chép lý thuyết mà không có ví dụ tính toán thực tế bằng số không?
- [ ] Đã có mô hình toán học rõ ràng (biến, tham số, công thức)?
- [ ] Dữ liệu đầu vào và thiết lập thực nghiệm đã được mô tả chi tiết chưa?
- [ ] Đã có bảng số liệu và biểu đồ trực quan minh họa kết quả chưa?
- [ ] Đã so sánh đối chiếu hiệu năng với các baselines chưa?
- [ ] Có phần nào viết nhận xét mang tính cảm tính ("rất tốt", "hoàn hảo") mà thiếu số liệu chứng minh không?
- [ ] Đã liệt kê hạn chế của nghiên cứu chưa?
- [ ] Các trích dẫn tài liệu tham khảo có bị lỗi hiển thị hay thiếu nguồn không?
- [ ] Mã nguồn đi kèm có chạy lại được không?
