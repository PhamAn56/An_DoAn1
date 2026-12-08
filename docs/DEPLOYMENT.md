# Hướng dẫn Môi trường & Triển khai Cục bộ — CCES

> **Trạng thái hiện tại:** Hệ thống CCES đang ở **Phase 2 (Task 08 — Ontology Engineering & Reasoner Validation)**. Backend Web (Django/SQLite) và Frontend (HTML/CSS/JS/Bootstrap/Chart.js/Cytoscape.js) **chưa được triển khai**. Tài liệu này chỉ mô tả môi trường đã kiểm chứng ở giai đoạn hiện tại và nguyên tắc bảo mật cấu hình.

---

## 1. Môi trường đã kiểm chứng (Task 08 — Ontology & Pellet)

- **Python:** `3.12.7` (khuyến nghị dùng môi trường ảo `.venv` cô lập trong thư mục gốc repository).
- **Thư viện tối thiểu:** xem [ontology/cces_tbox_v1/requirements-ontology.txt](../ontology/cces_tbox_v1/requirements-ontology.txt):
  - `rdflib==7.6.0`
  - `owlready2==0.47` *(giữ `0.47` khi chạy trên Java 11; không nâng lên `0.51` do `jena-arq` trong `0.51` yêu cầu Java 25)*
  - `pyparsing==3.3.3`
- **Java Runtime:** `OpenJDK 11.0.25` (có thể dùng JRE cục bộ đi kèm Protégé 5.6.9 qua biến `PATH` của phiên shell mà không thay đổi cấu hình Java toàn hệ thống).
- **Reasoner:** `Pellet 2.3.1` (tích hợp sẵn trong `owlready2==0.47`).

Chi tiết lệnh tái tạo `cces_tbox.owl` và chạy kiểm thử 14 structural tests + 14 actual Pellet tests xem tại [ontology/cces_tbox_v1/README.md](../ontology/cces_tbox_v1/README.md).

---

## 2. Nguyên tắc bảo mật cấu hình & bí mật

- **Tuyệt đối không đóng gói tệp `.env`** vào Docker image, file thực thi (executable), file ZIP bàn giao hoặc commit lên Git.
- Chỉ dùng [.env.example](../.env.example) làm mẫu khai báo biến môi trường; khóa API thật (khi triển khai bước gọi LLM ở các Task sau) chỉ nạp qua biến môi trường tại máy chạy cục bộ hoặc secret store của môi trường triển khai.
- Không commit môi trường ảo `.venv/`, cơ sở dữ liệu phát triển (`db.sqlite3`) hoặc tệp chứa dữ liệu chưa công khai.

---

## 3. Kế hoạch triển khai các giai đoạn tiếp theo (Chưa thực hiện)

- **Phase 2 (Task 09–14):** Tích hợp Django + SQLite (`DS-APP`), tầng dịch vụ KG (`RDFLib` / `Owlready2` / `SPARQL` / `SWRL`), Cost Engine và giao diện Web (`Bootstrap`, `Chart.js`, `Cytoscape.js`).
- **Phase 3–4:** Kiểm thử tích hợp toàn luồng và hoàn thiện hướng dẫn triển khai ứng dụng Web cục bộ cho buổi bảo vệ Đồ án 1.
