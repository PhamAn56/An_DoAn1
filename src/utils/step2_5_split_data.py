import pandas as pd
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
INPUT_EXCEL = PROJECT_ROOT / "data" / "output" / "output.xlsx"
OUTPUT_EVAL = PROJECT_ROOT / "data" / "output" / "evaluation_data.json"
OUTPUT_ONTO = PROJECT_ROOT / "data" / "output" / "ontology_data.json"

def safe(val):
    if pd.isna(val): return None
    s = str(val).strip()
    return s if s and s.lower() not in ["nan", "none"] else None

def parse_json_col(val):
    if pd.isna(val) or not val: return []
    try:
        return json.loads(str(val))
    except:
        return []

def main():
    if not INPUT_EXCEL.exists():
        print(f"❌ Không tìm thấy {INPUT_EXCEL}")
        return

    df = pd.read_excel(INPUT_EXCEL, sheet_name=0)
    eval_records = []
    onto_records = []

    for _, row in df.iterrows():
        prov_id = safe(row.get("Mã_Điều_Khoản"))
        if not prov_id:
            continue

        doc_id = safe(row.get("Mã_Văn_Bản")) or "QD_13_2020_TTg"
        is_cost = row.get("predicted_is_compliance_cost", False)
        subjects = parse_json_col(row.get("predicted_subjects"))
        actions = parse_json_col(row.get("predicted_actions"))
        freq_raw = safe(row.get("predicted_frequency_raw"))
        freq_std = safe(row.get("predicted_frequency_standard"))
        document = safe(row.get("predicted_document"))
        submission_methods = [m.strip() for m in str(row.get("predicted_submission_methods","")).split(",") if m.strip() and m.strip() != "nan"]
        deadline = safe(row.get("predicted_deadline"))
        justification = safe(row.get("predicted_justification"))
        text = safe(row.get("Nội_Dung_Văn_Bản"))

        eval_records.append({
            "document_id": doc_id,
            "provision_id": prov_id,
            "text": text,
            "is_compliance_cost": is_cost,
            "subjects_raw": [s.get("raw", "") for s in subjects],
            "actions_raw": [a.get("raw", "") for a in actions],
            "frequency_raw": freq_raw,
            "document": document,
            "submission_methods_raw": submission_methods,
            "deadline": deadline,
            "justification_raw": justification
        })

        onto_records.append({
            "document_id": doc_id,
            "provision_id": prov_id,
            "is_compliance_cost": is_cost,
            "subjects": subjects,
            "actions": actions,
            "frequency_standard": freq_std,
            "document": document,
            "submission_methods_standard": submission_methods
        })

    OUTPUT_EVAL.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_EVAL, "w", encoding="utf-8") as f:
        json.dump(eval_records, f, ensure_ascii=False, indent=2)
    with open(OUTPUT_ONTO, "w", encoding="utf-8") as f:
        json.dump(onto_records, f, ensure_ascii=False, indent=2)

    print(f"✅ evaluation_data.json: {len(eval_records)} bản ghi")
    print(f"✅ ontology_data.json:   {len(onto_records)} bản ghi")

if __name__ == "__main__":
    main()