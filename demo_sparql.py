import sys
from pathlib import Path

# Config UTF-8 for Windows console output
try:
    sys.stdout.reconfigure(encoding='utf-8')
except AttributeError:
    pass

# Check if owlready2 is installed
try:
    from owlready2 import *
except ImportError:
    print("❌ LỖI: Thư viện 'owlready2' chưa được cài đặt.")
    print("Vui lòng kích hoạt virtual environment và cài đặt thư viện bằng lệnh:")
    print("  .venv\\Scripts\\activate")
    print("  pip install owlready2")
    sys.exit(1)

PROJECT_ROOT = Path(__file__).resolve().parent
Calculated_KG = PROJECT_ROOT / "data" / "output" / "step6_calculated_kg.owl"

if not Calculated_KG.exists():
    print(f"❌ LỖI: Không tìm thấy tệp đồ thị tri thức tại: {Calculated_KG}")
    print("Vui lòng chạy lại toàn bộ pipeline bằng lệnh: python run_all.py --skip-extract")
    sys.exit(1)

print("📖 Đang tải đồ thị tri thức (Knowledge Graph)...")
onto = get_ontology(str(Calculated_KG)).load()
print("✅ Tải đồ thị tri thức thành công!")

# Define the SPARQL query
query = """
PREFIX : <https://example.org/viecce.owl#>
SELECT ?prov_code ?cost_class ?amount
WHERE {
  ?provision a :LegalProvision .
  ?provision :provisionCode ?prov_code .
  ?provision :createsObligation ?obligation .
  ?obligation :hasCostComponent ?cost .
  ?cost a ?cost_class .
  ?obligation :hasCostEstimate ?estimate .
  ?estimate :annualCostAmount ?amount .
  
  FILTER (?cost_class != owl:Thing && ?cost_class != owl:NamedIndividual)
}
ORDER BY ?prov_code
"""

print("\n🚀 Đang thực thi câu lệnh truy vấn SPARQL...")
print("=" * 80)
print(f"{'Mã Điều Khoản':<15} | {'Loại Chi Phí (Cost Component)':<28} | {'Chi Phí Hàng Năm (VND)':<25}")
print("-" * 80)

results = list(default_world.sparql(query))
for row in results:
    prov_code = row[0]
    # Clean the class name (extract short name from URI)
    cost_class_str = str(row[1])
    cost_class = cost_class_str.split("#")[-1] if "#" in cost_class_str else cost_class_str.split(".")[-1]
    
    amount = f"{row[2]:,.0f}" if isinstance(row[2], (int, float)) else str(row[2])
    print(f"{prov_code:<15} | {cost_class:<28} | {amount:<25}")

print("=" * 80)
print(f"🎉 Đã truy vấn thành công {len(results)} bản ghi từ Knowledge Graph!")
