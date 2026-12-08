# CCES Task 08 — experimental OWL and tests

Giải nén toàn bộ thư mục vào `CCES/ontology/task08_experimental/` (hoặc thư mục thử nghiệm riêng). Không chép đè `VieCCE_Original`, không thay thế KG cũ trong `data/output`.

## Đầu vào và sử dụng
`generated/cces_tbox_experimental.owl` là bản schema thử nghiệm; có thể mở trực tiếp bằng Protégé. `generated/inherited_schema_rules_archive.owl` chỉ lưu luật/schema cũ. Hai file dùng cùng ontology IRI nên **không import/load chung**. Fixtures là các ontology tự chứa schema và dữ liệu tổng hợp, mở từng file độc lập.

## Kiểm thử trên Windows PowerShell (từ thư mục gói đã giải nén)
Dùng môi trường Python riêng; ưu tiên Python 3.11 hoặc 3.12, Java tương thích bản Owlready2/Pellet được cài. Kiểm tra thực tế phiên bản trước khi chạy. Không cần API key, không chạy run_all.py.

```powershell
python --version
java -version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install rdflib owlready2
.\.venv\Scripts\python.exe run_reasoner_tests.py --generated generated --out reasoner_validation_01
```

Nếu cần tái tạo từ OWL gốc (không cần nếu chỉ chạy test):
```powershell
.\.venv\Scripts\python.exe build_and_test.py --source "D:\Đồ án 1\REPO CCES\VieCCE_Original\data\output\step6_calculated_kg.owl" --out rebuilt_01
```

Đường dẫn source ở trên là ví dụ dựa trên workspace đã báo cáo. Kiểm tra file và hash trước khi build. `--out` phải là thư mục chưa tồn tại. Hai CSV property nằm cùng thư mục với script.

`run_reasoner_tests.py` sử dụng Pellet qua Owlready2, không phải Python matcher. Dự kiến 14 case; conflict chỉ pass nếu Reasoner xác nhận inconsistency. Nếu có lỗi thiếu module, Java, parser, SWRL built-in hoặc kết luận sai, giữ nguyên fixture và trả log; không chỉnh sửa để lách test. Script chưa được xác minh chạy thành công với Owlready2 vì môi trường tạo gói không có thư viện.

## Báo cáo gửi lại
- `reasoner_validation_01/reasoner_results.json` và stdout/stderr nếu lỗi.
- Ảnh Protégé Class Hierarchy, SWRL rules và Reasoner status; mở schema, multi fixture và conflict fixture riêng biệt.
- Ghi nhận Python, Java, Owlready2 và phiên bản Protégé thực tế.

Không dùng các file tổng hợp trong `generated/` làm dữ liệu thực nghiệm. Không chuyển Task 09 trước nghiệm thu. Xem PHASE2_HANDOFF.md để biết các giới hạn và quyết định còn cần xác minh.
