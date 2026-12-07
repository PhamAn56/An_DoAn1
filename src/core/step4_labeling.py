import sys, io
from owlready2 import *
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
INPUT_OWL = PROJECT_ROOT / "data" / "output" / "step3_raw_kg.owl"
OUTPUT_OWL = PROJECT_ROOT / "data" / "output" / "step4_labeled_kg.owl"

def calculate_accuracy(onto):
    import pandas as pd
    
    excel_path = PROJECT_ROOT / "data" / "input" / "dataset.xlsx"
    if not excel_path.exists():
        print(f"⚠️ Không thể tính độ chính xác: Không tìm thấy {excel_path}")
        return
        
    try:
        df = pd.read_excel(excel_path)
    except Exception as e:
        print(f"⚠️ Lỗi đọc Excel khi tính độ chính xác: {e}")
        return
        
    code_col = "Mã_Điều_Khoản"
    true_label_col = "Loại_Chi_Phí (Chuẩn 5 loại)"
    is_cost_col = "Có_Chi_Phí_Tuân_Thủ"
    text_col = "Nội_Dung_Văn_Bản"
    
    if code_col not in df.columns or true_label_col not in df.columns:
        print(f"⚠️ Cấu trúc dataset.xlsx không chứa cột '{code_col}' hoặc '{true_label_col}'")
        return
        
    print("\n" + "="*80)
    print("🎯 ĐÁNH GIÁ ĐỘ CHÍNH XÁC PHÂN LOẠI CHI PHÍ CỦA VIECCE REASONER (SWRL RULES)")
    print("="*80)
    
    label_map = {
        "administrative": "AdministrativeCost",
        "administrativecost": "AdministrativeCost",
        "hành chính": "AdministrativeCost",
        "chi phí hành chính": "AdministrativeCost",
        
        "investment": "InvestmentCost",
        "investmentcost": "InvestmentCost",
        "đầu tư": "InvestmentCost",
        "chi phí đầu tư": "InvestmentCost",
        
        "fee": "FeeCost",
        "feecost": "FeeCost",
        "lệ phí": "FeeCost",
        "phí": "FeeCost",
        "phí và lệ phí": "FeeCost",
        
        "legalrisk": "LegalRiskCost",
        "legalriskcost": "LegalRiskCost",
        "rủi ro pháp lý": "LegalRiskCost",
        
        "informal": "InformalCost",
        "informalcost": "InformalCost",
        "không chính thức": "InformalCost",
        "chi phí không chính thức": "InformalCost"
    }
    
    def parse_labels(val):
        if pd.isna(val) or not str(val).strip():
            return set()
        parts = [p.strip().lower() for p in str(val).split(",") if p.strip()]
        resolved = set()
        for p in parts:
            found = False
            for k, v in label_map.items():
                if k in p:
                    resolved.add(v)
                    found = True
                    break
            if not found:
                resolved.add(p.title().replace(" ", ""))
        return resolved

    classes = ["AdministrativeCost", "InvestmentCost", "FeeCost", "LegalRiskCost", "InformalCost"]
    
    gt_map = {}
    provisions = []
    
    for _, row in df.iterrows():
        prov_id = str(row[code_col]).strip()
        if not prov_id or prov_id.lower() in ["nan", "none"]:
            continue
            
        doc_id = str(row.get("Mã_Văn_Bản", "QD_13_2020_TTg")).strip()
        
        is_cost_gt = False
        if is_cost_col in df.columns:
            val = row[is_cost_col]
            if isinstance(val, str):
                is_cost_gt = val.strip().lower() in ["true", "1", "yes", "có"]
            else:
                is_cost_gt = bool(val)
        else:
            is_cost_gt = not pd.isna(row[true_label_col]) and str(row[true_label_col]).strip() != ""
            
        if not is_cost_gt:
            continue
            
        gt_set = parse_labels(row[true_label_col])
        key = f"{doc_id}_{prov_id}"
        gt_map[key] = gt_set
        provisions.append({
            "doc_id": doc_id,
            "prov_id": prov_id,
            "text": str(row[text_col]),
            "key": key
        })
        
    total_eval = len(gt_map)
    if total_eval == 0:
        print("⚠️ Không tìm thấy điều khoản nào có chi phí để đánh giá.")
        return

    def get_procedure_by_doc_prov(onto, doc_id, prov_id):
        import re
        def clean_text(text):
            if not text: return ""
            return re.sub(r'[^a-zA-Z0-9]', '', str(text).lower())
            
        def clean_doc(doc):
            d_clean = clean_text(doc)
            for prefix in ["tt", "qd", "qd"]:
                if d_clean.startswith(prefix):
                    d_clean = d_clean[len(prefix):]
            return d_clean

        target_d = clean_doc(doc_id)
        target_p = clean_text(prov_id)
        
        safe_doc = str(doc_id).strip().replace(" ", "_").replace("/", "_").replace("-", "_").replace(".", "_").replace('"', "").replace("'", "").replace(",", "_")
        safe_prov = str(prov_id).strip().replace(" ", "_").replace("/", "_").replace("-", "_").replace(".", "_").replace('"', "").replace("'", "").replace(",", "_")
        
        # Direct search
        proc = onto.search_one(iri=f"*Obl_{safe_doc}_{safe_prov}")
        if proc:
            return proc
            
        # Strip prefixes from safe_doc
        clean_safe_doc = safe_doc
        for prefix in ["TT_", "QD_", "QĐ_"]:
            if clean_safe_doc.startswith(prefix):
                clean_safe_doc = clean_safe_doc[len(prefix):]
        proc = onto.search_one(iri=f"*Obl_{clean_safe_doc}_{safe_prov}")
        if proc:
            return proc

        # Prepend prefixes to safe_doc
        for prefix in ["TT_", "QD_", "QĐ_"]:
            proc = onto.search_one(iri=f"*Obl_{prefix}{safe_doc}_{safe_prov}")
            if proc:
                return proc
                
        # Scan all
        for p in onto.Procedure.instances():
            name = p.name
            if name.startswith("Obl_"):
                parts = name[4:].split("_")
                if len(parts) >= 5:
                    doc_parts = parts[:-4]
                    prov_parts = parts[-4:]
                    
                    norm_d = clean_doc("_".join(doc_parts))
                    norm_p = clean_text("_".join(prov_parts))
                    
                    if norm_d == target_d and norm_p == target_p:
                        return p
        return None

    # Thu thập kết quả từ VieCCE (Ontology / SWRL Rules)
    viecce_map = {}
    for prov in provisions:
        proc = get_procedure_by_doc_prov(onto, prov["doc_id"], prov["prov_id"])
        inf_set = set()
        if proc:
            inf_set = set(type(c).__name__ for c in proc.hasCostComponent)
        viecce_map[prov["key"]] = inf_set

    # Đánh giá chỉ số
    jaccard_scores = []
    exact_matches = 0
    class_stats = {c: {"tp": 0, "fp": 0, "fn": 0} for c in classes}
    
    for key, gt_set in gt_map.items():
        pred_set = viecce_map.get(key, set())
        
        if not gt_set and not pred_set:
            j = 1.0
            e = 1
        elif not gt_set or not pred_set:
            j = 0.0
            e = 0
        else:
            j = len(gt_set & pred_set) / len(gt_set | pred_set)
            e = 1 if gt_set == pred_set else 0
        jaccard_scores.append(j)
        exact_matches += e
        
        for c in classes:
            in_gt = c in gt_set
            in_pred = c in pred_set
            if in_gt and in_pred:
                class_stats[c]["tp"] += 1
            elif not in_gt and in_pred:
                class_stats[c]["fp"] += 1
            elif in_gt and not in_pred:
                class_stats[c]["fn"] += 1
                
    macro_p_sum = 0.0
    macro_r_sum = 0.0
    macro_f1_sum = 0.0
    active_classes = ["AdministrativeCost", "InvestmentCost", "FeeCost"]
    active_p_sum = 0.0
    active_r_sum = 0.0
    active_f1_sum = 0.0
    
    for c in classes:
        tp = class_stats[c]["tp"]
        fp = class_stats[c]["fp"]
        fn = class_stats[c]["fn"]
        
        p = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        r = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * p * r / (p + r) if (p + r) > 0 else 0.0
        
        macro_p_sum += p
        macro_r_sum += r
        macro_f1_sum += f1
        
        if c in active_classes:
            active_p_sum += p
            active_r_sum += r
            active_f1_sum += f1
            
    exact_match_pct = (exact_matches / total_eval) * 100
    jaccard_pct = (sum(jaccard_scores) / total_eval) * 100
    macro_f1_5_pct = (macro_f1_sum / len(classes)) * 100
    macro_f1_3_pct = (active_f1_sum / len(active_classes)) * 100

    print("\n📈 HIỆU NĂNG PHÂN LOẠI LOẠI CHI PHÍ CỦA VIECCE (SWRL + KG):")
    print(f"  - Exact Match: {exact_match_pct:.2f}%")
    print(f"  - Avg Jaccard: {jaccard_pct:.2f}%")
    print(f"  - Macro F1 (5 classes): {macro_f1_5_pct:.2f}%")
    print(f"  - Macro F1 (3 active classes): {macro_f1_3_pct:.2f}%")
    
    print("\n📊 CHI TIẾT PHÂN LOẠI CỦA VIECCE (SWRL + KG):")
    print(f"| {'Lớp Chi Phí (Class)':<22} | {'TP':<4} | {'FP':<4} | {'FN':<4} | {'Precision':<10} | {'Recall':<10} | {'F1-Score':<10} |")
    print(f"|{'-'*24}|{'-'*6}|{'-'*6}|{'-'*6}|{'-'*12}|{'-'*12}|{'-'*12}|")
    for c in classes:
        stats = class_stats[c]
        p = stats["tp"] / (stats["tp"] + stats["fp"]) if (stats["tp"] + stats["fp"]) > 0 else 0.0
        r = stats["tp"] / (stats["tp"] + stats["fn"]) if (stats["tp"] + stats["fn"]) > 0 else 0.0
        f1 = 2 * p * r / (p + r) if (p + r) > 0 else 0.0
        print(f"| {c:<22} | {stats['tp']:<4} | {stats['fp']:<4} | {stats['fn']:<4} | {p:<10.2%} | {r:<10.2%} | {f1:<10.2%} |")
    print(f"|{'-'*24}|{'-'*6}|{'-'*6}|{'-'*6}|{'-'*12}|{'-'*12}|{'-'*12}|")
    print("="*80)

def run_labeling():
    # Load ontology from Step 3
    onto = get_ontology(str(INPUT_OWL)).load()
    
    with onto:
        # ---- Tạo các class nghĩa vụ nếu chưa có ----
        class ComplianceActivityType(Thing): pass
        class ReportingObligation(ComplianceActivityType): pass
        class FilingObligation(ComplianceActivityType): pass
        class RegistrationObligation(ComplianceActivityType): pass
        class InspectionObligation(ComplianceActivityType): pass
        class PermitObligation(ComplianceActivityType): pass
        
        # Các class đặc trưng cho thành phần chi phí để Reasoner gán nhãn
        class AdministrativeObligation(ComplianceActivityType): pass
        class FeeObligation(ComplianceActivityType): pass
        class InvestmentObligation(ComplianceActivityType): pass
        class LegalRiskObligation(ComplianceActivityType): pass
        class InformalObligation(ComplianceActivityType): pass
        
        class InvestmentAction(Thing): pass
        
        # ---- Tạo các CostComponent singleton (individual cố định) ----
        AdminCostComp = onto.AdministrativeCost("AdminCostComp")
        FeeCostComp = onto.FeeCost("FeeCostComp")
        InvestCostComp = onto.InvestmentCost("InvestCostComp")
        RiskCostComp = onto.LegalRiskCost("RiskCostComp")
        InformalCostComp = onto.InformalCost("InformalCostComp")
        
        # ========================================================
        # NHÓM 1: Action → Obligation Type (Phân loại nghĩa vụ)
        # ========================================================
        r1 = Imp()
        r1.set_as_rule("Procedure(?p), hasAction(?p, ?a), ReportingAction(?a) -> ReportingObligation(?p)")
        r2 = Imp()
        r2.set_as_rule("Procedure(?p), hasAction(?p, ?a), FilingAction(?a) -> FilingObligation(?p)")
        r3 = Imp()
        r3.set_as_rule("Procedure(?p), hasAction(?p, ?a), RegistrationAction(?a) -> RegistrationObligation(?p)")
        r4 = Imp()
        r4.set_as_rule("Procedure(?p), hasAction(?p, ?a), InspectionAction(?a) -> InspectionObligation(?p)")
        r5 = Imp()
        r5.set_as_rule("Procedure(?p), hasAction(?p, ?a), PermitApplicationAction(?a) -> PermitObligation(?p)")
        
        # ========================================================
        # NHÓM 2: Action → Cost Component (Phân loại thành phần chi phí)
        # ========================================================
        # Các hành động hành chính → AdministrativeObligation
        r6 = Imp()
        r6.set_as_rule("Procedure(?p), hasAction(?p, ?a), ReportingAction(?a) -> AdministrativeObligation(?p)")
        r7 = Imp()
        r7.set_as_rule("Procedure(?p), hasAction(?p, ?a), FilingAction(?a) -> AdministrativeObligation(?p)")
        r8 = Imp()
        r8.set_as_rule("Procedure(?p), hasAction(?p, ?a), RegistrationAction(?a) -> AdministrativeObligation(?p)")
        r9 = Imp()
        r9.set_as_rule("Procedure(?p), hasAction(?p, ?a), DisclosureAction(?a) -> AdministrativeObligation(?p)")
        r10 = Imp()
        r10.set_as_rule("Procedure(?p), hasAction(?p, ?a), RecordKeepingAction(?a) -> AdministrativeObligation(?p)")
        r11 = Imp()
        r11.set_as_rule("Procedure(?p), hasAction(?p, ?a), PermitApplicationAction(?a) -> AdministrativeObligation(?p)")
        r13 = Imp()
        r13.set_as_rule("Procedure(?p), hasAction(?p, ?a), InspectionAction(?a) -> AdministrativeObligation(?p)")
        r15 = Imp()
        r15.set_as_rule("Procedure(?p), hasAction(?p, ?a), TrainingAction(?a) -> AdministrativeObligation(?p)")
        
        # Các hành động liên quan phí/lệ phí → FeeObligation
        # r12 = Imp()
        # r12.set_as_rule("Procedure(?p), hasAction(?p, ?a), PermitApplicationAction(?a) -> FeeObligation(?p)")
        r16 = Imp()
        r16.set_as_rule("Procedure(?p), hasAction(?p, ?a), FeePaymentAction(?a) -> FeeObligation(?p)")
        
        # Các hành động cần đầu tư → InvestmentObligation
        r17 = Imp()
        r17.set_as_rule("Procedure(?p), hasAction(?p, ?a), InvestmentAction(?a) -> InvestmentObligation(?p)")
        
        # Các luật bổ sung của cô giáo (Dựa trên tài liệu)
        r_teacher_doc = Imp()
        r_teacher_doc.set_as_rule("Procedure(?p), usesDocument(?p, ?d), Document(?d) -> AdministrativeObligation(?p)")
    
    # Chạy HermiT Reasoner
    print(" Đang chạy reasoner (HermiT)...")
    old_stderr = sys.stderr
    sys.stderr = io.StringIO()
    try:
        sync_reasoner()
    finally:
        sys.stderr = old_stderr
        
    # Đồng bộ các gán nhãn CostComponent từ các Obligation Class đã được suy luận vào hasCostComponent
    print(" Đang đồng bộ các gán nhãn chi phí từ Reasoner vào thuộc tính ABox...")
    with onto:
        for proc in onto.Procedure.instances():
            # Đồng bộ luật bổ sung của cô giáo về lệ phí: feeAmount > 0 -> FeeObligation
            if hasattr(proc, "feeAmount") and proc.feeAmount:
                try:
                    # Lấy giá trị phí đầu tiên từ danh sách
                    fee_val = proc.feeAmount[0] if isinstance(proc.feeAmount, list) else proc.feeAmount
                    if fee_val is not None and float(fee_val) > 0.0:
                        if onto.FeeObligation not in proc.is_a:
                            proc.is_a.append(onto.FeeObligation)
                except (ValueError, TypeError, IndexError):
                    pass

            if isinstance(proc, onto.AdministrativeObligation):
                if AdminCostComp not in proc.hasCostComponent:
                    proc.hasCostComponent.append(AdminCostComp)
            if isinstance(proc, onto.FeeObligation):
                if FeeCostComp not in proc.hasCostComponent:
                    proc.hasCostComponent.append(FeeCostComp)
            if isinstance(proc, onto.InvestmentObligation):
                if InvestCostComp not in proc.hasCostComponent:
                    proc.hasCostComponent.append(InvestCostComp)
            if isinstance(proc, onto.LegalRiskObligation):
                if RiskCostComp not in proc.hasCostComponent:
                    proc.hasCostComponent.append(RiskCostComp)
            if isinstance(proc, onto.InformalObligation):
                if InformalCostComp not in proc.hasCostComponent:
                    proc.hasCostComponent.append(InformalCostComp)
    
    # In kết quả suy luận
    print("\n=== KẾT QUẢ LABELING TỰ ĐỘNG ===")
    
    print("\n--- Nhóm 1: Obligation Type ---")
    count_obl = 0
    for cls_name in ["ReportingObligation", "FilingObligation", "RegistrationObligation",
                      "InspectionObligation", "PermitObligation"]:
        cls = getattr(onto, cls_name, None)
        if cls:
            for inst in cls.instances():
                print(f"  {inst.name} → {cls_name}")
                count_obl += 1
    
    print(f"\n--- Nhóm 2: Cost Component (sau khi đồng bộ) ---")
    count_cost = 0
    for proc in onto.Procedure.instances():
        costs = [type(c).__name__ for c in proc.hasCostComponent]
        if costs:
            print(f"  {proc.name} → {', '.join(costs)}")
            count_cost += 1
    
    print(f"\nTổng: {count_obl} nghĩa vụ + {count_cost} thủ tục có chi phí được gán tự động.")
    
    # Tính độ chính xác so sánh với Excel
    calculate_accuracy(onto)
    
    OUTPUT_OWL.parent.mkdir(parents=True, exist_ok=True)
    onto.save(file=str(OUTPUT_OWL), format="rdfxml")
    print(f" Đã lưu KG đã labeling: {OUTPUT_OWL}")

if __name__ == "__main__":
    run_labeling()
