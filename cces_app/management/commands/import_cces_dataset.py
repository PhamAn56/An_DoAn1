"""Management command: Idempotently import official CCES Dataset v2 into SQLite."""
from __future__ import annotations

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from cces_app.models import AnalysisRun, LegalDocument, LegalProvision
from src.extraction import DatasetLoader, OFFICIAL_DATASET_SHA256


class Command(BaseCommand):
    help = "Idempotently import Legal_Documents and Legal_Provisions from Legal_Compliance_Dataset_v2.xlsx."

    def add_arguments(self, parser):
        parser.add_argument("--workbook", type=Path, default=settings.CCES_WORKBOOK_PATH)

    def handle(self, *args, **options):
        wb_path = Path(options["workbook"]).resolve()
        loader = DatasetLoader(wb_path, expected_sha256=OFFICIAL_DATASET_SHA256)

        docs_created = 0
        provs_created = 0
        # Group provisions by (document_id, version_id) so each LegalDocument row matches a real version scope
        doc_ver_pairs = sorted({(p.document_id, p.version_id) for p in loader.provisions.values()})

        for doc_id, ver_id in doc_ver_pairs:
            drec = loader.documents[doc_id]
            dv_id = f"{doc_id}__{ver_id}"
            existing = LegalDocument.objects.filter(pk=dv_id).first()
            if existing is not None:
                if existing.document_number != drec.document_number or existing.title != drec.document_title:
                    if AnalysisRun.objects.filter(document_version=existing).exists():
                        raise CommandError(
                            f"Refusing to overwrite LegalDocument {dv_id} already referenced by an AnalysisRun."
                        )
            else:
                LegalDocument.objects.create(
                    document_version_id=dv_id,
                    document_id=doc_id,
                    version_id=ver_id,
                    document_number=drec.document_number,
                    title=drec.document_title,
                    source_url=drec.source_url or "",
                )
                docs_created += 1

        for p in loader.provisions.values():
            dv_id = f"{p.document_id}__{p.version_id}"
            existing_p = LegalProvision.objects.filter(pk=p.provision_id).first()
            if existing_p is not None:
                if existing_p.provision_text != p.provision_text:
                    if AnalysisRun.objects.filter(document_version_id=dv_id).exists():
                        raise CommandError(
                            f"Refusing to overwrite LegalProvision {p.provision_id} referenced by an AnalysisRun."
                        )
            else:
                LegalProvision.objects.create(
                    provision_id=p.provision_id,
                    document_version_id=dv_id,
                    provision_code=p.provision_code,
                    provision_text=p.provision_text,
                    provision_status=p.provision_status,
                )
                provs_created += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Dataset import complete (SHA-256 verified): "
                f"LegalDocument +{docs_created} (total={LegalDocument.objects.count()}), "
                f"LegalProvision +{provs_created} (total={LegalProvision.objects.count()})."
            )
        )
