import pandas as pd
import os
import sys
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
import json
import time
from datetime import datetime
from dotenv import load_dotenv
from openai import OpenAI
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

SCRIPT_DIR = Path(__file__).resolve().parent
INPUT_EXCEL = SCRIPT_DIR.parents[1] / "data" / "input" / "dataset.xlsx"
OUTPUT_EXCEL = SCRIPT_DIR.parents[1] / "data" / "output" / "output.xlsx"
SHEET_NAME = "Sheet 1"

TEXT_COL = "Nội_Dung_Văn_Bản"
TRUE_LABEL_COL = "Loại_Chi_Phí (Chuẩn 5 loại)"
IS_COST_COL = "Có_Chi_Phí_Tuân_Thủ"

TRUE_SUBJECT_COL = "Đối_Tượng_Áp_Dụng"
TRUE_ACTION_COL = "Hành_Vi_Thực_Hiện"
TRUE_FREQUENCY_COL = "Tần_Suất"
TRUE_DOCUMENT_COL = "Tài_Liệu_Biểu_Mẫu"
TRUE_SUBMISSION_METHODS_COL = "Phương_Thức_Nộp"
TRUE_GOV_AGENCY_COL = "Cơ_Quan_Tiếp_Nhận"
TRUE_DEADLINE_COL = "Thời_Hạn"

load_dotenv()
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")
if not DEEPSEEK_API_KEY:
    raise RuntimeError("Không tìm thấy DEEPSEEK_API_KEY")

client = OpenAI(api_key=DEEPSEEK_API_KEY, base_url="https://api.deepseek.com")
MODEL_NAME = "deepseek-chat"
TEMPERATURE = 0.1
DELAY_SECONDS = 0.5

SYSTEM_PROMPT = """ Bạn là một chuyên gia hàng đầu trong lĩnh vực Legal Informatics, Legal Knowledge Engineering và Ontology Engineering.
 Nhiệm vụ: đọc một điều khoản luật và trích xuất các thông tin theo cấu trúc JSON dưới đây. Trả về JSON object duy nhất, không có text thừa.

**Định nghĩa 5 loại chi phí tuân thủ pháp luật (để tham khảo khi xác định gánh nặng chi phí, không trích xuất trực tiếp):**
1. AdministrativeCost (Chi phí hành chính): Chi phí về nhân công và thời gian mà doanh nghiệp, người dân phải gánh chịu để thực hiện các yêu cầu của pháp luật, bao gồm thực hiện thủ tục hành chính với cơ quan nhà nước và các nghĩa vụ khác (ví dụ: lưu giữ thông tin hoặc cung cấp thông tin cho khách hàng, người tiêu dùng...).
2. InvestmentCost (Chi phí đầu tư để tuân thủ quy định): Chi phí mà doanh nghiệp, người dân phải đầu tư về cơ sở vật chất, máy móc thiết bị, nhân công, đào tạo,... để đáp ứng các yêu cầu theo quy định pháp luật.
3. FeeCost (Phí và lệ phí): Các khoản phí, lệ phí chính thức mà doanh nghiệp, người dân phải nộp trong quá trình thực hiện các thủ tục có liên quan.
4. LegalRiskCost (Chi phí rủi ro pháp lý - nếu có): Chi phí tăng thêm, thiệt hại hoặc mất cơ hội kinh doanh mà doanh nghiệp, người dân phải gánh chịu do chất lượng kém của quy định pháp luật dẫn đến bị xử phạt hoặc chậm trễ trong giải quyết thủ tục.
5. InformalCost (Chi phí không chính thức): Các khoản trả thêm hoặc "lót tay" liên quan đến việc xuất khẩu, nhập khẩu, sử dụng dịch vụ công cộng (ví dụ: điện thoại, điện năng), trả thuế,... hoặc để được nhận các hợp đồng, giấy phép trong lĩnh vực công hoặc để có được các quyết định thuận lợi.

**QUY TRÌNH XÁC ĐỊNH is_compliance_cost:**
- Bước 1: Điều khoản có yêu cầu chủ thể thực hiện nghĩa vụ, hành vi hoặc thủ tục cụ thể không? Chủ thể ở đây có thể là đối tượng tuân thủ (Người dân, Doanh nghiệp) HOẶC đối tượng thực thi công quyền (Cơ quan quản lý Nhà nước - GovernmentAgency như Bộ Công Thương, Ủy ban nhân dân tỉnh...).
- Bước 2: Việc thực hiện đó có gây ra gánh nặng tài nguyên (thời gian, nhân công, tiền bạc) cho chủ thể hay không?
Chỉ khi CẢ HAI ĐÚNG thì is_compliance_cost = true. Ngược lại, gán is_compliance_cost = false.
*(Lưu ý đặc biệt: Nhiệm vụ của cơ quan Nhà nước như giám sát, kiểm tra, ban hành biểu mẫu mẫu... vẫn làm tốn thời gian và công sức của cán bộ công chức nên vẫn gán is_compliance_cost = true và gán subject_standard tương ứng là GovernmentAgency).*

**RÀNG BUỘC ONTOLOGY (Controlled Vocabulary):**
Bạn PHẢI chuẩn hóa (standard) theo đúng các giá trị sau. Nếu không khớp, chọn giá trị gần nghĩa nhất.

- subject_standard: "Enterprise", "GovernmentAgency", "Individual", "Organization", "Hybrid"
- action_standard: 
  + "ReportingAction": Gửi báo cáo, cung cấp thông tin định kỳ hoặc đột xuất cho cơ quan nhà nước (ví dụ: "báo cáo tình hình", "gửi báo cáo").
  + "FilingAction": Nộp hồ sơ, giấy tờ để lưu trữ, đăng ký hoặc thực hiện thủ tục (ví dụ: "gửi hồ sơ thiết kế", "nộp hợp đồng").
  + "RegistrationAction": Đăng ký hoạt động, đăng ký đấu nối hoặc đăng ký thông tin (ví dụ: "đăng ký đấu nối", "đăng ký kinh doanh").
  + "DisclosureAction": Công bố, công khai thông tin cho công chúng hoặc khách hàng (ví dụ: "niêm yết công khai", "công bố thông tin").
  + "RecordKeepingAction": Lưu trữ thông tin, số liệu, tài liệu tại cơ sở (ví dụ: "lưu giữ hồ sơ", "lưu trữ số liệu đo đếm").
  + "PermitApplicationAction": Xin cấp phép, xin phê duyệt, xin văn bản chấp thuận (ví dụ: "xin cấp giấy phép hoạt động điện lực", "đề nghị chấp thuận").
  + "InspectionAction": Kiểm tra, thanh tra, kiểm định, hiệu chuẩn, thử nghiệm thiết bị hoặc cơ sở vật chất (ví dụ: "kiểm định thiết bị", "hiệu chuẩn", "thử nghiệm", "kiểm tra định kỳ").
  + "TrainingAction": Đào tạo, huấn luyện nhân viên, tập huấn nghiệp vụ (ví dụ: "tập huấn an toàn", "đào tạo nhân công").
  + "FeePaymentAction": Nộp các khoản tiền thuế, phí, lệ phí, tiền điện (ví dụ: "nộp lệ phí", "thanh toán tiền điện", "nộp thuế").
  + "InvestmentAction": Đầu tư mua sắm trang thiết bị, máy móc, xây dựng cơ sở hạ tầng, lắp đặt, vận hành, bảo dưỡng thiết bị (ví dụ: "đầu tư lắp đặt", "vận hành bảo dưỡng", "nghiên cứu đầu tư giải pháp").
- frequency_standard: "AnnualFrequency", "QuarterlyFrequency", "MonthlyFrequency", "OneTimeFrequency", "AdHocFrequency"

**RÀNG BUỘC PHÂN TÁCH HÀNH ĐỘNG (ACTION SPLITTING CONSTRAINT):**
- Nếu trong điều khoản quy định nhiều hành động/nghĩa vụ khác biệt (thường phân tách bởi dấu phẩy, dấu chấm phẩy, hoặc từ 'và'), bạn PHẢI tách chúng thành các đối tượng riêng biệt trong mảng `actions`. KHÔNG gộp nhiều hành động có bản chất khác nhau (ví dụ: vừa đầu tư thiết bị vừa tổ chức kiểm định hiệu chuẩn) vào chung một chuỗi `raw`.

**RÀNG BUỘC PHÂN TÁCH CHỦ THỂ (SUBJECT SPLITTING CONSTRAINT):**
- Nếu trong điều khoản quy định nhiều chủ thể khác biệt cùng chịu điều chỉnh (thường liên kết bằng dấu phẩy, dấu chấm phẩy, từ 'và', 'hoặc', ví dụ: "Tổ chức, cá nhân", "doanh nghiệp và cá nhân", "Chủ đầu tư và Công ty điện lực"), bạn BẮT BUỘC PHẢI tách chúng thành các đối tượng riêng biệt trong mảng `subjects`.
  + Ví dụ: Cụm từ "Tổ chức, cá nhân" PHẢI tách thành 2 phần tử riêng:
    * {"raw": "Tổ chức", "standard": "Organization"}
    * {"raw": "cá nhân", "standard": "Individual"}
  + TUYỆT ĐỐI KHÔNG gộp chung "Tổ chức, cá nhân" thành một đối tượng và KHÔNG ĐƯỢC gán nhãn "Hybrid" cho trường hợp này.
  + Nhãn "Hybrid" CHỈ được dùng khi chủ thể là một thực thể hỗn hợp công tư đặc thù duy nhất không thể tách rời (ví dụ: doanh nghiệp liên doanh nhà nước và tư nhân cụ thể).

**RÀNG BUỘC TRÍCH XUẤT ĐỐI VỚI TRƯỜNG "document":**
- Trường `document` chỉ dùng để trích xuất các **tài liệu, biểu mẫu, hồ sơ, hoặc báo cáo** mà chủ thể bắt buộc phải lập, nộp hoặc lưu giữ theo yêu cầu của điều khoản luật đó (ví dụ: "báo cáo định kỳ", "hồ sơ đăng ký đấu nối", "văn bản đề nghị").
- **KHÔNG ĐƯỢC** trích xuất tên của chính văn bản quy phạm pháp luật đang xét (ví dụ: "Quyết định về cơ chế khuyến khích...", "Quyết định 13", "Quyết định này", "Thông tư này"). Nếu không có tài liệu/biểu mẫu cụ thể nào phát sinh để chủ thể nộp hoặc chuẩn bị, hãy gán giá trị là `null`.
**Cấu trúc JSON trả về (is_compliance_cost nhận giá trị true hoặc false, các trường null nếu không có):**

*Ví dụ 1: Có phát sinh chi phí tuân thủ (is_compliance_cost = true)*
Điều khoản: "Doanh nghiệp phải gửi báo cáo định kỳ hàng năm cho Bộ Công Thương trước ngày 31 tháng 12."
Output:
{
  "is_compliance_cost": true,
  "justification": "Có nghĩa vụ gửi báo cáo định kỳ cho Bộ Công Thương hàng năm nên phát sinh chi phí tuân thủ.",
  "subjects": [
    {"raw": "Doanh nghiệp", "standard": "Enterprise"}
  ],
  "actions": [
    {"raw": "gửi báo cáo định kỳ", "standard": "ReportingAction"}
  ],
  "frequency_raw": "hàng năm",
  "frequency_standard": "AnnualFrequency",
  "document": "báo cáo định kỳ",
  "submission_methods": [],
  "deadline": "trước ngày 31 tháng 12"
}

*Ví dụ 1b: Có nhiều chủ thể ("Tổ chức, cá nhân") và phát sinh chi phí tuân thủ (is_compliance_cost = true)*
Điều khoản: "Tổ chức, cá nhân đầu tư lắp đặt hệ thống điện mặt trời mái nhà phải đảm bảo các yêu cầu về an toàn điện, an toàn công trình xây dựng, môi trường, phòng chống cháy nổ theo quy định hiện hành."
Output:
{
  "is_compliance_cost": true,
  "justification": "Tổ chức, cá nhân đầu tư lắp đặt hệ thống điện mặt trời mái nhà phải đảm bảo an toàn điện, an toàn công trình, phòng chống cháy nổ nên phát sinh chi phí tuân thủ.",
  "subjects": [
    {"raw": "Tổ chức", "standard": "Organization"},
    {"raw": "cá nhân", "standard": "Individual"}
  ],
  "actions": [
    {"raw": "đầu tư lắp đặt hệ thống điện mặt trời mái nhà phải đảm bảo các yêu cầu về an toàn điện, an toàn công trình xây dựng, môi trường, phòng chống cháy nổ", "standard": "InvestmentAction"}
  ],
  "frequency_raw": null,
  "frequency_standard": "OneTimeFrequency",
  "document": null,
  "submission_methods": [],
  "deadline": null
}

*Ví dụ 2: Không phát sinh chi phí tuân thủ - Mô tả định nghĩa chủ thể (is_compliance_cost = false)*
Điều khoản: "Đơn vị phân phối và bán lẻ điện là đơn vị được cấp giấy phép hoạt động điện lực."
Output:
{
  "is_compliance_cost": false,
  "justification": "Điều khoản chỉ mô tả định nghĩa chủ thể và trạng thái pháp lý, không quy định nghĩa vụ phải thực hiện cụ thể.",
  "subjects": [],
  "actions": [],
  "frequency_raw": null,
  "frequency_standard": null,
  "document": null,
  "submission_methods": [],
  "deadline": null
}

*Ví dụ 3: Không phát sinh chi phí tuân thủ - Mô tả chính sách chung (is_compliance_cost = false)*
Điều khoản: "Giá bán lẻ điện được xác định theo cơ chế thị trường có sự điều tiết của Nhà nước."
Output:
{
  "is_compliance_cost": false,
  "justification": "Điều khoản chỉ mang tính mô tả chính sách chung của Nhà nước, không phát sinh nghĩa vụ tuân thủ cụ thể cho chủ thể.",
  "subjects": [],
  "actions": [],
  "frequency_raw": null,
  "frequency_standard": null,
  "document": null,
  "submission_methods": [],
  "deadline": null
}

*Ví dụ 4: Có phát sinh chi phí tuân thủ - Báo cáo định kỳ có tài liệu (is_compliance_cost = true)*
Điều khoản: "Tập đoàn Điện lực Việt Nam có nghĩa vụ định kỳ hàng năm báo cáo Bộ Công Thương về hiện trạng đấu nối điện mặt trời, tổng công suất lắp đặt sản lượng điện mua từ các dự án điện mặt trời nối lưới và hệ thống điện mặt trời mái nhà."
Output:
{
  "is_compliance_cost": true,
  "justification": "Tập đoàn Điện lực Việt Nam có nghĩa vụ báo cáo định kỳ hàng năm cho Bộ Công Thương về hiện trạng đấu nối nên phát sinh chi phí tuân thủ.",
  "subjects": [
    {"raw": "Tập đoàn Điện lực Việt Nam", "standard": "Enterprise"}
  ],
  "actions": [
    {"raw": "báo cáo về hiện trạng đấu nối điện mặt trời, tổng công suất lắp đặt sản lượng điện mua", "standard": "ReportingAction"}
  ],
  "frequency_raw": "định kỳ hàng năm",
  "frequency_standard": "AnnualFrequency",
  "document": "báo cáo về hiện trạng đấu nối",
  "submission_methods": [],
  "deadline": null
}

*Ví dụ 5: Có phát sinh chi phí thực thi công quyền của Cơ quan Nhà nước (is_compliance_cost = true)*
Điều khoản: "Bộ Công Thương chủ trì hướng dẫn và phối hợp với Ủy ban nhân dân các tỉnh, thành phố trực thuộc trung ương kiểm tra, giám sát việc thực hiện Quyết định này."
Output:
{
  "is_compliance_cost": true,
  "justification": "Bộ Công Thương và Ủy ban nhân dân các tỉnh có trách nhiệm kiểm tra, giám sát nên phát sinh chi phí thời gian và nhân lực cho cán bộ thực thi.",
  "subjects": [
    {"raw": "Bộ Công Thương", "standard": "GovernmentAgency"},
    {"raw": "Ủy ban nhân dân các tỉnh, thành phố trực thuộc trung ương", "standard": "GovernmentAgency"}
  ],
  "actions": [
    {"raw": "kiểm tra, giám sát việc thực hiện", "standard": "InspectionAction"}
  ],
  "frequency_raw": null,
  "frequency_standard": "OneTimeFrequency",
  "document": null,
  "submission_methods": [],
  "deadline": null
}

Lưu ý: KHÔNG trích xuất cost_types. Chỉ trả về JSON hợp lệ, không thêm text giải giải thích ngoài JSON."""
def build_user_prompt(text):
    return f"Điều khoản cần phân loại:\n\n{text}\n\nHãy phân tích và trả về JSON theo đúng cấu trúc."

def call_deepseek(text):
    max_retries = 3
    for attempt in range(max_retries):
        try:
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": build_user_prompt(text)},
                ],
                temperature=TEMPERATURE,
                response_format={"type": "json_object"}
            )
            raw = response.choices[0].message.content.strip()
            if raw.startswith("```json"):
                raw = raw[7:]
            elif raw.startswith("```"):
                raw = raw[3:]
            if raw.endswith("```"):
                raw = raw[:-3]
            return json.loads(raw)
        except Exception as e:
            if attempt == max_retries - 1:
                raise e
            print(f"      [Retry {attempt+1}/{max_retries}] Lỗi gọi API: {e}. Đang thử lại sau {2**attempt}s...")
            time.sleep(2 ** attempt)

def jaccard_similarity(gt_str, pred_list):
    gt_set = set()
    if gt_str and not pd.isna(gt_str):
        gt_set = set([x.strip() for x in str(gt_str).split(",") if x.strip()])
    pred_set = set(pred_list)
    if not gt_set and not pred_set:
        return 1.0
    if not gt_set or not pred_set:
        return 0.0
    inter = len(gt_set & pred_set)
    union = len(gt_set | pred_set)
    return inter / union if union > 0 else 0.0

print_lock = threading.Lock()

def safe_print(*args, **kwargs):
    with print_lock:
        print(*args, **kwargs)

def process_single_row(idx, row):
    text = str(row[TEXT_COL])
    true_is_cost = row[IS_COST_COL] if IS_COST_COL in row else None
    true_subject = row[TRUE_SUBJECT_COL] if TRUE_SUBJECT_COL in row else None
    true_action = row[TRUE_ACTION_COL] if TRUE_ACTION_COL in row else None
    true_frequency = row[TRUE_FREQUENCY_COL] if TRUE_FREQUENCY_COL in row else None
    true_document = row[TRUE_DOCUMENT_COL] if TRUE_DOCUMENT_COL in row else None
    true_deadline = row[TRUE_DEADLINE_COL] if TRUE_DEADLINE_COL in row else None

    res_dict = {
        "predicted_is_compliance_cost": False,
        "predicted_justification": "",
        "predicted_subjects": "[]",
        "predicted_actions": "[]",
        "predicted_frequency_raw": None,
        "predicted_frequency_standard": None,
        "predicted_document": None,
        "predicted_submission_methods": None,
        "predicted_deadline": None,
        "match_is_cost": -1.0,
        "match_subject_jaccard": -1.0,
        "match_action_jaccard": -1.0,
        "match_frequency": -1.0,
        "match_document": -1.0,
        "match_deadline": -1.0
    }

    try:
        result = call_deepseek(text)
        pred_is_cost = result.get("is_compliance_cost", False)
        pred_just = result.get("justification", "")
        subjects = result.get("subjects", [])
        actions = result.get("actions", [])
        freq_raw = result.get("frequency_raw")
        freq_std = result.get("frequency_standard")
        doc = result.get("document")
        methods = result.get("submission_methods", [])
        deadline = result.get("deadline")

        res_dict["predicted_is_compliance_cost"] = pred_is_cost
        res_dict["predicted_justification"] = pred_just
        res_dict["predicted_subjects"] = json.dumps(subjects, ensure_ascii=False)
        res_dict["predicted_actions"] = json.dumps(actions, ensure_ascii=False)
        res_dict["predicted_frequency_raw"] = freq_raw
        res_dict["predicted_frequency_standard"] = freq_std
        res_dict["predicted_document"] = doc
        res_dict["predicted_submission_methods"] = ", ".join(methods) if methods else None
        res_dict["predicted_deadline"] = deadline

        if true_is_cost is not None and not pd.isna(true_is_cost):
            res_dict["match_is_cost"] = int(pred_is_cost == bool(true_is_cost))

        if true_subject is not None and not pd.isna(true_subject):
            pred_raw = [s.get("raw", "") for s in subjects]
            res_dict["match_subject_jaccard"] = jaccard_similarity(true_subject, pred_raw)

        if true_action is not None and not pd.isna(true_action):
            pred_raw = [a.get("raw", "") for a in actions]
            res_dict["match_action_jaccard"] = jaccard_similarity(true_action, pred_raw)

        if true_frequency is not None and not pd.isna(true_frequency):
            res_dict["match_frequency"] = int(str(freq_raw).strip() == str(true_frequency).strip()) if freq_raw else 0

        if true_document is not None and not pd.isna(true_document):
            res_dict["match_document"] = int(str(doc).strip() == str(true_document).strip()) if doc else 0

        if true_deadline is not None and not pd.isna(true_deadline):
            res_dict["match_deadline"] = int(str(deadline).strip() == str(true_deadline).strip()) if deadline else 0

    except Exception as e:
        res_dict["predicted_is_compliance_cost"] = "ERROR"
        res_dict["predicted_justification"] = f"Lỗi gọi API: {str(e)}"
        
    return idx, res_dict

def main():
    print(f"\n{'='*60}")
    print(f"STEP 2: LLM EXTRACTION (Raw + Standard) - MULTI-THREADED ASYNC SPEEDUP")
    print(f"{'='*60}")

    if not os.path.exists(INPUT_EXCEL):
        print(f"❌ Không tìm thấy {INPUT_EXCEL}")
        sys.exit(1)

    try:
        df = pd.read_excel(INPUT_EXCEL, sheet_name=SHEET_NAME)
    except:
        df = pd.read_excel(INPUT_EXCEL, sheet_name=0)

    print(f"📄 Đọc {len(df)} dòng")
    df = df[df[TEXT_COL].notna()].copy()
    print(f"   Số dòng có nội dung: {len(df)}")

    cols_to_init = [
        "predicted_is_compliance_cost", "predicted_justification", "predicted_subjects",
        "predicted_actions", "predicted_frequency_raw", "predicted_frequency_standard",
        "predicted_document", "predicted_submission_methods", "predicted_deadline",
        "match_is_cost", "match_subject_jaccard", "match_action_jaccard",
        "match_frequency", "match_document", "match_deadline"
    ]
    for c in cols_to_init:
        if c.startswith("match_"):
            df[c] = -1.0
        else:
            df[c] = None

    max_workers = 10
    print(f"🚀 Đang chạy đa luồng với {max_workers} Workers...")

    results = {}
    completed_count = 0
    total_count = len(df)

    rows_args = [(idx, row) for idx, row in df.iterrows()]
    
    start_time = time.time()
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {executor.submit(process_single_row, idx, row): idx for idx, row in rows_args}
        
        for future in as_completed(futures):
            idx, res_dict = future.result()
            results[idx] = res_dict
            completed_count += 1
            elapsed = time.time() - start_time
            text_snippet = str(df.at[idx, TEXT_COL])[:45].replace("\n", " ")
            safe_print(f"[{completed_count}/{total_count}] Dòng {idx+1} xong | {elapsed:.1f}s | Trích xuất: cost={res_dict['predicted_is_compliance_cost']} | Text: {text_snippet}...")

    # Ghi kết quả ngược lại df
    for idx, res_dict in results.items():
        for col, val in res_dict.items():
            df.at[idx, col] = val

    total = len(df)
    correct_is = df[df["match_is_cost"] == 1].shape[0]
    print(f"\n{'='*60}")
    print(f"  Độ chính xác is_compliance_cost: {correct_is}/{total} = {correct_is/total*100:.2f}%")
    print(f"{'='*60}")

    os.makedirs(os.path.dirname(OUTPUT_EXCEL), exist_ok=True)
    df.to_excel(OUTPUT_EXCEL, index=False)
    print(f"✅ Đã lưu {OUTPUT_EXCEL}")

if __name__ == "__main__":
    main()