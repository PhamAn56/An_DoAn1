# Hướng dẫn Tái lập Thực nghiệm và Kiểm chứng CCES

Tài liệu này tổng hợp danh mục hiện vật (artifacts), mã băm toàn vẹn (SHA-256), điều kiện tái lập và các lệnh kiểm chứng của nguyên mẫu **CCES** (*Compliance Cost Estimation System*) tại mốc nghiệm thu giao diện HUST (`8d3dd0bcfa3fa87aa6e71c26a410a77c0601a225`). Tài liệu không chứa khóa API, mật khẩu hay dữ liệu nhạy cảm.

---

## 1. Danh mục hiện vật và mã băm SHA-256 đã xác minh

| Thành phần | Đường dẫn cục bộ | Mã băm SHA-256 | Trạng thái GitHub |
| :--- | :--- | :--- | :--- |
| Bộ dữ liệu chuẩn hóa chính thức | `data/input/Legal_Compliance_Dataset_v2.xlsx` | `00666de1721c65d73892851f0dc1da8c2bbd0e851ff3995ed840d2a05e0cf51b` | Giữ cục bộ (không công khai) |
| Lược đồ Ontology sản xuất (TBox) | `ontology/cces_tbox_v1/generated/cces_tbox.owl` | `fbc98063017195aa6729044ef90aa8c11477ba72e08dddf199ee200c95cf7051` | Công khai trên repository |
| Nhật ký trích xuất mẫu thử 10 đơn vị | `tmp/task09_pilot_gemini_04/pilot_extraction_results.json` | Đối chiếu trực tiếp trong tệp | Giữ cục bộ (`tmp/`) |
| Đồ thị tri thức đã suy luận (Pellet) | `tmp/task11_inferred_kg_pilot_03/<VERSION>/inferred_kg_<VERSION>.owl` | `V3_ND58_POST243`: `403c9f6f7af8...` | Giữ cục bộ (`tmp/`) |
| Kết quả tính toán xem thử kỹ thuật | `tmp/task12_cost_engine_pilot_02/pilot_preview_summary.json` | Đối chiếu trực tiếp trong tệp | Giữ cục bộ (`tmp/`) |

---

## 2. Yêu cầu môi trường & điều kiện tái lập

- **Hệ điều hành kiểm chứng:** Windows 11 (Python `3.12.7`, OpenJDK `11.0.25` hoặc JRE tương thích có `java` trên `PATH` cho Pellet `2.3.1`).
- **Cài đặt phụ thuộc tối thiểu:**
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\Activate.ps1
  pip install -r requirements-cces.txt
  ```
- **Biến môi trường:** Sao chép `.env.example` thành `.env`. Toàn bộ 103 kiểm thử tự động, kịch bản E2E cô lập và chế độ `CACHE_ONLY` chạy **hoàn toàn ngoại tuyến**, không cần `GEMINI_API_KEY`. Riêng chế độ `LIVE_EXTRACTION` cần `GEMINI_API_KEY` hợp lệ trong `.env`.
- **Điều kiện với bản clone mới:** Do workbook chính thức (`Legal_Compliance_Dataset_v2.xlsx`) và các bản chụp pilot trong `tmp/` không được công khai trên GitHub, cần đặt đúng các tệp cục bộ có mã băm tương ứng trước khi chạy đầy đủ các bài test tích hợp pilot và lệnh `import_cces_dataset` / `import_pilot_artifacts`. Không dùng `run_all.py` của VieCCE để vận hành CCES.

---

## 3. Lệnh tái lập kiểm thử và kết quả xác minh cục bộ

### 3.1. Kiểm chứng Ontology và Pellet
```powershell
python ontology/cces_tbox_v1/run_cces_reasoner_tests.py --out tmp/pellet_repro_run
```
- **Kết quả đã xác minh:** `14/14` kiểm tra cấu trúc và `14/14` ca Pellet thực tế PASS (49 lớp, 16 thuộc tính đối tượng, 46 thuộc tính dữ liệu, 3 luật SWRL `C01`–`C03`).

### 3.2. Kiểm thử đơn vị và tích hợp các module xử lý
```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```
- **Kết quả đã xác minh trên máy cục bộ:** **91/91 PASS** (`29` Extraction + `22` KG + `20` SWRL/Pellet + `14` Cost Engine + `6` Reporting).

### 3.3. Kiểm thử ứng dụng web Django & API
```powershell
python manage.py check
python manage.py migrate
python manage.py test cces_app --verbosity=2
```
- **Kết quả đã xác minh trên máy cục bộ:** **12/12 PASS** (tổng bộ kiểm thử phần mềm tự động: **103/103 PASS**).

### 3.4. Kiểm thử trình duyệt E2E & xác minh KG Explorer
```powershell
python tests/e2e_full_browser_creation.py
```
- **E2E cô lập (`tests/e2e_full_browser_creation.py`):** **24/24 bước PASS** trên giao diện HUST mới nhất (DB tạm cô lập, chặn mạng ngoài, Actual Pellet 2.3.1, kết quả tổng hợp kiểm thử `370.000 VND`, xuất CSV/JSON hợp lệ, `0` lỗi console/exception).
- **Xác minh KG Explorer:** Đồ thị con truy vết lọc ở lớp giao diện từ khoản ước tính `180.000 VND` (`V3_ND58_POST243`) hiển thị `14/50` thực thể và `17/70` quan hệ; đối chiếu trực tiếp với API Backend xác nhận **14/14 thực thể và 17/17 quan hệ khớp 100% RDF thật** (0 thực thể/cạnh giả).
- **E2E trên DB phát triển cục bộ (`tests/e2e_browser_workflow.py`):** Không tuyên bố PASS toàn bộ trên `db.sqlite3` cục bộ hiện tại do revision mới nhất trong DB đó (`rev_28951a9bc281`) là bản thử nghiệm cũ có 0 nghĩa vụ nên dừng tại kiểm tra `.edit-subj-std` (không phải lỗi giao diện).
- **CI:** Repository hiện chưa thiết lập GitHub Actions CI; mọi kết quả kiểm thử trên là kết quả thực thi xác minh cục bộ.

---

## 4. Giới hạn còn tồn tại (ghi nhận minh bạch)

1. Đánh giá sơ bộ độ đúng ngữ nghĩa trên 8 đầu ra mẫu thử (`pilot_semantic_audit_8units.json`) do sinh viên tự đối chiếu với nguyên văn điều khoản, **chưa phải** bộ nhãn chuẩn do chuyên gia pháp lý thẩm định độc lập; chưa thực hiện đánh giá định lượng toàn tập 159 đơn vị (Accuracy, Precision, Recall, Macro-F1).
2. Thử nghiệm độ nhạy 5 kịch bản ($t_{\mathrm{prep}} \in \{1..5\}$ giờ, $w = 60.000$ đồng/giờ) kiểm chứng tính tuyến tính của công thức và bất biến bản chụp KG, không phải khảo sát chi phí kinh tế thực tế.
3. API Backend `build_subgraph(root_uri=...)` hiện trả thành phần liên thông đầy đủ (`50/50` thực thể) do BFS vô hướng không giới hạn độ sâu; việc thu gọn đồ thị con truy vết `14/50` thực thể hiện được thực hiện ở lớp giao diện frontend trên đúng dữ liệu RDF trả về.
4. Chính sách `SUPERSEDED`: Backend chặn tuyệt đối `review`, `confirm` và tính toán `PRODUCTION` trên bản đã thay thế, nhưng `create_parameter_configuration()` chưa chặn tạo cấu hình mới cho bản `SUPERSEDED` và các ô nhập trên giao diện Review/Parameters chưa chuyển sang `disabled`.
