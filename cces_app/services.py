"""CCES Backend Service Adapters (Orchestrating Task 09–13 Modules for UC01–UC09)."""
from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
from typing import Any, Optional
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction

from src.cost_engine import (
    BASIS_ANNUAL_POPULATION,
    CalculationRequest,
    CostEngineService,
    MODE_PRODUCTION,
    MODE_TECHNICAL_PREVIEW,
    ParameterConfiguration as EngineParamConfig,
    ParameterValidationError,
    ParameterValueSpec,
    ReviewGateError,
    validate_parameter_configuration,
)
from src.extraction import DatasetLoader, ExtractionService, OFFICIAL_DATASET_SHA256
from src.knowledge_graph import build_draft_kg_for_version
from src.reasoning import ReasoningService
from src.reporting import ReportInputRef, ReportingService

from .models import (
    AnalysisRun,
    CalculationRun,
    DefaultParameter,
    KnowledgeRevision,
    LegalDocument,
    LegalProvision,
    ParameterConfiguration,
    ParameterValue,
)
from .storage import ArtifactStorage, sha256_file


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def create_analysis_run(
    *,
    document_version_id: str,
    provision_ids: list[str],
    source_mode: str = "MOCK_OR_CACHE",
) -> AnalysisRun:
    doc_ver = LegalDocument.objects.get(pk=document_version_id)
    if not provision_ids:
        raise ValidationError("provision_ids must be a non-empty list.")
    provs = list(LegalProvision.objects.filter(provision_id__in=provision_ids))
    found_ids = {p.provision_id for p in provs}
    missing = sorted(set(provision_ids) - found_ids)
    if missing:
        raise ValidationError(f"Unknown provision_ids: {missing}")
    wrong_scope = [p.provision_id for p in provs if p.document_version_id != document_version_id]
    if wrong_scope:
        raise ValidationError(
            f"Provisions do not belong to document_version {document_version_id}: {wrong_scope}"
        )
    return AnalysisRun.objects.create(
        analysis_run_id=_new_id("ar"),
        document_version=doc_ver,
        analysis_scope={
            "version_id": doc_ver.version_id,
            "provision_ids": sorted(set(provision_ids)),
            "source_mode": source_mode,
        },
        processing_status="PENDING",
    )


def prepare_analysis_run(
    run: AnalysisRun,
    *,
    extracted_records: Optional[list[dict[str, Any]]] = None,
    llm_client: Any = None,
    run_pellet: bool = False,
    storage: Optional[ArtifactStorage] = None,
    workbook_path: Optional[Path] = None,
) -> KnowledgeRevision:
    """UC02: Run Extraction (or use provided records) -> Draft KG -> Pellet -> KnowledgeRevision."""
    if run.processing_status == "RUNNING":
        raise ValidationError("AnalysisRun is already running; duplicate execution blocked.")

    store = storage or ArtifactStorage()
    run.processing_status = "RUNNING"
    run.save(update_fields=["processing_status"])

    version_id = run.document_version.version_id
    prov_ids = run.analysis_scope.get("provision_ids", [])
    wb_path = workbook_path or settings.CCES_WORKBOOK_PATH
    loader = DatasetLoader(wb_path, expected_sha256=OFFICIAL_DATASET_SHA256)

    rev_id = _new_id("rev")
    rev_dir = store.revision_dir(rev_id)

    try:
        if extracted_records is None:
            if llm_client is None:
                raise ValidationError("Either extracted_records or llm_client must be provided.")
            ext_svc = ExtractionService(client=llm_client)
            provs = loader.select_provisions(version_id=version_id, provision_ids=prov_ids)
            extracted_records = [
                ext_svc.extract_provision(p, analysis_run_id=run.analysis_run_id)
                for p in provs
            ]

        # Build Draft/Asserted KG in isolated revision directory
        draft_res = build_draft_kg_for_version(
            version_id=version_id,
            records=extracted_records,
            loader=loader,
            output_dir=rev_dir / "draft",
            tbox_path=settings.CCES_TBOX_PATH,
            analyst_confirmed=False,
        )

        # Save extraction records alongside revision for Analyst Review
        store.write_json_immutable(
            f"revisions/{rev_id}/extraction_records.json",
            {"analysis_run_id": run.analysis_run_id, "records": extracted_records},
        )

        if run_pellet:
            inf_res = ReasoningService().reason_snapshot(
                asserted_owl_path=draft_res.owl_path,
                metadata_path=draft_res.metadata_path,
                sidecar_path=draft_res.sidecar_path,
                output_dir=rev_dir / "inferred",
            )
            if inf_res.status != "SUCCEEDED" or inf_res.inferred_owl_path is None:
                run.processing_status = "FAILED"
                run.save(update_fields=["processing_status"])
                raise ValidationError(f"Pellet reasoning failed ({inf_res.status}): {inf_res.error}")
            kg_path = inf_res.inferred_owl_path
            meta_rel = store.to_rel_ref(inf_res.metadata_path)
            diag_rel = store.to_rel_ref(inf_res.diagnostics_path)
        else:
            kg_path = draft_res.owl_path
            meta_rel = store.to_rel_ref(draft_res.metadata_path)
            diag_rel = store.to_rel_ref(draft_res.sidecar_path)

        kg_rel = store.to_rel_ref(kg_path)
        snap_hash = sha256_file(kg_path)

        # Write revision manifest for uniform lookup across services
        store.write_json_immutable(
            f"revisions/{rev_id}/manifest.json",
            {
                "revision_id": rev_id,
                "analysis_run_id": run.analysis_run_id,
                "version_id": version_id,
                "kg_reference": kg_rel,
                "metadata_reference": meta_rel,
                "diagnostics_reference": diag_rel,
                "sidecar_reference": store.to_rel_ref(draft_res.sidecar_path),
                "extraction_reference": f"revisions/{rev_id}/extraction_records.json",
                "snapshot_hash": snap_hash,
                "reasoned_with_pellet": run_pellet,
                "source_mode": run.analysis_scope.get("source_mode", "MOCK_OR_CACHE"),
            },
        )

        rev = KnowledgeRevision.objects.create(
            revision_id=rev_id,
            analysis_run=run,
            kg_reference=kg_rel,
            snapshot_hash=snap_hash,
            schema_version="1.0.0",
            review_status="DRAFT_PENDING_REVIEW",
        )
        run.processing_status = "READY"
        run.save(update_fields=["processing_status"])
        return rev
    except Exception:
        if run.processing_status != "FAILED":
            run.processing_status = "FAILED"
            run.save(update_fields=["processing_status"])
        raise


def get_revision_manifest(rev: KnowledgeRevision, storage: Optional[ArtifactStorage] = None) -> dict[str, Any]:
    store = storage or ArtifactStorage()
    manifest_p = store.resolve_ref(f"revisions/{rev.revision_id}/manifest.json")
    return json.loads(manifest_p.read_text(encoding="utf-8"))


def get_revision_obligations(rev: KnowledgeRevision, storage: Optional[ArtifactStorage] = None) -> dict[str, Any]:
    """UC03: Read obligations, evidence, review flags, and classification diagnostics for Analyst Review."""
    store = storage or ArtifactStorage()
    store.verify_file_hash(rev.kg_reference, rev.snapshot_hash)
    manifest = get_revision_manifest(rev, store)
    sidecar = json.loads(store.resolve_ref(manifest["sidecar_reference"]).read_text(encoding="utf-8"))
    diag = json.loads(store.resolve_ref(manifest["diagnostics_reference"]).read_text(encoding="utf-8"))
    ext_ref = manifest.get("extraction_reference")
    ext_records = (
        json.loads(store.resolve_ref(ext_ref).read_text(encoding="utf-8")).get("records", [])
        if ext_ref and store.resolve_ref(ext_ref).is_file()
        else []
    )
    return {
        "revision_id": rev.revision_id,
        "analysis_run_id": rev.analysis_run_id,
        "version_id": manifest["version_id"],
        "review_status": rev.review_status,
        "obligations_sidecar": sidecar.get("sidecar_links", []),
        "diagnostics": diag,
        "extraction_records": ext_records,
    }


def review_knowledge_revision(
    rev: KnowledgeRevision,
    *,
    updated_records: list[dict[str, Any]],
    run_pellet: bool = False,
    storage: Optional[ArtifactStorage] = None,
    workbook_path: Optional[Path] = None,
) -> KnowledgeRevision:
    """UC03: Apply Analyst-reviewed fact edits by creating a NEW KnowledgeRevision (preserving old)."""
    store = storage or ArtifactStorage()
    store.verify_file_hash(rev.kg_reference, rev.snapshot_hash)
    new_rev = prepare_analysis_run(
        rev.analysis_run,
        extracted_records=updated_records,
        run_pellet=run_pellet,
        storage=store,
        workbook_path=workbook_path,
    )
    if rev.review_status == "DRAFT_PENDING_REVIEW":
        rev.review_status = "SUPERSEDED"
        rev.save(update_fields=["review_status"])
    return new_rev


def confirm_knowledge_revision(
    rev: KnowledgeRevision,
    *,
    scope_complete: bool = False,
    explicit_no_cost_verified: bool = False,
    review_notes: str = "",
    storage: Optional[ArtifactStorage] = None,
) -> KnowledgeRevision:
    """UC03: Confirm a KnowledgeRevision after verifying scope completeness & No-Cost evidence."""
    if rev.review_status == "CONFIRMED":
        raise ValidationError("KnowledgeRevision is already CONFIRMED.")
    if rev.review_status == "REJECTED_INCONSISTENT":
        raise ValidationError("Cannot confirm a REJECTED_INCONSISTENT revision.")

    store = storage or ArtifactStorage()
    store.verify_file_hash(rev.kg_reference, rev.snapshot_hash)
    manifest = get_revision_manifest(rev, store)
    diag = json.loads(store.resolve_ref(manifest["diagnostics_reference"]).read_text(encoding="utf-8"))
    preserved_diags = diag.get("preserved_non_component_cases", {}).get("diagnostics", [])
    has_incomplete = any(
        d.get("status") in ("FAILED_EXTRACTION", "NOT_EXECUTED", "BLOCKED_MISSING_CONTEXT_CROSS_REFERENCE")
        for d in preserved_diags
    )

    if scope_complete and has_incomplete:
        raise ValidationError(
            "Cannot mark scope_complete=True while FAILED, NOT_EXECUTED, or BLOCKED provisions remain."
        )
    if explicit_no_cost_verified:
        if not scope_complete:
            raise ValidationError("explicit_no_cost_verified requires scope_complete=True.")
        if diag.get("components"):
            raise ValidationError("Cannot mark explicit_no_cost_verified=True when CostComponents exist.")

    # Create a new confirmed metadata file (never mutating historical draft metadata)
    meta_p = store.resolve_ref(manifest["metadata_reference"])
    meta_obj = json.loads(meta_p.read_text(encoding="utf-8"))
    meta_obj["review_status"] = "CONFIRMED"
    meta_obj["analyst_confirmed"] = True
    meta_obj["scope_complete"] = scope_complete
    meta_obj["explicit_no_cost_verified"] = explicit_no_cost_verified
    meta_obj["review_notes"] = review_notes
    confirmed_meta_rel = f"revisions/{rev.revision_id}/confirmed_metadata.json"
    store.write_json_immutable(confirmed_meta_rel, meta_obj)

    # Update manifest pointer to confirmed metadata
    manifest_p = store.resolve_ref(f"revisions/{rev.revision_id}/manifest.json")
    manifest["confirmed_metadata_reference"] = confirmed_meta_rel
    manifest_p.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    rev.review_status = "CONFIRMED"
    rev.save()
    return rev


def create_parameter_configuration(
    *,
    revision: KnowledgeRevision,
    scenario_name: str,
    values: list[dict[str, Any]],
    storage: Optional[ArtifactStorage] = None,
) -> ParameterConfiguration:
    """UC04: Create ParameterConfiguration + validated ParameterValues tied to a KnowledgeRevision."""
    store = storage or ArtifactStorage()
    store.verify_file_hash(revision.kg_reference, revision.snapshot_hash)
    manifest = get_revision_manifest(revision, store)
    version_id = manifest["version_id"]

    # Validate non-null values via Cost Engine validator before saving to DB
    engine_specs: list[ParameterValueSpec] = []
    for item in values:
        val = item.get("value")
        if val is not None:
            parsed_val: Decimal | int = int(val) if item["parameter_key"] == "affected_entities" else Decimal(str(val))
            engine_specs.append(
                ParameterValueSpec(
                    target_uri=item["target_uri"],
                    parameter_key=item["parameter_key"],
                    value=parsed_val,
                    unit=item["unit"],
                    source_type=item.get("parameter_type", "USER_SCENARIO"),
                    parameter_source=item.get("source", "User Scenario"),
                )
            )
    validate_parameter_configuration(
        EngineParamConfig(config_id="precheck", version_id=version_id, values=tuple(engine_specs))
    )

    with transaction.atomic():
        cfg = ParameterConfiguration.objects.create(
            configuration_id=_new_id("cfg"),
            revision=revision,
            scenario_name=scenario_name,
        )
        for item in values:
            dp = None
            if item.get("default_parameter_id"):
                dp = DefaultParameter.objects.get(pk=item["default_parameter_id"])
            val = item.get("value")
            ParameterValue.objects.create(
                parameter_value_id=_new_id("pv"),
                configuration=cfg,
                default_parameter=dp,
                target_uri=item["target_uri"],
                parameter_key=item["parameter_key"],
                value=Decimal(str(val)) if val is not None else None,
                unit=item["unit"],
                source=item.get("source", "User Scenario"),
                parameter_type=item.get("parameter_type", "USER_SCENARIO"),
            )
    return cfg


def execute_calculation_run(
    *,
    config: ParameterConfiguration,
    mode: str = MODE_PRODUCTION,
    requested_basis: str = BASIS_ANNUAL_POPULATION,
    storage: Optional[ArtifactStorage] = None,
) -> CalculationRun:
    """UC05: Execute CostEngineService using DB-authoritative review status & immutable config."""
    store = storage or ArtifactStorage()
    rev = config.revision
    store.verify_file_hash(rev.kg_reference, rev.snapshot_hash)
    manifest = get_revision_manifest(rev, store)
    version_id = manifest["version_id"]

    # DB-authoritative Production Gate (never trust client-supplied confirmation flags)
    if mode == MODE_PRODUCTION and rev.review_status != "CONFIRMED":
        calc = CalculationRun.objects.create(
            calculation_run_id=_new_id("calc"),
            configuration=config,
            execution_status="BLOCKED_REVIEW_GATE",
            result_status=None,
            formula_version="CCES_SCM_v1.0",
        )
        raise ReviewGateError(
            f"PRODUCTION calculation blocked: KnowledgeRevision {rev.revision_id} is {rev.review_status}."
        )

    calc_id = _new_id("calc")
    calc = CalculationRun.objects.create(
        calculation_run_id=calc_id,
        configuration=config,
        execution_status="RUNNING",
        result_status=None,
        formula_version="CCES_SCM_v1.0",
    )

    # Reconstruct immutable EngineParamConfig from DB ParameterValues (skipping None=Unknown)
    specs: list[ParameterValueSpec] = []
    for pv in config.values.all():
        if pv.value is None:
            continue
        val: Decimal | int = int(pv.value) if pv.parameter_key == "affected_entities" else pv.value
        specs.append(
            ParameterValueSpec(
                target_uri=pv.target_uri,
                parameter_key=pv.parameter_key,
                value=val,
                unit=pv.unit,
                source_type=pv.parameter_type if pv.parameter_type in ("WORKBOOK_REFERENCE", "DEFAULT_PARAMETER", "USER_SCENARIO") else "USER_SCENARIO",
                parameter_source=pv.source,
                parameter_type=pv.parameter_type,
            )
        )
    engine_cfg = EngineParamConfig(
        config_id=config.configuration_id,
        version_id=version_id,
        currency="VND",
        values=tuple(specs),
        description=config.scenario_name,
    )

    meta_ref = manifest.get("confirmed_metadata_reference") if rev.review_status == "CONFIRMED" else manifest["metadata_reference"]
    try:
        res = CostEngineService().calculate(
            CalculationRequest(
                inferred_owl_path=store.resolve_ref(rev.kg_reference),
                inferred_metadata_path=store.resolve_ref(meta_ref),
                diagnostics_path=store.resolve_ref(manifest["diagnostics_reference"]),
                sidecar_path=store.resolve_ref(manifest["sidecar_reference"]),
                parameter_config=engine_cfg,
                calculation_run_id=calc_id,
                output_dir=store.calculation_dir(calc_id),
                mode=mode,
                requested_basis=requested_basis,
                knowledge_revision_id=rev.revision_id if rev.review_status == "CONFIRMED" else None,
            )
        )
        # Generate & export structured report immediately under private report_dir
        rep_ref = ReportInputRef(
            calculated_owl_path=res.calculated_owl_path,
            calculation_summary_path=res.summary_path,
            version_id=version_id,
            calculation_run_id=calc_id,
            analysis_run_id=rev.analysis_run_id,
            parameter_config_id=config.configuration_id,
            knowledge_revision_id=rev.revision_id if rev.review_status == "CONFIRMED" else None,
            classification_diagnostics_path=store.resolve_ref(manifest["diagnostics_reference"]),
        )
        rep_svc = ReportingService()
        report = rep_svc.generate_report(rep_ref)
        graph_payload = rep_svc.build_subgraph(rep_ref)
        exported = rep_svc.export_report(report, store.report_dir(calc_id), graph_payload=graph_payload)

        calc.execution_status = res.execution_status
        calc.result_status = res.result_status
        calc.result_reference = store.to_rel_ref(res.summary_path)
        calc.report_reference = store.to_rel_ref(exported["json_report"])
        calc.save()
        return calc
    except Exception:
        calc.execution_status = "FAILED"
        calc.save(update_fields=["execution_status"])
        raise


def build_report_input_ref_for_calculation(
    calc: CalculationRun, storage: Optional[ArtifactStorage] = None
) -> ReportInputRef:
    store = storage or ArtifactStorage()
    if not calc.result_reference:
        raise ValidationError(f"CalculationRun {calc.calculation_run_id} has no result_reference.")
    sum_p = store.resolve_ref(calc.result_reference)
    sum_obj = json.loads(sum_p.read_text(encoding="utf-8"))
    owl_p = sum_p.parent / sum_obj["calculated_owl_file"]
    rev = calc.configuration.revision
    manifest = get_revision_manifest(rev, store)
    return ReportInputRef(
        calculated_owl_path=owl_p,
        calculation_summary_path=sum_p,
        version_id=manifest["version_id"],
        calculation_run_id=calc.calculation_run_id,
        analysis_run_id=rev.analysis_run_id,
        parameter_config_id=calc.configuration_id,
        knowledge_revision_id=sum_obj.get("knowledge_revision_id"),
        classification_diagnostics_path=store.resolve_ref(manifest["diagnostics_reference"]),
    )
