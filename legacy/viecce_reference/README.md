# Legacy VieCCE Reference Artifacts (`LEGACY_REFERENCE`)

Thư mục này lưu giữ nguyên trạng các dữ liệu, cấu hình, đồ thị tri thức, kết quả thực nghiệm, cache baseline và tài liệu mô tả được kế thừa từ repository **VieCCE** gốc (`https://github.com/CygnuS2610/Doan_1`, nhánh `main`, commit `a4849ac476a8fb05737529daacae94b085c606b2`).

## Nguyên tắc sử dụng
- Toàn bộ nội dung trong thư mục này thuộc nghiên cứu **VieCCE cũ**, **không phải** dữ liệu chính thức hay kết quả thực nghiệm của **CCES**.
- Không chỉnh sửa kết quả nghiên cứu cũ để biến thành kết quả mới của CCES.
- Tệp `data/output/step6_calculated_kg.owl` được giữ nguyên vẹn làm nguồn trích xuất TBox 49 lớp và 16 luật SWRL lưu trữ cho script `ontology/cces_tbox_v1/build_cces_ontology.py`.

## Cấu trúc
- `data/input/`: Bộ dữ liệu Excel cũ của VieCCE (`dataset.xlsx`).
- `data/config/`: Cấu hình tham số tĩnh cũ (`cost_params.json`, `affected_entities.json`).
- `data/output/`: Các KG trung gian (`step3`–`step6`), JSON trung gian và cache baseline cũ của VieCCE.
- `result/`: Báo cáo truy vết, so sánh mô hình và bộ kết quả baseline cũ của VieCCE.
- `docs/`: Tài liệu giải thích mã nguồn cũ (`giai_thich_code.md`), quy cách Đồ án Toán ứng dụng cũ (`yeu_cau_do_an.md`), `Demo_Chay_Query.md` và sơ đồ `Pineline.png`.
