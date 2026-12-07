import sys
from pathlib import Path

# Cấu hình UTF-8 để hiển thị tiếng Việt chính xác trên console Windows
try:
    sys.stdout.reconfigure(encoding='utf-8')
except AttributeError:
    pass

# Kiểm tra thư viện owlready2 đã cài đặt chưa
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
print("✅ Tải đồ thị tri thức thành công!\n")

def clean_name(uri):
    """Trích xuất tên ngắn gọn từ URI hoặc đường dẫn thực thể"""
    if uri is None:
        return "N/A"
    uri_str = str(uri)
    
    # Ở Windows, owlready2 in ra class hoặc individual có kèm đường dẫn file
    # Ví dụ: "d:\\Do an\\data\\output\\step6_calculated_kg.AdministrativeCost"
    # Hoặc: "https://example.org/viecce.owl#Procedure"
    if "." in uri_str:
        name = uri_str.split(".")[-1]
    elif "#" in uri_str:
        name = uri_str.split("#")[-1]
    elif "/" in uri_str:
        name = uri_str.split("/")[-1]
    elif "\\" in uri_str:
        name = uri_str.split("\\")[-1]
    else:
        name = uri_str
    
    # Làm sạch tiền tố phổ biến
    name = name.replace("Doc_", "").replace("SM_", "").replace("Obl_", "").replace("Act_", "").replace("Freq_", "")
    # Thay thế ký tự gạch dưới thành khoảng trắng
    name = name.replace("_", " ").strip()
    return name

def format_currency(value):
    """Định dạng tiền tệ sang VND"""
    if isinstance(value, (int, float)):
        return f"{value:,.0f} VND"
    return str(value)

def run_query_1():
    print("\n" + "="*95)
    print("🔥 TRUY VẤN 1: TOP 10 THỦ TỤC HÀNH CHÍNH CÓ CHI PHÍ TUÂN THỦ HÀNG NĂM LỚN NHẤT")
    print("="*95)
    
    query = """
    PREFIX : <https://example.org/viecce.owl#>
    SELECT ?prov_code ?obligation ?amount
    WHERE {
      ?provision a :LegalProvision .
      ?provision :provisionCode ?prov_code .
      ?provision :createsObligation ?obligation .
      ?obligation :hasCostEstimate ?estimate .
      ?estimate :annualCostAmount ?amount .
    }
    ORDER BY DESC(?amount)
    LIMIT 10
    """
    
    results = list(default_world.sparql(query))
    print(f"{'Hạng':<5} | {'Mã Điều Khoản':<15} | {'Tên Thủ Tục / Nghĩa Vụ':<42} | {'Chi Phí Hàng Năm (VND)':<25}")
    print("-" * 95)
    
    for idx, row in enumerate(results, 1):
        prov_code = row[0]
        ob_name = clean_name(row[1])
        # Rút gọn chuỗi nếu quá dài
        if len(ob_name) > 39:
            ob_name = ob_name[:36] + "..."
        amount = format_currency(row[2])
        print(f"{idx:<5} | {prov_code:<15} | {ob_name:<42} | {amount:<25}")
    print("=" * 95)
    print(f"🎉 Đã tìm thấy {len(results)} thủ tục.")

def run_query_2():
    print("\n" + "="*95)
    print("🔥 TRUY VẤN 2: THỐNG KÊ CHI PHÍ THEO TỪNG NHÓM THÀNH PHẦN CHI PHÍ (COST COMPONENT)")
    print("="*95)
    
    query = """
    PREFIX : <https://example.org/viecce.owl#>
    SELECT ?cost_class (COUNT(?cost) AS ?count) (SUM(?amount) AS ?total_amount) (AVG(?amount) AS ?avg_amount)
    WHERE {
      ?provision a :LegalProvision .
      ?provision :createsObligation ?obligation .
      ?obligation :hasCostComponent ?cost .
      ?cost a ?cost_class .
      ?obligation :hasCostEstimate ?estimate .
      ?estimate :annualCostAmount ?amount .
      FILTER (?cost_class != owl:Thing && ?cost_class != owl:NamedIndividual)
    }
    GROUP BY ?cost_class
    ORDER BY DESC(?total_amount)
    """
    
    results = list(default_world.sparql(query))
    print(f"{'Loại Chi Phí':<25} | {'Số Lượng':<10} | {'Tổng Chi Phí (VND)':<25} | {'Chi Phí Trung Bình (VND)':<25}")
    print("-" * 95)
    
    for row in results:
        cost_class = clean_name(row[0])
        count = row[1]
        total = format_currency(row[2])
        avg = format_currency(row[3])
        print(f"{cost_class:<25} | {count:<10} | {total:<25} | {avg:<25}")
    print("=" * 95)

def run_query_3():
    print("\n" + "="*110)
    print("🔥 TRUY VẤN 3: TRA CỨU HỒ SƠ YÊU CẦU (DOCUMENT) VÀ PHƯƠNG THỨC NỘP HỒ SƠ (SUBMISSION METHOD)")
    print("="*110)
    
    query = """
    PREFIX : <https://example.org/viecce.owl#>
    SELECT ?prov_code ?doc ?sm
    WHERE {
      ?provision a :LegalProvision .
      ?provision :provisionCode ?prov_code .
      ?provision :createsObligation ?obligation .
      ?obligation :usesDocument ?doc .
      OPTIONAL {
        ?obligation :hasSubmissionMethod ?sm .
      }
    }
    ORDER BY ?prov_code
    LIMIT 15
    """
    
    results = list(default_world.sparql(query))
    print(f"{'Mã Điều Khoản':<15} | {'Tài Liệu Yêu Cầu (Document)':<50} | {'Phương Thức Nộp (Submission Method)':<35}")
    print("-" * 110)
    
    for row in results:
        prov_code = row[0]
        doc_name = clean_name(row[1])
        if len(doc_name) > 47:
            doc_name = doc_name[:44] + "..."
            
        sm_name = clean_name(row[2]) if row[2] else "Không xác định"
        if len(sm_name) > 32:
            sm_name = sm_name[:29] + "..."
            
        print(f"{prov_code:<15} | {doc_name:<50} | {sm_name:<35}")
    print("=" * 110)
    print(f"🎉 Đã hiển thị 15 bản ghi đầu tiên.")

def main():
    while True:
        print("\nCHƯƠNG TRÌNH DEMO TRUY VẤN SPARQL TRÊN KNOWLEDGE GRAPH")
        print("1. Chạy Truy vấn 1 (Top 10 thủ tục chi phí lớn nhất)")
        print("2. Chạy Truy vấn 2 (Thống kê theo Loại Chi Phí)")
        print("3. Chạy Truy vấn 3 (Xem Hồ sơ & Phương thức nộp cho từng điều khoản)")
        print("4. Chạy TẤT CẢ truy vấn")
        print("5. Thoát chương trình")
        
        choice = input("\nNhập lựa chọn của bạn (1-5): ").strip()
        if choice == '1':
            run_query_1()
        elif choice == '2':
            run_query_2()
        elif choice == '3':
            run_query_3()
        elif choice == '4':
            run_query_1()
            run_query_2()
            run_query_3()
        elif choice == '5':
            print("Tạm biệt!")
            break
        else:
            print("Lựa chọn không hợp lệ, vui lòng chọn lại.")

if __name__ == "__main__":
    main()
