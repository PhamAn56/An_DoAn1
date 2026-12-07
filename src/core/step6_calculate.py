from owlready2 import *
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
INPUT_OWL = PROJECT_ROOT / "data" / "output" / "step5_stored_kg.owl"
OUTPUT_OWL = PROJECT_ROOT / "data" / "output" / "step6_calculated_kg.owl"
ENTITIES_CONFIG = PROJECT_ROOT / "data" / "config" / "affected_entities.json"

ADMIN_ACTION_TYPES = {
    "AdministrativeAction",
    "ReportingAction",
    "FilingAction",
    "RegistrationAction",
    "DisclosureAction",
    "RecordKeepingAction",
    "PermitApplicationAction",
    "InspectionAction",
    "TrainingAction",
}

INVESTMENT_ACTION_TYPES = (
    "InvestmentAction",
)

def load_entity_config():
    with open(ENTITIES_CONFIG, "r", encoding="utf-8") as f:
        return json.load(f)

def get_numeric_value(individual, property_name, default=None):
    """Đọc một giá trị số từ data property của cá thể OWL."""
    values = getattr(individual, property_name, None) if individual else None
    if values:
        return float(values[0])
    if default is not None:
        return float(default)
    name = individual.name if individual else "None"
    raise ValueError(f"Thiếu {property_name} trong CostParameter {name}")

def get_entity_count(subject_inst, onto, config):
    """Tra bảng affected_entities.json → số đối tượng"""
    specific = config.get("specific_subjects", {})
    clean_name = subject_inst.name
    # Strip prefix "Subj_"
    if clean_name.startswith("Subj_"):
        clean_name = clean_name[len("Subj_"):]
    
    if clean_name in specific:
        return specific[clean_name]
    
    # Fallback theo class
    defaults = config.get("default", {})
    for cls_name in ["Enterprise", "GovernmentAgency", "Individual", "Organization", "Hybrid"]:
        if hasattr(onto, cls_name) and isinstance(subject_inst, getattr(onto, cls_name)):
            return defaults.get(cls_name, 1)
            
    return defaults.get("Enterprise", 1000)

def compute_cost(proc, onto, entity_config):
    """
    Algorithm 1: Tính chi phí cho 1 Procedure
    - Nhiều actions → cộng C_admin
    - Nhiều subjects → cộng số đối tượng
    """
    estimate = proc.hasCostEstimate[0] if proc.hasCostEstimate else None
    if not estimate: return 0.0
    
    # ======== Đọc tham số trực tiếp từ Đồ thị tri thức (Ontology KG) ========
    linked_params = {p_inst.name: p_inst for p_inst in estimate.usesCostParameter}
    global_param = linked_params.get("GlobalParam_2026")
    if global_param is None:
        raise ValueError(f"{proc.name} không liên kết GlobalParam_2026")

    w = get_numeric_value(global_param, "hourlyWage")
    t_travel = get_numeric_value(global_param, "travelTimeHours")
    c_fee_default = get_numeric_value(global_param, "feeAmount", 0)
    c_risk_default = get_numeric_value(global_param, "riskAmount", 0)
    c_informal_default = get_numeric_value(global_param, "informalAmount", 0)
    
    # ======== Nhận diện các loại chi phí qua hasCostComponent ========
    # Lấy tên các class của cost components (đã được HermiT suy luận ở Step 4)
    cost_classes = [type(c).__name__ for c in proc.hasCostComponent]
    has_admin = "AdministrativeCost" in cost_classes
    has_fee = "FeeCost" in cost_classes
    has_invest = "InvestmentCost" in cost_classes
    has_risk = "LegalRiskCost" in cost_classes
    has_informal = "InformalCost" in cost_classes
    
    C_admin = 0.0
    action_details = []  # Lưu chi tiết từng action cho truy vết
    
    if has_admin:
        if proc.hasAction:
            for act in proc.hasAction:
                act_type = type(act).__name__
                # Chỉ các action được ánh xạ sang AdministrativeObligation
                # mới được đóng góp vào C_admin.
                if act_type not in ADMIN_ACTION_TYPES:
                    continue

                # Đọc tham số trực tiếp từ cá thể CostParameter trong Ontology
                act_param_inst = linked_params.get(f"Param_{act_type}")
                if act_param_inst is None:
                    raise ValueError(f"{proc.name} thiếu Param_{act_type}")
                t_prep = get_numeric_value(act_param_inst, "preparationTimeHours")
                c_service = get_numeric_value(act_param_inst, "serviceCost", 0)

                c_act = (t_prep + t_travel) * w + c_service
                C_admin += c_act
                action_details.append(f"{act_type}: ({t_prep}h+{t_travel}h)×{w:,.0f}+{c_service:,.0f}={c_act:,.0f}")
        else:
            # Không có action cụ thể -> không thể tính, bỏ qua.
            print(f"⚠️ Cảnh báo: Procedure {proc.name} có AdministrativeCost nhưng không có Action. Bỏ qua C_admin.")
            C_admin = 0.0
            action_details.append("❌ Không có action -> C_admin=0")

    C_fee = c_fee_default if has_fee else 0.0
    C_investment = 0.0
    if has_invest:
        investment_param = next(
            (
                linked_params.get(f"Param_{action_type}")
                for action_type in INVESTMENT_ACTION_TYPES
                if linked_params.get(f"Param_{action_type}")
                and linked_params[f"Param_{action_type}"].investmentAmount
            ),
            None,
        )
        if investment_param is not None:
            C_investment = get_numeric_value(investment_param, "investmentAmount")
        else:
            C_investment = get_numeric_value(global_param, "investmentAmount")
    C_risk = c_risk_default if has_risk else 0.0
    C_informal = c_informal_default if has_informal else 0.0
    
    # ======== Tần suất f_i ========
    freq = proc.hasFrequency[0] if proc.hasFrequency else None
    f_i = freq.frequencyPerYear[0] if freq and freq.frequencyPerYear else 1.0
    
    # ======== Công thức (7): C_per_entity ========
    C_per_entity = (C_admin + C_fee) * f_i + C_investment + C_risk + C_informal
    
    # ======== Công thức (8): Nhân hệ số đối tượng ========
    subjects = list(proc.hasSubject)
    subject_details = []
    N_entities = 0
    for s in subjects:
        count = get_entity_count(s, onto, entity_config)
        N_entities += count
        subject_details.append(f"{s.name.replace('Subj_','')}({type(s).__name__})={count}")
    if N_entities == 0:
        N_entities = 1  # Mặc định nếu không có subject
        subject_details.append("DefaultEnterprise=1")
    
    C_total_provision = C_per_entity * N_entities
    
    # ======== Ghi vào Ontology ========
    estimate.annualCostAmount = [C_total_provision]
    estimate.onceCostAmount = [C_admin + C_fee + C_investment + C_risk + C_informal]
    
    # Ghi công thức chi tiết (Traceability)
    formula = []
    if action_details:
        formula.append(f"C_admin = {' + '.join(action_details)} = {C_admin:,.0f}đ")
    formula.append(f"C_fee={C_fee:,.0f} | C_invest={C_investment:,.0f} | C_risk={C_risk:,.0f} | C_informal={C_informal:,.0f}")
    formula.append(f"C_per_entity = ({C_admin:,.0f}+{C_fee:,.0f})×{f_i}+{C_investment:,.0f}+{C_risk:,.0f}+{C_informal:,.0f} = {C_per_entity:,.0f}đ")
    formula.append(f"Subjects: {', '.join(subject_details)} → N={N_entities}")
    formula.append(f"C_total = {C_per_entity:,.0f} × {N_entities} = {C_total_provision:,.0f}đ/năm")
    estimate.calculationFormula = [" | ".join(formula)]
    
    return C_total_provision

def main():
    onto = get_ontology(str(INPUT_OWL)).load()
    entity_config = load_entity_config()
    
    # ======== Algorithm 1: Main loop ========
    C_total = 0.0
    count = 0
    
    # Re-declare properties to make sure calculations can be saved properly
    with onto:
        class CostEstimate(Thing): pass
        class annualCostAmount(DataProperty): domain=[CostEstimate]; range=[float]
        class onceCostAmount(DataProperty): domain=[CostEstimate]; range=[float]
        class calculationFormula(DataProperty): domain=[CostEstimate]; range=[str]

    for proc in onto.Procedure.instances():
        if not (proc.isImpactful and proc.isImpactful[0]):
            continue
        
        C_annual_i = compute_cost(proc, onto, entity_config)
        C_total += C_annual_i
        count += 1
        
        print(f"   {proc.name}: C_total = {C_annual_i:,.0f} VND")
    
    OUTPUT_OWL.parent.mkdir(parents=True, exist_ok=True)
    onto.save(file=str(OUTPUT_OWL), format="rdfxml")
    print(f"\n Đã tính {count} điều khoản và ghi chi phí vào: {OUTPUT_OWL}")
    print(f" C_total (Tổng chi phí tuân thủ toàn xã hội): {C_total:,.0f} VND/năm")

if __name__ == "__main__":
    main()
