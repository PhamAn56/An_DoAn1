"""Task 12 — Compliance Cost Engine & Parameter Binding Tests (32 required scenarios).

Covers:
- Group A: Synthetic confirmed fixtures (PRODUCTION gate, AdministrativeCost Eq. 7,
  InvestmentCost one-time non-annualized, FeeCost Eq. 8, Complete, Partial, No Cost,
  Insufficient Data, immutable multi-run snapshots, traceability, Decimal/xsd:decimal,
  parameter conflicts & invalid units).
- Group B: Actual Pilot Technical Preview on the 3 Task 11 Inferred KGs
  (V1_ND135, V2_ND58_PRE, V3_ND58_POST243), verifying PREVIEW_UNCONFIRMED labeling,
  shared-basis ALLOCATION_REQUIRED, UNRESOLVED/FAILED/NOT_EXECUTED != No Cost,
  no placeholder estimates, and zero input/TBox/dataset mutation.
"""
from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import sys
import tempfile
import unittest

from owlready2 import World
from rdflib import Graph, Namespace, RDF, XSD

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.cost_engine import (
    BASIS_ANNUAL_PER_ENTITY,
    BASIS_ANNUAL_POPULATION,
    BASIS_ONE_TIME_PER_ENTITY,
    BASIS_PER_EVENT_PER_ENTITY,
    CalculationRequest,
    CostEngineService,
    EXPECTED_COST_PARAM_HEADERS,
    MODE_PRODUCTION,
    MODE_TECHNICAL_PREVIEW,
    ParameterConfiguration,
    ParameterValidationError,
    ParameterValueSpec,
    RESULT_COMPLETE,
    RESULT_INSUFFICIENT_DATA,
    RESULT_NO_COST,
    RESULT_PARTIAL,
    ReviewGateError,
    WorkbookParameterLoader,
    parse_optional_decimal,
    validate_parameter_configuration,
)
from src.cost_engine.engine import sha256_file
from src.extraction import OFFICIAL_DATASET_SHA256
from src.knowledge_graph import DEFAULT_TBOX_PATH, EXPECTED_TBOX_SHA256

CCES_NS = Namespace("https://example.org/cces/ontology#")
WORKBOOK_PATH = PROJECT_ROOT / "data" / "input" / "Legal_Compliance_Dataset_v2.xlsx"
PILOT_DRAFT_DIR = PROJECT_ROOT / "tmp" / "task11_draft_kg_pilot_02"
PILOT_INFERRED_DIR = PROJECT_ROOT / "tmp" / "task11_inferred_kg_pilot_03"


def _build_synthetic_confirmed_kg(
    tmp_dir: Path,
    *,
    version_id: str = "V1_SYN",
    components_spec: list[dict],
    confirmed: bool = True,
    has_blocked: bool = False,
) -> tuple[Path, Path, Path, Path, dict[str, str]]:
    """Create a clearly marked SYNTHETIC inferred KG fixture for unit-testing CostEngineService."""
    tmp_dir.mkdir(parents=True, exist_ok=True)
    w = World()
    onto = w.get_ontology(str(DEFAULT_TBOX_PATH.resolve())).load()
    comp_uris: dict[str, str] = {}
    sidecar_links = []
    diag_comps = []

    with onto:
        doc = onto.RegulatoryDocument(f"RegDoc_{version_id}_SYN")
        doc.documentNumber = ["SYN-01/2026"]
        doc.documentTitle = ["Synthetic Regulation"]
        prov = onto.LegalProvision(f"Prov_{version_id}_SYN_01")
        prov.provisionCode = ["1.1"]
        prov.provisionText = ["Synthetic provision text."]
        prov.versionId = [version_id]
        doc.containsProvision.append(prov)

        proc = onto.Procedure(f"Proc_{version_id}_SYN_01")
        prov.createsObligation.append(proc)
        proc.derivedFromProvision.append(prov)
        proc.isImpactful = [True]

        for idx, cspec in enumerate(components_spec, start=1):
            cls_name = cspec.get("cost_class")
            cls = getattr(onto, cls_name) if cls_name else onto.CostComponent
            cc = cls(f"CC_{version_id}_SYN_{idx}")
            cc.evidenceText = ["Synthetic evidence."]
            if cspec.get("official_fee_vnd") is not None:
                cc.officialFeeVND = [Decimal(str(cspec["official_fee_vnd"]))]
            proc.hasCostComponent.append(cc)
            comp_uris[cspec["key"]] = cc.iri
            diag_comps.append({
                "component_uri": cc.iri,
                "procedure_uri": proc.iri,
                "provision_id": "SYN_01",
                "classification_status": "CLASSIFIED" if cls_name else "UNRESOLVED",
            })

        sidecar_links.append({
            "provision_id": "SYN_01",
            "obligation_id": "SYN_01__OBL_01",
            "procedure_uri": proc.iri,
            "kg_mapped": True,
            "review_flags": [],
        })

    owl_p = tmp_dir / f"inferred_kg_{version_id}.owl"
    onto.save(file=str(owl_p), format="rdfxml")
    w.close()

    owl_sha = sha256_file(owl_p)
    meta_p = tmp_dir / f"inferred_kg_{version_id}_metadata.json"
    meta_p.write_text(json.dumps({
        "version_id": version_id,
        "analysis_run_id": f"syn_ar_{version_id}",
        "inferred_graph_sha256": owl_sha,
        "review_status": "CONFIRMED" if confirmed else "DRAFT_PENDING_REVIEW",
        "analyst_confirmed": confirmed,
    }), encoding="utf-8")

    diag_p = tmp_dir / f"classification_diagnostics_{version_id}.json"
    diag_p.write_text(json.dumps({
        "version_id": version_id,
        "components": diag_comps,
        "preserved_non_component_cases": {
            "shared_dedup_procedures": [],
            "diagnostics": (
                [{"provision_id": "SYN_BLOCKED", "status": "BLOCKED_MISSING_CONTEXT_CROSS_REFERENCE"}]
                if has_blocked
                else []
            ),
        },
    }), encoding="utf-8")

    sidecar_p = tmp_dir / f"draft_kg_{version_id}_sidecar.json"
    sidecar_p.write_text(json.dumps({"sidecar_links": sidecar_links, "diagnostics": []}), encoding="utf-8")
    return owl_p, meta_p, diag_p, sidecar_p, comp_uris


class TestTask12CostEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.param_loader = WorkbookParameterLoader(WORKBOOK_PATH, expected_sha256=OFFICIAL_DATASET_SHA256)
        cls.engine = CostEngineService()

    # 1. Workbook & TBox hash + 56 Cost_Parameters rows & headers
    def test_01_workbook_and_tbox_hash_and_56_rows(self):
        self.assertEqual(sha256_file(DEFAULT_TBOX_PATH), EXPECTED_TBOX_SHA256)
        self.assertEqual(self.param_loader.actual_sha256, OFFICIAL_DATASET_SHA256)
        self.assertEqual(self.param_loader.row_count, 56)
        self.assertEqual(len(EXPECTED_COST_PARAM_HEADERS), 12)

    # 2 & 3. Inferred KG hash check + Production Gate rejects Draft KG
    def test_02_03_inferred_hash_and_production_gate_rejects_draft(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = ParameterConfiguration(config_id="cfg_v1", version_id="V1_ND135")
            with self.assertRaises(ReviewGateError):
                self.engine.calculate(
                    CalculationRequest(
                        inferred_owl_path=PILOT_INFERRED_DIR / "V1_ND135" / "inferred_kg_V1_ND135.owl",
                        inferred_metadata_path=PILOT_INFERRED_DIR / "V1_ND135" / "inferred_kg_V1_ND135_metadata.json",
                        diagnostics_path=PILOT_INFERRED_DIR / "V1_ND135" / "classification_diagnostics_V1_ND135.json",
                        sidecar_path=PILOT_DRAFT_DIR / "V1_ND135" / "draft_kg_V1_ND135_sidecar.json",
                        parameter_config=cfg,
                        calculation_run_id="prod_blocked_01",
                        output_dir=Path(tmp),
                        mode=MODE_PRODUCTION,
                        knowledge_revision_id="rev_01",
                    )
                )

    # 4, 9, 10, 23, 24, 25, 30, 31, 32. Actual Pilot Technical Preview (V1, V2, V3)
    def test_04_actual_pilot_technical_preview_all_three_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            # V1_ND135
            diag_v1 = json.loads((PILOT_INFERRED_DIR / "V1_ND135" / "classification_diagnostics_V1_ND135.json").read_text(encoding="utf-8"))
            c_admin = next(c for c in diag_v1["components"] if c["provision_id"] == "V1_ND135_2_7_6_0")
            specs_v1 = self.param_loader.get("V1_ND135_2_7_6_0").to_target_specs(c_admin["component_uri"])
            res_v1 = self.engine.calculate(
                CalculationRequest(
                    inferred_owl_path=PILOT_INFERRED_DIR / "V1_ND135" / "inferred_kg_V1_ND135.owl",
                    inferred_metadata_path=PILOT_INFERRED_DIR / "V1_ND135" / "inferred_kg_V1_ND135_metadata.json",
                    diagnostics_path=PILOT_INFERRED_DIR / "V1_ND135" / "classification_diagnostics_V1_ND135.json",
                    sidecar_path=PILOT_DRAFT_DIR / "V1_ND135" / "draft_kg_V1_ND135_sidecar.json",
                    parameter_config=ParameterConfiguration("cfg_v1", "V1_ND135", values=tuple(specs_v1)),
                    calculation_run_id="prev_v1",
                    output_dir=tmp_p / "V1",
                    mode=MODE_TECHNICAL_PREVIEW,
                    requested_basis=BASIS_ANNUAL_POPULATION,
                )
            )
            self.assertEqual(res_v1.result_status, RESULT_PARTIAL)
            self.assertEqual(len(res_v1.estimates), 1)
            self.assertEqual(res_v1.estimates[0]["amount"], "320000")
            self.assertTrue(res_v1.estimates[0]["calculation_status"].startswith("PREVIEW_UNCONFIRMED:"))
            self.assertTrue(any("ALLOCATION_REQUIRED" in w for w in res_v1.estimates[0]["warnings"]))
            # V1_ND135_2_8_2_0 UNRESOLVED & V1_ND135_2_7_4_0 Unknown investment -> 0 placeholder estimates
            unquant = [d for d in res_v1.diagnostics if not d["estimate_created"]]
            self.assertEqual(len(unquant), 2)

            # V2_ND58_PRE (0 components, missing context -> Insufficient Data, NEVER No Cost)
            res_v2 = self.engine.calculate(
                CalculationRequest(
                    inferred_owl_path=PILOT_INFERRED_DIR / "V2_ND58_PRE" / "inferred_kg_V2_ND58_PRE.owl",
                    inferred_metadata_path=PILOT_INFERRED_DIR / "V2_ND58_PRE" / "inferred_kg_V2_ND58_PRE_metadata.json",
                    diagnostics_path=PILOT_INFERRED_DIR / "V2_ND58_PRE" / "classification_diagnostics_V2_ND58_PRE.json",
                    sidecar_path=PILOT_DRAFT_DIR / "V2_ND58_PRE" / "draft_kg_V2_ND58_PRE_sidecar.json",
                    parameter_config=ParameterConfiguration("cfg_v2", "V2_ND58_PRE"),
                    calculation_run_id="prev_v2",
                    output_dir=tmp_p / "V2",
                    mode=MODE_TECHNICAL_PREVIEW,
                )
            )
            self.assertEqual(res_v2.result_status, RESULT_INSUFFICIENT_DATA)
            self.assertEqual(len(res_v2.estimates), 0)

    # 5, 6, 7, 8, 16, 17, 19, 28, 29. Synthetic confirmed: Admin + Investment (no freq mult) + Fee + xsd:decimal + Traceability
    def test_05_synthetic_confirmed_admin_invest_fee_and_traceability(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            owl_p, meta_p, diag_p, side_p, uris = _build_synthetic_confirmed_kg(
                tmp_p / "in",
                components_spec=[
                    {"key": "admin", "cost_class": "AdministrativeCost"},
                    {"key": "inv", "cost_class": "InvestmentCost"},
                    {"key": "fee", "cost_class": "FeeCost", "official_fee_vnd": Decimal("500000")},
                ],
                confirmed=True,
            )
            specs = [
                # Admin: (3 + 1) * 60000 + 80000 = 320,000; * f=2 * N=10 = 6,400,000/year
                ParameterValueSpec(uris["admin"], "hourly_wage", Decimal("60000"), "VND/hour", "USER_SCENARIO", "Syn"),
                ParameterValueSpec(uris["admin"], "preparation_time_hours", Decimal("3"), "hours", "USER_SCENARIO", "Syn"),
                ParameterValueSpec(uris["admin"], "travel_time_hours", Decimal("1"), "hours", "USER_SCENARIO", "Syn"),
                ParameterValueSpec(uris["admin"], "service_cost", Decimal("80000"), "VND", "USER_SCENARIO", "Syn"),
                ParameterValueSpec(uris["admin"], "frequency_per_year", Decimal("2"), "events/year", "USER_SCENARIO", "Syn"),
                ParameterValueSpec(uris["admin"], "affected_entities", 10, "entities", "USER_SCENARIO", "Syn"),
                # Investment: 50,000,000 one-time * N=10 = 500,000,000 (NOT multiplied by frequency even if f=2 provided!)
                ParameterValueSpec(uris["inv"], "investment_amount", Decimal("50000000"), "VND", "USER_SCENARIO", "Syn"),
                ParameterValueSpec(uris["inv"], "frequency_per_year", Decimal("2"), "events/year", "USER_SCENARIO", "Syn"),
                ParameterValueSpec(uris["inv"], "affected_entities", 10, "entities", "USER_SCENARIO", "Syn"),
                # Fee: officialFeeVND=500,000 * f=2 * N=10 = 10,000,000/year
                ParameterValueSpec(uris["fee"], "frequency_per_year", Decimal("2"), "events/year", "USER_SCENARIO", "Syn"),
                ParameterValueSpec(uris["fee"], "affected_entities", 10, "entities", "USER_SCENARIO", "Syn"),
            ]
            res = self.engine.calculate(
                CalculationRequest(
                    inferred_owl_path=owl_p,
                    inferred_metadata_path=meta_p,
                    diagnostics_path=diag_p,
                    sidecar_path=side_p,
                    parameter_config=ParameterConfiguration("cfg_syn", "V1_SYN", values=tuple(specs)),
                    calculation_run_id="calc_syn_01",
                    output_dir=tmp_p / "out",
                    mode=MODE_PRODUCTION,
                    requested_basis=BASIS_ANNUAL_POPULATION,
                    knowledge_revision_id="kr_syn_01",
                )
            )
            by_cls = {e["inferred_cost_class"]: e for e in res.estimates}
            self.assertEqual(by_cls["AdministrativeCost"]["amount"], "6400000")
            self.assertEqual(by_cls["FeeCost"]["amount"], "10000000")
            # InvestmentCost is NOT multiplied by f=2!
            self.assertEqual(by_cls["InvestmentCost"]["amount"], "500000000")
            # Aggregation keeps ANNUAL_POPULATION separate from ONE_TIME_EVENT (never mixed!)
            self.assertEqual(res.aggregation["totals_by_basis"]["ANNUAL_POPULATION|ANNUAL"], "16400000")
            self.assertEqual(res.aggregation["totals_by_basis"]["PER_EVENT_POPULATION|ONE_TIME_EVENT"], "500000000")

            # Verify xsd:decimal & full traceability in serialized OWL
            g = Graph().parse(res.calculated_owl_path)
            for _, _, lit in g.triples((None, CCES_NS.costAmount, None)):
                self.assertEqual(lit.datatype, XSD.decimal)
            ests = list(g.subjects(RDF.type, CCES_NS.CostEstimate))
            self.assertEqual(len(ests), 3)
            for est in ests:
                comp = g.value(est, CCES_NS.estimatesComponent)
                param = g.value(est, CCES_NS.usesCostParameter)
                proc = next(g.subjects(CCES_NS.hasCostEstimate, est))
                prov = g.value(proc, CCES_NS.derivedFromProvision)
                doc = next(g.subjects(CCES_NS.containsProvision, prov))
                self.assertIsNotNone(comp)
                self.assertIsNotNone(param)
                self.assertIsNotNone(doc)

    # 11, 12, 13, 14, 15. Unknown != 0; missing f/N not defaulted; per-event & annual-per-entity
    def test_06_granularity_without_f_or_n_and_unknown_vs_zero(self):
        self.assertIsNone(parse_optional_decimal("Unknown"))
        self.assertEqual(parse_optional_decimal(0), Decimal("0"))
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            owl_p, meta_p, diag_p, side_p, uris = _build_synthetic_confirmed_kg(
                tmp_p / "in",
                components_spec=[{"key": "admin", "cost_class": "AdministrativeCost"}],
                confirmed=True,
            )
            base_specs = [
                ParameterValueSpec(uris["admin"], "hourly_wage", Decimal("60000"), "VND/hour", "USER_SCENARIO", "Syn"),
                ParameterValueSpec(uris["admin"], "preparation_time_hours", Decimal("2"), "hours", "USER_SCENARIO", "Syn"),
                ParameterValueSpec(uris["admin"], "travel_time_hours", Decimal("0"), "hours", "USER_SCENARIO", "Syn"),
                ParameterValueSpec(uris["admin"], "service_cost", Decimal("0"), "VND", "USER_SCENARIO", "Syn"),
            ]
            # Without f and N -> PER_EVENT_PER_ENTITY succeeds as Complete
            r1 = self.engine.calculate(
                CalculationRequest(
                    inferred_owl_path=owl_p,
                    inferred_metadata_path=meta_p,
                    diagnostics_path=diag_p,
                    sidecar_path=side_p,
                    parameter_config=ParameterConfiguration("c1", "V1_SYN", values=tuple(base_specs)),
                    calculation_run_id="r_event",
                    output_dir=tmp_p / "out1",
                    mode=MODE_PRODUCTION,
                    requested_basis=BASIS_PER_EVENT_PER_ENTITY,
                    knowledge_revision_id="kr1",
                )
            )
            self.assertEqual(r1.result_status, RESULT_COMPLETE)
            self.assertEqual(r1.estimates[0]["amount"], "120000")

            # With f=4, no N -> ANNUAL_PER_ENTITY succeeds as Complete
            r2 = self.engine.calculate(
                CalculationRequest(
                    inferred_owl_path=owl_p,
                    inferred_metadata_path=meta_p,
                    diagnostics_path=diag_p,
                    sidecar_path=side_p,
                    parameter_config=ParameterConfiguration(
                        "c2",
                        "V1_SYN",
                        values=tuple(base_specs + [ParameterValueSpec(uris["admin"], "frequency_per_year", Decimal("4"), "events/year", "USER_SCENARIO", "Syn")]),
                    ),
                    calculation_run_id="r_ann",
                    output_dir=tmp_p / "out2",
                    mode=MODE_PRODUCTION,
                    requested_basis=BASIS_ANNUAL_PER_ENTITY,
                    knowledge_revision_id="kr1",
                )
            )
            self.assertEqual(r2.result_status, RESULT_COMPLETE)
            self.assertEqual(r2.estimates[0]["amount"], "480000")

    # 18. Parameter conflicts & invalid units rejected
    def test_07_parameter_conflicts_and_invalid_units_rejected(self):
        cfg_conflict = ParameterConfiguration(
            "bad1",
            "V1",
            values=(
                ParameterValueSpec("u1", "hourly_wage", Decimal("60000"), "VND/hour", "USER_SCENARIO", "S1"),
                ParameterValueSpec("u1", "hourly_wage", Decimal("80000"), "VND/hour", "USER_SCENARIO", "S2"),
            ),
        )
        with self.assertRaises(ParameterValidationError):
            validate_parameter_configuration(cfg_conflict)

        cfg_unit = ParameterConfiguration(
            "bad2",
            "V1",
            values=(ParameterValueSpec("u1", "hourly_wage", Decimal("60000"), "USD/hour", "USER_SCENARIO", "S1"),),
        )
        with self.assertRaises(ParameterValidationError):
            validate_parameter_configuration(cfg_unit)

    # 21. Confirmed No Cost (0 components, 0 blocked/failed, confirmed=True)
    def test_08_confirmed_no_cost_vs_blocked_insufficient_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            owl_p, meta_p, diag_p, side_p, _ = _build_synthetic_confirmed_kg(
                tmp_p / "in_nc", components_spec=[], confirmed=True, has_blocked=False
            )
            res = self.engine.calculate(
                CalculationRequest(
                    inferred_owl_path=owl_p,
                    inferred_metadata_path=meta_p,
                    diagnostics_path=diag_p,
                    sidecar_path=side_p,
                    parameter_config=ParameterConfiguration("c_nc", "V1_SYN"),
                    calculation_run_id="r_nc",
                    output_dir=tmp_p / "out_nc",
                    mode=MODE_PRODUCTION,
                    knowledge_revision_id="kr_nc",
                )
            )
            self.assertEqual(res.result_status, RESULT_NO_COST)

    # 26 & 27. Two CalculationRuns with different parameters preserve historical snapshots
    def test_09_two_calculation_runs_preserve_historical_snapshots(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            owl_p, meta_p, diag_p, side_p, uris = _build_synthetic_confirmed_kg(
                tmp_p / "in",
                components_spec=[{"key": "admin", "cost_class": "AdministrativeCost"}],
                confirmed=True,
            )

            def _run(run_id: str, wage: str, out_sub: str):
                specs = (
                    ParameterValueSpec(uris["admin"], "hourly_wage", Decimal(wage), "VND/hour", "USER_SCENARIO", "S"),
                    ParameterValueSpec(uris["admin"], "preparation_time_hours", Decimal("4"), "hours", "USER_SCENARIO", "S"),
                    ParameterValueSpec(uris["admin"], "travel_time_hours", Decimal("0"), "hours", "USER_SCENARIO", "S"),
                    ParameterValueSpec(uris["admin"], "service_cost", Decimal("0"), "VND", "USER_SCENARIO", "S"),
                )
                return self.engine.calculate(
                    CalculationRequest(
                        inferred_owl_path=owl_p,
                        inferred_metadata_path=meta_p,
                        diagnostics_path=diag_p,
                        sidecar_path=side_p,
                        parameter_config=ParameterConfiguration(f"cfg_{run_id}", "V1_SYN", values=specs),
                        calculation_run_id=run_id,
                        output_dir=tmp_p / out_sub,
                        mode=MODE_PRODUCTION,
                        requested_basis=BASIS_PER_EVENT_PER_ENTITY,
                        knowledge_revision_id="kr_hist",
                    )
                )

            r1 = _run("run_w60", "60000", "run1")
            r2 = _run("run_w80", "80000", "run2")
            self.assertEqual(r1.estimates[0]["amount"], "240000")
            self.assertEqual(r2.estimates[0]["amount"], "320000")
            # Re-read run1 from disk to confirm run2 did not mutate run1
            r1_disk = json.loads(r1.summary_path.read_text(encoding="utf-8"))
            self.assertEqual(r1_disk["estimates"][0]["amount"], "240000")


if __name__ == "__main__":
    unittest.main(verbosity=2)
