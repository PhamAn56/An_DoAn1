> [!NOTE]
> **LEGACY_REFERENCE (VieCCE gốc):** Tài liệu và kết quả mẫu dưới đây thuộc hệ thống VieCCE cũ (`data/output/step6_calculated_kg.owl`, namespace `https://example.org/viecce.owl#`), **không phải** kết quả thực nghiệm của **CCES**. Xem [README.md](README.md) và [ontology/cces_tbox_v1/README.md](ontology/cces_tbox_v1/README.md) cho Ontology CCES hiện hành.

# Demo Chạy Truy Vấn SPARQL (Knowledge Graph)

Tài liệu này hướng dẫn cách chạy và giải thích chi tiết các câu truy vấn SPARQL minh họa trên Đồ thị Tri thức (Knowledge Graph - KG) được xây dựng từ các văn bản pháp luật về chi phí tuân thủ (VieCCE).

---

## 🚀 Hướng Dẫn Chạy Script Demo

Hệ thống đã được tích hợp sẵn một script Python chạy giao diện dòng lệnh (CLI) tương tác. Bạn có thể thực thi script này bằng các bước sau:

1. **Kích hoạt môi trường ảo (Virtual Environment):**
   ```powershell
   .venv\Scripts\activate
   ```
2. **Chạy file script demo:**
   ```bash
   python demo_chay_query.py
   ```
3. **Nhập lựa chọn từ 1 đến 5** trên màn hình để chạy câu truy vấn tương ứng hoặc chạy tất cả cùng lúc.

---

## 🔍 Chi Tiết Các Câu Truy Vấn SPARQL

### 1. Truy vấn 1: Top 10 thủ tục hành chính có chi phí tuân thủ hàng năm lớn nhất
* **Mục tiêu:** Xác định những điều khoản quy định các thủ tục/nghĩa vụ pháp lý tốn kém nhất cho doanh nghiệp và các đối tượng chịu tác động.
* **Mã SPARQL:**
```sparql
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
```
* **Kết quả mẫu:**
```text
Hạng  | Mã Điều Khoản   | Tên Thủ Tục / Nghĩa Vụ                     | Chi Phí Hàng Năm (VND)
-----------------------------------------------------------------------------------------------
1     | 3.9.4.0         | QD 13 2020 TTg 3 9 4 0                     | 1,530,000,000,000 VND
2     | 2.11.3.0        | TT 16 2017 TT BCT 2 11 3 0                 | 379,200,000,000 VND
3     | 1.11.5.0        | 21 2020 TT BCT 1 11 5 0                    | 181,503,300,000 VND
...
```

---

### 2. Truy vấn 2: Thống kê chi phí theo từng nhóm loại chi phí (Cost Component)
* **Mục tiêu:** Phân tích tổng quan xem nguồn lực xã hội đổ vào nhóm chi phí nào nhiều nhất (Chi phí đầu tư - `InvestmentCost`, Chi phí hành chính - `AdministrativeCost`, hay Lệ phí - `FeeCost`).
* **Mã SPARQL:**
```sparql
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
```
* **Kết quả mẫu:**
```text
Loại Chi Phí              | Số Lượng   | Tổng Chi Phí (VND)        | Chi Phí Trung Bình (VND)
-----------------------------------------------------------------------------------------------
InvestmentCost            | 17         | 2,835,201,580,000 VND     | 166,776,563,529 VND
AdministrativeCost        | 81         | 1,210,358,280,000 VND     | 14,942,694,815 VND
FeeCost                   | 1          | 500,000,000 VND           | 500,000,000 VND
```

---

### 3. Truy vấn 3: Tra cứu hồ sơ yêu cầu và phương thức nộp tương ứng cho từng điều khoản
* **Mục tiêu:** Xem chi tiết các tài liệu hồ sơ bắt buộc (Document) và hình thức nộp hồ sơ (Submission Method - trực tuyến, trực tiếp, bưu điện) liên kết với từng điều khoản pháp luật.
* **Mã SPARQL:**
```sparql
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
```
* **Kết quả mẫu:**
```text
Mã Điều Khoản   | Tài Liệu Yêu Cầu (Document)                        | Phương Thức Nộp (Submission Method)
--------------------------------------------------------------------------------------------------------------
1.10.1.0        | văn bản đề nghị và bản sao giấy chứng nhận đ...    | Không xác định
1.11.3.0        | hồ sơ cấp giấy phép hoạt động điện lực             | trực tuyến qua Cổng dịch vụ c...
1.11.3.0        | hồ sơ cấp giấy phép hoạt động điện lực             | trực tiếp
1.11.3.0        | hồ sơ cấp giấy phép hoạt động điện lực             | qua đường dịch vụ bưu chính
...
```
