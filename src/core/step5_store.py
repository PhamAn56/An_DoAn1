from owlready2 import *
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
INPUT_OWL = PROJECT_ROOT / "data" / "output" / "step4_labeled_kg.owl"
OUTPUT_OWL = PROJECT_ROOT / "data" / "output" / "step5_stored_kg.owl"
COST_PARAMS_FILE = PROJECT_ROOT / "data" / "config" / "cost_params.json"

def store_parameters():
    onto = get_ontology(str(INPUT_OWL)).load()
    with open(COST_PARAMS_FILE, "r", encoding="utf-8") as f:
        params = json.load(f)
    
    with onto:
        # Khai báo lại các property để Python/owlready2 nhận diện đúng
        class CostParameter(Thing): pass
        class CostEstimate(Thing): pass
        class Procedure(Thing): pass
        
        class hourlyWage(DataProperty): domain=[CostParameter]; range=[float]
        class travelTimeHours(DataProperty): domain=[CostParameter]; range=[float]
        class preparationTimeHours(DataProperty): domain=[CostParameter]; range=[float]
        class serviceCost(DataProperty): domain=[CostParameter]; range=[float]
        class feeAmount(DataProperty): domain=[CostParameter]; range=[float]
        class investmentAmount(DataProperty): domain=[CostParameter]; range=[float]
        class riskAmount(DataProperty): domain=[CostParameter]; range=[float]
        class informalAmount(DataProperty): domain=[CostParameter]; range=[float]
        
        class usesCostParameter(ObjectProperty): domain=[CostEstimate]; range=[CostParameter]
        class hasCostEstimate(ObjectProperty): domain=[Procedure]; range=[CostEstimate]
        class currency(DataProperty): domain=[CostEstimate]; range=[str]
        class annualCostAmount(DataProperty): domain=[CostEstimate]; range=[float]

        # Tạo CostParameter chung
        global_param = onto.CostParameter("GlobalParam_2026")
        global_param.hourlyWage = [float(params["hourly_wage"])]
        global_param.travelTimeHours = [float(params["travel_time_hours"])]
        global_param.serviceCost = [float(params["service_cost"])]
        global_param.feeAmount = [float(params["fee_default"])]
        global_param.investmentAmount = [float(params["investment_default"])]
        global_param.riskAmount = [float(params["risk_default"])]
        global_param.informalAmount = [float(params["informal_default"])]
        
        # Tạo CostParameter riêng cho mỗi loại Action
        action_params = params.get("action_params", {})
        for action_type, ap in action_params.items():
            ap_inst = onto.CostParameter(f"Param_{action_type}")
            if "prep_hours" in ap:
                ap_inst.preparationTimeHours = [float(ap["prep_hours"])]
            if "external" in ap:
                ap_inst.serviceCost = [float(ap["external"])]
            if "investment_amount" in ap:
                ap_inst.investmentAmount = [float(ap["investment_amount"])]
            if "prep_hours" in ap or "external" in ap:
                ap_inst.hourlyWage = [float(params["hourly_wage"])]
                ap_inst.travelTimeHours = [float(params["travel_time_hours"])]
        
        # Gắn CostEstimate placeholder cho mỗi Procedure
        for proc in onto.Procedure.instances():
            estimate = onto.CostEstimate(f"Est_{proc.name}")
            estimate.usesCostParameter.append(global_param)
            estimate.currency = ["VND"]
            estimate.annualCostAmount = [0.0]  # Placeholder, sẽ được tính ở Step 6
            proc.hasCostEstimate.append(estimate)
            
            # Gắn thêm ActionParam riêng cho TẤT CẢ các action của Procedure
            if proc.hasAction:
                for act in proc.hasAction:
                    act_type = type(act).__name__
                    act_param = onto.search_one(iri=f"*Param_{act_type}")
                    if act_param and act_param not in estimate.usesCostParameter:
                        estimate.usesCostParameter.append(act_param)
    
    OUTPUT_OWL.parent.mkdir(parents=True, exist_ok=True)
    onto.save(file=str(OUTPUT_OWL), format="rdfxml")
    print(f" Đã lưu KG + tham số: {OUTPUT_OWL}")

if __name__ == "__main__":
    store_parameters()
