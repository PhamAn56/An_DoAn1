"""Management command: Import actual Task 09–13 Pilot Artifacts into Backend (PREVIEW_UNCONFIRMED)."""
from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from cces_app.models import (
    AnalysisRun,
    CalculationRun,
    KnowledgeRevision,
    LegalDocument,
    ParameterConfiguration,
    ParameterValue,
)
from cces_app.storage import ArtifactStorage, sha256_file


class Command(BaseCommand):
    help = "Import actual Task 09-13 pilot artifacts into private artifact store and SQLite (PREVIEW_UNCONFIRMED)."

    def add_arguments(self, parser):
        parser.add_argument("--base-tmp", type=Path, default=settings.BASE_DIR / "tmp")

    def handle(self, *args, **options):
        base_tmp = Path(options["base_tmp"]).resolve()
        draft_dir = base_tmp / "task11_draft_kg_pilot_02"
        inf_dir = base_tmp / "task11_inferred_kg_pilot_03"
        calc_dir = base_tmp / "task12_cost_engine_pilot_02"
        rep_dir = base_tmp / "task13_reporting_pilot_01"
        store = ArtifactStorage()

        imported = 0
        for ver in ("V1_ND135", "V2_ND58_PRE", "V3_ND58_POST243"):
            inf_meta = json.loads((inf_dir / ver / f"inferred_kg_{ver}_metadata.json").read_text(encoding="utf-8"))
            sum_p = sorted((calc_dir / ver).glob(f"calculation_summary_{ver}_*.json"))[-1]
            sum_obj = json.loads(sum_p.read_text(encoding="utf-8"))
            rep_p = sorted((rep_dir / ver).glob(f"report_{ver}_*.json"))[-1]

            ar_id = inf_meta["analysis_run_id"]
            if AnalysisRun.objects.filter(pk=ar_id).exists():
                self.stdout.write(f"Skipping already imported pilot scope {ver} ({ar_id})")
                continue

            doc_id = inf_meta["document_ids"][0]
            doc_ver = LegalDocument.objects.get(pk=f"{doc_id}__{ver}")

            ar = AnalysisRun.objects.create(
                analysis_run_id=ar_id,
                document_version=doc_ver,
                analysis_scope={
                    "version_id": ver,
                    "provision_ids": inf_meta.get("source_references", []),
                    "source_mode": "IMPORTED_ACTUAL_PILOT",
                },
                processing_status="READY",
            )

            rev_id = f"pilot_rev_{ver}"
            kg_rel, kg_sha = store.copy_immutable(
                inf_dir / ver / f"inferred_kg_{ver}.owl",
                f"revisions/{rev_id}/inferred_kg_{ver}.owl",
            )
            assert kg_sha == inf_meta["inferred_graph_sha256"]
            meta_rel, _ = store.copy_immutable(
                inf_dir / ver / f"inferred_kg_{ver}_metadata.json",
                f"revisions/{rev_id}/inferred_kg_{ver}_metadata.json",
            )
            diag_rel, _ = store.copy_immutable(
                inf_dir / ver / f"classification_diagnostics_{ver}.json",
                f"revisions/{rev_id}/classification_diagnostics_{ver}.json",
            )
            side_rel, _ = store.copy_immutable(
                draft_dir / ver / f"draft_kg_{ver}_sidecar.json",
                f"revisions/{rev_id}/draft_kg_{ver}_sidecar.json",
            )
            store.write_json_immutable(
                f"revisions/{rev_id}/manifest.json",
                {
                    "revision_id": rev_id,
                    "analysis_run_id": ar_id,
                    "version_id": ver,
                    "kg_reference": kg_rel,
                    "metadata_reference": meta_rel,
                    "diagnostics_reference": diag_rel,
                    "sidecar_reference": side_rel,
                    "snapshot_hash": kg_sha,
                    "source_mode": "IMPORTED_ACTUAL_PILOT",
                },
            )
            # NEVER fake confirmed revision for pilot!
            rev = KnowledgeRevision.objects.create(
                revision_id=rev_id,
                analysis_run=ar,
                kg_reference=kg_rel,
                snapshot_hash=kg_sha,
                schema_version="1.0.0",
                review_status="DRAFT_PENDING_REVIEW",
            )

            cfg_id = sum_obj["parameter_config_id"]
            cfg = ParameterConfiguration.objects.create(
                configuration_id=cfg_id,
                revision=rev,
                scenario_name=f"Imported Pilot Preview ({ver})",
            )
            for idx, v in enumerate(sum_obj["parameter_config_snapshot"].get("values", []), start=1):
                ParameterValue.objects.create(
                    parameter_value_id=f"pv_{ver}_{idx:03d}",
                    configuration=cfg,
                    target_uri=v["target_uri"],
                    parameter_key=v["parameter_key"],
                    value=Decimal(v["value"]),
                    unit=v["unit"],
                    source=v["parameter_source"],
                    parameter_type=v["source_type"],
                )

            calc_id = sum_obj["calculation_run_id"]
            store.copy_immutable(
                calc_dir / ver / sum_obj["calculated_owl_file"],
                f"calculations/{calc_id}/{sum_obj['calculated_owl_file']}",
            )
            res_rel, _ = store.copy_immutable(
                sum_p, f"calculations/{calc_id}/{sum_p.name}"
            )
            rep_rel, _ = store.copy_immutable(
                rep_p, f"reports/{calc_id}/{rep_p.name}"
            )
            CalculationRun.objects.create(
                calculation_run_id=calc_id,
                configuration=cfg,
                execution_status=sum_obj["execution_status"],
                result_status=sum_obj["result_status"],
                formula_version=sum_obj["formula_version"],
                result_reference=res_rel,
                report_reference=rep_rel,
            )
            imported += 1

        self.stdout.write(
            self.style.SUCCESS(f"Imported {imported} actual pilot scopes (all DRAFT_PENDING_REVIEW / PREVIEW_UNCONFIRMED).")
        )
