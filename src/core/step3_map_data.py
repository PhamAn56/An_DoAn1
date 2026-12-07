from owlready2 import *
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
INPUT_JSON = PROJECT_ROOT / "data" / "output" / "ontology_data.json"
OUTPUT_OWL = PROJECT_ROOT / "data" / "output" / "step3_raw_kg.owl"
ONTOLOGY_IRI = "https://example.org/viecce.owl"

FREQ_PER_YEAR = {
    "AnnualFrequency": 1.0,
    "QuarterlyFrequency": 4.0,
    "MonthlyFrequency": 12.0,
    "OneTimeFrequency": 1.0,
    "AdHocFrequency": 1.0,
}

def safe_name(s):
    if not s: return None
    return s.strip().replace(" ", "_").replace("/", "_").replace("-", "_").replace(".", "_").replace('"', "").replace("'", "").replace(",", "_")

def create_ontology():
    onto = get_ontology(ONTOLOGY_IRI)
    with onto:
        class RegulatoryDocument(Thing): pass
        class LegalProvision(Thing): pass
        class ComplianceObligation(Thing): pass
        class Procedure(ComplianceObligation): pass

        class Subject(Thing): pass
        class Enterprise(Subject): pass
        class GovernmentAgency(Subject): pass
        class Individual(Subject): pass
        class Organization(Subject): pass
        class Hybrid(Subject): pass

        class AdministrativeAction(Thing): pass
        class ReportingAction(AdministrativeAction): pass
        class FilingAction(AdministrativeAction): pass
        class RegistrationAction(AdministrativeAction): pass
        class DisclosureAction(AdministrativeAction): pass
        class RecordKeepingAction(AdministrativeAction): pass
        class PermitApplicationAction(AdministrativeAction): pass
        class InspectionAction(AdministrativeAction): pass
        class TrainingAction(AdministrativeAction): pass
        class FeePaymentAction(AdministrativeAction): pass
        class InvestmentAction(AdministrativeAction): pass

        class Document(Thing): pass
        class SubmissionMethod(Thing): pass

        class Frequency(Thing): pass
        class AnnualFrequency(Frequency): pass
        class QuarterlyFrequency(Frequency): pass
        class MonthlyFrequency(Frequency): pass
        class OneTimeFrequency(Frequency): pass
        class AdHocFrequency(Frequency): pass

        class CostComponent(Thing): pass
        class AdministrativeCost(CostComponent): pass
        class InvestmentCost(CostComponent): pass
        class FeeCost(CostComponent): pass
        class LegalRiskCost(CostComponent): pass
        class InformalCost(CostComponent): pass

        class CostEstimate(Thing): pass
        class CostParameter(Thing): pass
        class ExtractionRecord(Thing): pass

        class hasSubject(ObjectProperty): domain=[ComplianceObligation]; range=[Subject]
        class hasAction(ObjectProperty): domain=[ComplianceObligation]; range=[AdministrativeAction]
        class hasFrequency(ObjectProperty): domain=[ComplianceObligation]; range=[Frequency]
        class hasCostComponent(ObjectProperty): domain=[ComplianceObligation]; range=[CostComponent]
        class usesDocument(ObjectProperty): domain=[ComplianceObligation]; range=[Document]
        class hasSubmissionMethod(ObjectProperty): domain=[ComplianceObligation]; range=[SubmissionMethod]
        class hasCostEstimate(ObjectProperty): domain=[ComplianceObligation]; range=[CostEstimate]
        class usesCostParameter(ObjectProperty): domain=[CostEstimate]; range=[CostParameter]
        class extractedBy(ObjectProperty): domain=[ComplianceObligation]; range=[ExtractionRecord]
        class derivedFromProvision(ObjectProperty): domain=[ComplianceObligation]; range=[LegalProvision]
        class containsProvision(ObjectProperty): domain=[RegulatoryDocument]; range=[LegalProvision]
        class createsObligation(ObjectProperty): domain=[LegalProvision]; range=[ComplianceObligation]
        class managedBy(ObjectProperty): domain=[ComplianceObligation]; range=[GovernmentAgency]

        class provisionCode(DataProperty): domain=[LegalProvision]; range=[str]
        class documentNumber(DataProperty): domain=[RegulatoryDocument]; range=[str]
        class documentTitle(DataProperty): domain=[RegulatoryDocument]; range=[str]
        class isImpactful(DataProperty): domain=[ComplianceObligation]; range=[bool]
        class frequencyPerYear(DataProperty): domain=[Frequency]; range=[float]
        class annualCostAmount(DataProperty): domain=[CostEstimate]; range=[float]
        class onceCostAmount(DataProperty): domain=[CostEstimate]; range=[float]
        class costAmount(DataProperty): domain=[CostEstimate]; range=[float]
        class currency(DataProperty): domain=[CostEstimate]; range=[str]
        class preparationTimeHours(DataProperty): domain=[CostParameter]; range=[float]
        class travelTimeHours(DataProperty): domain=[CostParameter]; range=[float]
        class hourlyWage(DataProperty): domain=[CostParameter]; range=[float]
        class serviceCost(DataProperty): domain=[CostParameter]; range=[float]
        class feeAmount(DataProperty): domain=[CostParameter]; range=[float]
        class investmentAmount(DataProperty): domain=[CostParameter]; range=[float]
        class calculationFormula(DataProperty): domain=[CostEstimate]; range=[str]
        class justificationText(DataProperty): domain=[ExtractionRecord]; range=[str]
        class modelName(DataProperty): domain=[ExtractionRecord]; range=[str]

        AllDisjoint([AdministrativeCost, InvestmentCost, FeeCost, LegalRiskCost, InformalCost])
    return onto

def build_instances(onto):
    with open(INPUT_JSON, "r", encoding="utf-8") as f:
        records = json.load(f)

    with onto:
        onto.AdministrativeCost("AdminCostComp")
        onto.FeeCost("FeeCostComp")
        onto.InvestmentCost("InvestCostComp")
        onto.LegalRiskCost("RiskCostComp")
        onto.InformalCost("InformalCostComp")

        created_docs = {}

        for rec in records:
            prov_id = rec.get("provision_id")
            if not prov_id: continue
            is_cost = rec.get("is_compliance_cost", False)
            if not is_cost: continue

            doc_id = rec.get("document_id") or "QD_13_2020_TTg"
            safe_doc_id = safe_name(doc_id)
            if safe_doc_id not in created_docs:
                doc = onto.RegulatoryDocument(safe_doc_id)
                doc.documentNumber = [doc_id]
                doc.documentTitle = [f"Regulatory Document {doc_id}"]
                created_docs[safe_doc_id] = doc
            else:
                doc = created_docs[safe_doc_id]

            safe_prov = safe_name(prov_id)
            prov = onto.LegalProvision(f"Prov_{safe_doc_id}_{safe_prov}")
            prov.provisionCode = [prov_id]
            doc.containsProvision.append(prov)

            obligation = onto.Procedure(f"Obl_{safe_doc_id}_{safe_prov}")
            prov.createsObligation.append(obligation)
            obligation.derivedFromProvision.append(prov)
            obligation.isImpactful = [True]

            # 1. Subjects (MẢNG — nhiều chủ thể)
            for i, subj in enumerate(rec.get("subjects", [])):
                subj_std = subj.get("standard")
                subj_raw = subj.get("raw")
                if subj_std:
                    subj_cls = getattr(onto, subj_std, None)
                    if subj_cls is not None:
                        name_str = safe_name(subj_raw) if subj_raw else f"{safe_doc_id}_{safe_prov}_{i}"
                        subj_inst = subj_cls(f"Subj_{name_str}")
                        obligation.hasSubject.append(subj_inst)
                    else:
                        print(f" Cảnh báo: Lớp Subject '{subj_std}' không có trong ontology.")
            
            # 2. Actions (MẢNG — nhiều hành động)
            for i, act in enumerate(rec.get("actions", [])):
                std = act.get("standard")
                if std:
                    cls = getattr(onto, std, None)
                    if cls is not None:
                        inst = cls(f"Act_{safe_doc_id}_{safe_prov}_{i}")
                        obligation.hasAction.append(inst)
                    else:
                        print(f" Cảnh báo: Lớp Action '{std}' không có trong ontology.")
            
            # 3. Frequency
            freq_std = rec.get("frequency_standard") or "OneTimeFrequency"
            if freq_std:
                freq_cls = getattr(onto, freq_std, None)
                if freq_cls is not None:
                    freq_inst = freq_cls(f"Freq_{safe_doc_id}_{safe_prov}")
                    freq_inst.frequencyPerYear = [FREQ_PER_YEAR.get(freq_std, 1.0)]
                    obligation.hasFrequency.append(freq_inst)
                else:
                    print(f" Cảnh báo: Lớp Frequency '{freq_std}' không có trong ontology.")

            doc_name = rec.get("document")
            if doc_name:
                doc_inst = onto.Document(f"Doc_{safe_name(doc_name)}")
                obligation.usesDocument.append(doc_inst)

            for sm in rec.get("submission_methods_standard", []):
                if sm:
                    sm_inst = onto.SubmissionMethod(f"SM_{safe_name(sm)}")
                    obligation.hasSubmissionMethod.append(sm_inst)

    onto.save(file=str(OUTPUT_OWL), format="rdfxml")
    print(f" Đã lưu KG thô: {OUTPUT_OWL}")

def main():
    onto = create_ontology()
    build_instances(onto)

if __name__ == "__main__":
    main()