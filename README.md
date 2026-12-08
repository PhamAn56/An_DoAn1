# CCES — Compliance Cost Estimation System

## 1. Giới thiệu

**Compliance Cost Estimation System (CCES)** là hệ thống thông tin hỗ trợ phân tích nghĩa vụ pháp lý và ước tính chi phí tuân thủ văn bản quy phạm pháp luật (VBPL) tiếng Việt.

- **Tên đề tài (Tiếng Việt):** *“Ước tính chi phí tuân thủ văn bản quy phạm pháp luật bằng việc xây dựng Business Process Model, Ontology và Knowledge Graph”*
- **Tên đề tài (Tiếng Anh):** *“Compliance Cost Estimation of Legal Regulations Using Business Process Modeling, Ontology and Knowledge Graphs”*
- **Sinh viên thực hiện:** Phạm Thùy An
- **Trường:** Đại học Bách khoa Hà Nội
- **Chuyên ngành:** Hệ thống thông tin quản lý (Học phần: Đồ án 1)
- **Repository:** `PhamAn56/An_DoAn1`

Mục tiêu của dự án là xây dựng một nguyên mẫu ứng dụng web tích hợp cơ sở dữ liệu ứng dụng (SQLite) và đồ thị tri thức ngữ nghĩa (OWL/RDF Knowledge Graph), kế thừa nền tảng phương pháp và mã nguồn lõi của **VieCCE**, đồng thời khắc phục các hạn chế về quản lý phiên bản pháp luật, tách biệt `CostComponent` – `CostEstimate`, bảo toàn tham số thiếu (không mặc định bằng `0`) và khả năng truy vết ngược về điều khoản gốc.

---

## 2. Phạm vi nghiên cứu

- **Lĩnh vực pháp luật:** Các văn bản quy phạm pháp luật về phát triển **điện mặt trời mái nhà tự sản xuất, tự tiêu thụ** tại Việt Nam (dataset chính thức `Legal_Compliance_Dataset_v2(3).xlsx`, 159 đơn vị phân tích).
- **Ba trạng thái pháp luật độc lập:**
  - `V1_ND135` (Nghị định 135/2024/NĐ-CP)
  - `V2_ND58_PRE` (Nghị định 58/2025/NĐ-CP trước sửa đổi)
  - `V3_ND58_POST243` (Nghị định 58/2025/NĐ-CP sau khi được sửa đổi, bổ sung bởi Nghị định 243/2026/NĐ-CP)
- **Nguyên tắc phân tích:** Phân biệt trạng thái pháp luật qua thuộc tính `versionId`; **không cộng gộp chi phí** giữa các trạng thái pháp luật thay thế nhau; chỉ định lượng 3 nhóm chi phí trong MVP (`AdministrativeCost`, `InvestmentCost`, `FeeCost`).

---

## 3. Phương pháp

CCES kế thừa phương pháp nền tảng của **VieCCE**, tích hợp chuỗi quy trình nghiệp vụ và kỹ thuật tri thức:

1. **Business Process Modeling (BPM):** Mô hình hóa quy trình nghiệp vụ vận hành của hệ thống thông tin CCES.
2. **LLM Information Extraction:** Trích xuất có cấu trúc nghĩa vụ pháp lý, chủ thể, hành động, tần suất, hồ sơ và điều kiện áp dụng từ VBPL.
3. **Ontology Engineering:** Xây dựng TBox chuẩn hóa (`https://example.org/cces/ontology#`) tách biệt `CostComponent` và `CostEstimate`, bảo toàn tính rời nhau (disjointness).
4. **Knowledge Graph Construction:** Biểu diễn điều khoản, thủ tục, căn cứ chi phí, tham số và kết quả ước lượng dưới dạng RDF/OWL.
5. **SWRL Reasoning:** Suy luận phân loại thành phần chi phí bằng luật SWRL và bộ suy luận Pellet (không sử dụng nhãn Ground Truth làm đầu vào luật).
6. **Compliance Cost Estimation:** Lượng hóa chi phí theo Mô hình Chi phí Chuẩn (SCM), tách biệt chi phí một lần / định kỳ / theo sự kiện và giữ nguyên trạng thái thiếu tham số (`NULL` / `Unknown`, không mặc định bằng `0`).
7. **Reporting, Legal Traceability & KG Visualization:** Tổng hợp báo cáo theo từng phiên bản pháp luật, truy vết ngược về điều khoản nguồn và trực quan hóa đồ thị con (subgraph).

> **Giới hạn phạm vi:** BPM trong CCES chỉ phục vụ mô hình hóa nghiệp vụ hệ thống thông tin. Dự án **không** triển khai Legal Change-aware BPM, Legal Change Detection, Automated BPM Generation, Selective Cost Recalculation, BPM Execution Engine, Business Process Simulation, Process Mining hay Enterprise Compliance Checking.

---

## 4. Công nghệ

| Nhóm | Công nghệ | Trạng thái hiện tại trong repository |
|---|---|---|
| **Ontology & KG** | Python (`3.12.7`), RDFLib (`7.6.0`), Owlready2 (`0.47`), OWL/RDF, SWRL, Pellet (`2.3.1`, OpenJDK `11.0.25`) | **Đã sử dụng & kiểm chứng** trong Task 08 (`ontology/cces_tbox_v1/`) |
| **Truy vấn & Tích hợp LLM** | SPARQL, External LLM API (`openai` SDK) | **Kế thừa nền tảng** trong `src/core/` (chưa tích hợp vào Web App CCES) |
| **Backend & Database** | Django, SQLite | **Dự kiến triển khai** ở các Task tiếp theo (chưa hoàn thành) |
| **Frontend & Trực quan hóa** | HTML/CSS/JavaScript, Bootstrap, Chart.js, Cytoscape.js | **Dự kiến triển khai** ở các Task tiếp theo (chưa hoàn thành) |

---

## 5. Tiến độ thực hiện

- **Phase 1 (Thiết kế hệ thống):** Hoàn thành thiết kế (BPM 3 biểu đồ, Use Case UC01–UC09, System Architecture, Sequence Diagrams SD01–SD06, ERD 8 bảng / 7 khóa ngoại).
- **Phase 2 — Task 08 (Ontology Engineering & Reasoner Validation):**
  - Đã kiểm toán mã nguồn VieCCE và lập kế hoạch tái sử dụng (`docs/audit/`).
  - Đã xây dựng Ontology sản xuất `cces_tbox.owl` (`v1.0.0`, namespace `https://example.org/cces/ontology#`, 49 Classes, 16 Object Properties, 46 Data Properties, 3 luật SWRL hoạt động `C01`–`C03`, 16 luật kế thừa lưu riêng trong archive).
  - Đạt **14/14 RDF Structural/Matching Tests** và **14/14 Actual Pellet Reasoner Tests** theo báo cáo kiểm thử (`ontology/cces_tbox_v1/`).
  - Trạng thái hiện tại: **Đang chờ Final Acceptance** cho Task 08.
- **Task 09–14 (Backend, Cost Engine, Integration, Frontend):** Chưa triển khai chính thức.
- **Phase 3–4 (Kiểm thử tích hợp, đánh giá & hoàn thiện báo cáo):** Chưa hoàn thành.

---

## 6. Cấu trúc repository thực tế

```text
CCES/
├── README.md                                   # [CCES_ACTIVE] Tài liệu tổng quan dự án CCES
├── AGENTS.md                                   # [CCES_ACTIVE] Quy tắc làm việc & an toàn repository
├── LICENSE                                     # MIT License (bảo toàn gốc VieCCE + bổ sung thông báo đóng góp CCES)
├── .gitignore                                  # [CCES_ACTIVE] Quy tắc loại trừ file tạm, môi trường ảo, DB dev
├── .env.example                                # Mẫu biến môi trường (không chứa khóa thật)
├── requirements.txt                            # [INHERITED_SOURCE] Phụ thuộc gốc VieCCE (tham chiếu)
├── data/
│   └── input/                                  # [CCES_ACTIVE] Khu vực đặt dataset CCES chính thức (Legal_Compliance_Dataset_v2.xlsx — giữ cục bộ, chưa công khai khi chưa xác nhận)
├── ontology/                                   # [CCES_ACTIVE] Sản phẩm Task 08
│   ├── cces_tbox_v1/                           # Ontology sản xuất v1.0.0, script build/test & bằng chứng Pellet
│   ├── task08_experimental/                    # Bản thử nghiệm v0.3 được bảo toàn đối chiếu
│   └── CCES_Task08_Final_Acceptance_v1.0.zip   # Gói đóng gói sản phẩm nghiệm thu Task 08
├── docs/
│   ├── audit/                                  # [CCES_ACTIVE] Báo cáo audit nguồn VieCCE & Reuse Mapping
│   └── DEPLOYMENT.md                           # [CCES_ACTIVE] Hướng dẫn môi trường cục bộ hiện hành
├── src/                                        # [INHERITED_SOURCE] Mã nguồn nền tảng VieCCE chờ điều chỉnh theo Task 09–12
│   ├── core/                                   # step2_extract.py -> step7_8_report_traceability.py
│   ├── utils/                                  # step2_5_split_data.py, audit_traceability.py
│   └── baselines/                              # Các script đánh giá đối chứng của VieCCE cũ
├── run_all.py, run_all.bat, run_all.sh         # [INHERITED_SOURCE] Script điều phối CLI VieCCE cũ
├── demo_chay_query.py, demo_sparql.py          # [INHERITED_SOURCE] Demo SPARQL console VieCCE cũ
└── legacy/
    └── viecce_reference/                       # [LEGACY_REFERENCE] Dữ liệu, KG, báo cáo & tài liệu VieCCE cũ (không phải kết quả CCES)
        ├── README.md
        ├── data/ (input, config, output)       # Gồm step6_calculated_kg.owl là nguồn build cho cces_tbox.owl
        ├── result/                             # Báo cáo thực nghiệm & cache baseline VieCCE cũ
        └── docs/                               # giai_thich_code.md, yeu_cau_do_an.md, Demo_Chay_Query.md, Pineline.png
```

---

## 7. Cài đặt và kiểm thử (Đã kiểm chứng)

Hiện tại, thành phần đã được triển khai và kiểm chứng chạy thực tế là **CCES Ontology TBox v1.0.0 & bộ kiểm thử Pellet** (14 structural/matching tests + 14 actual Pellet tests).

Xem hướng dẫn cài đặt môi trường tối thiểu (`Python 3.12.7`, `RDFLib 7.6.0`, `Owlready2 0.47`, `Pellet 2.3.1`, `OpenJDK 11.0.25`) và lệnh tái lập chi tiết tại:

- [ontology/cces_tbox_v1/README.md](ontology/cces_tbox_v1/README.md)
- [ontology/cces_tbox_v1/requirements-ontology.txt](ontology/cces_tbox_v1/requirements-ontology.txt)
- [ontology/cces_tbox_v1/PHASE2_HANDOFF.md](ontology/cces_tbox_v1/PHASE2_HANDOFF.md)

> **Lưu ý:** Không sử dụng `run_all.py` như pipeline chính thức của CCES. Các module kế thừa từ VieCCE (`src/`, `run_all.py`, `demo_*.py`) hiện vẫn giữ đường dẫn cũ, chưa được điều chỉnh hoàn chỉnh theo cấu trúc repository CCES mới (`legacy/viecce_reference/`) và sẽ được refactor lần lượt ở **Task 09–14**.

---

## 8. Acknowledgements & Third-Party Attribution

- **Nguồn kế thừa:** Dự án **CCES** được phát triển bởi **Phạm Thùy An** trong khuôn khổ học phần **Đồ án 1** (Đại học Bách khoa Hà Nội), kế thừa phương pháp nghiên cứu và một phần mã nguồn nền tảng từ hệ thống **VieCCE**.
- **Repository nguồn:** https://github.com/CygnuS2610/Doan_1
- **Commit nền tảng được kế thừa:** `a4849ac476a8fb05737529daacae94b085c606b2` (nhánh `main`)
- **Giấy phép:** Tệp [LICENSE](LICENSE) (MIT License) bảo toàn nguyên văn thông báo bản quyền kế thừa của VieCCE (kèm placeholder `[Tên của bạn]` chưa hoàn thiện từ repo nguồn) và bổ sung dòng thông báo bản quyền riêng cho phần đóng góp/sửa đổi của CCES (`Copyright (c) 2026 Phạm Thùy An — CCES-specific contributions and modifications.`).
- **Phân định đóng góp:**
  - *Kế thừa từ VieCCE:* Phương pháp nền tảng (LLM Extraction → OWL/SWRL → SCM → Traceability), mã nguồn khởi điểm trong `src/`, và 49 lớp lõi cùng 16 luật SWRL lưu trữ trong `inherited_schema_rules_archive.owl`. Toàn bộ dữ liệu, kết quả và tài liệu trong `legacy/viecce_reference/` thuộc nghiên cứu VieCCE cũ, không phải kết quả thực nghiệm của CCES.
  - *Phát triển mới của CCES:* Thiết kế hệ thống Phase 1 (BPM, Use Case, Architecture, SD01–SD06, ERD), kiểm toán & lập bản đồ tái sử dụng (`docs/audit/`), Ontology TBox sản xuất `v1.0.0` (`https://example.org/cces/ontology#`) với 29 thuộc tính mở rộng, bộ luật thử nghiệm `C01`–`C03` tách căn cứ chi phí, cùng quy trình kiểm thử Pellet thực tế (`ontology/cces_tbox_v1/`).
