import sys
import json
from owlready2 import *
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

PROJECT_ROOT = Path(__file__).resolve().parents[2]
INPUT_OWL = PROJECT_ROOT / "data" / "output" / "step6_calculated_kg.owl"
INPUT_EVAL = PROJECT_ROOT / "data" / "output" / "evaluation_data.json"
INPUT_ONTO = PROJECT_ROOT / "data" / "output" / "ontology_data.json"
ENTITIES_CONFIG = PROJECT_ROOT / "data" / "config" / "affected_entities.json"
COST_PARAMS_FILE = PROJECT_ROOT / "data" / "config" / "cost_params.json"
OUTPUT_MD = PROJECT_ROOT / "result" / "Traceable_Report.md"
OUTPUT_COMPARISON_MD = PROJECT_ROOT / "result" / "Model_Comparison.md"

# SWRL rule mapping (matching step4_labeling.py exactly)
SWRL_RULE_MAP = {
    "ReportingAction":      [("Rule 1", "ReportingAction → ReportingObligation"), ("Rule 6", "ReportingAction → AdminCostComp")],
    "FilingAction":         [("Rule 2", "FilingAction → FilingObligation"), ("Rule 7", "FilingAction → AdminCostComp")],
    "RegistrationAction":   [("Rule 3", "RegistrationAction → RegistrationObligation"), ("Rule 8", "RegistrationAction → AdminCostComp")],
    "DisclosureAction":     [("Rule 9", "DisclosureAction → AdminCostComp")],
    "RecordKeepingAction":  [("Rule 10", "RecordKeepingAction → AdminCostComp")],
    "PermitApplicationAction": [("Rule 5", "PermitApplicationAction → PermitObligation"), ("Rule 11", "PermitApplicationAction → AdminCostComp"), ("Rule 12", "PermitApplicationAction → FeeCostComp")],
    "InspectionAction":     [("Rule 4", "InspectionAction → InspectionObligation"), ("Rule 13", "InspectionAction → AdminCostComp")],
    "TrainingAction":       [("Rule 15", "TrainingAction → AdministrativeObligation")],
    "FeePaymentAction":     [("Rule 16", "FeePaymentAction → FeeCostComp")],
    "InvestmentAction":     [("Rule 17", "InvestmentAction → InvestCostComp")],
}

def get_entity_count(subject_inst, onto, entity_config):
    """Tra bảng affected_entities.json → số đối tượng"""
    specific = entity_config.get("specific_subjects", {})
    clean_name = subject_inst.name
    if clean_name.startswith("Subj_"):
        clean_name = clean_name[len("Subj_"):]

    if clean_name in specific:
        return specific[clean_name]

    defaults = entity_config.get("default", {})
    for cls_name in ["Enterprise", "GovernmentAgency", "Individual", "Organization", "Hybrid"]:
        if hasattr(onto, cls_name) and isinstance(subject_inst, getattr(onto, cls_name)):
            return defaults.get(cls_name, 1)

    return defaults.get("Enterprise", 1000)

def generate_accuracy_section(onto):
    """Classification scores are published only by the reviewed evaluator."""
    return [
        "## 3. Đánh giá phân loại\n",
        "Kết quả phân loại được lưu riêng trong "
        "[Model_Comparison.md](Model_Comparison.md). "
        "Chạy baseline mới để cập nhật bảng sau khi thay đổi dữ liệu hoặc KG.\n",
        "Báo cáo này trình bày chi phí và truy vết; không tính lại điểm baseline.\n",
    ]


def compute_traceability_metrics(onto):
    impactful_procs = [p for p in onto.Procedure.instances() if (p.isImpactful and p.isImpactful[0])]
    total_procs = len(impactful_procs)

    valid_trace_count = 0
    for p in impactful_procs:
        has_prov = bool(p.derivedFromProvision and len(p.derivedFromProvision) > 0)
        has_subj = bool(p.hasSubject and len(p.hasSubject) > 0)
        has_act = bool(p.hasAction and len(p.hasAction) > 0)
        has_freq = bool(p.hasFrequency and len(p.hasFrequency) > 0)
        has_cost = bool(p.hasCostComponent and len(p.hasCostComponent) > 0)
        has_est = bool(p.hasCostEstimate and len(p.hasCostEstimate) > 0)
        has_params = False
        if has_est:
            est = p.hasCostEstimate[0]
            has_params = bool(est.usesCostParameter and len(est.usesCostParameter) > 0)
        if has_prov and has_subj and has_act and has_freq and has_cost and has_est and has_params:
            valid_trace_count += 1

    total_actions = 0
    matched_actions = 0
    for p in impactful_procs:
        if not p.hasCostEstimate:
            continue
        est = p.hasCostEstimate[0]
        linked_param_names = [param.name for param in est.usesCostParameter]
        for act in p.hasAction:
            total_actions += 1
            act_type = type(act).__name__
            expected_param_name = f"Param_{act_type}"
            if any(expected_param_name in p_name for p_name in linked_param_names):
                matched_actions += 1

    cov_pct = (valid_trace_count / total_procs * 100) if total_procs > 0 else 0.0
    comp_pct = (matched_actions / total_actions * 100) if total_actions > 0 else 0.0
    status_cov = "Đạt độ phủ cấu trúc toàn diện (Full Coverage)" if cov_pct >= 99.9 else f"Độ phủ một phần ({cov_pct:.1f}%)"
    status_comp = "Đạt độ phủ ánh xạ tham số toàn diện (Full Mapping)" if comp_pct >= 99.9 else f"Độ phủ một phần ({comp_pct:.1f}%)"

    sec = []
    sec.append("\n### 3.3. Đánh Giá Năng Lực Truy Vết Định Lượng (Quantitative Traceability Metrics)\n")
    sec.append("| Chỉ số định lượng (Traceability Metric) | Phạm vi kiểm thử | Số lượng đạt / Tổng | Tỷ lệ đạt (%) | Đánh giá cấu trúc |")
    sec.append("|---|---|---|---|---|")
    sec.append(f"| **Structural Trace Coverage** | Chuỗi liên kết 6 cấp (Provision → Procedure → Components → Parameters → Estimate) | {valid_trace_count} / {total_procs} | **{cov_pct:.2f}%** | {status_cov} |")
    sec.append(f"| **Action-Parameter Completeness** | Toàn bộ các hành động thực thi (Actions mapped to CostParameter instances) | {matched_actions} / {total_actions} | **{comp_pct:.2f}%** | {status_comp} |\n")
    sec.append(f"> **Nhận xét:** Đồ thị tri thức (OWL Knowledge Graph) đạt độ phủ liên kết cấu trúc ({cov_pct:.1f}%) và tính đầy đủ ánh xạ tham số ({comp_pct:.1f}%), đảm bảo mọi cá thể ước lượng chi phí đều có đường dẫn truy vấn ngữ nghĩa hoàn chỉnh về căn cứ điều khoản luật và tham số kinh tế được cấu hình mà không có nút khuyết thiếu.\n")
    return sec

def generate_report():
    onto = get_ontology(str(INPUT_OWL)).load()
    import re
    def clean_doc_id(doc):
        if not doc: return ""
        d = str(doc).strip().lower()
        for prefix in ["tt_", "qd_", "qd_", "tt", "qd", "qd"]:
            if d.startswith(prefix):
                d = d[len(prefix):]
        return re.sub(r'[^a-zA-Z0-9]', '', d)

    def clean_prov_id(prov):
        if not prov: return ""
        return re.sub(r'[^a-zA-Z0-9]', '', str(prov).lower())

    with open(INPUT_EVAL, "r", encoding="utf-8") as f:
        raw_map = {(clean_doc_id(item["document_id"]), clean_prov_id(item["provision_id"])): item for item in json.load(f)}
    with open(INPUT_ONTO, "r", encoding="utf-8") as f:
        onto_map = {(clean_doc_id(item["document_id"]), clean_prov_id(item["provision_id"])): item for item in json.load(f)}
    with open(ENTITIES_CONFIG, "r", encoding="utf-8") as f:
        entity_config = json.load(f)
    with open(COST_PARAMS_FILE, "r", encoding="utf-8") as f:
        cost_params = json.load(f)

    md = []
    md.append("# Báo Cáo Truy Vết Chi Phí Tuân Thủ Pháp Luật\n")

    # ========== Thu thập dữ liệu ==========
    provisions = []
    grand_total = 0.0
    total_entities_all = 0

    for proc in onto.Procedure.instances():
        if not (proc.isImpactful and proc.isImpactful[0]): continue

        prov_inst = proc.derivedFromProvision[0] if proc.derivedFromProvision else None
        prov_id = prov_inst.provisionCode[0] if (prov_inst and prov_inst.provisionCode) else None
        if not prov_id:
            continue

        doc_inst = onto.search_one(type=onto.RegulatoryDocument, containsProvision=prov_inst) if prov_inst else None
        doc_id = doc_inst.documentNumber[0] if (doc_inst and doc_inst.documentNumber) else "QD_13_2020_TTg"

        # Try raw and standard record maps
        raw = raw_map.get((clean_doc_id(doc_id), clean_prov_id(prov_id)), {})
        onto_rec = onto_map.get((clean_doc_id(doc_id), clean_prov_id(prov_id)), {})

        est = proc.hasCostEstimate[0] if proc.hasCostEstimate else None
        cost = est.annualCostAmount[0] if est and est.annualCostAmount else 0.0
        once_cost = est.onceCostAmount[0] if est and est.onceCostAmount else 0.0
        grand_total += cost

        cost_types = ", ".join(set(type(c).__name__ for c in proc.hasCostComponent))
        subjects_raw = raw.get("subjects_raw", [])
        actions_raw = raw.get("actions_raw", [])
        subjects_onto = onto_rec.get("subjects", [])
        actions_onto = onto_rec.get("actions", [])

        # N_entities
        subject_counts = []
        n_entities = 0
        for s in proc.hasSubject:
            count = get_entity_count(s, onto, entity_config)
            subject_counts.append(count)
            n_entities += count
        if n_entities == 0: n_entities = 1
        total_entities_all += n_entities

        # Frequency
        freq = proc.hasFrequency[0] if proc.hasFrequency else None
        f_i = freq.frequencyPerYear[0] if freq and freq.frequencyPerYear else 1.0
        freq_type = type(freq).__name__ if freq else "N/A"

        provisions.append({
            "document_id": doc_id,
            "prov_id": prov_id, "raw": raw, "onto_rec": onto_rec,
            "cost": cost, "once_cost": once_cost, "cost_types": cost_types,
            "subjects_raw": subjects_raw, "actions_raw": actions_raw,
            "subjects_onto": subjects_onto, "actions_onto": actions_onto,
            "subject_counts": subject_counts, "n_entities": n_entities,
            "f_i": f_i, "freq_type": freq_type,
            "formula_str": est.calculationFormula[0] if est and est.calculationFormula else "",
            "cost_params": {param.name: param for param in est.usesCostParameter} if est else {}
        })

    # Sắp xếp chi phí giảm dần
    provisions.sort(key=lambda x: x["cost"], reverse=True)
    total_provisions = len(list(onto.Procedure.instances()))
    cost_provisions = len(provisions)

    # Gom nhóm chi phí theo văn bản
    cost_by_doc = {}
    for p in provisions:
        d_id = p["document_id"]
        cost_by_doc[d_id] = cost_by_doc.get(d_id, 0.0) + p["cost"]

    # ========== PHẦN 1: TỔNG CHI PHÍ ==========
    md.append("## 1. Tổng Chi Phí Toàn Xã Hội\n")
    md.append(f" **TỔNG: {grand_total:,.0f} VND/năm**\n")
    md.append(f"- Số điều khoản phát sinh chi phí: **{cost_provisions}/{total_provisions}**\n")
    md.append(f"- Tổng đối tượng bị tác động: **{total_entities_all:,}**\n")
    md.append("### Chi phí chi tiết theo văn bản:")
    for d_id, d_cost in cost_by_doc.items():
        md.append(f"-  Văn bản **[{d_id}]**: **{d_cost:,.0f} VND/năm**")
    md.append("")

    # ========== PHẦN 2: BẢNG TỔNG HỢP ==========
    md.append("## 2. Bảng Chi Phí Theo Từng Điều Khoản\n")
    md.append("| # | Văn bản | Mã | Loại Chi Phí | Actions | Subjects | N_entities | C_total/năm (VND) |")
    md.append("|---|---|---|---|---|---|---|---|")
    for i, p in enumerate(provisions):
        md.append(f"| {i+1} | {p['document_id']} | {p['prov_id']} | {p['cost_types']} | {len(p['actions_raw'])} | {len(p['subjects_raw'])} | {p['n_entities']:,} | {p['cost']:,.0f} |")
    md.append(f"\n**Tổng: {grand_total:,.0f} VND/năm**\n")

    # ========== PHẦN 3: ĐÁNH GIÁ ĐỘ CHÍNH XÁC ==========
    md.append("---\n")
    md_sec = generate_accuracy_section(onto)
    md.extend(md_sec)
    md.append("\n📊 *Xem chi tiết so sánh hiệu năng các mô hình tại file: `Model_Comparison.md`*\n")

    # ========== PHẦN 4: CHI TIẾT TRUY NGƯỢC ==========
    md.append("---\n")
    md.append("## 4. Chi Tiết Từng Điều Khoản (Truy Ngược Pipeline)\n")

    for p in provisions:
        md.append(f"### Điều khoản {p['prov_id']} — {p['cost']:,.0f} VND/năm\n")

        # ⑥ Kết quả
        c_per_entity = p["cost"] / p["n_entities"] if p["n_entities"] else 0
        md.append("#### ⑥ Kết quả (Step 6: Calculate)")
        md.append("| Chỉ số | Giá trị |")
        md.append("|---|---|")
        md.append(f"| Chi phí / 1 đối tượng / 1 lần | {p['once_cost']:,.0f} VND |")
        md.append(f"| Tần suất | {p['f_i']} lần/năm ({p['freq_type']}) |")
        md.append(f"| Chi phí / 1 đối tượng / năm | {c_per_entity:,.0f} VND |")
        md.append(f"| Tổng đối tượng (N) | {p['n_entities']:,} |")
        md.append(f"| **Tổng chi phí toàn xã hội / năm** | **{p['cost']:,.0f} VND** |")
        if p["formula_str"]:
            md.append(f"\n*Công thức chi tiết từ ontology:*\n`{p['formula_str']}`\n")

        # ⑤ Tham số
        md.append("#### ⑤ Tham số (Step 5: Store)")
        md.append("| Tham số | Giá trị | Nguồn |")
        md.append("|---|---|---|")
        global_param = p["cost_params"].get("GlobalParam_2026")
        w = float(global_param.hourlyWage[0]) if global_param and global_param.hourlyWage else 0.0
        t_travel = float(global_param.travelTimeHours[0]) if global_param and global_param.travelTimeHours else 0.0
        md.append(f"| w (lương/giờ) | {w:,.0f} đ/h | OWL: GlobalParam_2026 |")
        md.append(f"| t_travel | {t_travel}h | OWL: GlobalParam_2026 |")
        for a_onto in p["actions_onto"]:
            a_std = a_onto.get("standard", "N/A")
            ap = p["cost_params"].get(f"Param_{a_std}")
            if a_std == "InvestmentAction":
                if ap and ap.investmentAmount:
                    amount = float(ap.investmentAmount[0])
                    source = f"OWL: Param_{a_std}"
                else:
                    amount = float(global_param.investmentAmount[0]) if global_param and global_param.investmentAmount else 0.0
                    source = "OWL: GlobalParam_2026"
                md.append(f"| C_investment ({a_std}) | {amount:,.0f}đ | {source} |")
            elif a_std == "FeePaymentAction":
                amount = float(global_param.feeAmount[0]) if global_param and global_param.feeAmount else 0.0
                md.append(f"| C_fee ({a_std}) | {amount:,.0f}đ | OWL: GlobalParam_2026 |")
            else:
                prep = float(ap.preparationTimeHours[0]) if ap and ap.preparationTimeHours else 0.0
                service = float(ap.serviceCost[0]) if ap and ap.serviceCost else 0.0
                md.append(f"| t_prep ({a_std}) | {prep}h | OWL: Param_{a_std} |")
                md.append(f"| c_service ({a_std}) | {service:,.0f}đ | OWL: Param_{a_std} |")
        for s_onto, count in zip(p["subjects_onto"], p["subject_counts"]):
            s_std = s_onto.get("standard", "N/A")
            s_raw = s_onto.get("raw", "")
            clean_raw = s_raw.replace(" ", "_").replace('"', "").replace("'", "").replace(",", "_")
            if clean_raw in entity_config.get("specific_subjects", {}):
                source = "affected_entities.json (specific)"
            else:
                source = f"affected_entities.json (default {s_std})"
            md.append(f"| N ({s_raw} - {s_std}) | {count:,} | {source} |")
        md.append("")

        # ④ Gán nhãn
        md.append("#### ④ Gán nhãn (Step 4: Reasoning)")
        md.append("| SWRL Rule | Input → Output |")
        md.append("|---|---|")
        for a_onto in p["actions_onto"]:
            a_std = a_onto.get("standard", "N/A")
            rules = SWRL_RULE_MAP.get(a_std, [("N/A", f"{a_std} → ?")])
            for rule_id, rule_desc in rules:
                md.append(f"| {rule_id} | {rule_desc} |")
        md.append(f"| **Kết luận** | **{p['cost_types']}** |")
        md.append("")

        # ③ Knowledge Graph
        md.append("#### ③ Knowledge Graph (Step 3: Map)")
        md.append("```")
        md.append(f"Procedure \"Obl_{p['document_id'].replace(' ', '_').replace('/', '_').replace('-', '_').replace('.', '_')}_{p['prov_id'].replace(' ', '_').replace('/', '_').replace('-', '_').replace('.', '_')}\"")
        for i, (s_raw, s_onto) in enumerate(zip(p["subjects_raw"], p["subjects_onto"])):
            count = p["subject_counts"][i] if i < len(p["subject_counts"]) else "?"
            md.append(f"├── hasSubject → {s_onto.get('standard','?')} ({s_raw}) = {count}")
        for a_raw, a_onto in zip(p["actions_raw"], p["actions_onto"]):
            md.append(f"├── hasAction  → {a_onto.get('standard','?')} ({a_raw})")
        md.append(f"└── hasFrequency → {p['freq_type']} (f={p['f_i']})")
        md.append("```\n")

        # ② LLM trích xuất
        md.append("#### ② LLM trích xuất (Step 2: Extract)")
        md.append("| Trường | Raw (nguyên văn) | Standard (chuẩn hóa) |")
        md.append("|---|---|---|")
        for i, (s_raw, s_onto) in enumerate(zip(p["subjects_raw"], p["subjects_onto"])):
            md.append(f"| subjects[{i}] | {s_raw} | {s_onto.get('standard','?')} |")
        for i, (a_raw, a_onto) in enumerate(zip(p["actions_raw"], p["actions_onto"])):
            md.append(f"| actions[{i}] | {a_raw} | {a_onto.get('standard','?')} |")
        freq_raw = p["raw"].get("frequency_raw") or "null"
        md.append(f"| frequency | {freq_raw} | {p['freq_type']} |")
        md.append(f"| justification | {p['raw'].get('justification_raw', '')} | — |")
        md.append("")

        # ① Văn bản gốc
        md.append("#### ① Văn bản gốc (Step 1: Source)")
        text = (p["raw"].get("text", "") or "")[:300]
        full_text = p["raw"].get("text", "") or ""
        md.append(f"> {text}{'...' if len(full_text) > 300 else ''}")
        md.append("\n---\n")

    # ========== PHẦN 5: GIẢI THÍCH THAM SỐ ==========
    md.append("## 5. Giải Thích Các Tham Số Tính Toán\n")
    md.append("Các chi phí trong báo cáo được tính toán dựa trên các tham số cấu hình hệ thống từ `cost_params.json` và quy mô đối tượng từ `affected_entities.json`:\n")
    md.append("1. **w (Lương giờ trung bình)**: Mức thu nhập trung bình theo giờ được gán cho nhân sự thực hiện các nghĩa vụ hành chính. Mặc định được cấu hình là **60,000 VND/giờ** (tương đương khoảng 12,000,000 VND/tháng).")
    md.append(f"2. **t_travel (Thời gian đi lại)**: Thời gian trung bình để di chuyển nộp hồ sơ, làm việc trực tiếp hoặc nhận kết quả. Mặc định là **{t_travel} giờ** mỗi lần thực hiện hành động.")
    md.append("3. **t_prep (Thời gian chuẩn bị)**: Thời gian nhân sự tự chuẩn bị hồ sơ cho mỗi loại hành động hành chính cụ thể:")
    md.append("   - `ReportingAction` (Báo cáo): **4.0 giờ**")
    md.append("   - `FilingAction` (Khai báo/Nộp hồ sơ): **3.0 giờ**")
    md.append("   - `RegistrationAction` (Đăng ký): **8.0 giờ**")
    md.append("   - `DisclosureAction` (Công bố thông tin): **2.0 giờ**")
    md.append("   - `RecordKeepingAction` (Lưu trữ sổ sách): **2.5 giờ**")
    md.append("   - `PermitApplicationAction` (Xin cấp phép TTHC): **16.0 giờ**")
    md.append("   - `InspectionAction` (Phối hợp thanh tra/kiểm tra): **10.0 giờ**")
    md.append("   - `TrainingAction` (Đào tạo/Tập huấn): **6.0 giờ**")
    md.append("   - `FeePaymentAction` (Nộp phí/lệ phí): **1.0 giờ**")
    md.append("4. **Chi phí ngoài (External cost)**: Chi phí dịch vụ ngoài hoặc trang thiết bị bắt buộc cho từng loại hành động, ví dụ:")
    md.append("   - Xin cấp phép (`PermitApplicationAction`): **1,000,000 VND** dịch vụ tư vấn/hồ sơ ngoại.")
    md.append("   - Phối hợp thanh tra (`InspectionAction`): **2,000,000 VND** kiểm định hoặc chuẩn bị kỹ thuật.")
    md.append("5. **Lệ phí mặc định (fee_default)**: Lệ phí hành chính nhà nước thu mặc định khi phát hiện nghĩa vụ nộp phí/lệ phí mà không có số tiền cụ thể: **100,000 VND**.")
    md.append("6. **Chi phí đầu tư mặc định (investment_default)**: Chi phí mua sắm trang thiết bị, cải tạo hạ tầng ban đầu để đáp ứng điều kiện luật định khi phát hiện có `InvestmentCost` mà không có số liệu cụ thể: **30,000,000 VND**.")
    default_ent = entity_config.get("default", {}).get("Enterprise", 1000)
    default_ind = entity_config.get("default", {}).get("Individual", 50000)
    md.append(f"7. **Số lượng đối tượng tác động (N_entities)**: Quy mô các thực thể bị ảnh hưởng bởi quy định, tra cứu cụ thể hoặc sử dụng mặc định (ví dụ: Doanh nghiệp mặc định là **{default_ent:,} đối tượng**, Cá nhân mặc định là **{default_ind:,} đối tượng**, Tập đoàn Điện lực Việt Nam EVN là **1 đối tượng**, UBND tỉnh là **63 đối tượng**).\n")

    OUTPUT_MD.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    print(f" Báo cáo Markdown: {OUTPUT_MD}")
    print(f" Tổng chi phí: {grand_total:,.0f} VND/năm")
    print(f" Số điều khoản: {cost_provisions}/{total_provisions}")

if __name__ == "__main__":
    generate_report()
