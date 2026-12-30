"""Task 11 — SWRL Reasoning Integration & Regression Tests (20 required scenarios).

Uses Actual Pellet 2.3.1 (owlready2.sync_reasoner_pellet) on:
- The 3 actual pilot inferred KG snapshots in tmp/task11_inferred_kg_pilot_03/
- Dedicated synthetic fixtures for C03 (FeeCost with officialFeeVND > 0) and
  disjointness conflict (REJECTED_INCONSISTENT).
Does NOT call Gemini API or modify TBox/Dataset/Asserted snapshots.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

from owlready2 import World
from rdflib import Graph, Namespace, OWL, RDF

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.extraction import DatasetLoader, OFFICIAL_DATASET_SHA256
from src.knowledge_graph import (
    DEFAULT_TBOX_PATH,
    EXPECTED_TBOX_SHA256,
    build_draft_kg_for_version,
)
from src.knowledge_graph.builder import sha256_file
from src.reasoning import (
    COST_SUBCLASSES,
    ReasoningService,
    STATUS_CLASSIFIED,
    STATUS_REJECTED_INCONSISTENT,
    STATUS_UNRESOLVED,
)

CCES_NS = Namespace("https://example.org/cces/ontology#")
WORKBOOK_PATH = PROJECT_ROOT / "data" / "input" / "Legal_Compliance_Dataset_v2.xlsx"
PILOT_DRAFT_DIR = PROJECT_ROOT / "tmp" / "task11_draft_kg_pilot_02"
PILOT_INFERRED_DIR = PROJECT_ROOT / "tmp" / "task11_inferred_kg_pilot_03"


def _make_norm_record(
    *,
    prov_id: str,
    doc_id: str,
    version_id: str,
    run_id: str,
    ext_run_id: str,
    src_hash: str,
    obligations: list[dict],
) -> dict:
    return {
        "metadata": {
            "document_id": doc_id,
            "version_id": version_id,
            "provision_id": prov_id,
            "provision_code": "1.0.0",
            "legal_reference": "Synthetic Test Ref",
            "provision_status": "Active",
            "analysis_run_id": run_id,
            "extraction_run_id": ext_run_id,
            "prompt_version": "cces_extract_v1.0.0",
            "schema_version": "1.0.0",
            "model_name": "synthetic-fixture",
            "actual_model": "synthetic-fixture",
            "source_text_hash": src_hash,
        },
        "validation_status": "VALID",
        "validation_errors": [],
        "validation_warnings": [],
        "extraction": {
            "is_compliance_cost": True,
            "justification": "Synthetic fixture for Pellet C03/inconsistency verification.",
            "needs_context": False,
            "cross_references": [],
            "obligations": obligations,
        },
    }


class TestTask11SWRLReasoning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.loader = DatasetLoader(WORKBOOK_PATH, expected_sha256=OFFICIAL_DATASET_SHA256)
        cls.service = ReasoningService()
        cls.versions = ("V1_ND135", "V2_ND58_PRE", "V3_ND58_POST243")
        cls.inferred_graphs = {
            v: Graph().parse(PILOT_INFERRED_DIR / v / f"inferred_kg_{v}.owl")
            for v in cls.versions
        }
        cls.diagnostics = {
            v: json.loads((PILOT_INFERRED_DIR / v / f"classification_diagnostics_{v}.json").read_text(encoding="utf-8"))
            for v in cls.versions
        }
        cls.metadata = {
            v: json.loads((PILOT_INFERRED_DIR / v / f"inferred_kg_{v}_metadata.json").read_text(encoding="utf-8"))
            for v in cls.versions
        }

    # 1. Load TBox & namespace
    def test_01_tbox_and_namespace(self):
        self.assertEqual(sha256_file(DEFAULT_TBOX_PATH), EXPECTED_TBOX_SHA256)
        for v, g in self.inferred_graphs.items():
            versions = {str(o) for o in g.objects(None, OWL.versionInfo)}
            self.assertIn("1.0.0", versions)
            for s, p, o in g:
                for term in (s, p, o):
                    self.assertNotIn("viecce.owl", str(term))

    # 2. Asserted snapshot hashes verified
    def test_02_asserted_snapshot_hashes(self):
        for v in self.versions:
            draft_owl = PILOT_DRAFT_DIR / v / f"draft_kg_{v}.owl"
            self.assertEqual(sha256_file(draft_owl), self.metadata[v]["asserted_graph_sha256"])
            self.assertEqual(sha256_file(draft_owl), self.diagnostics[v]["asserted_snapshot_sha256"])

    # 3. Three version scopes isolated
    def test_03_three_isolated_version_scopes(self):
        for v, g in self.inferred_graphs.items():
            self.assertEqual({str(o) for o in g.objects(None, CCES_NS.versionId)}, {v})

    # 4. Actual Pellet C01 classification (AdministrativeCost)
    def test_04_actual_pellet_c01_administrative_cost(self):
        self.assertEqual(self.diagnostics["V1_ND135"]["counts"]["AdministrativeCost"], 1)
        self.assertEqual(self.diagnostics["V3_ND58_POST243"]["counts"]["AdministrativeCost"], 4)

    # 5. Actual Pellet C02 classification (InvestmentCost)
    def test_05_actual_pellet_c02_investment_cost(self):
        self.assertEqual(self.diagnostics["V1_ND135"]["counts"]["InvestmentCost"], 1)
        self.assertEqual(self.diagnostics["V3_ND58_POST243"]["counts"]["InvestmentCost"], 1)

    # 6. Actual Pellet C03 classification on synthetic fee fixture (pilot has no officialFeeVND)
    def test_06_actual_pellet_c03_fee_cost_on_fixture(self):
        prov = self.loader.get_provision("V1_ND135_2_8_2_0")
        rec = _make_norm_record(
            prov_id=prov.provision_id,
            doc_id=prov.document_id,
            version_id=prov.version_id,
            run_id="syn_c03_run",
            ext_run_id="syn_c03_ext",
            src_hash=prov.source_text_hash,
            obligations=[{
                "obligation_id": "V1_ND135_2_8_2_0__OBL_01",
                "subjects": [{"raw": "Tổ chức", "standard": "Organization"}],
                "actions": [{"raw": "đề nghị cấp giấy phép hoạt động điện lực", "standard": "FeePaymentAction"}],
                "frequency_raw": None,
                "frequency_standard": None,
                "documents": [],
                "submission_methods": [],
                "deadline": None,
                "legal_conditions": None,
                "official_fee_vnd": 1500000,
                "evidence_text": prov.provision_text,
                "is_compliance_cost": True,
                "actor_role": "REGULATED_ENTITY",
            }],
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            draft_res = build_draft_kg_for_version(
                version_id="V1_ND135",
                records=[rec],
                loader=self.loader,
                output_dir=tmp_path / "draft",
            )
            inf_res = self.service.reason_snapshot(
                asserted_owl_path=draft_res.owl_path,
                metadata_path=draft_res.metadata_path,
                sidecar_path=draft_res.sidecar_path,
                output_dir=tmp_path / "inferred",
            )
            self.assertEqual(inf_res.status, "SUCCEEDED")
            self.assertEqual(inf_res.counts["FeeCost"], 1)
            self.assertEqual(inf_res.counts["CLASSIFIED"], 1)

    # 7. Missing official fee does NOT trigger C03
    def test_07_missing_fee_does_not_trigger_c03(self):
        self.assertEqual(self.diagnostics["V1_ND135"]["counts"]["FeeCost"], 0)
        self.assertEqual(self.diagnostics["V3_ND58_POST243"]["counts"]["FeeCost"], 0)

    # 8. Actual pilot UNRESOLVED (V1_ND135_2_8_2_0)
    def test_08_actual_pilot_unresolved(self):
        self.assertEqual(self.diagnostics["V1_ND135"]["counts"]["UNRESOLVED"], 1)
        unresolved = [c for c in self.diagnostics["V1_ND135"]["components"] if c["classification_status"] == STATUS_UNRESOLVED]
        self.assertEqual(len(unresolved), 1)
        self.assertEqual(unresolved[0]["provision_id"], "V1_ND135_2_8_2_0")
        self.assertEqual(unresolved[0]["inferred_cost_classes"], [])

    # 9. Expected OWL disjointness inconsistency detection by Pellet on conflict fixture
    def test_09_pellet_inconsistency_detection_on_conflict_fixture(self):
        prov = self.loader.get_provision("V1_ND135_2_7_6_0")
        # Single obligation with BOTH InvestmentAction and Document -> mixed into one component by hand to test Pellet disjointness
        rec = _make_norm_record(
            prov_id=prov.provision_id,
            doc_id=prov.document_id,
            version_id=prov.version_id,
            run_id="syn_conflict_run",
            ext_run_id="syn_conflict_ext",
            src_hash=prov.source_text_hash,
            obligations=[{
                "obligation_id": "V1_ND135_2_7_6_0__OBL_01",
                "subjects": [{"raw": "Tổ chức", "standard": "Organization"}],
                "actions": [{"raw": "Thông báo", "standard": "InvestmentAction"}],
                "frequency_raw": None,
                "frequency_standard": None,
                "documents": ["Mẫu số 04"],
                "submission_methods": [],
                "deadline": None,
                "legal_conditions": None,
                "official_fee_vnd": None,
                "evidence_text": prov.provision_text,
                "is_compliance_cost": True,
                "actor_role": "REGULATED_ENTITY",
            }],
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            draft_res = build_draft_kg_for_version(
                version_id="V1_ND135",
                records=[rec],
                loader=self.loader,
                output_dir=tmp_path / "draft",
            )
            # Inject a cross-basis link (costBasisAction -> InvestmentAction on the admin component) to trigger C01 + C02 on same individual
            w = World()
            onto = w.get_ontology(str(draft_res.owl_path.resolve())).load()
            with onto:
                admin_cc = [c for c in onto.CostComponent.instances() if c.name.endswith("_admin")][0]
                inv_act = [a for a in onto.InvestmentAction.instances()][0]
                admin_cc.costBasisAction.append(inv_act)
            conflict_owl = tmp_path / "draft" / "conflict_V1_ND135.owl"
            onto.save(file=str(conflict_owl), format="rdfxml")
            w.close()

            meta = json.loads(draft_res.metadata_path.read_text(encoding="utf-8"))
            meta["asserted_graph_sha256"] = sha256_file(conflict_owl)
            conflict_meta = tmp_path / "draft" / "conflict_meta.json"
            conflict_meta.write_text(json.dumps(meta), encoding="utf-8")

            inf_res = self.service.reason_snapshot(
                asserted_owl_path=conflict_owl,
                metadata_path=conflict_meta,
                sidecar_path=draft_res.sidecar_path,
                output_dir=tmp_path / "inferred",
            )
            self.assertEqual(inf_res.status, STATUS_REJECTED_INCONSISTENT)
            self.assertIsNone(inf_res.inferred_owl_path)

    # 10. No cross-component inference to unrelated components
    def test_10_no_unrelated_component_inference(self):
        for v in self.versions:
            for comp in self.diagnostics[v]["components"]:
                if comp["classification_status"] == STATUS_CLASSIFIED:
                    self.assertEqual(len(comp["inferred_cost_classes"]), 1)

    # 11. Shared CostComponent (Mẫu số 04) not cloned during reasoning
    def test_11_shared_cost_component_not_cloned(self):
        g = self.inferred_graphs["V1_ND135"]
        self.assertEqual(len(list(g.subjects(RDF.type, CCES_NS.CostComponent))), 3)

    # 12. Procedures without CostComponent due to dedup are NOT turned into No Cost
    def test_12_dedup_procedures_not_no_cost(self):
        dedups = self.diagnostics["V1_ND135"]["preserved_non_component_cases"]["shared_dedup_procedures"]
        self.assertEqual(len(dedups), 2)
        self.assertTrue(all(d["kg_mapped"] is True for d in dedups))

    # 13. V2 has 0 components & preserves missing context warning
    def test_13_v2_preserves_missing_context_without_components(self):
        self.assertEqual(self.diagnostics["V2_ND58_PRE"]["counts"]["total_cost_components"], 0)
        unmapped = self.diagnostics["V2_ND58_PRE"]["preserved_non_component_cases"]["sidecar_unmapped_links"]
        self.assertEqual(len(unmapped), 1)
        self.assertTrue(unmapped[0]["needs_context"])

    # 14. Zero CostEstimate individuals
    def test_14_zero_cost_estimates(self):
        for v, g in self.inferred_graphs.items():
            self.assertEqual(len(list(g.subjects(RDF.type, CCES_NS.CostEstimate))), 0)

    # 15. Inference persistence after save/reopen in fresh World (NO re-reasoning)
    def test_15_inference_persistence_after_reopen(self):
        for v in self.versions:
            owl_p = PILOT_INFERRED_DIR / v / f"inferred_kg_{v}.owl"
            w = World()
            try:
                w.get_ontology(str(owl_p.resolve())).load()
                g = w.as_rdflib_graph()
                inferred_cnt = sum(len(list(g.subjects(RDF.type, CCES_NS[c]))) for c in COST_SUBCLASSES)
                self.assertEqual(inferred_cnt, self.diagnostics[v]["counts"]["CLASSIFIED"])
            finally:
                w.close()

    # 16. Do not overwrite asserted snapshot
    def test_16_asserted_snapshot_unmodified(self):
        for v in self.versions:
            draft_owl = PILOT_DRAFT_DIR / v / f"draft_kg_{v}.owl"
            self.assertEqual(sha256_file(draft_owl), self.metadata[v]["asserted_graph_sha256"])

    # 17. Refuse overwrite of existing inferred snapshot
    def test_17_refuse_overwrite_inferred_snapshot(self):
        with self.assertRaises(FileExistsError):
            self.service.reason_snapshot(
                asserted_owl_path=PILOT_DRAFT_DIR / "V2_ND58_PRE" / "draft_kg_V2_ND58_PRE.owl",
                metadata_path=PILOT_DRAFT_DIR / "V2_ND58_PRE" / "draft_kg_V2_ND58_PRE_metadata.json",
                sidecar_path=PILOT_DRAFT_DIR / "V2_ND58_PRE" / "draft_kg_V2_ND58_PRE_sidecar.json",
                output_dir=PILOT_INFERRED_DIR / "V2_ND58_PRE",
            )

    # 18. Preserve URIs & provenance
    def test_18_preserve_uris_and_provenance(self):
        g_v3 = self.inferred_graphs["V3_ND58_POST243"]
        self.assertEqual(len(list(g_v3.subjects(RDF.type, CCES_NS.ExtractionRecord))), 4)
        self.assertEqual(len(list(g_v3.subjects(RDF.type, CCES_NS.Procedure))), 5)

    # 19. Preserve Draft Review Status
    def test_19_preserve_draft_review_status(self):
        for v in self.versions:
            self.assertEqual(self.metadata[v]["review_status"], "DRAFT_PENDING_REVIEW")
            self.assertFalse(self.metadata[v]["analyst_confirmed"])

    # 20. Preserve TBox & dataset hashes
    def test_20_preserve_tbox_and_dataset_hashes(self):
        self.assertEqual(sha256_file(DEFAULT_TBOX_PATH), EXPECTED_TBOX_SHA256)
        self.assertEqual(sha256_file(WORKBOOK_PATH), OFFICIAL_DATASET_SHA256)


if __name__ == "__main__":
    unittest.main(verbosity=2)
