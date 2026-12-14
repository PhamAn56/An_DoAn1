"""Task 14 — Django Backend, Database, Workflow, Pilot, Actual Pellet E2E & Security Integration Tests."""
from __future__ import annotations

import csv
from decimal import Decimal
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db.models.deletion import ProtectedError
from django.test import Client, TestCase, override_settings

from cces_app.models import (
    AnalysisRun,
    CalculationRun,
    DefaultParameter,
    KnowledgeRevision,
    LegalDocument,
    LegalProvision,
    ParameterConfiguration,
    ParameterValue,
)
from cces_app.services import (
    confirm_knowledge_revision,
    create_analysis_run,
    create_parameter_configuration,
    execute_calculation_run,
    prepare_analysis_run,
    review_knowledge_revision,
)
from cces_app.storage import ArtifactSecurityError, ArtifactStorage, sha256_file
from cces_app.views import ensure_cces_groups
from src.cost_engine import BASIS_PER_EVENT_PER_ENTITY, MODE_PRODUCTION
from src.extraction.client import LLMCompletionResult
from tests.test_task12_cost_engine import _build_synthetic_confirmed_kg

User = get_user_model()


class _DeterministicMockLLMClient:
    """Offline mock LLM client implementing ExtractionLLMProtocol for P01/P08 testing (zero API calls)."""

    provider = "gemini"
    model_name = "mock-gemini-offline"
    temperature = 0.0

    def __init__(self, payload_dict: dict) -> None:
        self._payload_str = json.dumps(payload_dict, ensure_ascii=False)
        self.calls = 0

    def extract_raw(self, system_prompt: str, user_prompt: str) -> str:
        self.calls += 1
        return self._payload_str

    def extract_completion(self, system_prompt: str, user_prompt: str) -> LLMCompletionResult:
        raw = self.extract_raw(system_prompt, user_prompt)
        return LLMCompletionResult(
            content=raw,
            provider=self.provider,
            requested_model=self.model_name,
            actual_model=self.model_name,
            response_id="mock-resp-001",
            prompt_tokens=120,
            completion_tokens=80,
            total_tokens=200,
            attempts=1,
            retries=0,
        )


def _sample_v1_276_llm_payload(provision_text: str) -> dict:
    """Valid Task 09 CCES_LLM_Extraction_Output_v1 payload grounded verbatim in V1_ND135_2_7_6_0."""
    snippet = provision_text[:120].strip()
    return {
        "is_compliance_cost": True,
        "justification": "Quy định nghĩa vụ gửi thông báo theo Mẫu số 04 phát sinh chi phí tuân thủ hành chính.",
        "needs_context": False,
        "cross_references": [],
        "obligations": [
            {
                "subjects": [
                    {"raw": "Tổ chức, cá nhân", "standard": "Enterprise"}
                ],
                "actions": [
                    {"raw": "gửi thông báo", "standard": "FilingAction"}
                ],
                "frequency_raw": "trước khi lắp đặt",
                "frequency_standard": "OneTimeFrequency",
                "documents": ["Mẫu số 04"],
                "submission_methods": ["Hybrid"],
                "deadline": None,
                "legal_conditions": "công suất dưới 100 kW",
                "official_fee_vnd": None,
                "evidence_text": snippet,
                "is_compliance_cost": True,
            }
        ],
    }


class TestTask14DjangoBackend(TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.artifact_root = Path(self._tmp.name) / "artifacts"
        self.cache_dir = self.artifact_root / "extraction_cache"
        self._override = override_settings(
            CCES_ARTIFACT_ROOT=self.artifact_root,
            CCES_EXTRACTION_CACHE_DIR=self.cache_dir,
        )
        self._override.enable()

        self.analyst_grp, self.admin_grp = ensure_cces_groups()
        self.analyst = User.objects.create_user(username="analyst1", password="StrongTestPassword!123")
        self.analyst.groups.add(self.analyst_grp)
        self.admin = User.objects.create_user(username="admin1", password="StrongTestPassword!456")
        self.admin.groups.add(self.admin_grp)

        self.anon_client = Client()
        self.analyst_client = Client()
        self.analyst_client.force_login(self.analyst)
        self.admin_client = Client()
        self.admin_client.force_login(self.admin)

    def tearDown(self):
        self._override.disable()
        self._tmp.cleanup()

    # 1. Database: 8 tables, 7 FKs, idempotent import, null parameter handling, PROTECT & immutability
    def test_01_database_schema_idempotent_import_and_immutability(self):
        call_command("import_cces_dataset", stdout=io.StringIO())
        self.assertEqual(LegalDocument.objects.count(), 4)
        self.assertEqual(LegalProvision.objects.count(), 159)
        call_command("import_cces_dataset", stdout=io.StringIO())
        self.assertEqual(LegalDocument.objects.count(), 4)
        self.assertEqual(LegalProvision.objects.count(), 159)

        doc_v1 = LegalDocument.objects.get(pk="DOC01__V1_ND135")
        with self.assertRaises(ProtectedError):
            doc_v1.delete()

        run = create_analysis_run(document_version_id="DOC01__V1_ND135", provision_ids=["V1_ND135_2_7_6_0"])
        # LegalDocument & LegalProvision referenced by an AnalysisRun are immutable (P07)
        with self.assertRaises(ValidationError):
            doc_v1.title = "Tampered Title"
            doc_v1.save()
        prov_276 = LegalProvision.objects.get(pk="V1_ND135_2_7_6_0")
        with self.assertRaises(ValidationError):
            prov_276.provision_text = "Tampered Text"
            prov_276.save()

        rev = KnowledgeRevision.objects.create(
            revision_id="rev_null_test",
            analysis_run=run,
            kg_reference="revisions/rev_null_test/kg.owl",
            snapshot_hash="a" * 64,
            review_status="DRAFT_PENDING_REVIEW",
        )
        cfg = ParameterConfiguration.objects.create(
            configuration_id="cfg_null_test", revision=rev, scenario_name="Null test"
        )
        pv = ParameterValue.objects.create(
            parameter_value_id="pv_null_1",
            configuration=cfg,
            target_uri="https://example.org/cces/ontology#CC1",
            parameter_key="affected_entities",
            value=None,
            unit="entities",
            source="Unknown",
        )
        self.assertIsNone(ParameterValue.objects.get(pk=pv.pk).value)

        CalculationRun.objects.create(
            calculation_run_id="calc_lock_1",
            configuration=cfg,
            execution_status="SUCCEEDED",
            result_status="Insufficient Data",
        )
        with self.assertRaises(ValidationError):
            cfg.scenario_name = "Mutated"
            cfg.save()
        with self.assertRaises(ValidationError):
            pv.value = Decimal("10")
            pv.save()

    # 2. Workflow: single-version scope, out-of-scope rejection, unreasoned diagnostic mode NEVER READY
    def test_02_workflow_scope_isolation_and_review_revisioning(self):
        call_command("import_cces_dataset", stdout=io.StringIO())
        resp_bad = self.analyst_client.post(
            "/api/analysis-runs/",
            data=json.dumps({
                "document_version_id": "DOC01__V1_ND135",
                "provision_ids": ["V2_ND58_3_15_1_0"],
            }),
            content_type="application/json",
        )
        self.assertEqual(resp_bad.status_code, 400)

        pilot_recs = json.loads(
            (settings.BASE_DIR / "tmp" / "task09_pilot_gemini_04" / "pilot_extraction_results.json").read_text(encoding="utf-8")
        )["records"]
        rec_276 = json.loads(json.dumps(next(r for r in pilot_recs if r["metadata"]["provision_id"] == "V1_ND135_2_7_6_0")))
        run = create_analysis_run(document_version_id="DOC01__V1_ND135", provision_ids=["V1_ND135_2_7_6_0"])
        rec_276["metadata"]["analysis_run_id"] = run.analysis_run_id

        # Diagnostic mode run_pellet=False MUST NOT mark run READY (P02)
        rev1 = prepare_analysis_run(run, extraction_mode="MOCK_TEST", extracted_records=[rec_276], run_pellet=False)
        run.refresh_from_db()
        self.assertEqual(run.processing_status, "PENDING")
        self.assertEqual(rev1.review_status, "DRAFT_PENDING_REVIEW")
        rev1_sha = rev1.snapshot_hash

        rev2 = review_knowledge_revision(
            rev1, updated_records=[rec_276], reviewer_username="analyst1", run_pellet=False
        )
        rev1.refresh_from_db()
        self.assertNotEqual(rev1.revision_id, rev2.revision_id)
        self.assertEqual(rev1.review_status, "SUPERSEDED")
        self.assertEqual(rev1.snapshot_hash, rev1_sha)

    # 3. Actual Pilot Integration: import Task 09-13 pilot artifacts & query via REST API
    def test_03_actual_pilot_import_and_api_reporting(self):
        call_command("import_cces_dataset", stdout=io.StringIO())
        call_command("import_pilot_artifacts", stdout=io.StringIO())

        self.assertEqual(KnowledgeRevision.objects.filter(review_status="CONFIRMED").count(), 0)
        self.assertEqual(CalculationRun.objects.count(), 3)

        # P06: Imported pilot revisions have full extraction_records via /obligations/
        obl_v1 = self.analyst_client.get("/api/knowledge-revisions/pilot_rev_V1_ND135/obligations/")
        self.assertEqual(obl_v1.status_code, 200)
        obl_data = obl_v1.json()
        self.assertTrue(len(obl_data["extraction_records"]) >= 1)
        self.assertTrue(obl_data["reasoned_with_pellet"])

        # Parameter recommendations endpoint works on imported pilot revision
        rec_resp = self.analyst_client.get("/api/knowledge-revisions/pilot_rev_V1_ND135/parameter-recommendations/")
        self.assertEqual(rec_resp.status_code, 200)
        self.assertGreaterEqual(len(rec_resp.json()["components"]), 1)

        # V1: 320,000 VND, Partial, ALLOCATION_REQUIRED, trace & graph & CSV
        c_v1 = CalculationRun.objects.get(configuration__revision__revision_id="pilot_rev_V1_ND135")
        r_v1 = self.analyst_client.get(f"/api/calculation-runs/{c_v1.calculation_run_id}/report/")
        self.assertEqual(r_v1.status_code, 200)
        d_v1 = r_v1.json()
        self.assertEqual(d_v1["report_metadata"]["result_status"], "Partial")
        self.assertTrue(d_v1["report_metadata"]["is_preview_unconfirmed"])
        self.assertEqual(d_v1["cost_estimates"][0]["amount"], "320000")
        self.assertTrue(len(d_v1["shared_basis_allocation_warnings"]) >= 1)

        est_uri = d_v1["cost_estimates"][0]["estimate_uri"]
        t_v1 = self.analyst_client.get(
            f"/api/calculation-runs/{c_v1.calculation_run_id}/trace/", {"estimate_uri": est_uri}
        )
        self.assertEqual(t_v1.status_code, 200)
        self.assertTrue(t_v1.json()["trace_complete"])

        g_v1 = self.analyst_client.get(f"/api/calculation-runs/{c_v1.calculation_run_id}/graph/")
        self.assertEqual(g_v1.status_code, 200)
        self.assertGreater(g_v1.json()["metadata"]["node_count"], 10)

        csv_v1 = self.analyst_client.get(
            f"/api/calculation-runs/{c_v1.calculation_run_id}/export/", {"format": "csv"}
        )
        self.assertEqual(csv_v1.status_code, 200)
        rows = list(csv.DictReader(io.StringIO(csv_v1.content.decode("utf-8-sig"))))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["is_preview_unconfirmed"], "PREVIEW_UNCONFIRMED")
        self.assertIn("frequency_per_year", rows[0]["missing_parameters"])

        # V2: Insufficient Data
        c_v2 = CalculationRun.objects.get(configuration__revision__revision_id="pilot_rev_V2_ND58_PRE")
        d_v2 = self.analyst_client.get(f"/api/calculation-runs/{c_v2.calculation_run_id}/report/").json()
        self.assertEqual(d_v2["report_metadata"]["result_status"], "Insufficient Data")
        self.assertEqual(len(d_v2["cost_estimates"]), 0)

        # V3: 180,000 & 480,000 separately, NOT summed into 660,000
        c_v3 = CalculationRun.objects.get(configuration__revision__revision_id="pilot_rev_V3_ND58_POST243")
        d_v3 = self.analyst_client.get(f"/api/calculation-runs/{c_v3.calculation_run_id}/report/").json()
        self.assertEqual(d_v3["report_metadata"]["result_status"], "Partial")
        self.assertEqual(sorted(e["amount"] for e in d_v3["cost_estimates"]), ["180000", "480000"])
        self.assertEqual(d_v3["aggregation"]["comparable_subtotals"], {})

        # Production gate MUST reject running PRODUCTION mode on unconfirmed pilot revision
        prod_try = self.analyst_client.post(
            "/api/calculation-runs/",
            data=json.dumps({"configuration_id": c_v1.configuration_id, "mode": MODE_PRODUCTION}),
            content_type="application/json",
        )
        self.assertEqual(prod_try.status_code, 409)

    # 4. Synthetic Confirmed Production Workflow
    def test_04_synthetic_confirmed_production_workflow(self):
        doc = LegalDocument.objects.create(
            document_version_id="SYN_DOC__V1_SYN",
            document_id="SYN_DOC",
            version_id="V1_SYN",
            document_number="SYN-01/2026",
            title="Synthetic Test Regulation",
        )
        LegalProvision.objects.create(
            provision_id="SYN_PROV_1",
            document_version=doc,
            provision_code="Art 1",
            provision_text="Enterprise must submit notification form.",
            provision_status="Active",
        )
        ar = AnalysisRun.objects.create(
            analysis_run_id="syn_ar_V1_SYN",
            document_version=doc,
            analysis_scope={
                "version_id": "V1_SYN",
                "provision_ids": ["SYN_PROV_1"],
                "source_mode": "SYNTHETIC_FIXTURE",
            },
            processing_status="READY",
        )
        store = ArtifactStorage()
        rev_id = "rev_syn_prod"
        owl_p, meta_p, diag_p, side_p, uris = _build_synthetic_confirmed_kg(
            store.revision_dir(rev_id),
            version_id="V1_SYN",
            components_spec=[{"key": "admin", "cost_class": "AdministrativeCost", "provision_id": "SYN_PROV_1"}],
            confirmed=False,
        )
        kg_rel = store.to_rel_ref(owl_p)
        kg_sha = sha256_file(owl_p)
        store.write_json_immutable(
            f"revisions/{rev_id}/manifest.json",
            {
                "revision_id": rev_id,
                "analysis_run_id": ar.analysis_run_id,
                "version_id": "V1_SYN",
                "reasoned_with_pellet": True,
                "kg_reference": kg_rel,
                "metadata_reference": store.to_rel_ref(meta_p),
                "diagnostics_reference": store.to_rel_ref(diag_p),
                "sidecar_reference": store.to_rel_ref(side_p),
                "snapshot_hash": kg_sha,
            },
        )
        rev = KnowledgeRevision.objects.create(
            revision_id=rev_id,
            analysis_run=ar,
            kg_reference=kg_rel,
            snapshot_hash=kg_sha,
            review_status="DRAFT_PENDING_REVIEW",
        )
        conf_resp = self.analyst_client.post(
            f"/api/knowledge-revisions/{rev_id}/confirm/",
            data=json.dumps({
                "scope_complete": True,
                "review_notes": "Synthetic confirmation",
                "review_decisions": [
                    {
                        "provision_id": "SYN_PROV_1",
                        "decision": "CONFIRMED_COST",
                        "notes": "Verified synthetic admin obligation.",
                    }
                ],
            }),
            content_type="application/json",
        )
        self.assertEqual(conf_resp.status_code, 200)
        rev.refresh_from_db()
        self.assertEqual(rev.review_status, "CONFIRMED")

        cfg = create_parameter_configuration(
            revision=rev,
            scenario_name="Synthetic Production Scenario",
            values=[
                {"target_uri": uris["admin"], "parameter_key": "hourly_wage", "value": "60000", "unit": "VND/hour", "source": "Syn"},
                {"target_uri": uris["admin"], "parameter_key": "preparation_time_hours", "value": "4", "unit": "hours", "source": "Syn"},
                {"target_uri": uris["admin"], "parameter_key": "travel_time_hours", "value": "0", "unit": "hours", "source": "Syn"},
                {"target_uri": uris["admin"], "parameter_key": "service_cost", "value": "0", "unit": "VND", "source": "Syn"},
            ],
        )
        calc = execute_calculation_run(
            config=cfg, mode=MODE_PRODUCTION, requested_basis=BASIS_PER_EVENT_PER_ENTITY
        )
        self.assertEqual(calc.execution_status, "SUCCEEDED")
        self.assertEqual(calc.result_status, "Complete")
        rep = self.analyst_client.get(f"/api/calculation-runs/{calc.calculation_run_id}/report/").json()
        self.assertFalse(rep["report_metadata"]["is_preview_unconfirmed"])
        self.assertEqual(rep["cost_estimates"][0]["amount"], "240000")

    # 5. Security: anonymous denied, RBAC Analyst vs Admin, path traversal, CSRF enforced
    def test_05_security_auth_rbac_csrf_and_path_traversal(self):
        self.assertEqual(self.anon_client.get("/api/documents/").status_code, 401)
        self.assertEqual(self.anon_client.get("/api/calculation-runs/").status_code, 401)

        payload = {
            "default_parameter_id": "dp_wage_1",
            "parameter_key": "hourly_wage",
            "value": "60000",
            "unit": "VND/hour",
            "source": "Ministry Circular",
        }
        self.assertEqual(
            self.analyst_client.post("/api/default-parameters/", data=json.dumps(payload), content_type="application/json").status_code,
            403,
        )
        self.assertEqual(
            self.admin_client.post("/api/default-parameters/", data=json.dumps(payload), content_type="application/json").status_code,
            201,
        )

        store = ArtifactStorage()
        with self.assertRaises(ArtifactSecurityError):
            store.resolve_ref("../../.env")
        with self.assertRaises(ArtifactSecurityError):
            store.resolve_ref("C:/Windows/win.ini")

        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin)
        r_csrf = csrf_client.post("/api/default-parameters/", data=json.dumps(payload), content_type="application/json")
        self.assertEqual(r_csrf.status_code, 403)

    # 6. P08 Full 16-step End-to-End Integration Test with ACTUAL PELLET 2.3.1 (zero Gemini calls)
    def test_06_full_end_to_end_with_actual_pellet(self):
        call_command("import_cces_dataset", stdout=io.StringIO())
        prov = LegalProvision.objects.get(pk="V1_ND135_2_7_6_0")

        # Step 1: Create AnalysisRun via HTTP API
        ar_resp = self.analyst_client.post(
            "/api/analysis-runs/",
            data=json.dumps({
                "document_version_id": "DOC01__V1_ND135",
                "provision_ids": ["V1_ND135_2_7_6_0"],
            }),
            content_type="application/json",
        )
        self.assertEqual(ar_resp.status_code, 201, ar_resp.content)
        run = AnalysisRun.objects.get(pk=ar_resp.json()["analysis_run_id"])

        # Step 2-4: Prepare via real ExtractionService + deterministic mock client + KG Builder + ACTUAL PELLET
        mock_llm = _DeterministicMockLLMClient(_sample_v1_276_llm_payload(prov.provision_text))
        rev1 = prepare_analysis_run(run, extraction_mode="MOCK_TEST", llm_client=mock_llm, run_pellet=True)
        run.refresh_from_db()
        self.assertEqual(run.processing_status, "READY")
        self.assertEqual(rev1.review_status, "DRAFT_PENDING_REVIEW")
        self.assertEqual(mock_llm.calls, 1)
        rev1_sha = rev1.snapshot_hash

        # Step 5: Inspect extracted obligations via HTTP API
        obl_resp = self.analyst_client.get(f"/api/knowledge-revisions/{rev1.revision_id}/obligations/")
        self.assertEqual(obl_resp.status_code, 200)
        obl_payload = obl_resp.json()
        self.assertTrue(obl_payload["reasoned_with_pellet"])
        self.assertEqual(len(obl_payload["extraction_records"]), 1)

        # Step 6-7: Review obligation via HTTP API -> creates rev2, runs ACTUAL PELLET, supersedes rev1
        updated_records = json.loads(json.dumps(obl_payload["extraction_records"]))
        updated_records[0]["extraction"]["obligations"][0]["legal_conditions"] = "công suất dưới 100 kW; đã rà soát bởi chuyên viên"
        rev_resp = self.analyst_client.post(
            f"/api/knowledge-revisions/{rev1.revision_id}/review/",
            data=json.dumps({"updated_records": updated_records, "review_notes": "Added analyst review condition"}),
            content_type="application/json",
        )
        self.assertEqual(rev_resp.status_code, 201)
        rev2_id = rev_resp.json()["new_revision_id"]
        rev1.refresh_from_db()
        self.assertEqual(rev1.review_status, "SUPERSEDED")
        self.assertEqual(rev1.snapshot_hash, rev1_sha)

        # Step 8: Confirm rev2 with valid structured review_decisions
        conf_resp = self.analyst_client.post(
            f"/api/knowledge-revisions/{rev2_id}/confirm/",
            data=json.dumps({
                "scope_complete": True,
                "review_notes": "Analyst verified obligation and Pellet classification.",
                "review_decisions": [
                    {
                        "provision_id": "V1_ND135_2_7_6_0",
                        "decision": "CONFIRMED_COST",
                        "notes": "Notification form Mẫu số 04 confirmed as AdministrativeCost.",
                    }
                ],
            }),
            content_type="application/json",
        )
        self.assertEqual(conf_resp.status_code, 200)
        self.assertEqual(conf_resp.json()["review_status"], "CONFIRMED")

        # Step 9: Fetch parameter recommendations (verify Actual Pellet inferred AdministrativeCost)
        rec_resp = self.analyst_client.get(f"/api/knowledge-revisions/{rev2_id}/parameter-recommendations/")
        self.assertEqual(rec_resp.status_code, 200)
        comps = rec_resp.json()["components"]
        self.assertEqual(len(comps), 1)
        self.assertEqual(comps[0]["inferred_cost_class"], "AdministrativeCost")
        comp_uri = comps[0]["component_uri"]

        # Step 10: Create ParameterConfiguration via HTTP API
        cfg_resp = self.analyst_client.post(
            "/api/parameter-configurations/",
            data=json.dumps({
                "revision_id": rev2_id,
                "scenario_name": "Actual Pellet E2E Production Scenario",
                "values": [
                    {"target_uri": comp_uri, "parameter_key": "hourly_wage", "value": "80000", "unit": "VND/hour", "source": "Analyst E2E"},
                    {"target_uri": comp_uri, "parameter_key": "preparation_time_hours", "value": "3", "unit": "hours", "source": "Analyst E2E"},
                    {"target_uri": comp_uri, "parameter_key": "travel_time_hours", "value": "1", "unit": "hours", "source": "Analyst E2E"},
                    {"target_uri": comp_uri, "parameter_key": "service_cost", "value": "50000", "unit": "VND", "source": "Analyst E2E"},
                ],
            }),
            content_type="application/json",
        )
        self.assertEqual(cfg_resp.status_code, 201)
        cfg_id = cfg_resp.json()["configuration_id"]

        # Step 11: Execute PRODUCTION CalculationRun via HTTP API
        calc_resp = self.analyst_client.post(
            "/api/calculation-runs/",
            data=json.dumps({
                "configuration_id": cfg_id,
                "mode": MODE_PRODUCTION,
                "requested_basis": BASIS_PER_EVENT_PER_ENTITY,
            }),
            content_type="application/json",
        )
        self.assertEqual(calc_resp.status_code, 201)
        calc_id = calc_resp.json()["calculation_run_id"]
        self.assertEqual(calc_resp.json()["execution_status"], "SUCCEEDED")
        self.assertEqual(calc_resp.json()["result_status"], "Complete")

        # Step 12-16: Report -> Trace -> Graph -> CSV Export -> History Lookup
        rep_resp = self.analyst_client.get(f"/api/calculation-runs/{calc_id}/report/")
        self.assertEqual(rep_resp.status_code, 200)
        rep = rep_resp.json()
        self.assertFalse(rep["report_metadata"]["is_preview_unconfirmed"])
        # (3 + 1) * 80000 + 50000 = 370000
        self.assertEqual(rep["cost_estimates"][0]["amount"], "370000")

        est_uri = rep["cost_estimates"][0]["estimate_uri"]
        trace_resp = self.analyst_client.get(f"/api/calculation-runs/{calc_id}/trace/", {"estimate_uri": est_uri})
        self.assertEqual(trace_resp.status_code, 200)
        self.assertTrue(trace_resp.json()["trace_complete"])

        graph_resp = self.analyst_client.get(f"/api/calculation-runs/{calc_id}/graph/")
        self.assertEqual(graph_resp.status_code, 200)
        self.assertGreater(graph_resp.json()["metadata"]["node_count"], 5)

        csv_resp = self.analyst_client.get(f"/api/calculation-runs/{calc_id}/export/", {"format": "csv"})
        self.assertEqual(csv_resp.status_code, 200)
        rows = list(csv.DictReader(io.StringIO(csv_resp.content.decode("utf-8-sig"))))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["amount"], "370000")
        self.assertEqual(rows[0]["is_preview_unconfirmed"], "CONFIRMED")

        hist_resp = self.analyst_client.get("/api/calculation-runs/")
        self.assertEqual(hist_resp.status_code, 200)
        self.assertTrue(any(c["calculation_run_id"] == calc_id for c in hist_resp.json()["calculation_runs"]))

    # 7. P08 Comprehensive Failure & Integrity Cases (P01-P07)
    def test_07_p01_p07_failure_and_integrity_cases(self):
        call_command("import_cces_dataset", stdout=io.StringIO())
        pilot_recs = json.loads(
            (settings.BASE_DIR / "tmp" / "task09_pilot_gemini_04" / "pilot_extraction_results.json").read_text(encoding="utf-8")
        )["records"]
        base_rec = json.loads(json.dumps(next(r for r in pilot_recs if r["metadata"]["provision_id"] == "V1_ND135_2_7_6_0")))

        # F1: CACHE_ONLY miss MUST fail with meaningful error and NOT call Gemini
        run_cache = create_analysis_run(document_version_id="DOC01__V1_ND135", provision_ids=["V1_ND135_2_7_6_0"])
        r_miss = self.analyst_client.post(
            f"/api/analysis-runs/{run_cache.analysis_run_id}/prepare/",
            data=json.dumps({"extraction_mode": "CACHE_ONLY"}),
            content_type="application/json",
        )
        self.assertEqual(r_miss.status_code, 400)
        self.assertIn("CACHE_ONLY", r_miss.json()["message"])
        run_cache.refresh_from_db()
        self.assertEqual(run_cache.processing_status, "FAILED")

        # F2: Mixed AnalysisRun ID rejected
        run_scope = create_analysis_run(document_version_id="DOC01__V1_ND135", provision_ids=["V1_ND135_2_7_6_0"])
        bad_run_rec = json.loads(json.dumps(base_rec))
        bad_run_rec["metadata"]["analysis_run_id"] = "WRONG_RUN_ID"
        with self.assertRaises(ValidationError):
            prepare_analysis_run(run_scope, extraction_mode="MOCK_TEST", extracted_records=[bad_run_rec], run_pellet=False)

        # F3: Out-of-scope provision rejected
        run_oos = create_analysis_run(document_version_id="DOC01__V1_ND135", provision_ids=["V1_ND135_2_7_6_0"])
        oos_rec = json.loads(json.dumps(base_rec))
        oos_rec["metadata"]["analysis_run_id"] = run_oos.analysis_run_id
        oos_rec["metadata"]["provision_id"] = "V1_ND135_2_8_2_0"
        with self.assertRaises(ValidationError):
            prepare_analysis_run(run_oos, extraction_mode="MOCK_TEST", extracted_records=[oos_rec], run_pellet=False)

        # F4: Missing selected provision rejected
        run_missing = create_analysis_run(
            document_version_id="DOC01__V1_ND135",
            provision_ids=["V1_ND135_2_7_6_0", "V1_ND135_2_8_2_0"],
        )
        only_one = json.loads(json.dumps(base_rec))
        only_one["metadata"]["analysis_run_id"] = run_missing.analysis_run_id
        with self.assertRaises(ValidationError):
            prepare_analysis_run(run_missing, extraction_mode="MOCK_TEST", extracted_records=[only_one], run_pellet=False)

        # F5: Pellet failure -> FAILED run, no READY/confirmable revision
        run_pellet_fail = create_analysis_run(document_version_id="DOC01__V1_ND135", provision_ids=["V1_ND135_2_7_6_0"])
        pf_rec = json.loads(json.dumps(base_rec))
        pf_rec["metadata"]["analysis_run_id"] = run_pellet_fail.analysis_run_id
        fake_fail = SimpleNamespace(
            status="INCONSISTENT",
            inferred_owl_path=None,
            error="Simulated Pellet inconsistency",
        )
        with patch("cces_app.services.ReasoningService.reason_snapshot", return_value=fake_fail):
            with self.assertRaises(ValidationError):
                prepare_analysis_run(run_pellet_fail, extraction_mode="MOCK_TEST", extracted_records=[pf_rec], run_pellet=True)
        run_pellet_fail.refresh_from_db()
        self.assertEqual(run_pellet_fail.processing_status, "FAILED")
        self.assertEqual(KnowledgeRevision.objects.filter(analysis_run=run_pellet_fail).count(), 0)

        # F6 & F7: Confirm unreasoned revision rejected; Confirm SUPERSEDED revision rejected
        run_unr = create_analysis_run(document_version_id="DOC01__V1_ND135", provision_ids=["V1_ND135_2_7_6_0"])
        unr_rec = json.loads(json.dumps(base_rec))
        unr_rec["metadata"]["analysis_run_id"] = run_unr.analysis_run_id
        rev_unr = prepare_analysis_run(run_unr, extraction_mode="MOCK_TEST", extracted_records=[unr_rec], run_pellet=False)
        with self.assertRaises(ValidationError):
            confirm_knowledge_revision(
                rev_unr,
                reviewer_username="analyst1",
                review_decisions=[{"provision_id": "V1_ND135_2_7_6_0", "decision": "CONFIRMED_COST"}],
            )
        rev_unr2 = review_knowledge_revision(rev_unr, updated_records=[unr_rec], reviewer_username="analyst1", run_pellet=False)
        rev_unr.refresh_from_db()
        self.assertEqual(rev_unr.review_status, "SUPERSEDED")
        with self.assertRaises(ValidationError):
            confirm_knowledge_revision(
                rev_unr,
                reviewer_username="analyst1",
                review_decisions=[{"provision_id": "V1_ND135_2_7_6_0", "decision": "CONFIRMED_COST"}],
            )
        self.assertEqual(rev_unr2.review_status, "DRAFT_PENDING_REVIEW")

        # Prepare a valid synthetic reasoned revision for F8-F12
        doc = LegalDocument.objects.create(
            document_version_id="FAIL_DOC__V1_FAIL",
            document_id="FAIL_DOC",
            version_id="V1_FAIL",
            document_number="FAIL-01",
            title="Fail Test Doc",
        )
        LegalProvision.objects.create(
            provision_id="FAIL_P1",
            document_version=doc,
            provision_code="Art 1",
            provision_text="Provision text",
            provision_status="Active",
        )
        ar_f = AnalysisRun.objects.create(
            analysis_run_id="fail_ar_1",
            document_version=doc,
            analysis_scope={"version_id": "V1_FAIL", "provision_ids": ["FAIL_P1"]},
            processing_status="READY",
        )
        store = ArtifactStorage()
        owl_p, meta_p, diag_p, side_p, uris = _build_synthetic_confirmed_kg(
            store.revision_dir("rev_fail_1"),
            version_id="V1_FAIL",
            components_spec=[{"key": "admin", "cost_class": "AdministrativeCost"}],
            confirmed=False,
        )
        kg_rel = store.to_rel_ref(owl_p)
        kg_sha = sha256_file(owl_p)
        store.write_json_immutable(
            "revisions/rev_fail_1/manifest.json",
            {
                "revision_id": "rev_fail_1",
                "analysis_run_id": ar_f.analysis_run_id,
                "version_id": "V1_FAIL",
                "reasoned_with_pellet": True,
                "kg_reference": kg_rel,
                "metadata_reference": store.to_rel_ref(meta_p),
                "diagnostics_reference": store.to_rel_ref(diag_p),
                "sidecar_reference": store.to_rel_ref(side_p),
                "snapshot_hash": kg_sha,
            },
        )
        rev_f = KnowledgeRevision.objects.create(
            revision_id="rev_fail_1",
            analysis_run=ar_f,
            kg_reference=kg_rel,
            snapshot_hash=kg_sha,
            review_status="DRAFT_PENDING_REVIEW",
        )

        # F8: Confirm missing review_decisions rejected (400)
        r_no_dec = self.analyst_client.post(
            "/api/knowledge-revisions/rev_fail_1/confirm/",
            data=json.dumps({"scope_complete": True}),
            content_type="application/json",
        )
        self.assertEqual(r_no_dec.status_code, 400)

        # F9: explicit_no_cost_verified=True without CONFIRMED_NO_COST rejected (400)
        r_fake_nc = self.analyst_client.post(
            "/api/knowledge-revisions/rev_fail_1/confirm/",
            data=json.dumps({
                "scope_complete": True,
                "explicit_no_cost_verified": True,
                "review_decisions": [{"provision_id": "FAIL_P1", "decision": "CONFIRMED_COST"}],
            }),
            content_type="application/json",
        )
        self.assertEqual(r_fake_nc.status_code, 400)

        # F10: Invalid target_uri rejected even when value is None (P05)
        r_bad_uri = self.analyst_client.post(
            "/api/parameter-configurations/",
            data=json.dumps({
                "revision_id": "rev_fail_1",
                "scenario_name": "Bad URI",
                "values": [
                    {
                        "target_uri": "https://example.org/cces/ontology#NON_EXISTENT",
                        "parameter_key": "hourly_wage",
                        "value": None,
                        "unit": "VND/hour",
                        "source": "Test",
                    }
                ],
            }),
            content_type="application/json",
        )
        self.assertEqual(r_bad_uri.status_code, 400)

        # F11: Fractional affected_entities ("10.5") rejected (P05)
        r_frac = self.analyst_client.post(
            "/api/parameter-configurations/",
            data=json.dumps({
                "revision_id": "rev_fail_1",
                "scenario_name": "Fractional Entities",
                "values": [
                    {
                        "target_uri": uris["admin"],
                        "parameter_key": "affected_entities",
                        "value": "10.5",
                        "unit": "entities",
                        "source": "Test",
                    }
                ],
            }),
            content_type="application/json",
        )
        self.assertEqual(r_frac.status_code, 400)

        # F12: DefaultParameter mismatch rejected (P05)
        dp = DefaultParameter.objects.create(
            default_parameter_id="dp_strict_1",
            parameter_key="hourly_wage",
            value=Decimal("60000"),
            unit="VND/hour",
            source="Official",
        )
        r_dp_mismatch = self.analyst_client.post(
            "/api/parameter-configurations/",
            data=json.dumps({
                "revision_id": "rev_fail_1",
                "scenario_name": "DP Mismatch",
                "values": [
                    {
                        "target_uri": uris["admin"],
                        "parameter_key": "hourly_wage",
                        "value": "99999",
                        "unit": "VND/hour",
                        "source": "Official",
                        "default_parameter_id": dp.default_parameter_id,
                    }
                ],
            }),
            content_type="application/json",
        )
        self.assertEqual(r_dp_mismatch.status_code, 400)

    # 8. P09 Session Authentication Endpoints (/api/auth/login, /me, /logout)
    def test_08_auth_session_endpoints(self):
        c = Client()
        self.assertEqual(c.get("/api/auth/me/").status_code, 401)
        bad = c.post(
            "/api/auth/login/",
            data=json.dumps({"username": "analyst1", "password": "WrongPassword"}),
            content_type="application/json",
        )
        self.assertEqual(bad.status_code, 401)

        ok = c.post(
            "/api/auth/login/",
            data=json.dumps({"username": "analyst1", "password": "StrongTestPassword!123"}),
            content_type="application/json",
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["username"], "analyst1")
        self.assertIn("Analyst", ok.json()["roles"])

        me = c.get("/api/auth/me/")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.json()["username"], "analyst1")

        out = c.post("/api/auth/logout/")
        self.assertEqual(out.status_code, 200)
        self.assertEqual(c.get("/api/auth/me/").status_code, 401)

    # 9. Phase 3 Web UI Screens, Auth Redirect, Dashboard Summary & Parameter Config List
    def test_09_phase3_web_ui_pages_and_dashboard_summary(self):
        call_command("import_cces_dataset", stdout=io.StringIO())
        call_command("import_pilot_artifacts", stdout=io.StringIO())

        # Anonymous user redirected to /login/
        anon_home = self.anon_client.get("/")
        self.assertEqual(anon_home.status_code, 302)
        self.assertIn("/login/", anon_home["Location"])

        # Login page loads with CSRF cookie
        login_page = self.anon_client.get("/login/")
        self.assertEqual(login_page.status_code, 200)
        self.assertIn("csrftoken", login_page.cookies)

        # Authenticated Analyst can render all Web UI screens
        calc_v3 = CalculationRun.objects.get(configuration__revision__revision_id="pilot_rev_V3_ND58_POST243")
        for url in [
            "/",
            "/documents/",
            "/analyses/",
            "/review/",
            "/parameters/",
            "/results/",
            f"/trace/{calc_v3.calculation_run_id}/",
            "/graph/",
            "/reports/",
        ]:
            resp = self.analyst_client.get(url)
            self.assertEqual(resp.status_code, 200, f"Failed rendering {url}")

        # Dashboard summary returns real DB counts (zero hard-coded mock metrics)
        dash = self.analyst_client.get("/api/dashboard-summary/")
        self.assertEqual(dash.status_code, 200)
        d = dash.json()
        self.assertEqual(d["kpis"]["document_versions"], 4)
        self.assertEqual(d["kpis"]["legal_provisions"], 159)
        self.assertEqual(d["kpis"]["analysis_runs"], 3)
        self.assertEqual(d["kpis"]["quantified_estimates"], 3)

        # Parameter configurations collection GET works
        cfgs = self.analyst_client.get("/api/parameter-configurations/")
        self.assertEqual(cfgs.status_code, 200)
        self.assertEqual(len(cfgs.json()["parameter_configurations"]), 3)

    # 10. Task 18 P01-P05 Regression: FeeCost contract, provenance, reviewed_corrections & Dashboard no double-count
    def test_10_task18_p01_p05_integration_contracts(self):
        call_command("import_cces_dataset", stdout=io.StringIO())
        call_command("import_pilot_artifacts", stdout=io.StringIO())

        # P01 & P05: Authoritative parameter_units & available_default_parameters on recommendations
        dp_fee = DefaultParameter.objects.create(
            default_parameter_id="dp_fee_test",
            parameter_key="fee_amount",
            value=Decimal("500000"),
            unit="VND",
            source="Circular Fee Schedule",
        )
        recs = self.analyst_client.get("/api/knowledge-revisions/pilot_rev_V1_ND135/parameter-recommendations/").json()
        self.assertEqual(recs["parameter_units"]["fee_amount"], "VND")
        self.assertEqual(recs["parameter_units"]["frequency_per_year"], "events/year")
        self.assertTrue(any(d["default_parameter_id"] == "dp_fee_test" for d in recs["available_default_parameters"]))

        # P01 & P05: FeeCost synthetic fixture with fee_amount (DEFAULT_PARAMETER), events/year (WORKBOOK_REFERENCE) & entities
        doc = LegalDocument.objects.create(
            document_version_id="FEE_DOC__V1_FEE",
            document_id="FEE_DOC",
            version_id="V1_FEE",
            document_number="FEE-01/2026",
            title="Synthetic Fee Regulation",
        )
        LegalProvision.objects.create(
            provision_id="FEE_P1",
            document_version=doc,
            provision_code="Art 5",
            provision_text="Enterprise pays official fee.",
            provision_status="Active",
        )
        ar_fee = AnalysisRun.objects.create(
            analysis_run_id="syn_ar_V1_FEE",
            document_version=doc,
            analysis_scope={"version_id": "V1_FEE", "provision_ids": ["FEE_P1"]},
            processing_status="READY",
        )
        store = ArtifactStorage()
        owl_p, meta_p, diag_p, side_p, uris = _build_synthetic_confirmed_kg(
            store.revision_dir("rev_fee_1"),
            version_id="V1_FEE",
            components_spec=[{"key": "fee", "cost_class": "FeeCost"}],
            confirmed=False,
        )
        kg_rel = store.to_rel_ref(owl_p)
        kg_sha = sha256_file(owl_p)
        diag_obj = json.loads(diag_p.read_text(encoding="utf-8"))
        diag_obj["components"] = [{
            "component_uri": uris["fee"],
            "provision_id": "FEE_P1",
            "inferred_cost_classes": ["FeeCost"],
            "classification_status": "CLASSIFIED_SINGLE",
        }]
        diag_p.write_text(json.dumps(diag_obj, ensure_ascii=False, indent=2), encoding="utf-8")
        store.write_json_immutable(
            "revisions/rev_fee_1/manifest.json",
            {
                "revision_id": "rev_fee_1",
                "analysis_run_id": ar_fee.analysis_run_id,
                "version_id": "V1_FEE",
                "reasoned_with_pellet": True,
                "kg_reference": kg_rel,
                "metadata_reference": store.to_rel_ref(meta_p),
                "diagnostics_reference": store.to_rel_ref(diag_p),
                "sidecar_reference": store.to_rel_ref(side_p),
                "snapshot_hash": kg_sha,
            },
        )
        rev_fee = KnowledgeRevision.objects.create(
            revision_id="rev_fee_1",
            analysis_run=ar_fee,
            kg_reference=kg_rel,
            snapshot_hash=kg_sha,
            review_status="DRAFT_PENDING_REVIEW",
        )
        cfg_resp = self.analyst_client.post(
            "/api/parameter-configurations/",
            data=json.dumps({
                "revision_id": rev_fee.revision_id,
                "scenario_name": "FeeCost Provenance Test",
                "values": [
                    {"target_uri": uris["fee"], "parameter_key": "fee_amount", "default_parameter_id": dp_fee.default_parameter_id},
                    {"target_uri": uris["fee"], "parameter_key": "frequency_per_year", "value": "2", "unit": "events/year", "source": "Workbook", "parameter_type": "WORKBOOK_REFERENCE"},
                    {"target_uri": uris["fee"], "parameter_key": "affected_entities", "value": "10", "unit": "entities", "source": "Analyst", "parameter_type": "USER_SCENARIO"},
                ],
            }),
            content_type="application/json",
        )
        self.assertEqual(cfg_resp.status_code, 201, cfg_resp.content)
        cfg_detail = self.analyst_client.get(f"/api/parameter-configurations/{cfg_resp.json()['configuration_id']}/").json()
        by_key = {v["parameter_key"]: v for v in cfg_detail["values"]}
        self.assertEqual(by_key["fee_amount"]["parameter_type"], "DEFAULT_PARAMETER")
        self.assertEqual(Decimal(by_key["fee_amount"]["value"]), Decimal("500000"))
        self.assertEqual(by_key["frequency_per_year"]["parameter_type"], "WORKBOOK_REFERENCE")
        self.assertEqual(by_key["frequency_per_year"]["unit"], "events/year")
        self.assertEqual(by_key["affected_entities"]["parameter_type"], "USER_SCENARIO")

        # P04: Dashboard semantic integrity — distinct legal_version_scopes vs document_version_records, no double-count
        dash1 = self.analyst_client.get("/api/dashboard-summary/").json()
        self.assertEqual(dash1["kpis"]["document_version_records"], 5)  # 4 official + 1 synthetic
        self.assertEqual(dash1["kpis"]["legal_version_scopes"], 4)  # 3 official + 1 synthetic
        # Running 2 CalculationRuns on the same revision must NOT double-count CostComponents in active scope
        c1 = execute_calculation_run(
            config=ParameterConfiguration.objects.get(pk=cfg_resp.json()["configuration_id"]),
            mode="TECHNICAL_PREVIEW",
            requested_basis=BASIS_PER_EVENT_PER_ENTITY,
        )
        c2 = execute_calculation_run(
            config=ParameterConfiguration.objects.get(pk=cfg_resp.json()["configuration_id"]),
            mode="TECHNICAL_PREVIEW",
            requested_basis=BASIS_PER_EVENT_PER_ENTITY,
        )
        self.assertNotEqual(c1.calculation_run_id, c2.calculation_run_id)
        dash2 = self.analyst_client.get("/api/dashboard-summary/").json()
        self.assertEqual(dash2["kpis"]["unique_cost_components_active_scope"], 1, {"active": dash2["active_run"], "errors": dash2["artifact_errors"], "dist": dash2["cost_class_distribution"]})
        self.assertEqual(sum(dash2["cost_class_distribution"].values()), 1)

    # 11. Task 19 System Testing: Review Semantic Safety, Security, Recovery & Dual-Scenario Immutability
    def test_11_task19_system_security_recovery_and_review_safety(self):
        call_command("import_cces_dataset", stdout=io.StringIO())

        # S1: Open redirect sanitization on /login/?next=//evil.com
        r_redir = self.anon_client.get("/login/?next=//evil.com")
        self.assertEqual(r_redir.status_code, 200)
        self.assertNotContains(r_redir, "//evil.com")

        # S2: DatasetLoader init failure in prepare_analysis_run NEVER leaves run stuck in RUNNING
        run_fail_ds = create_analysis_run(document_version_id="DOC01__V1_ND135", provision_ids=["V1_ND135_2_7_6_0"])
        with self.assertRaises(Exception):
            prepare_analysis_run(
                run_fail_ds,
                extraction_mode="CACHE_ONLY",
                workbook_path=Path(self._tmp.name) / "missing_workbook.xlsx",
            )
        run_fail_ds.refresh_from_db()
        self.assertEqual(run_fail_ds.processing_status, "FAILED")

        # Build synthetic confirmed revision with 1 AdministrativeCost component for S3-S6
        doc = LegalDocument.objects.create(
            document_version_id="SEC_DOC__V1_SEC",
            document_id="SEC_DOC",
            version_id="V1_SEC",
            document_number="SEC-01/2026",
            title="Security & Recovery Test Doc",
        )
        LegalProvision.objects.create(
            provision_id="SEC_P1",
            document_version=doc,
            provision_code="Art 1",
            provision_text="Enterprise must file report.",
            provision_status="Active",
        )
        ar = AnalysisRun.objects.create(
            analysis_run_id="syn_ar_V1_SEC",
            document_version=doc,
            analysis_scope={"version_id": "V1_SEC", "provision_ids": ["SEC_P1"]},
            processing_status="READY",
        )
        store = ArtifactStorage()
        owl_p, meta_p, diag_p, side_p, uris = _build_synthetic_confirmed_kg(
            store.revision_dir("rev_sec_1"),
            version_id="V1_SEC",
            components_spec=[{"key": "admin", "cost_class": "AdministrativeCost", "provision_id": "SEC_P1"}],
            confirmed=False,
        )
        diag_obj = json.loads(diag_p.read_text(encoding="utf-8"))
        diag_obj["components"] = [{
            "component_uri": uris["admin"],
            "provision_id": "SEC_P1",
            "inferred_cost_classes": ["AdministrativeCost"],
            "classification_status": "CLASSIFIED_SINGLE",
        }]
        diag_p.write_text(json.dumps(diag_obj, ensure_ascii=False, indent=2), encoding="utf-8")
        kg_rel = store.to_rel_ref(owl_p)
        kg_sha = sha256_file(owl_p)
        store.write_json_immutable(
            "revisions/rev_sec_1/manifest.json",
            {
                "revision_id": "rev_sec_1",
                "analysis_run_id": ar.analysis_run_id,
                "version_id": "V1_SEC",
                "reasoned_with_pellet": True,
                "kg_reference": kg_rel,
                "metadata_reference": store.to_rel_ref(meta_p),
                "diagnostics_reference": store.to_rel_ref(diag_p),
                "sidecar_reference": store.to_rel_ref(side_p),
                "snapshot_hash": kg_sha,
            },
        )
        rev = KnowledgeRevision.objects.create(
            revision_id="rev_sec_1",
            analysis_run=ar,
            kg_reference=kg_rel,
            snapshot_hash=kg_sha,
            review_status="DRAFT_PENDING_REVIEW",
        )

        # S3: CONFIRMED_NO_COST contradicting existing CostComponent -> 400
        r_contra = self.analyst_client.post(
            "/api/knowledge-revisions/rev_sec_1/confirm/",
            data=json.dumps({
                "scope_complete": True,
                "review_decisions": [{"provision_id": "SEC_P1", "decision": "CONFIRMED_NO_COST", "notes": "Wrong"}],
            }),
            content_type="application/json",
        )
        self.assertEqual(r_contra.status_code, 400)
        self.assertNotIn("Traceback", r_contra.content.decode("utf-8"))

        # S4: NEEDS_MORE_INFO with scope_complete=True -> 400
        r_nmi = self.analyst_client.post(
            "/api/knowledge-revisions/rev_sec_1/confirm/",
            data=json.dumps({
                "scope_complete": True,
                "review_decisions": [{"provision_id": "SEC_P1", "decision": "NEEDS_MORE_INFO", "notes": "Pending"}],
            }),
            content_type="application/json",
        )
        self.assertEqual(r_nmi.status_code, 400)

        # S5: EXCLUDED_OUT_OF_SCOPE without rationale notes -> 400
        r_excl = self.analyst_client.post(
            "/api/knowledge-revisions/rev_sec_1/confirm/",
            data=json.dumps({
                "scope_complete": True,
                "review_decisions": [{"provision_id": "SEC_P1", "decision": "EXCLUDED_OUT_OF_SCOPE", "notes": ""}],
            }),
            content_type="application/json",
        )
        self.assertEqual(r_excl.status_code, 400)

        # Confirm legitimately
        r_ok = self.analyst_client.post(
            "/api/knowledge-revisions/rev_sec_1/confirm/",
            data=json.dumps({
                "scope_complete": True,
                "review_decisions": [{"provision_id": "SEC_P1", "decision": "CONFIRMED_COST", "notes": "Verified"}],
            }),
            content_type="application/json",
        )
        self.assertEqual(r_ok.status_code, 200)
        rev.refresh_from_db()

        # S6 (Extended for P03): Two CalculationRuns on SAME revision with different parameters
        # Verify distinct configs/calcs, zero new revisions, zero LLM/Extraction/Pellet re-runs, and unchanged hashes/report A
        rev_count_before = KnowledgeRevision.objects.count()
        cfg_a = create_parameter_configuration(
            revision=rev,
            scenario_name="Scenario A",
            values=[
                {"target_uri": uris["admin"], "parameter_key": "hourly_wage", "value": "50000", "unit": "VND/hour", "source": "A"},
                {"target_uri": uris["admin"], "parameter_key": "preparation_time_hours", "value": "2", "unit": "hours", "source": "A"},
                {"target_uri": uris["admin"], "parameter_key": "travel_time_hours", "value": "0", "unit": "hours", "source": "A"},
                {"target_uri": uris["admin"], "parameter_key": "service_cost", "value": "0", "unit": "VND", "source": "A"},
            ],
        )
        calc_a = execute_calculation_run(config=cfg_a, mode=MODE_PRODUCTION, requested_basis=BASIS_PER_EVENT_PER_ENTITY)
        from cces_app.services import build_report_input_ref_for_calculation
        ref_a_before = build_report_input_ref_for_calculation(calc_a)
        owl_a_sha_before = sha256_file(ref_a_before.calculated_owl_path)
        sum_a_sha_before = sha256_file(ref_a_before.calculation_summary_path)
        rep_a_before = self.analyst_client.get(f"/api/calculation-runs/{calc_a.calculation_run_id}/report/").json()

        with (
            patch("cces_app.services.ExtractionService", side_effect=AssertionError("Extraction must NOT run on param revision")),
            patch("cces_app.services.create_extraction_client", side_effect=AssertionError("LLM client must NOT run on param revision")),
            patch("cces_app.services.ReasoningService.reason_snapshot", side_effect=AssertionError("Pellet must NOT re-run on param revision")),
        ):
            cfg_b = create_parameter_configuration(
                revision=rev,
                scenario_name="Scenario B",
                values=[
                    {"target_uri": uris["admin"], "parameter_key": "hourly_wage", "value": "100000", "unit": "VND/hour", "source": "B"},
                    {"target_uri": uris["admin"], "parameter_key": "preparation_time_hours", "value": "3", "unit": "hours", "source": "B"},
                    {"target_uri": uris["admin"], "parameter_key": "travel_time_hours", "value": "0", "unit": "hours", "source": "B"},
                    {"target_uri": uris["admin"], "parameter_key": "service_cost", "value": "0", "unit": "VND", "source": "B"},
                ],
            )
            calc_b = execute_calculation_run(config=cfg_b, mode=MODE_PRODUCTION, requested_basis=BASIS_PER_EVENT_PER_ENTITY)

        self.assertNotEqual(cfg_a.configuration_id, cfg_b.configuration_id)
        self.assertNotEqual(calc_a.calculation_run_id, calc_b.calculation_run_id)
        self.assertEqual(KnowledgeRevision.objects.count(), rev_count_before)
        self.assertEqual(sha256_file(ref_a_before.calculated_owl_path), owl_a_sha_before)
        self.assertEqual(sha256_file(ref_a_before.calculation_summary_path), sum_a_sha_before)

        rep_a = self.analyst_client.get(f"/api/calculation-runs/{calc_a.calculation_run_id}/report/").json()
        rep_b = self.analyst_client.get(f"/api/calculation-runs/{calc_b.calculation_run_id}/report/").json()
        self.assertEqual(rep_a["cost_estimates"][0]["amount"], "100000")
        self.assertEqual(rep_a_before["report_metadata"]["calculated_owl_sha256"], rep_a["report_metadata"]["calculated_owl_sha256"])
        self.assertEqual(rep_b["cost_estimates"][0]["amount"], "300000")
        hist_ids = [c["calculation_run_id"] for c in self.analyst_client.get("/api/calculation-runs/").json()["calculation_runs"]]
        self.assertIn(calc_a.calculation_run_id, hist_ids)
        self.assertIn(calc_b.calculation_run_id, hist_ids)

        # S7: Artifact tampering detected -> 409 INTEGRITY_ERROR without stack trace
        calc_owl_p = ref_a_before.calculated_owl_path
        calc_owl_p.write_text(calc_owl_p.read_text(encoding="utf-8") + "\n<!-- tampered -->", encoding="utf-8")
        r_tamper = self.analyst_client.get(f"/api/calculation-runs/{calc_a.calculation_run_id}/report/")
        self.assertEqual(r_tamper.status_code, 409)
        self.assertEqual(r_tamper.json()["error_code"], "INTEGRITY_ERROR")
        self.assertNotIn("Traceback", r_tamper.content.decode("utf-8"))

    # 12. Final Business Logic Consistency Patch: P01 (7 cases), P02 (Official Data Consistency), P04 (2x2 Matrix)
    def test_12_final_business_logic_p01_p04_consistency(self):
        from cces_app.services import verify_official_reference_data_consistency
        from rdflib import Graph, Namespace, RDF

        CCES_NS = Namespace("https://example.org/cces/ontology#")
        call_command("import_cces_dataset", stdout=io.StringIO())

        # --- P02: Official Reference Data Consistency ---
        p02_rep = verify_official_reference_data_consistency(strict_extra=True)
        self.assertEqual(p02_rep["expected_document_version_records"], 4)
        self.assertEqual(p02_rep["expected_legal_version_scopes"], 3)
        self.assertEqual(p02_rep["expected_provisions"], 159)

        # Detect modified official provision (bypass model guard via queryset .update to simulate DB drift)
        orig_text = LegalProvision.objects.get(pk="V1_ND135_2_7_6_0").provision_text
        LegalProvision.objects.filter(pk="V1_ND135_2_7_6_0").update(provision_text="DRIFTED_TEXT")
        with self.assertRaises(ValidationError):
            verify_official_reference_data_consistency(strict_extra=True)
        # Restore clean text
        LegalProvision.objects.filter(pk="V1_ND135_2_7_6_0").update(provision_text=orig_text)

        # Helper to create synthetic multi-provision reasoned revision
        def _make_rev(tag: str, prov_ids: list[str], comps_spec: list[dict]):
            doc = LegalDocument.objects.create(
                document_version_id=f"BL_{tag}__V_{tag}",
                document_id=f"BL_{tag}",
                version_id=f"V_{tag}",
                document_number=f"BL-{tag}/2026",
                title=f"Business Logic Test {tag}",
            )
            for pid in prov_ids:
                LegalProvision.objects.create(
                    provision_id=pid,
                    document_version=doc,
                    provision_code=pid,
                    provision_text=f"Text for {pid}",
                    provision_status="Active",
                )
            ar = AnalysisRun.objects.create(
                analysis_run_id=f"syn_ar_V_{tag}",
                document_version=doc,
                analysis_scope={"version_id": f"V_{tag}", "provision_ids": prov_ids},
                processing_status="READY",
            )
            store = ArtifactStorage()
            rev_id = f"rev_bl_{tag}"
            owl_p, meta_p, diag_p, side_p, uris = _build_synthetic_confirmed_kg(
                store.revision_dir(rev_id),
                version_id=f"V_{tag}",
                components_spec=comps_spec,
                confirmed=False,
            )
            diag_obj = json.loads(diag_p.read_text(encoding="utf-8"))
            diag_obj["components"] = [
                {
                    "component_uri": uris[cs["key"]],
                    "provision_id": cs["provision_id"],
                    "inferred_cost_classes": [cs["cost_class"]],
                    "classification_status": "CLASSIFIED_SINGLE",
                }
                for cs in comps_spec
            ]
            diag_p.write_text(json.dumps(diag_obj, ensure_ascii=False, indent=2), encoding="utf-8")
            kg_rel = store.to_rel_ref(owl_p)
            kg_sha = sha256_file(owl_p)
            store.write_json_immutable(
                f"revisions/{rev_id}/manifest.json",
                {
                    "revision_id": rev_id,
                    "analysis_run_id": ar.analysis_run_id,
                    "version_id": f"V_{tag}",
                    "reasoned_with_pellet": True,
                    "kg_reference": kg_rel,
                    "metadata_reference": store.to_rel_ref(meta_p),
                    "diagnostics_reference": store.to_rel_ref(diag_p),
                    "sidecar_reference": store.to_rel_ref(side_p),
                    "snapshot_hash": kg_sha,
                },
            )
            rev = KnowledgeRevision.objects.create(
                revision_id=rev_id,
                analysis_run=ar,
                kg_reference=kg_rel,
                snapshot_hash=kg_sha,
                review_status="DRAFT_PENDING_REVIEW",
            )
            return rev, uris, store

        def _admin_vals(uri: str, wage: str = "50000"):
            return [
                {"target_uri": uri, "parameter_key": "hourly_wage", "value": wage, "unit": "VND/hour", "source": "Test"},
                {"target_uri": uri, "parameter_key": "preparation_time_hours", "value": "2", "unit": "hours", "source": "Test"},
                {"target_uri": uri, "parameter_key": "travel_time_hours", "value": "0", "unit": "hours", "source": "Test"},
                {"target_uri": uri, "parameter_key": "service_cost", "value": "0", "unit": "VND", "source": "Test"},
            ]

        # --- P01 Cases 1, 2, 3, 4: Mixed scope (CONFIRMED_COST + EXCLUDED_OUT_OF_SCOPE + NEEDS_MORE_INFO) ---
        rev_mix, uris_mix, store_mix = _make_rev(
            "MIX",
            ["MIX_P1", "MIX_P2", "MIX_P3"],
            [
                {"key": "c1", "cost_class": "AdministrativeCost", "provision_id": "MIX_P1"},
                {"key": "c2", "cost_class": "AdministrativeCost", "provision_id": "MIX_P2"},
                {"key": "c3", "cost_class": "AdministrativeCost", "provision_id": "MIX_P3"},
            ],
        )
        confirm_knowledge_revision(
            rev_mix,
            reviewer_username="analyst1",
            scope_complete=False,  # required when NEEDS_MORE_INFO present
            review_decisions=[
                {"provision_id": "MIX_P1", "decision": "CONFIRMED_COST", "notes": "Eligible"},
                {"provision_id": "MIX_P2", "decision": "EXCLUDED_OUT_OF_SCOPE", "notes": "Outside study scope"},
                {"provision_id": "MIX_P3", "decision": "NEEDS_MORE_INFO", "notes": "Awaiting cross-ref"},
            ],
        )
        cfg_mix = create_parameter_configuration(
            revision=rev_mix,
            scenario_name="Mixed Scope Scenario",
            values=_admin_vals(uris_mix["c1"], "60000") + _admin_vals(uris_mix["c2"], "70000") + _admin_vals(uris_mix["c3"], "80000"),
        )
        calc_mix = execute_calculation_run(config=cfg_mix, mode=MODE_PRODUCTION, requested_basis=BASIS_PER_EVENT_PER_ENTITY)
        rep_mix = self.analyst_client.get(f"/api/calculation-runs/{calc_mix.calculation_run_id}/report/").json()
        # Only MIX_P1 (120000) is estimated; MIX_P2 & MIX_P3 must NOT produce Production estimates!
        self.assertEqual(len(rep_mix["cost_estimates"]), 1)
        self.assertEqual(rep_mix["cost_estimates"][0]["amount"], "120000")
        self.assertEqual(calc_mix.result_status, "Partial")
        # All 3 CostComponents remain preserved in calculated OWL KG (never deleted!)
        from cces_app.services import build_report_input_ref_for_calculation
        g_mix = Graph().parse(build_report_input_ref_for_calculation(calc_mix).calculated_owl_path)
        self.assertEqual(len(set(g_mix.subjects(RDF.type, CCES_NS.AdministrativeCost))), 3)

        # --- P01 Case 5: All Excluded -> Insufficient Data (NEVER No Cost or 0 VND) ---
        rev_ex, uris_ex, _ = _make_rev(
            "EX", ["EX_P1"], [{"key": "c1", "cost_class": "AdministrativeCost", "provision_id": "EX_P1"}]
        )
        confirm_knowledge_revision(
            rev_ex,
            reviewer_username="analyst1",
            scope_complete=True,
            review_decisions=[{"provision_id": "EX_P1", "decision": "EXCLUDED_OUT_OF_SCOPE", "notes": "Excluded"}],
        )
        cfg_ex = create_parameter_configuration(revision=rev_ex, scenario_name="All Excluded", values=_admin_vals(uris_ex["c1"]))
        calc_ex = execute_calculation_run(config=cfg_ex, mode=MODE_PRODUCTION, requested_basis=BASIS_PER_EVENT_PER_ENTITY)
        self.assertEqual(calc_ex.result_status, "Insufficient Data")

        # --- P01 Case 7: CONFIRMED_COST without mapped component -> NEVER No Cost or Complete ---
        rev_unm, _, _ = _make_rev("UNM", ["UNM_P1"], [])
        confirm_knowledge_revision(
            rev_unm,
            reviewer_username="analyst1",
            scope_complete=True,
            review_decisions=[{"provision_id": "UNM_P1", "decision": "CONFIRMED_COST", "notes": "Unmapped cost"}],
        )
        cfg_unm = create_parameter_configuration(revision=rev_unm, scenario_name="Unmapped Cost", values=[])
        calc_unm = execute_calculation_run(config=cfg_unm, mode=MODE_PRODUCTION, requested_basis=BASIS_PER_EVENT_PER_ENTITY)
        self.assertEqual(calc_unm.result_status, "Insufficient Data")

        # --- P01 Case 6: Tampered review_decisions.json -> PRODUCTION blocked (ReviewGateError / 409) ---
        rd_p = store_mix.resolve_ref(f"revisions/{rev_mix.revision_id}/review_decisions.json")
        rd_p.write_text(rd_p.read_text(encoding="utf-8") + " ", encoding="utf-8")
        r_tamp_rd = self.analyst_client.post(
            "/api/calculation-runs/",
            data=json.dumps({"configuration_id": cfg_mix.configuration_id, "mode": MODE_PRODUCTION}),
            content_type="application/json",
        )
        self.assertEqual(r_tamp_rd.status_code, 409)

        # --- P04: 2x2 Matrix (Draft/Confirmed x Production/Technical Preview) ---
        rev_p4, uris_p4, _ = _make_rev(
            "P4", ["P4_P1"], [{"key": "c1", "cost_class": "AdministrativeCost", "provision_id": "P4_P1"}]
        )
        cfg_p4 = create_parameter_configuration(revision=rev_p4, scenario_name="P4 Matrix", values=_admin_vals(uris_p4["c1"], "50000"))

        # 1) Draft + Production -> 409 blocked
        r_dp = self.analyst_client.post(
            "/api/calculation-runs/",
            data=json.dumps({"configuration_id": cfg_p4.configuration_id, "mode": MODE_PRODUCTION}),
            content_type="application/json",
        )
        self.assertEqual(r_dp.status_code, 409)

        # 2) Draft + Technical Preview -> is_preview_unconfirmed=True
        c_dtp = execute_calculation_run(config=cfg_p4, mode="TECHNICAL_PREVIEW", requested_basis=BASIS_PER_EVENT_PER_ENTITY)
        rep_dtp = self.analyst_client.get(f"/api/calculation-runs/{c_dtp.calculation_run_id}/report/").json()
        self.assertTrue(rep_dtp["report_metadata"]["is_preview_unconfirmed"])

        # Confirm rev_p4
        confirm_knowledge_revision(
            rev_p4,
            reviewer_username="analyst1",
            scope_complete=True,
            review_decisions=[{"provision_id": "P4_P1", "decision": "CONFIRMED_COST", "notes": "Confirmed"}],
        )

        # 3) Confirmed + Production -> is_preview_unconfirmed=False, CSV CONFIRMED
        c_cp = execute_calculation_run(config=cfg_p4, mode=MODE_PRODUCTION, requested_basis=BASIS_PER_EVENT_PER_ENTITY)
        rep_cp = self.analyst_client.get(f"/api/calculation-runs/{c_cp.calculation_run_id}/report/").json()
        self.assertFalse(rep_cp["report_metadata"]["is_preview_unconfirmed"])
        csv_cp = self.analyst_client.get(f"/api/calculation-runs/{c_cp.calculation_run_id}/export/", {"format": "csv"}).content.decode("utf-8-sig")
        self.assertIn("CONFIRMED", csv_cp)
        self.assertNotIn("PREVIEW_UNCONFIRMED", csv_cp)

        # 4) Confirmed + Technical Preview -> MUST remain is_preview_unconfirmed=True across report, graph & CSV!
        c_ctp = execute_calculation_run(config=cfg_p4, mode="TECHNICAL_PREVIEW", requested_basis=BASIS_PER_EVENT_PER_ENTITY)
        rep_ctp = self.analyst_client.get(f"/api/calculation-runs/{c_ctp.calculation_run_id}/report/").json()
        self.assertTrue(rep_ctp["report_metadata"]["is_preview_unconfirmed"])
        graph_ctp = self.analyst_client.get(f"/api/calculation-runs/{c_ctp.calculation_run_id}/graph/").json()
        self.assertTrue(any("PREVIEW_UNCONFIRMED" in w for w in graph_ctp["warnings"]))
        csv_ctp = self.analyst_client.get(f"/api/calculation-runs/{c_ctp.calculation_run_id}/export/", {"format": "csv"}).content.decode("utf-8-sig")
        self.assertIn("PREVIEW_UNCONFIRMED", csv_ctp)
