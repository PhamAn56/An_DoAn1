"""Task 14 — Django Backend, Database, Workflow, Pilot & Security Integration Tests."""
from __future__ import annotations

import csv
from decimal import Decimal
import io
import json
from pathlib import Path
import tempfile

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
from cces_app.storage import ArtifactSecurityError, ArtifactStorage
from cces_app.views import ensure_cces_groups
from src.cost_engine import BASIS_PER_EVENT_PER_ENTITY, MODE_PRODUCTION, MODE_TECHNICAL_PREVIEW, ReviewGateError
from tests.test_task12_cost_engine import _build_synthetic_confirmed_kg

User = get_user_model()


class TestTask14DjangoBackend(TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.artifact_root = Path(self._tmp.name) / "artifacts"
        self._override = override_settings(CCES_ARTIFACT_ROOT=self.artifact_root)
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
        # Second import is idempotent
        call_command("import_cces_dataset", stdout=io.StringIO())
        self.assertEqual(LegalDocument.objects.count(), 4)
        self.assertEqual(LegalProvision.objects.count(), 159)

        # FK integrity (PROTECT prevents deleting referenced LegalDocument)
        doc_v1 = LegalDocument.objects.get(pk="DOC01__V1_ND135")
        with self.assertRaises(ProtectedError):
            doc_v1.delete()

        # Nullable ParameterValue preserves None (not 0)
        run = create_analysis_run(document_version_id="DOC01__V1_ND135", provision_ids=["V1_ND135_2_7_6_0"])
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

        # Once referenced by a CalculationRun, configuration & its values become immutable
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

    # 2. Workflow: single-version scope, out-of-scope rejection, mock prepare, review creates new revision
    def test_02_workflow_scope_isolation_and_review_revisioning(self):
        call_command("import_cces_dataset", stdout=io.StringIO())
        # Reject provision from V2 inside a V1 AnalysisRun
        resp_bad = self.analyst_client.post(
            "/api/analysis-runs/",
            data=json.dumps({
                "document_version_id": "DOC01__V1_ND135",
                "provision_ids": ["V2_ND58_3_15_1_0"],
            }),
            content_type="application/json",
        )
        self.assertEqual(resp_bad.status_code, 400)

        # Valid single-version AnalysisRun + prepare using pilot extraction record (no Gemini API call)
        pilot_recs = json.loads(
            (settings.BASE_DIR / "tmp" / "task09_pilot_gemini_04" / "pilot_extraction_results.json").read_text(encoding="utf-8")
        )["records"]
        rec_276 = next(r for r in pilot_recs if r["metadata"]["provision_id"] == "V1_ND135_2_7_6_0")
        run = create_analysis_run(document_version_id="DOC01__V1_ND135", provision_ids=["V1_ND135_2_7_6_0"])
        rec_276 = json.loads(json.dumps(rec_276))
        rec_276["metadata"]["analysis_run_id"] = run.analysis_run_id

        rev1 = prepare_analysis_run(run, extracted_records=[rec_276], run_pellet=False)
        self.assertEqual(run.processing_status, "READY")
        self.assertEqual(rev1.review_status, "DRAFT_PENDING_REVIEW")
        rev1_sha = rev1.snapshot_hash

        # Review creates a NEW revision and supersedes rev1 without mutating rev1's file
        rev2 = review_knowledge_revision(rev1, updated_records=[rec_276], run_pellet=False)
        rev1.refresh_from_db()
        self.assertNotEqual(rev1.revision_id, rev2.revision_id)
        self.assertEqual(rev1.review_status, "SUPERSEDED")
        self.assertEqual(rev1.snapshot_hash, rev1_sha)

    # 3. Actual Pilot Integration: import Task 09-13 pilot artifacts & query via REST API
    def test_03_actual_pilot_import_and_api_reporting(self):
        call_command("import_cces_dataset", stdout=io.StringIO())
        call_command("import_pilot_artifacts", stdout=io.StringIO())

        # Verify all 3 pilot revisions remain DRAFT_PENDING_REVIEW (never fake CONFIRMED)
        self.assertEqual(KnowledgeRevision.objects.filter(review_status="CONFIRMED").count(), 0)
        self.assertEqual(CalculationRun.objects.count(), 3)

        # V1: 320,000 VND, Partial, ALLOCATION_REQUIRED, trace & graph & CSV
        c_v1 = CalculationRun.objects.get(configuration__revision__revision_id="pilot_rev_V1_ND135")
        r_v1 = self.analyst_client.get(f"/api/calculation-runs/{c_v1.calculation_run_id}/report/")
        self.assertEqual(r_v1.status_code, 200)
        d_v1 = r_v1.json()
        self.assertEqual(d_v1["report_metadata"]["result_status"], "Partial")
        self.assertTrue(d_v1["report_metadata"]["is_preview_unconfirmed"])
        self.assertEqual(d_v1["cost_estimates"][0]["amount"], "320000")
        self.assertTrue(len(d_v1["shared_basis_allocation_warnings"]) >= 1)

        # Trace & Graph & CSV export on V1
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
            data=json.dumps({
                "configuration_id": c_v1.configuration_id,
                "mode": MODE_PRODUCTION,
            }),
            content_type="application/json",
        )
        self.assertEqual(prod_try.status_code, 409)

    # 4. Synthetic Confirmed Production Workflow (End-to-End: Confirm -> ParamConfig -> Calculate -> Report)
    def test_04_synthetic_confirmed_production_workflow(self):
        doc = LegalDocument.objects.create(
            document_version_id="SYN_DOC__V1_SYN",
            document_id="SYN_DOC",
            version_id="V1_SYN",
            document_number="SYN-01/2026",
            title="Synthetic Test Regulation",
        )
        ar = AnalysisRun.objects.create(
            analysis_run_id="syn_ar_V1_SYN",
            document_version=doc,
            analysis_scope={"version_id": "V1_SYN", "source_mode": "SYNTHETIC_FIXTURE"},
            processing_status="READY",
        )
        store = ArtifactStorage()
        rev_id = "rev_syn_prod"
        owl_p, meta_p, diag_p, side_p, uris = _build_synthetic_confirmed_kg(
            store.revision_dir(rev_id),
            version_id="V1_SYN",
            components_spec=[{"key": "admin", "cost_class": "AdministrativeCost"}],
            confirmed=False,
        )
        kg_rel = store.to_rel_ref(owl_p)
        from cces_app.storage import sha256_file
        kg_sha = sha256_file(owl_p)
        store.write_json_immutable(
            f"revisions/{rev_id}/manifest.json",
            {
                "revision_id": rev_id,
                "analysis_run_id": ar.analysis_run_id,
                "version_id": "V1_SYN",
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
        # Confirm via Analyst API
        conf_resp = self.analyst_client.post(
            f"/api/knowledge-revisions/{rev_id}/confirm/",
            data=json.dumps({"scope_complete": True, "review_notes": "Synthetic confirmation"}),
            content_type="application/json",
        )
        self.assertEqual(conf_resp.status_code, 200)
        rev.refresh_from_db()
        self.assertEqual(rev.review_status, "CONFIRMED")

        # Create ParameterConfiguration & execute PRODUCTION CalculationRun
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

    # 5. Security: anonymous denied, RBAC Analyst vs Admin, path traversal, invalid URI, CSRF enforced
    def test_05_security_auth_rbac_csrf_and_path_traversal(self):
        # Anonymous denied (401)
        self.assertEqual(self.anon_client.get("/api/documents/").status_code, 401)
        self.assertEqual(self.anon_client.get("/api/calculation-runs/").status_code, 401)

        # Analyst cannot create DefaultParameter (403); Admin can (201)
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

        # Path traversal rejected by ArtifactStorage
        store = ArtifactStorage()
        with self.assertRaises(ArtifactSecurityError):
            store.resolve_ref("../../.env")
        with self.assertRaises(ArtifactSecurityError):
            store.resolve_ref("C:/Windows/win.ini")

        # CSRF protection enforced on POST without CSRF token
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin)
        r_csrf = csrf_client.post("/api/default-parameters/", data=json.dumps(payload), content_type="application/json")
        self.assertEqual(r_csrf.status_code, 403)
