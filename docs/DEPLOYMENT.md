# Hướng dẫn Triển khai & Vận hành Cục bộ — CCES

> **Phiên bản đồng bộ:** CCES MVP — HUST Design System (`c91a974`), Django `5.2.20` LTS + SQLite + RDFLib `7.6.0` + Owlready2 `0.47` + Actual Pellet `2.3.1`.
> **Lưu ý:** Không sử dụng `run_all.py` của VieCCE để chạy hệ thống CCES. Entrypoint chính thức của CCES là `manage.py`.

---

## 1. Yêu cầu môi trường

- **Hệ điều hành kiểm chứng:** Windows 11 (64-bit).
- **Python:** `3.12.7` (sử dụng môi trường ảo `.venv` cô lập trong thư mục gốc `CCES/`).
- **Java Runtime (cho Pellet 2.3.1):** OpenJDK `11.0.25` (hoặc JRE tương thích có `java` trên biến `PATH` của phiên shell).
  - Giữ nguyên `owlready2==0.47` khi chạy cùng Java 11; không tự nâng lên `0.51`.
- **Trình duyệt (cho kiểm thử E2E):** Microsoft Edge hoặc Google Chrome cài đặt cục bộ (chạy chế độ `--headless=new` qua CDP, không cần Selenium/Playwright).

---

## 2. Cài đặt phụ thuộc & cấu hình biến môi trường

```powershell
# 1. Tạo và kích hoạt môi trường ảo Python
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Cài đặt đúng bộ phụ thuộc tối thiểu của CCES (KHÔNG dùng requirements.txt cũ của VieCCE)
pip install -r requirements-cces.txt

# 3. Tạo tệp biến môi trường cục bộ từ mẫu (không commit .env)
Copy-Item .env.example .env
```

Nội dung biến môi trường trong `.env`:
- `LLM_PROVIDER=gemini`
- `GEMINI_MODEL=gemini-3.5-flash`
- `GEMINI_API_KEY=...` *(chỉ bắt buộc khi chạy chế độ `LIVE_EXTRACTION`; chế độ `CACHE_ONLY`, toàn bộ 103 kiểm thử tự động và demo offline **không** yêu cầu khóa API).*

> **Nguyên tắc bảo mật:** Tuyệt đối không commit `.env`, API key, mật khẩu thật, `db.sqlite3`, `private_artifacts/`, `tmp/` hoặc workbook `data/input/Legal_Compliance_Dataset_v2*.xlsx`.

---

## 3. Khởi tạo cơ sở dữ liệu, nạp dữ liệu & quản lý tài khoản

```powershell
# Kiểm tra cấu hình Django & schema migrations (8 bảng ERD, 7 FK on_delete=PROTECT)
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate

# Nạp dữ liệu pháp luật chính thức (yêu cầu workbook cục bộ đúng SHA-256)
python manage.py import_cces_dataset

# Nạp các bản chụp thực nghiệm pilot (yêu cầu thư mục tmp/ cục bộ tương ứng)
python manage.py import_pilot_artifacts

# Tạo tài khoản Quản trị viên (sau đó có thể phân quyền Analyst / Administrator trong /admin/)
python manage.py createsuperuser
```

---

## 4. Chạy ứng dụng Web CCES

Đảm bảo `java` có trên `PATH` trước khi khởi động máy chủ để các bước **Chuẩn bị tri thức** (`UC02`) và **Lưu hiệu chỉnh & Chạy lại Pellet** (`UC03`) thực thi Pellet 2.3.1 thực tế:

```powershell
python manage.py runserver 127.0.0.1:8000 --noreload
```

Truy cập ứng dụng tại: `http://127.0.0.1:8000/` (đăng nhập tại `/login/`, quản trị tại `/admin/`).

---

## 5. Kiểm thử hồi quy & kiểm thử E2E cô lập

### 5.1. Bộ 103 kiểm thử phần mềm tự động
```powershell
# 91 ca Unit & Integration tests (Extraction, KG, Reasoning, Cost Engine, Reporting)
python -m unittest discover -s tests -p "test_*.py" -v

# 12 ca Django Backend, API & Actual Pellet E2E tests
python manage.py test cces_app --verbosity=2
```

### 5.2. Kiểm thử trình duyệt toàn trình 24 bước trên môi trường cô lập
```powershell
python tests/e2e_full_browser_creation.py
```
- Kịch bản tạo DB SQLite và thư mục cache tạm hoàn toàn độc lập (không tác động `db.sqlite3` chính thức), chặn toàn bộ kết nối mạng ngoài, chạy Actual Pellet 2.3.1 và kiểm tra đủ 24 bước từ đăng nhập, tạo phiên phân tích, rà soát, xác nhận, cấu hình tham số, tính chi phí `PRODUCTION` (`370.000 VND` từ bộ tham số tổng hợp kiểm thử), truy vết, KG Explorer, xuất JSON/CSV đến đăng xuất.

---

## 6. Điều kiện Demo Offline & Dữ liệu không công khai

- **Tài nguyên Frontend 100% cục bộ (`cces_app/static/cces/`):** Bootstrap `5.3.3`, Bootstrap Icons `1.11.3`, Chart.js `4.4.4`, Cytoscape.js `3.30.2`, 12 tệp font `Be Vietnam Pro` WOFF2 (SIL OFL 1.1) và 2 logo gốc HUST/FaMI. Không phụ thuộc bất kỳ CDN ngoài nào khi trình chiếu.
- **Dữ liệu không công khai trên GitHub (lưu cục bộ để tái lập đầy đủ):**
  - `data/input/Legal_Compliance_Dataset_v2.xlsx` (SHA-256: `00666de1721c65d73892851f0dc1da8c2bbd0e851ff3995ed840d2a05e0cf51b`)
  - Các bản chụp pilot và cache trong `tmp/` (`task09_pilot_gemini_04/`, `task11_draft_kg_pilot_02/`, `task11_inferred_kg_pilot_03/`, `task12_cost_engine_pilot_02/`)
  - Cơ sở dữ liệu cục bộ `db.sqlite3` và thư mục `private_artifacts/`
