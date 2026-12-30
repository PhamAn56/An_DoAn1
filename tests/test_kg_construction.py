"""Task 10 — Knowledge Graph Construction & Validation Tests (22 required scenarios).

Tests both the 3 actual Gemini Pilot Draft KGs (V1_ND135, V2_ND58_PRE, V3_ND58_POST243)
and synthetic edge-case fixtures (multi-component, shared-basis dedup, domain/range,
no-overwrite, URI isolation, missing freq/fee). Does NOT run Pellet or Gemini API.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

from owlready2 import World
from rdflib import Graph, Namespace, OWL, RDF, RDFS, XSD

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.extraction import DatasetLoader, OFFICIAL_DATASET_SHA256
from src.knowledge_graph import (
    DEFAULT_TBOX_PATH,
    EXPECTED_TBOX_SHA256,
    NormalizedContractError,
    build_draft_kg_for_version,
    build_pilot_draft_kgs,
    validate_normalized_batch,
)
from src.knowledge_graph.builder import sha256_file

CCES_NS = Namespace("https://example.org/cces/ontology#")
WORKBOOK_PATH = PROJECT_ROOT / "data" / "input" / "Legal_Compliance_Dataset_v2.xlsx"
PILOT_RESULTS_PATH = PROJECT_ROOT / "tmp" / "task09_pilot_gemini_04" / "pilot_extraction_results.json"
PILOT_SELECTION_PATH = PROJECT_ROOT / "src" / "extraction" / "pilot_selection.json"


def _make_norm_record(
    *,
    prov_id: str,
    doc_id: str,
    version_id: str,
    run_id: str,
    ext_run_id: str,
    src_hash: str,
    obligations: list[dict],
    status: str = "VALID",
    is_cc: bool | None = True,
    needs_context: bool = False,
    cross_refs: list[str] | None = None,
) -> dict:
    return {
        "metadata": {
            "document_id": doc_id,
            "version_id": version_id,
            "provision_id": prov_id,
            "provision_code": "1.0.0",
            "legal_reference": "Test Ref",
            "provision_status": "Active",
            "analysis_run_id": run_id,
            "extraction_run_id": ext_run_id,
            "prompt_version": "cces_extract_v1.0.0",
            "schema_version": "1.0.0",
            "model_name": "gemini-3.5-flash",
            "actual_model": "gemini-3.6-flash",
            "source_text_hash": src_hash,
        },
        "validation_status": status,
        "validation_errors": [],
        "validation_warnings": [],
        "extraction": None if status == "FAILED" else {
            "is_compliance_cost": is_cc,
            "justification": "Test justification.",
            "needs_context": needs_context,
            "cross_references": cross_refs or [],
            "obligations": obligations,
        },
    }


class TestTask10KGConstruction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.loader = DatasetLoader(WORKBOOK_PATH, expected_sha256=OFFICIAL_DATASET_SHA256)
        cls.pilot_data = json.loads(PILOT_RESULTS_PATH.read_text(encoding="utf-8"))
        cls.tmp_dir = tempfile.TemporaryDirectory()
        cls.pilot_kgs = build_pilot_draft_kgs(
            pilot_results_path=PILOT_RESULTS_PATH,
            pilot_selection_path=PILOT_SELECTION_PATH,
            workbook_path=WORKBOOK_PATH,
            output_dir=Path(cls.tmp_dir.name) / "pilot_kgs",
            tbox_path=DEFAULT_TBOX_PATH,
        )
        cls.graphs = {ver: Graph().parse(res.owl_path) for ver, res in cls.pilot_kgs.items()}
        cls.tbox_graph = Graph().parse(DEFAULT_TBOX_PATH)

    @classmethod
    def tearDownClass(cls):
        cls.tmp_dir.cleanup()

    # 1. Load TBox CCES with exact version & hash
    def test_01_tbox_version_and_hash(self):
        self.assertEqual(sha256_file(DEFAULT_TBOX_PATH), EXPECTED_TBOX_SHA256)
        versions = [str(o) for o in self.tbox_graph.objects(None, OWL.versionInfo)]
        self.assertIn("1.0.0", versions)

    # 2. Normalized Extraction Contract validation (including obligation_id & duplicate/missing check)
    def test_02_normalized_contract_validation(self):
        v1_recs = [r for r in self.pilot_data["records"] if r["metadata"]["version_id"] == "V1_ND135"]
        res = validate_normalized_batch(v1_recs, expected_version_id="V1_ND135")
        self.assertEqual(len(res), len(v1_recs))
        # Missing obligation_id must fail
        bad = json.loads(json.dumps(v1_recs[0]))
        del bad["extraction"]["obligations"][0]["obligation_id"]
        with self.assertRaises(NormalizedContractError):
            validate_normalized_batch([bad], expected_version_id="V1_ND135")

    # 3. Separate three KG scopes by legal version
    def test_03_three_isolated_kg_scopes(self):
        self.assertEqual(sorted(self.pilot_kgs.keys()), ["V1_ND135", "V2_ND58_PRE", "V3_ND58_POST243"])
        for ver, g in self.graphs.items():
            ver_ids = {str(o) for o in g.objects(None, CCES_NS.versionId)}
            self.assertEqual(ver_ids, {ver})

    # 4. One provision -> multiple obligations (V1_ND135_2_7_6_0 has 3 Procedures)
    def test_04_single_provision_multiple_obligations(self):
        g = self.graphs["V1_ND135"]
        provs = [s for s, o in g.subject_objects(CCES_NS.provisionCode) if str(o) == "2.7.6.0"]
        self.assertEqual(len(provs), 1)
        obls = list(g.objects(provs[0], CCES_NS.createsObligation))
        self.assertEqual(len(obls), 3)

    # 5. Multiple subjects/actions without Cartesian product
    def test_05_no_cartesian_product(self):
        g = self.graphs["V1_ND135"]
        # V1_ND135_2_8_2_0 has 1 Procedure, 2 Subjects, 2 Actions (not 4 Procedures)
        provs = [s for s, o in g.subject_objects(CCES_NS.provisionCode) if str(o) == "2.8.2.0"]
        obls = list(g.objects(provs[0], CCES_NS.createsObligation))
        self.assertEqual(len(obls), 1)
        self.assertEqual(len(list(g.objects(obls[0], CCES_NS.hasSubject))), 2)
        self.assertEqual(len(list(g.objects(obls[0], CCES_NS.hasAction))), 2)

    # 6. Controlled Vocabulary valid (all Subject/Action/Frequency types come from TBox)
    def test_06_controlled_vocabulary_valid(self):
        tbox_classes = set(self.tbox_graph.subjects(RDF.type, OWL.Class))
        for g in self.graphs.values():
            for _, _, cls in g.triples((None, RDF.type, None)):
                if str(cls).startswith(str(CCES_NS)):
                    self.assertIn(cls, tbox_classes)

    # 7. Domain/range checks on asserted triples
    def test_07_domain_and_range_compliance(self):
        tbox_obj_props = set(self.tbox_graph.subjects(RDF.type, OWL.ObjectProperty))
        tbox_data_props = set(self.tbox_graph.subjects(RDF.type, OWL.DatatypeProperty))
        for g in self.graphs.values():
            for p in g.objects(None, CCES_NS.hasCostComponent):
                self.assertIn((p, RDF.type, CCES_NS.CostComponent), g)
            for _, _, lit in g.triples((None, CCES_NS.sourceURL, None)):
                self.assertEqual(lit.datatype, XSD.anyURI)
            for s, p, o in g:
                if str(p).startswith(str(CCES_NS)):
                    self.assertTrue(p in tbox_obj_props or p in tbox_data_props, f"Unknown property {p}")

    # 8. No properties or classes outside TBox schema
    def test_08_no_extra_schema_terms(self):
        tbox_terms = {
            t for t in self.tbox_graph.subjects()
            if str(t).startswith(str(CCES_NS))
        }
        for g in self.graphs.values():
            for s, p, o in g:
                for term in (p, o):
                    if str(term).startswith(str(CCES_NS)) and (
                        (term, RDF.type, OWL.Class) in g
                        or (term, RDF.type, OWL.ObjectProperty) in g
                        or (term, RDF.type, OWL.DatatypeProperty) in g
                    ):
                        self.assertIn(term, tbox_terms)

    # 9. Preserve source text & evidence
    def test_09_preserve_source_text_and_evidence(self):
        g = self.graphs["V1_ND135"]
        texts = [str(o) for o in g.objects(None, CCES_NS.provisionText)]
        evidences = [str(o) for o in g.objects(None, CCES_NS.evidenceText)]
        self.assertTrue(len(texts) >= 4)
        self.assertTrue(len(evidences) >= 3)
        self.assertTrue(all(len(e.strip()) > 0 for e in evidences))

    # 10. ExtractionRecord & provenance preserved
    def test_10_extraction_record_and_provenance(self):
        g = self.graphs["V3_ND58_POST243"]
        ext_recs = list(g.subjects(RDF.type, CCES_NS.ExtractionRecord))
        self.assertEqual(len(ext_recs), 4)
        for er in ext_recs:
            self.assertEqual(str(next(g.objects(er, CCES_NS.modelName))), "gemini-3.6-flash")
            self.assertEqual(str(next(g.objects(er, CCES_NS.promptVersion))), "cces_extract_v1.0.0")
            self.assertTrue(list(g.objects(er, CCES_NS.analysisRunId)))
            self.assertTrue(list(g.objects(er, CCES_NS.extractionRunId)))

    # 11. Missing frequency stays unknown (never defaulted to OneTimeFrequency or 1/year)
    def test_11_missing_frequency_not_defaulted(self):
        from src.knowledge_graph import FREQ_PER_YEAR
        self.assertEqual(set(FREQ_PER_YEAR.keys()), {"AnnualFrequency", "QuarterlyFrequency", "MonthlyFrequency"})
        self.assertNotIn("OneTimeFrequency", FREQ_PER_YEAR)
        self.assertNotIn("AdHocFrequency", FREQ_PER_YEAR)
        g = self.graphs["V1_ND135"]
        self.assertEqual(len(list(g.subjects(RDF.type, CCES_NS.OneTimeFrequency))), 0)
        self.assertEqual(len(list(g.objects(None, CCES_NS.hasFrequency))), 0)

    # 12. Missing fee never turned into 0
    def test_12_missing_fee_not_zero(self):
        g = self.graphs["V1_ND135"]
        fees = list(g.objects(None, CCES_NS.officialFeeVND))
        self.assertEqual(fees, [])  # V1_ND135_2_8_2_0 has unknown fee -> omitted, never 0

    # 13. FAILED & NOT_EXECUTED not treated as No Cost
    def test_13_failed_and_not_executed_not_no_cost(self):
        v1_meta = json.loads(self.pilot_kgs["V1_ND135"].metadata_path.read_text(encoding="utf-8"))
        v1_sidecar = json.loads(self.pilot_kgs["V1_ND135"].sidecar_path.read_text(encoding="utf-8"))
        self.assertEqual(v1_meta["counts"]["provisions_failed_extraction"], 1)
        failed_diag = [d for d in v1_sidecar["diagnostics"] if d["provision_id"] == "V1_ND135_1_3_1_0"]
        self.assertEqual(len(failed_diag), 1)
        self.assertFalse(failed_diag[0]["no_cost_assumed"])

        v3_meta = json.loads(self.pilot_kgs["V3_ND58_POST243"].metadata_path.read_text(encoding="utf-8"))
        v3_sidecar = json.loads(self.pilot_kgs["V3_ND58_POST243"].sidecar_path.read_text(encoding="utf-8"))
        self.assertEqual(v3_meta["counts"]["provisions_not_executed"], 1)
        ne_diag = [d for d in v3_sidecar["diagnostics"] if d["provision_id"] == "V3_ND58_5_34a_0_0"]
        self.assertEqual(len(ne_diag), 1)
        self.assertFalse(ne_diag[0]["no_cost_assumed"])

    # 14. GOVERNMENT_ENFORCEMENT creates zero CostComponents
    def test_14_government_enforcement_no_cost_component(self):
        v3_meta = json.loads(self.pilot_kgs["V3_ND58_POST243"].metadata_path.read_text(encoding="utf-8"))
        self.assertEqual(v3_meta["counts"]["obligations_excluded_government_enforcement"], 3)
        v3_sidecar = json.loads(self.pilot_kgs["V3_ND58_POST243"].sidecar_path.read_text(encoding="utf-8"))
        gov_diags = [d for d in v3_sidecar["diagnostics"] if d["status"] == "EXCLUDED_GOVERNMENT_ENFORCEMENT"]
        self.assertEqual(len(gov_diags), 3)
        self.assertTrue(all(d["cost_component_created"] is False for d in gov_diags))

    # 15. Missing context cross-reference does not become confirmed obligation
    def test_15_missing_context_not_confirmed(self):
        g_v2 = self.graphs["V2_ND58_PRE"]
        self.assertEqual(len(list(g_v2.subjects(RDF.type, CCES_NS.Procedure))), 0)
        self.assertEqual(len(list(g_v2.subjects(RDF.type, CCES_NS.CostComponent))), 0)

    # 16. Never preassign CostComponent subclasses
    def test_16_no_preassigned_cost_types(self):
        subclasses = ("AdministrativeCost", "InvestmentCost", "FeeCost", "LegalRiskCost", "InformalCost")
        for g in self.graphs.values():
            for cls_name in subclasses:
                self.assertEqual(len(list(g.subjects(RDF.type, CCES_NS[cls_name]))), 0)

    # 17. Multiple independent CostComponents allowed on same Procedure
    def test_17_multiple_independent_cost_components_on_same_procedure(self):
        prov = self.loader.get_provision("V1_ND135_2_7_4_0")
        rec = _make_norm_record(
            prov_id=prov.provision_id,
            doc_id=prov.document_id,
            version_id=prov.version_id,
            run_id="syn_run_17",
            ext_run_id="syn_ext_17",
            src_hash=prov.source_text_hash,
            obligations=[{
                "obligation_id": "V1_ND135_2_7_4_0__OBL_01",
                "subjects": [{"raw": "tổ chức", "standard": "Organization"}],
                "actions": [
                    {"raw": "trang bị các thiết bị", "standard": "InvestmentAction"},
                    {"raw": "phương tiện kết nối", "standard": "InvestmentAction"},
                ],
                "frequency_raw": None,
                "frequency_standard": None,
                "documents": [],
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
            res = build_draft_kg_for_version(
                version_id="V1_ND135",
                records=[rec],
                loader=self.loader,
                output_dir=Path(tmp),
            )
            self.assertEqual(res.stats["procedures_mapped"], 1)
            self.assertEqual(res.stats["cost_components_created"], 2)

    # 18. Shared basis does not duplicate CostComponents (V1_ND135_2_7_6_0 Mẫu số 04)
    def test_18_shared_basis_deduplicated(self):
        g = self.graphs["V1_ND135"]
        provs = [s for s, o in g.subject_objects(CCES_NS.provisionCode) if str(o) == "2.7.6.0"]
        obls = list(g.objects(provs[0], CCES_NS.createsObligation))
        ccs = [cc for obl in obls for cc in g.objects(obl, CCES_NS.hasCostComponent)]
        # 3 obligations share Mẫu số 04 -> only 1 administrative CostComponent created for Mẫu số 04 + hồ sơ thiết kế
        self.assertEqual(len(ccs), 1)

    # 19. Serialize and reopen OWL successfully
    def test_19_serialize_and_reopen_owl(self):
        for ver, res in self.pilot_kgs.items():
            w = World()
            onto = w.get_ontology(str(res.owl_path.resolve())).load()
            self.assertGreater(len(list(onto.individuals())), 0)

    # 20. Old snapshot cannot be overwritten
    def test_20_refuse_overwrite_existing_snapshot(self):
        v2_recs = [r for r in self.pilot_data["records"] if r["metadata"]["version_id"] == "V2_ND58_PRE"]
        with self.assertRaises(FileExistsError):
            build_draft_kg_for_version(
                version_id="V2_ND58_PRE",
                records=v2_recs,
                loader=self.loader,
                output_dir=self.pilot_kgs["V2_ND58_PRE"].owl_path.parent,
            )

    # 21. URIs never collide across versions
    def test_21_uri_isolation_across_versions(self):
        v1_uris = {str(s) for s in self.graphs["V1_ND135"].subjects() if str(s).startswith(str(CCES_NS))}
        v2_uris = {str(s) for s in self.graphs["V2_ND58_PRE"].subjects() if str(s).startswith(str(CCES_NS))}
        v3_uris = {str(s) for s in self.graphs["V3_ND58_POST243"].subjects() if str(s).startswith(str(CCES_NS))}
        tbox_uris = {str(s) for s in self.tbox_graph.subjects() if str(s).startswith(str(CCES_NS))}
        self.assertEqual((v1_uris - tbox_uris) & (v2_uris - tbox_uris), set())
        self.assertEqual((v2_uris - tbox_uris) & (v3_uris - tbox_uris), set())
        self.assertEqual((v1_uris - tbox_uris) & (v3_uris - tbox_uris), set())

    # 22. TBox, dataset, and extraction input hashes preserved
    def test_22_preserve_tbox_dataset_and_extraction_hashes(self):
        self.assertEqual(sha256_file(DEFAULT_TBOX_PATH), EXPECTED_TBOX_SHA256)
        self.assertEqual(sha256_file(WORKBOOK_PATH), OFFICIAL_DATASET_SHA256)
        for res in self.pilot_kgs.values():
            meta = json.loads(res.metadata_path.read_text(encoding="utf-8"))
            self.assertEqual(meta["tbox_sha256"], EXPECTED_TBOX_SHA256)
            self.assertEqual(meta["dataset_sha256"], OFFICIAL_DATASET_SHA256)


if __name__ == "__main__":
    unittest.main(verbosity=2)
