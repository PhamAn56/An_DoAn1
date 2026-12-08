# CCES Production TBox Ontology — v1.0.0 (Task 08 Final Acceptance)

- **Ontology IRI:** `https://example.org/cces/ontology`
- **Namespace:** `https://example.org/cces/ontology#` (`prefix cces:`)
- **Schema Version:** `1.0.0`
- **Active SWRL Scope:** `C01`–`C03` (giữ nguyên từ v0.3; không bổ sung luật mới ở Task 08)
- **Archive riêng:** `generated/inherited_schema_rules_archive.owl` (giữ nguyên 16 luật SWRL kế thừa của VieCCE dưới namespace gốc `https://example.org/viecce.owl#`; **không** nạp chung World với `cces_tbox.owl`).

## Môi trường đã kiểm chứng
- Python `3.12.7`
- RDFLib `7.6.0`
- Owlready2 `0.47` *(không nâng lên `0.51` khi dùng Java 11 do `jena-arq` trong `0.51` yêu cầu Java 25)*
- Pellet `2.3.1` (đi kèm `owlready2==0.47`)
- OpenJDK `11.0.25+9` (sử dụng JRE cục bộ `D:\Protege-5.6.9\jre\bin\java.exe`, không sửa Java toàn hệ thống)

## Hướng dẫn tái lập (PowerShell, chạy từ thư mục `CCES`)
```powershell
python -m venv .venv
.\.venv\bin\python.exe -m pip install -r ontology\cces_tbox_v1\requirements-ontology.txt

# 1. Xây dựng lại cces_tbox.owl + archive + 14 RDF structural/matching tests (chọn thư mục --out mới)
.\.venv\bin\python.exe ontology\cces_tbox_v1\build_cces_ontology.py --source legacy\viecce_reference\data\output\step6_calculated_kg.owl --out ontology\cces_tbox_v1\rebuilt_01

# 2. Chạy 14 Actual Pellet Reasoner tests (không cần sửa Java toàn hệ thống)
$env:PATH = "D:\Protege-5.6.9\jre\bin;" + $env:PATH
.\.venv\bin\python.exe ontology\cces_tbox_v1\run_cces_reasoner_tests.py --generated ontology\cces_tbox_v1\generated --out ontology\cces_tbox_v1\reasoner_validation_new
```
