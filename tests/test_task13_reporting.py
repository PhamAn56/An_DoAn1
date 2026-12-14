"""Task 13 — SPARQL Query, Cost Traceability, Graph Explorer & Reporting Tests (30 scenarios).

Clearly separates:
- Actual Pilot tests (on tmp/task12_cost_engine_pilot_02/ for V1_ND135, V2_ND58_PRE, V3_ND58_POST243)
- Synthetic fixture tests (integrity failures, missing links, No Cost, KG-native fee/frequency,
  CSV formula injection, multi-version rejection, no-overwrite).
"""
from __future__ import annotations

import csv
from decimal import Decimal
import json
from pathlib import Path
import sys
import tempfile
import unittest

from owlready2 import World
from rdflib import Graph, Namespace

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.cost_engine import (
    BASIS_ANNUAL_PER_ENTITY,
    CalculationRequest,
    CostEngineService,
    MODE_PRODUCTION,
    ParameterConfiguration,
    RESULT_INSUFFICIENT_DATA,
    RESULT_NO_COST,
    RESULT_PARTIAL,
)
from src.cost_engine.engine import sha256_file
from src.reporting import (
    ReportInputRef,
    ReportIntegrityError,
    ReportingService,
    SPARQLQueryService,
    sanitize_csv_cell,
)
from tests.test_task12_cost_engine import _build_synthetic_confirmed_kg

CCES_NS = Namespace("https://example.org/cces/ontology#")
CALC_PILOT_DIR = PROJECT_ROOT / "tmp" / "task12_cost_engine_pilot_02"
INF_PILOT_DIR = PROJECT_ROOT / "tmp" / "task11_inferred_kg_pilot_03"


def _load_pilot_ref(version_id: str) -> ReportInputRef:
    ver_dir = CALC_PILOT_DIR / version_id
    sum_p = sorted(ver_dir.glob(f"calculation_summary_{version_id}_*.json"))[-1]
    sum_obj = json.loads(sum_p.read_text(encoding="utf-8"))
    return ReportInputRef(
        calculated_owl_path=ver_dir / sum_obj["calculated_owl_file"],
        calculation_summary_path=sum_p,
        version_id=version_id,
        calculation_run_id=sum_obj["calculation_run_id"],
        analysis_run_id=sum_obj["analysis_run_id"],
        parameter_config_id=sum_obj["parameter_config_id"],
        knowledge_revision_id=sum_obj.get("knowledge_revision_id"),
        classification_diagnostics_path=INF_PILOT_DIR / version_id / f"classification_diagnostics_{version_id}.json",
    )


class TestTask13ReportingAndTraceability(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.service = ReportingService()
        cls.ref_v1 = _load_pilot_ref("V1_ND135")
        cls.ref_v2 = _load_pilot_ref("V2_ND58_PRE")
        cls.ref_v3 = _load_pilot_ref("V3_ND58_POST243")

    # 1–5. Valid snapshot hash + rejection of invalid hash, CalculationRun, version, param snapshot hash
    def test_01_input_integrity_and_rejection_cases(self):
        rep = self.service.generate_report(self.ref_v1)
        self.assertEqual(rep["report_metadata"]["version_id"], "V1_ND135")

        # Version mismatch
        bad_ver = ReportInputRef(**{**self.ref_v1.__dict__, "version_id": "V2_ND58_PRE"})
        with self.assertRaises(ReportIntegrityError):
            self.service.generate_report(bad_ver)

        # CalculationRun mismatch
        bad_run = ReportInputRef(**{**self.ref_v1.__dict__, "calculation_run_id": "WRONG_RUN"})
        with self.assertRaises(ReportIntegrityError):
            self.service.generate_report(bad_run)

        # Tampered OWL hash or parameter_config_snapshot_sha256
        with tempfile.TemporaryDirectory() as tmp:
            sum_obj = json.loads(Path(self.ref_v1.calculation_summary_path).read_text(encoding="utf-8"))
            bad_owl_sum = Path(tmp) / "bad_owl_sum.json"
            sum_obj_1 = dict(sum_obj, calculated_owl_sha256="0" * 64)
            bad_owl_sum.write_text(json.dumps(sum_obj_1), encoding="utf-8")
            with self.assertRaises(ReportIntegrityError):
                self.service.generate_report(
                    ReportInputRef(**{**self.ref_v1.__dict__, "calculation_summary_path": bad_owl_sum})
                )

            bad_cfg_sum = Path(tmp) / "bad_cfg_sum.json"
            sum_obj_2 = dict(sum_obj, parameter_config_snapshot_sha256="f" * 64)
            bad_cfg_sum.write_text(json.dumps(sum_obj_2), encoding="utf-8")
            with self.assertRaises(ReportIntegrityError):
                self.service.generate_report(
                    ReportInputRef(**{**self.ref_v1.__dict__, "calculation_summary_path": bad_cfg_sum})
                )

    # 6–12, 15, 17–21, 30. Actual Pilot SPARQL queries, full traceability on all 3 estimates, preview & non-aggregatable
    def test_02_actual_pilot_sparql_traceability_and_reporting(self):
        # V1_ND135: 1 estimate (320,000 VND), ALLOCATION_REQUIRED, complete trace
        provs_v1 = self.service.query_provisions(self.ref_v1, provision_code="2.7.6.0")
        self.assertEqual(len(provs_v1), 1)
        comps_v1 = self.service.query_cost_components(self.ref_v1, cost_type="AdministrativeCost")
        self.assertEqual(len(comps_v1), 1)

        rep_v1 = self.service.generate_report(self.ref_v1)
        self.assertTrue(rep_v1["report_metadata"]["is_preview_unconfirmed"])
        self.assertEqual(rep_v1["report_metadata"]["result_status"], RESULT_PARTIAL)
        self.assertEqual(len(rep_v1["cost_estimates"]), 1)
        est_v1 = rep_v1["cost_estimates"][0]
        self.assertEqual(est_v1["amount"], "320000")
        self.assertTrue(est_v1["trace_complete"])
        self.assertEqual(est_v1["missing_links"], [])
        self.assertTrue(len(est_v1["parameters_used"]) >= 4)
        self.assertIn("320000", est_v1["formula"])
        self.assertTrue(len(rep_v1["shared_basis_allocation_warnings"]) >= 1)

        # Direct trace_cost_estimate call
        traced_v1 = self.service.trace_cost_estimate(self.ref_v1, est_v1["estimate_uri"])
        self.assertEqual(traced_v1["legal_provision"]["provision_code"], "2.7.6.0")
        self.assertEqual(traced_v1["regulatory_document"]["document_number"], "135/2024/NĐ-CP")

        # V2_ND58_PRE: Insufficient Data (NOT 0 VND, NOT No Cost)
        rep_v2 = self.service.generate_report(self.ref_v2)
        self.assertEqual(rep_v2["report_metadata"]["result_status"], RESULT_INSUFFICIENT_DATA)
        self.assertEqual(len(rep_v2["cost_estimates"]), 0)
        self.assertTrue(rep_v2["report_metadata"]["is_preview_unconfirmed"])

        # V3_ND58_POST243: 2 separate estimates (180,000 & 480,000), NOT summed into 660,000
        rep_v3 = self.service.generate_report(self.ref_v3)
        self.assertEqual(rep_v3["report_metadata"]["result_status"], RESULT_PARTIAL)
        self.assertEqual(len(rep_v3["cost_estimates"]), 2)
        amounts_v3 = sorted(e["amount"] for e in rep_v3["cost_estimates"])
        self.assertEqual(amounts_v3, ["180000", "480000"])
        self.assertTrue(all(e["trace_complete"] for e in rep_v3["cost_estimates"]))
        self.assertEqual(rep_v3["aggregation"]["comparable_subtotals"], {})
        self.assertEqual(len(rep_v3["aggregation"]["non_aggregatable_estimates"]), 2)

    # 13, 16. Synthetic: KG-native fee & frequency provenance + confirmed No Cost semantics
    def test_03_synthetic_kg_native_provenance_and_confirmed_no_cost(self):
        engine = CostEngineService()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            # KG-native fee & frequency
            owl_p, meta_p, diag_p, side_p, _ = _build_synthetic_confirmed_kg(
                tmp_p / "in_fee",
                components_spec=[{"key": "fee", "cost_class": "FeeCost", "official_fee_vnd": Decimal("500000")}],
                confirmed=True,
                scope_complete=True,
                kg_frequency_per_year=Decimal("2.0"),
            )
            calc_res = engine.calculate(
                CalculationRequest(
                    inferred_owl_path=owl_p,
                    inferred_metadata_path=meta_p,
                    diagnostics_path=diag_p,
                    sidecar_path=side_p,
                    parameter_config=ParameterConfiguration("cfg_f", "V1_SYN"),
                    calculation_run_id="r_fee",
                    output_dir=tmp_p / "out_fee",
                    mode=MODE_PRODUCTION,
                    requested_basis=BASIS_ANNUAL_PER_ENTITY,
                    knowledge_revision_id="kr_f",
                )
            )
            ref = ReportInputRef(
                calculated_owl_path=calc_res.calculated_owl_path,
                calculation_summary_path=calc_res.summary_path,
                version_id="V1_SYN",
                calculation_run_id="r_fee",
                analysis_run_id="syn_ar_V1_SYN",
                parameter_config_id="cfg_f",
                knowledge_revision_id="kr_f",
            )
            rep = self.service.generate_report(ref)
            self.assertFalse(rep["report_metadata"]["is_preview_unconfirmed"])
            est = rep["cost_estimates"][0]
            self.assertEqual(est["amount"], "1000000")
            keys = {p["key"]: p for p in est["parameters_used"]}
            self.assertEqual(keys["officialFeeVND"]["source_type"], "KG_ASSERTED")
            self.assertEqual(keys["frequency_per_year"]["source_type"], "KG_ASSERTED")

            # Confirmed No Cost
            nc_owl, nc_meta, nc_diag, nc_side, _ = _build_synthetic_confirmed_kg(
                tmp_p / "in_nc",
                components_spec=[],
                confirmed=True,
                scope_complete=True,
                explicit_no_cost_verified=True,
            )
            nc_res = engine.calculate(
                CalculationRequest(
                    inferred_owl_path=nc_owl,
                    inferred_metadata_path=nc_meta,
                    diagnostics_path=nc_diag,
                    sidecar_path=nc_side,
                    parameter_config=ParameterConfiguration("cfg_nc", "V1_SYN"),
                    calculation_run_id="r_nc",
                    output_dir=tmp_p / "out_nc",
                    mode=MODE_PRODUCTION,
                    knowledge_revision_id="kr_nc",
                )
            )
            nc_ref = ReportInputRef(
                calculated_owl_path=nc_res.calculated_owl_path,
                calculation_summary_path=nc_res.summary_path,
                version_id="V1_SYN",
                calculation_run_id="r_nc",
                analysis_run_id="syn_ar_V1_SYN",
                parameter_config_id="cfg_nc",
                knowledge_revision_id="kr_nc",
            )
            nc_rep = self.service.generate_report(nc_ref)
            self.assertEqual(nc_rep["report_metadata"]["result_status"], RESULT_NO_COST)

    # 14. Synthetic: Missing links diagnostics reported honestly
    def test_04_missing_links_diagnostics_detected(self):
        g = Graph()
        est = CCES_NS.Est_Orphan
        g.add((est, Namespace("http://www.w3.org/1999/02/22-rdf-syntax-ns#").type, CCES_NS.CostEstimate))
        trace = SPARQLQueryService(g).trace_cost_estimate(str(est))
        self.assertFalse(trace["trace_complete"])
        self.assertTrue(len(trace["missing_links"]) >= 4)

    # 22–24. Cytoscape.js Graph Explorer: unique nodes, unique edges, zero dangling edges, root subgraph
    def test_05_graph_explorer_uniqueness_and_no_dangling_edges(self):
        for ref in (self.ref_v1, self.ref_v2, self.ref_v3):
            payload = self.service.build_subgraph(ref)
            node_ids = [n["id"] for n in payload["nodes"]]
            edge_ids = [e["id"] for e in payload["edges"]]
            self.assertEqual(len(node_ids), len(set(node_ids)))
            self.assertEqual(len(edge_ids), len(set(edge_ids)))
            node_set = set(node_ids)
            for e in payload["edges"]:
                self.assertIn(e["source"], node_set)
                self.assertIn(e["target"], node_set)

        # Subgraph rooted at actual CostEstimate URI in V1_ND135
        rep_v1 = self.service.generate_report(self.ref_v1)
        est_uri = rep_v1["cost_estimates"][0]["estimate_uri"]
        sub = self.service.build_subgraph(self.ref_v1, root_uri=est_uri)
        sub_ids = {n["id"] for n in sub["nodes"]}
        self.assertIn(est_uri, sub_ids)
        self.assertIn(rep_v1["cost_estimates"][0]["legal_provision"]["uri"], sub_ids)

    # 25–29. JSON & UTF-8 CSV export, CSV formula-injection safety, no overwrite, no OWL mutation
    def test_06_export_json_csv_injection_safety_and_immutability(self):
        self.assertEqual(sanitize_csv_cell("=CMD|'/C calc'!A0"), "'=CMD|'/C calc'!A0")
        self.assertEqual(sanitize_csv_cell("+SUM(A1:A2)"), "'+SUM(A1:A2)")
        self.assertEqual(sanitize_csv_cell("-100"), "'-100")
        self.assertEqual(sanitize_csv_cell("@HYPERLINK"), "'@HYPERLINK")
        self.assertEqual(sanitize_csv_cell("Điều 7 NĐ 135"), "Điều 7 NĐ 135")

        before_sha = sha256_file(Path(self.ref_v3.calculated_owl_path))
        rep_v3 = self.service.generate_report(self.ref_v3)
        graph_v3 = self.service.build_subgraph(self.ref_v3)
        with tempfile.TemporaryDirectory() as tmp:
            paths = self.service.export_report(rep_v3, Path(tmp), graph_payload=graph_v3)
            self.assertTrue(paths["json_report"].is_file())
            self.assertTrue(paths["csv_estimates"].is_file())
            self.assertTrue(paths["graph_json"].is_file())

            with paths["csv_estimates"].open("r", encoding="utf-8-sig", newline="") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 2)
            self.assertEqual(sorted(r["amount"] for r in rows), ["180000", "480000"])

            # Refuse overwrite of previous export
            with self.assertRaises(FileExistsError):
                self.service.export_report(rep_v3, Path(tmp), graph_payload=graph_v3)

        self.assertEqual(sha256_file(Path(self.ref_v3.calculated_owl_path)), before_sha)


if __name__ == "__main__":
    unittest.main(verbosity=2)
