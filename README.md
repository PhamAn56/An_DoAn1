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
- **Task 08 (Ontology Engineering & Reasoner Validation):** **ĐÃ NGHIỆM THU MVP** (`cces_tbox.owl` v1.0.0, namespace `https://example.org/cces/ontology#`, 49 Classes, 16 Object Properties, 46 Data Properties, 3 luật SWRL `C01`–`C03`, 14/14 Structural + 14/14 Actual Pellet Tests PASS).
- **Task 09 (LLM Information Extraction):** **ĐÃ NGHIỆM THU MVP** (tích hợp Google Gemini REST `v1beta` độc lập nhà cung cấp, 29/29 offline tests PASS, Actual Pilot 8/10 điều khoản thành công).
- **Task 10 (Knowledge Graph Construction):** **ĐÃ NGHIỆM THU MVP** (3 Draft/Asserted KG snapshots cô lập theo phiên bản, 22/22 tests PASS).
- **Task 11 (SWRL Reasoning Integration):** **ĐÃ NGHIỆM THU MVP** (Actual Pellet 2.3.1 `3/3 CONSISTENT`, `5 AdministrativeCost`, `2 InvestmentCost`, `0 FeeCost`, `1 UNRESOLVED`, 20/20 tests PASS).
- **Task 12 (Compliance Cost Engine & Parameter Binding):** **ĐÃ NGHIỆM THU MVP** (`c3657e2`; SCM Eq. 7–10, Parameter Binding, audit fixes P01–P09, 14/14 tests PASS).
- **Task 13 (KG Query, Traceability & Reporting):** **ĐÃ NGHIỆM THU MVP** (`ccc3988`; SPARQL Query Service, Traceability, Cytoscape.js Graph JSON, Dashboard Contract, JSON/CSV Export, 6/6 tests PASS).
- **Task 14 (Django Backend, Database & API Integration):** **ĐÃ NGHIỆM THU MVP** (`53b1d79`; Django 5.2.20 LTS + SQLite 8 bảng ERD / 7 FK, Private Artifact Storage, Server-side ExtractionService + Cache, Mandatory Actual Pellet 2.3.1, Structured Analyst Review, RBAC/CSRF).
- **Phase 3 — Tasks 15–17 (UI/UX Design, Frontend Web Workspace, Cost Dashboard & KG Explorer):** **ĐÃ NGHIỆM THU MVP** (`ba11c64`; 10 màn hình Django Templates + CSS Design System + Bootstrap 5 + Chart.js + Cytoscape.js).
- **Task 18 (System Integration & Final Web Workflow):** **ĐÃ NGHIỆM THU MVP** (`9d76f13`; P01–P05 parameter contract/provenance, structured Knowledge Review, XSS fixes, Dashboard semantic integrity).
- **Task 19 (System Testing & Demo Readiness + Final Business Logic Patch):** Hoàn thành ma trận nghiệm thu **UC01–UC09** (`10/10` PASS), **24-step Full Browser E2E** cô lập (Actual Pellet 2.3.1 + Offline Network Block), đóng gói **Local Vendor Assets** (Bootstrap 5.3.3, Bootstrap Icons 1.11.3, Chart.js 4.4.4, Cytoscape.js 3.30.2), và bản vá đồng bộ nghiệp vụ cuối (**P01–P05**: thực thi quyết định `review_decisions.json` trong Cost Engine trước khi tạo `CostEstimate`, kiểm chứng toàn vẹn dữ liệu tham chiếu SQLite vs Workbook chính thức `4` bản ghi / `3` phiên bản / `159` điều khoản, mở rộng kiểm thử Parameter Revision & ma trận `2×2` Production/Technical Preview). Kết quả: `12/12` Django tests PASS + `20/20` Task 12–13 regression tests PASS (`103/103` toàn bộ bộ test tự động PASS). Đang dừng tại **Final Business Logic Acceptance (Task 18–19)**.
- **Task 20–21 (Experimental Evaluation & Final Thesis Report):** Chưa hoàn thành.

### Chuẩn hóa 3 sơ đồ quy trình chính thức (v2) & Kiến trúc Shared Knowledge Graph
- **Figure 1 (`CCES_Figure_1_Business_Process_Model_v2.drawio`):** Mô hình quy trình nghiệp vụ mức tổng quan gồm hai tác nhân **Analyst** và **Administrator**.
- **Figure 2 (`CCES_Figure_2_System_Operational_Process_Model_v2.drawio`):** Mô hình quy trình vận hành hệ thống phân tách rõ tương tác giữa **User/Analyst**, **Frontend** và **Backend**.
- **Figure 3 (`CCES_Figure_3_Compliance_Cost_Estimation_Framework_v2.drawio`):** Khung phương pháp ước tính chi phí tuân thủ gồm **8 Stage kế thừa VieCCE** kết hợp các bước rà soát tri thức (`Knowledge Review`) và chuẩn bị tham số (`Parameter Preparation`) của CCES.
- **Lưu trữ Shared Knowledge Graph:** Về mặt logic, CCES vận hành trên một kho tri thức dùng chung (*Shared Knowledge Graph*). Về mặt triển khai vật lý, hệ thống lưu các **OWL snapshots bất biến** theo từng `KnowledgeRevision` và `CalculationRun` (không dùng một file OWL mutable ghi đè trực tiếp) nhằm bảo toàn provenance, immutability và historical traceability. Việc chuẩn hóa bộ Figure không làm thay đổi phương pháp nghiên cứu, kiến trúc hay phạm vi CCES.

---

## 6. Cấu trúc repository thực tế

```text
CCES/
├── README.md                                   # [CCES_ACTIVE] Tài liệu tổng quan dự án CCES
├── AGENTS.md                                   # [CCES_ACTIVE] Quy tắc làm việc & an toàn repository
├── LICENSE                                     # MIT License (bảo toàn gốc VieCCE + bổ sung thông báo đóng góp CCES)
├── .gitignore                                  # [CCES_ACTIVE] Quy tắc loại trừ file tạm, môi trường ảo, DB dev
├── manage.py                                   # [CCES_ACTIVE] Django CLI entrypoint (Task 14)
├── cces_backend/                               # [CCES_ACTIVE] Django settings, URLs, WSGI
├── cces_app/                                   # [CCES_ACTIVE] 8 bảng ERD, Admin, Artifact Storage, Services, REST API, Tests
├── .env.example                                # Mẫu biến môi trường (không chứa khóa thật)
├── requirements-cces.txt                       # [CCES_ACTIVE] Phụ thuộc runtime tối thiểu đã kiểm chứng cho CCES MVP
├── requirements.txt                            # [INHERITED_SOURCE] Phụ thuộc gốc VieCCE (chỉ dùng tham chiếu baselines cũ)
├── data/
│   └── input/                                  # [CCES_ACTIVE] Khu vực đặt dataset CCES chính thức (Legal_Compliance_Dataset_v2.xlsx — giữ cục bộ, không commit)
├── ontology/                                   # [CCES_ACTIVE] Sản phẩm Task 08
│   ├── cces_tbox_v1/                           # Ontology sản xuất v1.0.0, script build/test & bằng chứng Pellet
│   └── task08_experimental/                    # Bản thử nghiệm v0.3 được bảo toàn đối chiếu
├── docs/
│   ├── PHASE2_HANDOFF.md                       # [CCES_ACTIVE] Tài liệu chuyển giao tiến độ Phase 2 mới nhất
│   ├── audit/                                  # [CCES_ACTIVE] Báo cáo audit nguồn VieCCE & Reuse Mapping
│   └── DEPLOYMENT.md                           # [CCES_ACTIVE] Hướng dẫn môi trường cục bộ hiện hành
├── src/
│   ├── extraction/                             # [CCES_ACTIVE] Task 09 — Dataset Loader, Prompt, Schema, Gemini Client, Validator
│   ├── knowledge_graph/                        # [CCES_ACTIVE] Task 10 — Normalized Contract & Draft/Asserted KG Builder
│   ├── reasoning/                              # [CCES_ACTIVE] Task 11 — Actual Pellet SWRL Reasoning Service
│   ├── cost_engine/                            # [CCES_ACTIVE] Task 12 — Parameter Loader/Binding, Validator & SCM Cost Engine
│   ├── reporting/                              # [CCES_ACTIVE] Task 13 — SPARQL Queries, Traceability, Graph Explorer & JSON/CSV Export
│   ├── core/                                   # [INHERITED_SOURCE] Mã nguồn nền tảng VieCCE (step2–step8)
│   ├── utils/                                  # [INHERITED_SOURCE] Tiện ích VieCCE gốc
│   └── baselines/                              # [INHERITED_SOURCE] Các script đánh giá đối chứng của VieCCE cũ
├── tests/                                      # [CCES_ACTIVE] Bộ kiểm thử Task 09–13 (test_task09..13_*.py)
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

Cài đặt phụ thuộc tối thiểu của CCES MVP trong môi trường ảo Python 3.12 (`pip install -r requirements-cces.txt`). Cần OpenJDK 11 (`java` trên `PATH`) để chạy Pellet Reasoner (`Task 08`, `Task 11`, `prepare`/`review` trên Web). Toàn bộ thư viện Frontend (Bootstrap 5.3.3, Bootstrap Icons 1.11.3, Chart.js 4.4.4, Cytoscape.js 3.30.2) đã được lưu cục bộ tại `cces_app/static/cces/vendor/` (kèm `LICENSES.txt`), cho phép mở lại báo cáo pilot và KG Explorer **hoàn toàn offline** (riêng chế độ `LIVE_EXTRACTION` vẫn cần kết nối Internet và `GEMINI_API_KEY` trong `.env`).

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py import_cces_dataset         # Yêu cầu workbook cục bộ tại data/input/Legal_Compliance_Dataset_v2.xlsx
python manage.py import_pilot_artifacts      # Yêu cầu các snapshot pilot cục bộ tại tmp/
python manage.py createsuperuser             # Tạo tài khoản Quản trị / Chuyên viên
python manage.py test cces_app --verbosity=2
python -m unittest tests/test_task09_extraction.py tests/test_task10_kg_construction.py tests/test_task11_reasoning.py tests/test_task12_cost_engine.py tests/test_task13_reporting.py
python tests/e2e_full_browser_creation.py    # 24-step Full Browser E2E cô lập + Offline Demo check
python manage.py runserver 127.0.0.1:8000
```

> **Điều kiện tái lập cục bộ:** Một số test tích hợp yêu cầu workbook chính thức cục bộ `data/input/Legal_Compliance_Dataset_v2.xlsx` (không công khai trên GitHub) và các snapshot pilot cục bộ tại `tmp/` (`task09_pilot_gemini_04/`, `task11_draft_kg_pilot_02/`, `task11_inferred_kg_pilot_03/`). Do đó không thể chạy toàn bộ bộ test pilot trên bản clone mới khi chưa có dữ liệu cục bộ tương ứng.
>
> **Lưu ý:** Không sử dụng `run_all.py` như pipeline chính thức của CCES. Quy trình làm việc chính thức là `Implementation → Testing → Security Check → Commit & Push → Review → Acceptance`.

---

## 8. Acknowledgements & Third-Party Attribution

- **Nguồn kế thừa:** Dự án **CCES** được phát triển bởi **Phạm Thùy An** trong khuôn khổ học phần **Đồ án 1** (Đại học Bách khoa Hà Nội), kế thừa phương pháp nghiên cứu và một phần mã nguồn nền tảng từ hệ thống **VieCCE**.
- **Repository nguồn:** https://github.com/CygnuS2610/Doan_1
- **Commit nền tảng được kế thừa:** `a4849ac476a8fb05737529daacae94b085c606b2` (nhánh `main`)
- **Giấy phép:** Tệp [LICENSE](LICENSE) (MIT License) bảo toàn nguyên văn thông báo bản quyền kế thừa của VieCCE (kèm placeholder `[Tên của bạn]` chưa hoàn thiện từ repo nguồn) và bổ sung dòng thông báo bản quyền riêng cho phần đóng góp/sửa đổi của CCES (`Copyright (c) 2026 Phạm Thùy An — CCES-specific contributions and modifications.`).
- **Phân định đóng góp:**
  - *Kế thừa từ VieCCE:* Phương pháp nền tảng (LLM Extraction → OWL/SWRL → SCM → Traceability), mã nguồn khởi điểm trong `src/`, và 49 lớp lõi cùng 16 luật SWRL lưu trữ trong `inherited_schema_rules_archive.owl`. Toàn bộ dữ liệu, kết quả và tài liệu trong `legacy/viecce_reference/` thuộc nghiên cứu VieCCE cũ, không phải kết quả thực nghiệm của CCES.
  - *Phát triển mới của CCES:* Thiết kế hệ thống Phase 1 (BPM, Use Case, Architecture, SD01–SD06, ERD), kiểm toán & lập bản đồ tái sử dụng (`docs/audit/`), Ontology TBox sản xuất `v1.0.0` (`https://example.org/cces/ontology#`) với 29 thuộc tính mở rộng, bộ luật thử nghiệm `C01`–`C03` tách căn cứ chi phí, cùng quy trình kiểm thử Pellet thực tế (`ontology/cces_tbox_v1/`).
