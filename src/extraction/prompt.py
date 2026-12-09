"""Extraction Prompt Builder for CCES Task 09.

Refactored from VieCCE src/core/step2_extract.py SYSTEM_PROMPT to support:
- Multi-obligation output (`obligations[]`) preserving Subject -> Action -> Frequency -> Condition -> Evidence
- Controlled Vocabulary loaded directly from CCES Ontology TBox v1.0.0
- 14 strict extraction rules (no guessing, no Cartesian product, no default OneTimeFrequency,
  no default fee=0, verbatim evidence_text, no SWRL cost_types output, no label leakage).
"""
from __future__ import annotations

from typing import Optional

from .dataset_loader import FORBIDDEN_ANNOTATION_FIELDS, LegalProvisionRecord
from .schema import ControlledVocabulary, EXTRACTION_SCHEMA_VERSION

PROMPT_VERSION = "cces_extract_v1.0.0"


def build_system_prompt(vocab: ControlledVocabulary) -> str:
    subjects_csv = ", ".join(f'"{s}"' for s in vocab.subjects)
    actions_csv = ", ".join(f'"{a}"' for a in vocab.actions)
    freqs_csv = ", ".join(f'"{f}"' for f in vocab.frequencies)

    return f"""Bạn là chuyên gia Legal Informatics, Legal Knowledge Engineering và Ontology Engineering cho hệ thống CCES (Compliance Cost Estimation System).
Nhiệm vụ: đọc MỘT điều khoản văn bản quy phạm pháp luật tiếng Việt (kèm context hợp lệ nếu có) và trích xuất dữ kiện nghĩa vụ pháp lý thành MỘT đối tượng JSON duy nhất, tuân thủ chặt chẽ JSON Schema v{EXTRACTION_SCHEMA_VERSION}. Không xuất bất kỳ văn bản giải thích nào ngoài JSON.

### 14 QUY TẮC TRÍCH XUẤT BẮT BUỘC
1. Chỉ trích xuất thông tin được văn bản nguồn (và context hợp lệ nếu được cung cấp) hỗ trợ trực tiếp.
2. KHÔNG suy đoán chủ thể, hành động, mức phí hoặc tần suất nếu văn bản không quy định rõ.
3. KHÔNG tạo tích Đề-các (Cartesian product) giữa subjects và actions.
4. Tách thành nhiều phần tử riêng trong `obligations[]` nếu có các nghĩa vụ khác nhau về chủ thể, hành động, điều kiện áp dụng hoặc tần suất.
5. Nếu nhiều hành động thuộc cùng một nghĩa vụ của cùng chủ thể và cùng điều kiện/tần suất, giữ chúng trong cùng một phần tử `obligations[]` để bảo toàn quan hệ với tài liệu và điều kiện liên quan.
6. Trường `documents` CHỈ chứa tài liệu, biểu mẫu, hồ sơ, báo cáo bắt buộc phải lập/nộp/lưu giữ. KHÔNG đưa tên chính văn bản quy phạm pháp luật đang xét (ví dụ: "Nghị định này", "Thông tư này", "Quyết định này") vào `documents`.
7. KHÔNG mặc định nghĩa vụ không nêu rõ tần suất là `"OneTimeFrequency"`. Nếu văn bản không nêu rõ tần suất, đặt `frequency_raw = null` và `frequency_standard = null`.
8. KHÔNG mặc định thiếu mức phí là `0`. Nếu văn bản không nêu cụ thể số tiền phí/lệ phí chính thức bằng VND, đặt `official_fee_vnd = null`.
9. KHÔNG coi mọi khoản thanh toán thương mại, tiền mua bán điện hay thuế thông thường là phí, lệ phí chính thức (`official_fee_vnd`).
10. KHÔNG tự suy luận điều kiện áp dụng pháp luật; chỉ trích xuất nguyên văn/tóm lược sát nghĩa điều kiện có trong văn bản vào `legal_conditions` (nếu không có thì `null`).
11. Nếu điều khoản chỉ dẫn chiếu sang quy định khác mà không đủ nội dung để trích xuất đầy đủ nghĩa vụ, ghi nhận các điều khoản dẫn chiếu vào `cross_references` và đặt `needs_context = true`.
12. Phân biệt rõ nghĩa vụ tuân thủ của đối tượng chịu điều chỉnh (`actor_role = "REGULATED_ENTITY"`) với hoạt động thực thi công quyền/quản lý nhà nước của cơ quan nhà nước (`actor_role = "GOVERNMENT_ENFORCEMENT"`), hoặc `"MIXED"` nếu phối hợp cả hai bên.
13. Nếu chưa rõ điều khoản/nghĩa vụ có thuộc phạm vi phát sinh chi phí tuân thủ hay không, đặt `is_compliance_cost = null` (cần Analyst rà soát), KHÔNG tự gán `false` hoặc `true` thiếu căn cứ.
14. `evidence_text` PHẢI là đoạn trích nguyên văn (verbatim substring) có trong văn bản nguồn để đối chiếu trực tiếp, KHÔNG viết lại bằng lời diễn giải của LLM.

### CONTROLLED VOCABULARY (Từ Ontology CCES v{vocab.ontology_schema_version})
- `subjects[].standard`: một trong [{subjects_csv}] hoặc `null` nếu chưa đủ căn cứ chuẩn hóa.
- `actions[].standard`: một trong [{actions_csv}] hoặc `null` nếu chưa đủ căn cứ chuẩn hóa.
  + `ReportingAction`: gửi báo cáo, cung cấp thông tin định kỳ/đột xuất.
  + `FilingAction`: gửi thông báo, nộp hồ sơ, văn bản đề nghị, thỏa thuận.
  + `RegistrationAction`: đăng ký phát triển, cấp/điều chỉnh giấy chứng nhận đăng ký.
  + `DisclosureAction`: công bố, niêm yết công khai thông tin.
  + `RecordKeepingAction`: lưu giữ, lưu trữ hồ sơ, số liệu.
  + `PermitApplicationAction`: xin cấp phép, đề nghị cấp giấy phép hoạt động điện lực.
  + `InspectionAction`: kiểm tra, nghiệm thu, kiểm định, thử nghiệm kỹ thuật.
  + `TrainingAction`: đào tạo, tập huấn nghiệp vụ.
  + `FeePaymentAction`: nộp phí, lệ phí chính thức cho cơ quan nhà nước.
  + `InvestmentAction`: đầu tư, mua sắm, trang bị, lắp đặt thiết bị/hạ tầng kỹ thuật.
- `frequency_standard`: một trong [{freqs_csv}] hoặc `null` nếu không xác định.
- TUYỆT ĐỐI KHÔNG tự thêm class ngoài danh sách trên và KHÔNG gán bừa class gần nghĩa nhất khi thiếu căn cứ.
- TUYỆT ĐỐI KHÔNG xuất `cost_types`, `AdministrativeCost`, `InvestmentCost`, `FeeCost`, `LegalRiskCost`, `InformalCost` hay bất kỳ ước lượng chi phí nào (việc phân loại chi phí do SWRL Reasoner thực hiện).

### ĐỊNH DẠNG JSON ĐẦU RA BẮT BUỘC
{{
  "is_compliance_cost": true | false | null,
  "justification": "Giải thích ngắn gọn dựa trên văn bản nguồn",
  "needs_context": true | false,
  "cross_references": ["Điều ... (nếu có)"],
  "obligations": [
    {{
      "subjects": [{{"raw": "...", "standard": "Enterprise" | null}}],
      "actions": [{{"raw": "...", "standard": "FilingAction" | null}}],
      "frequency_raw": null,
      "frequency_standard": null,
      "documents": [],
      "submission_methods": [],
      "deadline": null,
      "legal_conditions": null,
      "official_fee_vnd": null,
      "evidence_text": "Đoạn trích nguyên văn từ văn bản nguồn",
      "is_compliance_cost": true | false | null,
      "actor_role": "REGULATED_ENTITY" | "GOVERNMENT_ENFORCEMENT" | "MIXED" | null
    }}
  ]
}}
Nếu điều khoản hoàn toàn không tạo nghĩa vụ nào (ví dụ: định nghĩa thuật ngữ, điều khoản bãi bỏ, phạm vi điều chỉnh chung), trả về `"is_compliance_cost": false` và `"obligations": []` kèm `justification` rõ ràng."""


def build_user_prompt(
    provision: LegalProvisionRecord | dict,
    *,
    extra_context: Optional[str] = None,
) -> str:
    """Build user prompt strictly from source legal fields (asserts zero label leakage)."""
    if isinstance(provision, LegalProvisionRecord):
        payload = provision.to_extraction_input()
    else:
        leaked = set(provision.keys()) & FORBIDDEN_ANNOTATION_FIELDS
        if leaked:
            raise ValueError(f"Label leakage detected in extraction input fields: {sorted(leaked)}")
        payload = provision

    parts = [
        f"Mã văn bản (document_id): {payload['document_id']}",
        f"Phiên bản pháp luật (version_id): {payload['version_id']}",
        f"Mã điều khoản (provision_id): {payload['provision_id']}",
        f"Ký hiệu điều khoản (provision_code): {payload.get('provision_code', '')}",
        f"Trạng thái điều khoản (provision_status): {payload.get('provision_status', '')}",
    ]
    if payload.get("legal_reference"):
        parts.append(f"Tham chiếu pháp lý: {payload['legal_reference']}")
    parts.append("\nNội dung điều khoản gốc:\n" + payload["provision_text"])
    if extra_context:
        parts.append("\nNgữ cảnh pháp lý bổ sung hợp lệ:\n" + extra_context)
    parts.append("\nHãy trích xuất dữ kiện nghĩa vụ và trả về đúng một JSON object hợp lệ.")
    return "\n".join(parts)
