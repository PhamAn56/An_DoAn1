# CCES — Compliance Cost Estimation System

## 1. Giới thiệu

**Compliance Cost Estimation System (CCES)** là hệ thống thông tin hỗ trợ phân tích nghĩa vụ pháp lý và ước tính chi phí tuân thủ văn bản quy phạm pháp luật (VBPL) tiếng Việt.

- **Tên đề tài (Tiếng Việt):** *“Ước tính chi phí tuân thủ văn bản quy phạm pháp luật bằng việc xây dựng Mô hình hóa quy trình nghiệp vụ, Ontology và Đồ thị tri thức”*
- **Tên đề tài (Tiếng Anh):** *“Compliance Cost Estimation of Legal Regulations Using Business Process Modeling, Ontology and Knowledge Graphs”*
- **Sinh viên thực hiện:** Phạm Thùy An
- **Trường:** Đại học Bách khoa Hà Nội
- **Chuyên ngành:** Hệ thống thông tin quản lý (Học phần: Đồ án 1)
- **Repository:** `PhamAn56/An_DoAn1`

Mục tiêu của dự án là xây dựng một nguyên mẫu ứng dụng web tích hợp cơ sở dữ liệu ứng dụng (SQLite) và đồ thị tri thức ngữ nghĩa (OWL/RDF Knowledge Graph) nhằm hỗ trợ phân tích nghĩa vụ pháp lý và ước tính chi phí tuân thủ theo mô hình chi phí chuẩn (SCM). Repository được khởi tạo từ bản sao nền của dự án **VieCCE** (`CygnuS2610/Doan_1`, commit `a4849ac4`) để tham khảo và đối chứng, nhưng toàn bộ hệ thống CCES đang vận hành (`manage.py`, `cces_backend/`, `cces_app/`, `src/extraction/`, `src/knowledge_graph/`, `src/reasoning/`, `src/cost_engine/`, `src/reporting/`, `ontology/cces_tbox_v1/`) được thiết kế và xây dựng mới hoặc điều chỉnh độc lập — **không** nhập khẩu (import) hay thực thi bất kỳ tệp nào trong `src/core/`, `src/utils/`, `src/baselines/` hay `legacy/viecce_reference/` khi chạy ứng dụng. CCES tập trung giải quyết các bài toán về mô hình hóa quy trình nghiệp vụ có cổng rà soát tri thức, quản lý đa phiên bản pháp luật, tách biệt `CostComponent` – `CostEstimate`, bảo toàn tham số thiếu (không mặc định bằng `0`) và truy xuất nguồn gốc ngược về điều khoản gốc.

---

## 2. Phạm vi nghiên cứu

- **Lĩnh vực pháp luật:** Các văn bản quy phạm pháp luật về phát triển **điện mặt trời mái nhà tự sản xuất, tự tiêu thụ** tại Việt Nam (dataset chính thức `Legal_Compliance_Dataset_v2.xlsx`, 159 đơn vị phân tích).
- **Ba trạng thái pháp luật độc lập:**
  - `V1_ND135` (Nghị định 135/2024/NĐ-CP)
  - `V2_ND58_PRE` (Nghị định 58/2025/NĐ-CP trước sửa đổi)
  - `V3_ND58_POST243` (Nghị định 58/2025/NĐ-CP sau khi được sửa đổi, bổ sung bởi Nghị định 243/2026/NĐ-CP)
- **Nguyên tắc phân tích:** Phân biệt trạng thái pháp luật qua thuộc tính `versionId`; **không cộng gộp chi phí** giữa các trạng thái pháp luật thay thế nhau; chỉ định lượng 3 nhóm chi phí trong MVP (`AdministrativeCost`, `InvestmentCost`, `FeeCost`).

---

## 3. Phương pháp

CCES tích hợp chuỗi quy trình nghiệp vụ và kỹ thuật biểu diễn tri thức gồm bảy thành phần chính (tham khảo có chọn lọc một số khái niệm Ontology, kỹ thuật gọi Pellet và mẫu truy vấn SPARQL từ công trình liên quan VieCCE):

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
| **Ontology & KG** | Python (`3.12.7`), RDFLib (`7.6.0`), Owlready2 (`0.47`), OWL/RDF, SWRL, Pellet (`2.3.1`, OpenJDK `11.0.25`) | **Đã triển khai & kiểm chứng** (`ontology/cces_tbox_v1/`, `src/knowledge_graph/`, `src/reasoning/`) |
| **Truy vấn & Tích hợp LLM** | SPARQL, Google Gemini REST API (`v1beta`, `urllib`) | **Đã triển khai & kiểm chứng** (`src/extraction/`, `src/reporting/`, hỗ trợ `LIVE_EXTRACTION` và `CACHE_ONLY`) |
| **Backend & Database** | Django (`5.2.20` LTS), SQLite | **Đã triển khai & kiểm chứng** (`cces_backend/`, `cces_app/`, 8 bảng ERD / 7 FK, RBAC/CSRF) |
| **Frontend & Trực quan hóa** | HTML/CSS/JavaScript, Bootstrap (`5.3.3`), Bootstrap Icons (`1.11.3`), Chart.js (`4.4.4`), Cytoscape.js (`3.30.2`), font `Be Vietnam Pro` (WOFF2 + OFL 1.1) | **Đã triển khai & nghiệm thu** (`8d3dd0b`; nhận diện HUST/FaMI, đóng gói 100% cục bộ tại `cces_app/static/cces/`, hỗ trợ demo offline) |

---

## 5. Các module chính đã triển khai

Hệ thống CCES được tổ chức thành 7 khối chức năng hoàn chỉnh theo kiến trúc Modular Monolith:

- **Mô hình hóa hệ thống & Thiết kế dữ liệu:** Bộ 3 sơ đồ quy trình chính thức (Business Process Model, System Operational Process Model, Compliance Cost Estimation Framework 8 giai đoạn), Use Case (UC01–UC09), Sequence Diagrams (SD01–SD06) và ERD/Class Diagram 8 bảng thực thể / 7 khóa ngoại (`on_delete=PROTECT`).
- **Ontology & Kiểm chứng suy luận (`ontology/cces_tbox_v1/`):** Lược đồ sản xuất `cces_tbox.owl` v1.0.0 (`https://example.org/cces/ontology#`, 49 lớp, 16 thuộc tính đối tượng, 46 thuộc tính dữ liệu, 3 luật SWRL `C01`–`C03`, tiên đề rời nhau 5 lớp chi phí), đạt `14/14` kiểm tra cấu trúc và `14/14` kiểm thử Actual Pellet 2.3.1.
- **Trích xuất thông tin pháp luật (`src/extraction/`):** Dataset Loader kiểm chứng SHA-256, schema đầu ra kiểm soát từ vựng, bộ nhớ đệm theo nhà cung cấp và kết nối Google Gemini REST API (`v1beta`) độc lập nhà cung cấp (`CACHE_ONLY` / `LIVE_EXTRACTION`).
- **Xây dựng Đồ thị Tri thức & Suy luận Pellet (`src/knowledge_graph/`, `src/reasoning/`):** Dựng bản chụp ABox cô lập theo từng phiên bản pháp luật (`V1_ND135`, `V2_ND58_PRE`, `V3_ND58_POST243`) và suy luận bắt buộc bằng Actual Pellet 2.3.1.
- **Định lượng chi phí & Liên kết tham số (`src/cost_engine/`):** Áp dụng công thức Standard Cost Model (SCM), bảo toàn tham số thiếu (`Unknown`/`NULL`), snapshot tham số bất biến, cổng kiểm soát `CONFIRMED` trước khi chạy `PRODUCTION` và thực thi quyết định rà soát `review_decisions.json`.
- **Truy vấn SPARQL, Truy xuất nguồn gốc & Báo cáo (`src/reporting/`):** Truy vấn chuỗi nguồn gốc ngược về nguyên văn điều khoản, xuất JSON/CSV an toàn chống CSV injection và chuẩn bị dữ liệu đồ thị Cytoscape.js.
- **Ứng dụng Web Django & Giao diện HUST (`cces_backend/`, `cces_app/`):** 10 màn hình ứng dụng Web theo nhận diện Đại học Bách khoa Hà Nội – Khoa Toán – Tin (`#C8102E`, 2 logo gốc HUST/FaMI, font `Be Vietnam Pro` WOFF2 ngoại tuyến), RBAC/CSRF, cùng **KG Explorer** hỗ trợ bố cục Force, panel chi tiết thu gọn mặc định và đồ thị con truy vết phân tầng ngang (`14/50` thực thể, `17/70` quan hệ khớp 100% RDF thực tế).
- **Báo cáo Đồ án 1:** Hoàn thiện bản báo cáo học thuật 61 trang (biên dịch XeLaTeX kèm 5 hình minh họa giao diện HUST độ phân giải cao; không công khai tệp PDF báo cáo trên GitHub khi chưa có xác nhận).

### Tổng hợp trạng thái kiểm thử (Minh bạch theo môi trường)
- **Kiểm thử phần mềm tự động cục bộ:** **103/103 PASS** (`29` Extraction + `22` KG + `20` SWRL/Pellet + `14` Cost Engine + `6` Reporting + `12` Django/API kèm Actual Pellet 2.3.1), tách biệt với **14/14** kiểm tra cấu trúc và **14/14** kiểm thử Pellet Ontology.
- **Kiểm thử E2E trình duyệt cô lập (`tests/e2e_full_browser_creation.py`):** **24/24 bước PASS** trên giao diện HUST mới nhất (DB cô lập, bộ nhớ đệm tương thích, Actual Pellet 2.3.1, chặn mạng ngoài, `0` lỗi console/exception).
- **Kiểm thử E2E trên DB phát triển cục bộ (`tests/e2e_browser_workflow.py`):** Không tuyên bố PASS toàn bộ trên `db.sqlite3` cục bộ hiện tại do revision mới nhất trong DB đó (`rev_28951a9bc281`) là bản thử nghiệm cũ có 0 nghĩa vụ nên bộ chọn mặc định trên `/review/` không có ô `.edit-subj-std`.
- **CI / Bản clone mới:** Repository chưa cấu hình GitHub Actions CI; các ca kiểm thử phụ thuộc vào workbook cục bộ (`data/input/Legal_Compliance_Dataset_v2.xlsx`) và pilot snapshots tại `tmp/` cần dữ liệu cục bộ tương ứng để tái lập đầy đủ.
- **Giới hạn nghiên cứu còn tồn tại:** Chưa có thẩm định độc lập bộ nhãn 159 đơn vị bởi chuyên gia pháp lý và chưa thực hiện đánh giá định lượng toàn tập (Accuracy, Precision, Recall, F1-score, Macro-F1).

### Chuẩn hóa 3 sơ đồ quy trình chính thức & Kiến trúc Shared Knowledge Graph
- **Figure 1 (`CCES_Figure_1_Business_Process_Model`):** Mô hình quy trình nghiệp vụ mức tổng quan gồm hai tác nhân **Analyst** và **Administrator**.
- **Figure 2 (`CCES_Figure_2_System_Operational_Process_Model`):** Mô hình quy trình vận hành hệ thống phân tách rõ tương tác giữa **User/Analyst**, **Frontend** và **Backend**.
- **Figure 3 (`CCES_Figure_3_Compliance_Cost_Estimation_Framework`):** Khung phương pháp ước tính chi phí tuân thủ gồm **8 giai đoạn (Stages 1–8)** kết hợp hai điểm kiểm soát của chuyên viên là rà soát tri thức (`Knowledge Review`) và chuẩn bị tham số (`Parameter Preparation`).
- **Lưu trữ Shared Knowledge Graph:** Về mặt logic, CCES vận hành trên một kho tri thức dùng chung (*Shared Knowledge Graph*). Về mặt triển khai vật lý, hệ thống lưu các **OWL snapshots bất biến** theo từng `KnowledgeRevision` và `CalculationRun` (không dùng một file OWL mutable ghi đè trực tiếp) nhằm bảo toàn provenance, immutability và historical traceability. Việc chuẩn hóa bộ Figure không làm thay đổi phương pháp nghiên cứu, kiến trúc hay phạm vi CCES.

---

## 6. Cấu trúc repository thực tế

```text
CCES/
├── README.md                                   # [CCES_ACTIVE] Tài liệu tổng quan dự án CCES
├── AGENTS.md                                   # [CCES_ACTIVE] Quy tắc làm việc & an toàn repository
├── LICENSE                                     # MIT License (bảo toàn gốc VieCCE + bổ sung thông báo đóng góp CCES)
├── .gitignore                                  # [CCES_ACTIVE] Quy tắc loại trừ file tạm, môi trường ảo, DB dev
├── manage.py                                   # [CCES_ACTIVE] Django CLI entrypoint
├── cces_backend/                               # [CCES_ACTIVE] Django settings, URLs, WSGI
├── cces_app/                                   # [CCES_ACTIVE] 8 bảng ERD, Admin, Artifact Storage, Services, REST API, Tests
├── .env.example                                # Mẫu biến môi trường (không chứa khóa thật)
├── requirements-cces.txt                       # [CCES_ACTIVE] Phụ thuộc runtime tối thiểu đã kiểm chứng cho CCES MVP
├── requirements.txt                            # [LEGACY_REFERENCE] Phụ thuộc gốc VieCCE (chỉ dùng tham chiếu baselines cũ; CCES không dùng)
├── data/
│   └── input/                                  # [CCES_ACTIVE] Khu vực đặt dataset CCES chính thức (Legal_Compliance_Dataset_v2.xlsx — giữ cục bộ, không commit)
├── ontology/                                   # [CCES_ACTIVE] Lược đồ Ontology & kiểm chứng Pellet
│   ├── cces_tbox_v1/                           # Ontology sản xuất v1.0.0, script build/test & bằng chứng Pellet
│   └── experimental_v03/                       # Bản thử nghiệm v0.3 được bảo toàn đối chiếu
├── docs/
│   ├── SYSTEM_HANDOFF.md                       # [CCES_ACTIVE] Tài liệu tổng hợp kiến trúc & chuyển giao kỹ thuật
│   ├── REPRODUCIBILITY.md                      # [CCES_ACTIVE] Bảng kiểm SHA-256 và hướng dẫn tái lập thực nghiệm
│   ├── audit/                                  # [CCES_ACTIVE] Báo cáo kiểm toán nguồn VieCCE, Ontology & Reuse Mapping
│   └── DEPLOYMENT.md                           # [CCES_ACTIVE] Hướng dẫn triển khai & vận hành cục bộ
├── src/
│   ├── extraction/                             # [CCES_ACTIVE] Dataset Loader, Prompt, Schema, Gemini Client, Validator
│   ├── knowledge_graph/                        # [CCES_ACTIVE] Normalized Contract & Draft/Asserted KG Builder
│   ├── reasoning/                              # [CCES_ACTIVE] Actual Pellet SWRL Reasoning Service
│   ├── cost_engine/                            # [CCES_ACTIVE] Parameter Loader/Binding, Validator & SCM Cost Engine
│   ├── reporting/                              # [CCES_ACTIVE] SPARQL Queries, Traceability, Graph Explorer & JSON/CSV Export
│   ├── core/                                   # [LEGACY_REFERENCE] Mã nguồn gốc VieCCE (step2–step8; lưu trữ đối chứng, 0 import từ CCES)
│   ├── utils/                                  # [LEGACY_REFERENCE] Tiện ích VieCCE gốc (lưu trữ đối chứng, 0 import từ CCES)
│   └── baselines/                              # [LEGACY_REFERENCE] Script đánh giá đối chứng của VieCCE cũ (0 import từ CCES)
├── tests/                                      # [CCES_ACTIVE] Bộ kiểm thử đơn vị/tích hợp (test_*.py) & E2E trình duyệt (103 + 24 bước)
├── run_all.py, run_all.bat, run_all.sh         # [LEGACY_REFERENCE] Script điều phối CLI VieCCE cũ (không dùng để chạy CCES)
├── demo_chay_query.py, demo_sparql.py          # [LEGACY_REFERENCE] Demo SPARQL console VieCCE cũ (không dùng trong CCES)
└── legacy/
    └── viecce_reference/                       # [LEGACY_REFERENCE] Dữ liệu, KG, báo cáo & tài liệu VieCCE cũ (không phải kết quả CCES)
        ├── README.md
        ├── data/ (input, config, output)       # Gồm step6_calculated_kg.owl là nguồn build cho cces_tbox.owl
        ├── result/                             # Báo cáo thực nghiệm & cache baseline VieCCE cũ
        └── docs/                               # giai_thich_code.md, yeu_cau_do_an.md, Demo_Chay_Query.md, Pineline.png
```

---

## 7. Cài đặt và kiểm thử (Đã kiểm chứng)

Cài đặt phụ thuộc tối thiểu của CCES MVP trong môi trường ảo Python 3.12 (`pip install -r requirements-cces.txt`). Cần OpenJDK (`java` trên `PATH`) để chạy Pellet Reasoner 2.3.1 (kiểm chứng Ontology, suy luận SWRL và các luồng `prepare`/`review` trên Web). Toàn bộ thư viện Frontend (Bootstrap 5.3.3, Bootstrap Icons 1.11.3, Chart.js 4.4.4, Cytoscape.js 3.30.2, font `Be Vietnam Pro` WOFF2 và logo gốc HUST/FaMI) đã được lưu cục bộ tại `cces_app/static/cces/` (kèm `LICENSES.txt`), cho phép mở lại báo cáo pilot và KG Explorer **hoàn toàn offline** (riêng chế độ `LIVE_EXTRACTION` vẫn cần kết nối Internet và `GEMINI_API_KEY` trong `.env`). Xem hướng dẫn chi tiết tại [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) và [docs/REPRODUCIBILITY.md](docs/REPRODUCIBILITY.md).

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py migrate
python manage.py import_cces_dataset         # Yêu cầu workbook cục bộ tại data/input/Legal_Compliance_Dataset_v2.xlsx
python manage.py import_pilot_artifacts      # Yêu cầu các snapshot pilot cục bộ tại tmp/
python manage.py createsuperuser             # Tạo tài khoản Quản trị / Chuyên viên
python manage.py test cces_app --verbosity=2
python -m unittest discover -s tests -p "test_*.py" -v
python tests/e2e_full_browser_creation.py    # 24-step Full Browser E2E cô lập + Offline Demo check
python manage.py runserver 127.0.0.1:8000
```

> **Điều kiện tái lập cục bộ:** Một số test tích hợp yêu cầu workbook chính thức cục bộ `data/input/Legal_Compliance_Dataset_v2.xlsx` (không công khai trên GitHub) và các snapshot pilot cục bộ tại `tmp/` (`task09_pilot_gemini_04/`, `task11_draft_kg_pilot_02/`, `task11_inferred_kg_pilot_03/`). Do đó không thể chạy toàn bộ bộ test pilot trên bản clone mới khi chưa có dữ liệu cục bộ tương ứng.
>
> **Lưu ý:** Không sử dụng `run_all.py` như pipeline chính thức của CCES. Quy trình làm việc chính thức là `Implementation → Testing → Security Check → Commit & Push → Review → Acceptance`.

---

## 8. Acknowledgements & Third-Party Attribution

- **Nguồn khởi tạo repository:** Dự án **CCES** được phát triển bởi **Phạm Thùy An** trong khuôn khổ học phần **Đồ án 1** (Đại học Bách khoa Hà Nội). Repository được khởi tạo từ bản sao đối chứng của dự án **VieCCE** tại commit khởi điểm `46e213e`; lịch sử Git của CCES đã được chuẩn hóa theo nhóm chức năng, đồng thời bảo toàn nguồn gốc, attribution và bản sao lưu lịch sử ban đầu.
- **Repository nguồn tham chiếu:** https://github.com/CygnuS2610/Doan_1
- **Commit tham chiếu:** `a4849ac476a8fb05737529daacae94b085c606b2` (nhánh `main`)
- **Giấy phép:** Tệp [LICENSE](LICENSE) (MIT License) bảo toàn nguyên văn thông báo bản quyền gốc từ repository nguồn (hiện còn placeholder `[Tên của bạn]` chờ xác nhận tác giả nguồn) và bổ sung dòng thông báo bản quyền riêng cho phần đóng góp/sửa đổi của CCES (`Copyright (c) 2026 Phạm Thùy An — CCES-specific contributions and modifications.`).
- **Phân định phạm vi sử dụng dựa trên kiểm toán mã nguồn (53 tệp Python đang hoạt động):**
  - *Lưu trữ tham khảo/đối chứng (không tham gia vận hành CCES, 0 lệnh `import` từ ứng dụng CCES):* `src/core/`, `src/utils/`, `src/baselines/`, `run_all.*`, `demo_chay_query.py`, `demo_sparql.py`, `requirements.txt`, `legacy/viecce_reference/` và `ontology/cces_tbox_v1/generated/inherited_schema_rules_archive.owl`. Toàn bộ dữ liệu và kết quả trong `legacy/viecce_reference/` thuộc nghiên cứu VieCCE cũ, không phải kết quả thực nghiệm của CCES.
  - *Tham chiếu, tái sử dụng có chọn lọc hoặc điều chỉnh:* Lược đồ cơ sở 49 lớp, thuộc tính ban đầu và tiên đề rời nhau 5 lớp chi phí được trích xuất ở thời điểm xây dựng TBox từ `step6_calculated_kg.owl` rồi chuyển sang không gian tên `https://example.org/cces/ontology#`; một số kỹ thuật xử lý được điều chỉnh lại trong mã nguồn viết mới của CCES (hàm `safe_name()` trong `src/knowledge_graph/builder.py`, kỹ thuật gọi Pellet/classpath Windows trong `src/reasoning/service.py`, mẫu truy vấn SPARQL trong `src/reporting/sparql_queries.py`, ý tưởng từ vựng kiểm soát trong `src/extraction/prompt.py`, khung công thức SCM trong `src/cost_engine/engine.py`); và một số tham số thời gian tham chiếu (`Param_FilingAction`, `Param_RegistrationAction`) trong trang tính `Cost_Parameters`.
  - *Thiết kế và phát triển mới trong CCES:* Bộ sơ đồ BPMN 2.0.2, Use Case, Class Diagram (8 lớp / 7 quan hệ); bộ dữ liệu 4 trang tính đa phiên bản (`159` đơn vị, 3 trạng thái `V1/V2/V3`); 29 thuộc tính Ontology mở rộng và 3 luật SWRL mới (`C01`–`C03`) kèm 28 ca kiểm thử Ontology/Pellet; toàn bộ pipeline mới trong `src/extraction/`, `src/knowledge_graph/`, `src/reasoning/`, `src/cost_engine/`, `src/reporting/`; ứng dụng web Django 5.2 + SQLite (`cces_backend/`, `cces_app/`, 10 màn hình, RBAC/CSRF, lưu trữ bản chụp bất biến, tài nguyên cục bộ offline); và 103 ca kiểm thử tự động cùng 24 bước E2E trình duyệt.
