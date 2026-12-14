"""CCES Backend Service Adapters (P01–P07 Hardened Workflow for UC01–UC09).

Implements:
- P01: Server-side ExtractionService + create_extraction_client() + ExtractionCache
       with explicit modes (CACHE_ONLY, LIVE_EXTRACTION, IMPORTED_ACTUAL_PILOT, MOCK_TEST).
- P02: Mandatory Actual Pellet reasoning (run_pellet=True default); unreasoned artifacts
       cannot be marked READY or CONFIRMED.
- P03: Structured Analyst Review Confirmation contract with immutable review_decisions.json.
- P04: Strict scope/provenance validation (analysis_run_id, version_id, selected provisions,
       source_text_hash, and separate reviewed_corrections.json provenance).
- P06: Target URI membership check against revision KG, strict non-truncating integer
       validation for affected_entities, authoritative DefaultParameter copy, and
       get_revision_parameter_recommendations().
- P07: Atomic AnalysisRun status claim and safe error handling.
"""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
from typing import Any, Optional
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from rdflib import Graph, Namespace, RDF

from src.cost_engine import (
    BASIS_ANNUAL_POPULATION,
    CalculationRequest,
    CostEngineService,
    MODE_PRODUCTION,
    ParameterConfiguration as EngineParamConfig,
    ParameterValidationError,
    ParameterValueSpec,
    ReviewGateError,
    WorkbookParameterLoader,
    validate_parameter_configuration,
)
from src.extraction import (
    DatasetLoader,
    ExtractionCache,
    ExtractionService,
    LLMClientError,
    OFFICIAL_DATASET_SHA256,
    create_extraction_client,
)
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

CCES_NS = Namespace("https://example.org/cces/ontology#")
VALID_EXTRACTION_MODES = frozenset({"CACHE_ONLY", "LIVE_EXTRACTION", "IMPORTED_ACTUAL_PILOT", "MOCK_TEST"})
VALID_REVIEW_DECISIONS = frozenset({
    "CONFIRMED_COST",
    "CONFIRMED_NO_COST",
    "EXCLUDED_OUT_OF_SCOPE",
    "NEEDS_MORE_INFO",
})

REQUIRED_PARAMS_BY_CLASS: dict[str, dict[str, list[str]]] = {
    "AdministrativeCost": {
        "required_unit": ["hourly_wage", "preparation_time_hours", "travel_time_hours", "service_cost"],
        "optional_scaling": ["frequency_per_year", "affected_entities"],
    },
    "InvestmentCost": {
        "required_unit": ["investment_amount"],
        "optional_scaling": ["affected_entities"],
    },
    "FeeCost": {
        "required_unit": ["fee_amount"],
        "optional_scaling": ["frequency_per_year", "affected_entities"],
    },
}


class _CacheOnlyBlockedTransport:
    """Fail-closed transport for CACHE_ONLY mode: NEVER calls external Gemini API."""

    def generate_content(self, **kwargs):
        raise LLMClientError(
            "CACHE_MISS: no compatible extraction cache entry found in CACHE_ONLY mode. "
            "Switch to LIVE_EXTRACTION to invoke Gemini API.",
            error_code="CACHE_MISS",
            retryable=False,
        )


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _validate_records_scope_and_provenance(
    records: list[dict[str, Any]],
    *,
    run: AnalysisRun,
    loader: DatasetLoader,
) -> None:
    """P04: Verify records match AnalysisRun ID, version_id, selected provision scope & source_text_hash."""
    expected_ver = run.document_version.version_id
    expected_provs = set(run.analysis_scope.get("provision_ids") or [])
    seen_provs: set[str] = set()

    for rec in records:
        meta = rec.get("metadata") or {}
        pid = meta.get("provision_id")
        if meta.get("analysis_run_id") != run.analysis_run_id:
            raise ValidationError(
                f"Record analysis_run_id mismatch for {pid!r}: "
                f"expected {run.analysis_run_id!r}, got {meta.get('analysis_run_id')!r}"
            )
        if meta.get("version_id") != expected_ver:
            raise ValidationError(
                f"Record version_id mismatch for {pid!r}: "
                f"expected {expected_ver!r}, got {meta.get('version_id')!r}"
            )
        if pid not in expected_provs:
            raise ValidationError(
                f"Out-of-scope provision_id {pid!r} not in AnalysisRun scope {sorted(expected_provs)}"
            )
        prov_rec = loader.get_provision(pid)
        if meta.get("source_text_hash") != prov_rec.source_text_hash:
            raise ValidationError(
                f"source_text_hash mismatch for {pid!r}: extraction does not match official workbook text."
            )
        seen_provs.add(pid)

    missing_provs = sorted(expected_provs - seen_provs)
    if missing_provs:
        raise ValidationError(
            f"Missing selected provision(s) from extraction records: {missing_provs}"
        )


def create_analysis_run(
    *,
    document_version_id: str,
    provision_ids: list[str],
    source_mode: str = "CACHE_ONLY",
) -> AnalysisRun:
    if source_mode not in VALID_EXTRACTION_MODES:
        raise ValidationError(f"Unsupported source_mode: {source_mode!r}")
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


def verify_official_reference_data_consistency(
    workbook_path: Optional[Path] = None,
    *,
    strict_extra: bool = False,
) -> dict[str, Any]:
    """P02: Verify SQLite LegalDocument & LegalProvision match official Workbook (4 docs, 3 scopes, 159 provs)."""
    wb_path = workbook_path or settings.CCES_WORKBOOK_PATH
    loader = DatasetLoader(wb_path, expected_sha256=OFFICIAL_DATASET_SHA256)

    expected_docs: dict[str, dict[str, str]] = {}
    doc_ver_pairs = sorted({(p.document_id, p.version_id) for p in loader.provisions.values()})
    for doc_id, ver_id in doc_ver_pairs:
        d = loader.documents[doc_id]
        dv_id = f"{doc_id}__{ver_id}"
        expected_docs[dv_id] = {
            "document_id": doc_id,
            "version_id": ver_id,
            "document_number": d.document_number,
            "title": d.document_title,
            "source_url": d.source_url or "",
        }
    expected_scopes = {v["version_id"] for v in expected_docs.values()}

    db_docs = {d.document_version_id: d for d in LegalDocument.objects.all()}
    missing_docs = sorted(set(expected_docs.keys()) - set(db_docs.keys()))
    extra_docs = sorted(set(db_docs.keys()) - set(expected_docs.keys()))
    modified_docs: list[dict[str, Any]] = []
    for dv_id, exp in expected_docs.items():
        if dv_id not in db_docs:
            continue
        cur = db_docs[dv_id]
        diffs = {
            k: {"expected": exp[k], "actual": getattr(cur, k) or ""}
            for k in ("document_id", "version_id", "document_number", "title", "source_url")
            if (getattr(cur, k) or "") != exp[k]
        }
        if diffs:
            modified_docs.append({"document_version_id": dv_id, "diffs": diffs})

    expected_provs: dict[str, dict[str, str]] = {}
    for p in loader.provisions.values():
        expected_provs[p.provision_id] = {
            "document_version_id": f"{p.document_id}__{p.version_id}",
            "provision_code": p.provision_code,
            "provision_text": p.provision_text,
            "provision_status": p.provision_status or "",
        }

    db_provs = {p.provision_id: p for p in LegalProvision.objects.all()}
    missing_provs = sorted(set(expected_provs.keys()) - set(db_provs.keys()))
    extra_provs = sorted(set(db_provs.keys()) - set(expected_provs.keys()))
    modified_provs: list[dict[str, Any]] = []
    for pid, exp in expected_provs.items():
        if pid not in db_provs:
            continue
        cur = db_provs[pid]
        diffs = {
            k: {"expected": exp[k], "actual": getattr(cur, k) or ""}
            for k in ("document_version_id", "provision_code", "provision_text", "provision_status")
            if (getattr(cur, k) or "") != exp[k]
        }
        if diffs:
            modified_provs.append({"provision_id": pid, "diffs": diffs})

    report = {
        "workbook_sha256": OFFICIAL_DATASET_SHA256,
        "expected_document_version_records": len(expected_docs),
        "expected_legal_version_scopes": len(expected_scopes),
        "expected_provisions": len(expected_provs),
        "missing_documents": missing_docs,
        "extra_documents": extra_docs,
        "modified_documents": modified_docs,
        "missing_provisions": missing_provs,
        "extra_provisions": extra_provs,
        "modified_provisions": modified_provs,
    }
    has_mismatch = bool(
        missing_docs
        or modified_docs
        or missing_provs
        or modified_provs
        or (strict_extra and (extra_docs or extra_provs))
    )
    if has_mismatch:
        raise ValidationError(
            "OFFICIAL_REFERENCE_DATA_MISMATCH: SQLite reference data diverges from official workbook "
            f"(missing_docs={len(missing_docs)}, modified_docs={len(modified_docs)}, "
            f"missing_provs={len(missing_provs)}, modified_provs={len(modified_provs)}, "
            f"extra_docs={len(extra_docs)}, extra_provs={len(extra_provs)})."
        )
    return report


def prepare_analysis_run(
    run: AnalysisRun,
    *,
    extraction_mode: str = "CACHE_ONLY",
    extracted_records: Optional[list[dict[str, Any]]] = None,
    llm_client: Any = None,
    run_pellet: bool = True,
    storage: Optional[ArtifactStorage] = None,
    cache_dir: Optional[Path] = None,
    workbook_path: Optional[Path] = None,
    review_provenance: Optional[dict[str, Any]] = None,
    previous_extraction_ref: Optional[str] = None,
) -> KnowledgeRevision:
    """UC02: Server-side Extraction -> Draft KG -> Mandatory Actual Pellet -> KnowledgeRevision."""
    if extraction_mode not in VALID_EXTRACTION_MODES:
        raise ValidationError(f"Unsupported extraction_mode: {extraction_mode!r}")

    # P07: Atomic status claim prevents concurrent double-execution of the same AnalysisRun
    with transaction.atomic():
        claimed = (
            AnalysisRun.objects.filter(pk=run.pk)
            .exclude(processing_status="RUNNING")
            .update(processing_status="RUNNING")
        )
        if claimed != 1:
            raise ValidationError("AnalysisRun is already running; duplicate execution blocked.")
    run.refresh_from_db()

    try:
        store = storage or ArtifactStorage()
        version_id = run.document_version.version_id
        prov_ids = run.analysis_scope.get("provision_ids", [])
        wb_path = workbook_path or settings.CCES_WORKBOOK_PATH
        loader = DatasetLoader(wb_path, expected_sha256=OFFICIAL_DATASET_SHA256)
        # P02: Validate official reference data consistency before using official DatasetLoader
        official_dv_ids = {f"{p.document_id}__{p.version_id}" for p in loader.provisions.values()}
        if run.document_version_id in official_dv_ids:
            verify_official_reference_data_consistency(wb_path, strict_extra=False)

        rev_id = _new_id("rev")
        rev_dir = store.revision_dir(rev_id)

        # P01: Server-side ExtractionService integration
        if extracted_records is None:
            cache = ExtractionCache(cache_dir or settings.CCES_EXTRACTION_CACHE_DIR)
            if extraction_mode == "MOCK_TEST":
                if llm_client is None:
                    raise ValidationError("MOCK_TEST mode requires an explicit server-side llm_client.")
                client = llm_client
            elif extraction_mode == "CACHE_ONLY":
                client = create_extraction_client(
                    transport=_CacheOnlyBlockedTransport(),
                    env_file=settings.BASE_DIR / ".env",
                )
            elif extraction_mode == "LIVE_EXTRACTION":
                client = llm_client or create_extraction_client(env_file=settings.BASE_DIR / ".env")
            else:
                raise ValidationError(
                    f"extraction_mode={extraction_mode!r} requires imported or server-side records."
                )

            ext_svc = ExtractionService(client=client, cache=cache)
            provs = loader.select_provisions(version_id=version_id, provision_ids=prov_ids)
            extracted_records = [
                ext_svc.extract_provision(p, analysis_run_id=run.analysis_run_id)
                for p in provs
            ]
            # Fail loudly in CACHE_ONLY if any provision hit CACHE_MISS
            if extraction_mode == "CACHE_ONLY":
                cache_misses = [
                    r["metadata"]["provision_id"]
                    for r in extracted_records
                    if any("CACHE_MISS" in e for e in r.get("validation_errors", []))
                ]
                if cache_misses:
                    raise ValidationError(
                        f"CACHE_MISS in CACHE_ONLY mode for provisions {cache_misses}; "
                        "no compatible cache found and Gemini API was not called."
                    )

        # P04: Strict scope & provenance validation on all records
        _validate_records_scope_and_provenance(extracted_records, run=run, loader=loader)

        draft_res = build_draft_kg_for_version(
            version_id=version_id,
            records=extracted_records,
            loader=loader,
            output_dir=rev_dir / "draft",
            tbox_path=settings.CCES_TBOX_PATH,
            analyst_confirmed=False,
        )

        # P04: Preserve original extraction provenance separately from reviewed corrections
        if review_provenance is not None and previous_extraction_ref is not None:
            ext_rel = previous_extraction_ref
            corr_rel, _ = store.write_json_immutable(
                f"revisions/{rev_id}/reviewed_corrections.json",
                {**review_provenance, "reviewed_records": extracted_records},
            )
        else:
            ext_rel, _ = store.write_json_immutable(
                f"revisions/{rev_id}/extraction_records.json",
                {
                    "analysis_run_id": run.analysis_run_id,
                    "extraction_mode": extraction_mode,
                    "records": extracted_records,
                },
            )
            corr_rel = None

        # P02: Mandatory Actual Pellet Reasoning for READY/confirmable revisions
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
            target_run_status = "READY"
        else:
            # Diagnostic-only unreasoned snapshot: NEVER mark READY or allow confirmation
            kg_path = draft_res.owl_path
            meta_rel = store.to_rel_ref(draft_res.metadata_path)
            diag_rel = store.to_rel_ref(draft_res.sidecar_path)
            target_run_status = "PENDING"

        kg_rel = store.to_rel_ref(kg_path)
        snap_hash = sha256_file(kg_path)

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
                "extraction_reference": ext_rel,
                "reviewed_corrections_reference": corr_rel,
                "snapshot_hash": snap_hash,
                "reasoned_with_pellet": run_pellet,
                "extraction_mode": extraction_mode,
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
        run.processing_status = target_run_status
        run.save(update_fields=["processing_status"])
        return rev
    except Exception:
        run.processing_status = "FAILED"
        run.save(update_fields=["processing_status"])
        raise


def get_revision_manifest(rev: KnowledgeRevision, storage: Optional[ArtifactStorage] = None) -> dict[str, Any]:
    store = storage or ArtifactStorage()
    manifest_p = store.resolve_ref(f"revisions/{rev.revision_id}/manifest.json")
    manifest = json.loads(manifest_p.read_text(encoding="utf-8"))
    if manifest.get("revision_id") != rev.revision_id or manifest.get("analysis_run_id") != rev.analysis_run_id:
        raise ValidationError("Revision manifest identity mismatch.")
    if manifest.get("snapshot_hash") != rev.snapshot_hash:
        raise ValidationError("Revision manifest snapshot_hash mismatch.")
    return manifest


def get_revision_obligations(rev: KnowledgeRevision, storage: Optional[ArtifactStorage] = None) -> dict[str, Any]:
    """UC03: Read obligations, evidence, review flags, and classification diagnostics for Analyst Review."""
    store = storage or ArtifactStorage()
    store.verify_file_hash(rev.kg_reference, rev.snapshot_hash)
    manifest = get_revision_manifest(rev, store)
    sidecar = json.loads(store.resolve_ref(manifest["sidecar_reference"]).read_text(encoding="utf-8"))
    diag = json.loads(store.resolve_ref(manifest["diagnostics_reference"]).read_text(encoding="utf-8"))

    ext_records: list[dict[str, Any]] = []
    ext_ref = manifest.get("extraction_reference")
    if ext_ref and store.resolve_ref(ext_ref).is_file():
        ext_records = json.loads(store.resolve_ref(ext_ref).read_text(encoding="utf-8")).get("records", [])

    reviewed_corrections = None
    corr_ref = manifest.get("reviewed_corrections_reference")
    if corr_ref and store.resolve_ref(corr_ref).is_file():
        reviewed_corrections = json.loads(store.resolve_ref(corr_ref).read_text(encoding="utf-8"))

    return {
        "revision_id": rev.revision_id,
        "analysis_run_id": rev.analysis_run_id,
        "version_id": manifest["version_id"],
        "review_status": rev.review_status,
        "reasoned_with_pellet": bool(manifest.get("reasoned_with_pellet")),
        "obligations_sidecar": sidecar.get("sidecar_links", []),
        "diagnostics": diag,
        "extraction_records": ext_records,
        "reviewed_corrections": reviewed_corrections,
    }


def review_knowledge_revision(
    rev: KnowledgeRevision,
    *,
    updated_records: list[dict[str, Any]],
    reviewer_username: str,
    review_notes: str = "",
    run_pellet: bool = True,
    storage: Optional[ArtifactStorage] = None,
    workbook_path: Optional[Path] = None,
) -> KnowledgeRevision:
    """UC03: Create NEW KnowledgeRevision with Actual Pellet refresh; preserve original extraction & old revision."""
    if rev.review_status == "SUPERSEDED":
        raise ValidationError("Cannot review a SUPERSEDED revision; review the latest active revision.")
    store = storage or ArtifactStorage()
    store.verify_file_hash(rev.kg_reference, rev.snapshot_hash)
    prev_manifest = get_revision_manifest(rev, store)

    new_rev = prepare_analysis_run(
        rev.analysis_run,
        extraction_mode=prev_manifest.get("extraction_mode", "CACHE_ONLY"),
        extracted_records=updated_records,
        run_pellet=run_pellet,
        storage=store,
        workbook_path=workbook_path,
        previous_extraction_ref=prev_manifest.get("extraction_reference"),
        review_provenance={
            "previous_revision_id": rev.revision_id,
            "previous_snapshot_hash": rev.snapshot_hash,
            "reviewer_username": reviewer_username,
            "review_notes": review_notes,
            "reviewed_utc": datetime.now(timezone.utc).isoformat(),
        },
    )
    if rev.review_status == "DRAFT_PENDING_REVIEW":
        rev.review_status = "SUPERSEDED"
        rev.save(update_fields=["review_status"])
    return new_rev


def confirm_knowledge_revision(
    rev: KnowledgeRevision,
    *,
    reviewer_username: str,
    review_decisions: list[dict[str, Any]],
    scope_complete: bool = False,
    explicit_no_cost_verified: bool = False,
    review_notes: str = "",
    storage: Optional[ArtifactStorage] = None,
) -> KnowledgeRevision:
    """P03: Confirm a Pellet-reasoned KnowledgeRevision using structured per-provision review decisions."""
    if rev.review_status != "DRAFT_PENDING_REVIEW":
        raise ValidationError(
            f"Only DRAFT_PENDING_REVIEW revisions can be confirmed (current: {rev.review_status!r})."
        )

    store = storage or ArtifactStorage()
    store.verify_file_hash(rev.kg_reference, rev.snapshot_hash)
    manifest = get_revision_manifest(rev, store)

    if not manifest.get("reasoned_with_pellet"):
        raise ValidationError("Cannot confirm an unreasoned revision; Actual Pellet reasoning is mandatory.")

    if not isinstance(review_decisions, list) or not review_decisions:
        raise ValidationError("review_decisions must be a non-empty list covering selected provisions.")

    expected_provs = set(rev.analysis_run.analysis_scope.get("provision_ids") or [])
    by_pid: dict[str, dict[str, Any]] = {}
    for dec in review_decisions:
        if not isinstance(dec, dict):
            raise ValidationError("Each review decision must be a JSON object.")
        pid = dec.get("provision_id")
        decision = dec.get("decision")
        if not pid or pid not in expected_provs:
            raise ValidationError(f"Invalid or out-of-scope provision_id in review_decisions: {pid!r}")
        if decision not in VALID_REVIEW_DECISIONS:
            raise ValidationError(f"Invalid review decision {decision!r} for {pid!r}")
        if pid in by_pid:
            raise ValidationError(f"Duplicate review decision for provision_id: {pid!r}")
        by_pid[pid] = {
            "provision_id": pid,
            "decision": decision,
            "notes": str(dec.get("notes", "")),
        }

    missing_decisions = sorted(expected_provs - set(by_pid.keys()))
    if missing_decisions:
        raise ValidationError(f"Missing review decisions for provisions in scope: {missing_decisions}")

    diag = json.loads(store.resolve_ref(manifest["diagnostics_reference"]).read_text(encoding="utf-8"))
    preserved_diags = diag.get("preserved_non_component_cases", {}).get("diagnostics", [])
    incomplete_pids = {
        d.get("provision_id")
        for d in preserved_diags
        if d.get("status") in ("FAILED_EXTRACTION", "NOT_EXECUTED", "BLOCKED_MISSING_CONTEXT_CROSS_REFERENCE")
    }
    unresolved_incomplete = [
        pid for pid in incomplete_pids
        if by_pid.get(pid, {}).get("decision") != "EXCLUDED_OUT_OF_SCOPE"
    ]
    needs_info_pids = [pid for pid, d in by_pid.items() if d["decision"] == "NEEDS_MORE_INFO"]

    if scope_complete and (unresolved_incomplete or needs_info_pids):
        raise ValidationError(
            f"Cannot mark scope_complete=True while unresolved/incomplete provisions remain: "
            f"{sorted(set(unresolved_incomplete) | set(needs_info_pids))}"
        )

    if explicit_no_cost_verified:
        if not scope_complete:
            raise ValidationError("explicit_no_cost_verified requires scope_complete=True.")
        if diag.get("components"):
            raise ValidationError("Cannot mark explicit_no_cost_verified=True when CostComponents exist.")
        non_excluded = [d for d in by_pid.values() if d["decision"] != "EXCLUDED_OUT_OF_SCOPE"]
        if not non_excluded or any(d["decision"] != "CONFIRMED_NO_COST" for d in non_excluded):
            raise ValidationError(
                "explicit_no_cost_verified requires explicit CONFIRMED_NO_COST decision on all active provisions."
            )

    # Task 19 Section 6: Review Semantic Safety checks
    comp_pids = {c.get("provision_id") for c in (diag.get("components") or []) if c.get("provision_id")}
    contradicting_no_cost = sorted(
        pid for pid, d in by_pid.items()
        if d["decision"] == "CONFIRMED_NO_COST" and pid in comp_pids
    )
    if contradicting_no_cost:
        raise ValidationError(
            f"CONFIRMED_NO_COST contradicts existing CostComponent(s) for provision(s): {contradicting_no_cost}"
        )
    excluded_without_reason = sorted(
        pid for pid, d in by_pid.items()
        if d["decision"] == "EXCLUDED_OUT_OF_SCOPE" and not (d.get("notes") or "").strip()
    )
    if excluded_without_reason:
        raise ValidationError(
            f"EXCLUDED_OUT_OF_SCOPE requires explicit rationale notes for provision(s): {excluded_without_reason}"
        )

    # Save immutable review_decisions.json artifact
    review_rel, review_sha = store.write_json_immutable(
        f"revisions/{rev.revision_id}/review_decisions.json",
        {
            "revision_id": rev.revision_id,
            "snapshot_hash": rev.snapshot_hash,
            "analysis_run_id": rev.analysis_run_id,
            "reviewer_username": reviewer_username,
            "reviewed_utc": datetime.now(timezone.utc).isoformat(),
            "scope_complete": scope_complete,
            "explicit_no_cost_verified": explicit_no_cost_verified,
            "review_notes": review_notes,
            "decisions": list(by_pid.values()),
        },
    )

    meta_p = store.resolve_ref(manifest["metadata_reference"])
    meta_obj = json.loads(meta_p.read_text(encoding="utf-8"))
    meta_obj["review_status"] = "CONFIRMED"
    meta_obj["analyst_confirmed"] = True
    meta_obj["scope_complete"] = scope_complete
    meta_obj["explicit_no_cost_verified"] = explicit_no_cost_verified
    meta_obj["reviewer_username"] = reviewer_username
    meta_obj["review_decisions_sha256"] = review_sha
    meta_obj["review_notes"] = review_notes
    confirmed_meta_rel = f"revisions/{rev.revision_id}/confirmed_metadata.json"
    store.write_json_immutable(confirmed_meta_rel, meta_obj)

    manifest_p = store.resolve_ref(f"revisions/{rev.revision_id}/manifest.json")
    manifest["confirmed_metadata_reference"] = confirmed_meta_rel
    manifest["review_decisions_reference"] = review_rel
    manifest_p.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    rev.review_status = "CONFIRMED"
    rev.save()
    return rev


def get_revision_parameter_recommendations(
    rev: KnowledgeRevision,
    *,
    storage: Optional[ArtifactStorage] = None,
    workbook_path: Optional[Path] = None,
) -> dict[str, Any]:
    """P06: Return CostComponents, required parameter keys, safe workbook refs, DefaultParameters & warnings."""
    store = storage or ArtifactStorage()
    store.verify_file_hash(rev.kg_reference, rev.snapshot_hash)
    manifest = get_revision_manifest(rev, store)
    diag = json.loads(store.resolve_ref(manifest["diagnostics_reference"]).read_text(encoding="utf-8"))

    wb_path = workbook_path or settings.CCES_WORKBOOK_PATH
    param_loader = WorkbookParameterLoader(wb_path, expected_sha256=OFFICIAL_DATASET_SHA256) if wb_path.is_file() else None

    comps = diag.get("components", [])
    comps_by_prov: dict[str, list[dict]] = {}
    for c in comps:
        if c.get("provision_id"):
            comps_by_prov.setdefault(c["provision_id"], []).append(c)

    dedup_provs = {
        d.get("provision_id")
        for d in diag.get("preserved_non_component_cases", {}).get("shared_dedup_procedures", [])
        if d.get("provision_id")
    }

    recommendations = []
    for c in comps:
        pid = c.get("provision_id")
        inferred_classes = c.get("inferred_cost_classes") or []
        cost_cls = inferred_classes[0] if len(inferred_classes) == 1 else None
        req_info = REQUIRED_PARAMS_BY_CLASS.get(cost_cls or "", {"required_unit": [], "optional_scaling": []})

        wb_refs = []
        # Never blindly copy provision-level params across multiple components
        if param_loader and pid and len(comps_by_prov.get(pid, [])) == 1 and cost_cls is not None:
            row = param_loader.get(pid)
            if row is not None:
                for spec in row.to_target_specs(c["component_uri"]):
                    wb_refs.append({
                        "parameter_key": spec.parameter_key,
                        "value": str(spec.value),
                        "unit": spec.unit,
                        "source": spec.parameter_source,
                        "source_type": "WORKBOOK_REFERENCE",
                        "parameter_type": "WORKBOOK_REFERENCE",
                    })

        warnings = list(c.get("review_flags") or [])
        if pid in dedup_provs:
            warnings.append("ALLOCATION_REQUIRED: shared document basis across multiple Procedures.")

        recommendations.append({
            "component_uri": c["component_uri"],
            "procedure_uri": c.get("procedure_uri"),
            "provision_id": pid,
            "inferred_cost_class": cost_cls,
            "classification_status": c.get("classification_status"),
            "required_unit_parameters": req_info["required_unit"],
            "optional_scaling_parameters": req_info["optional_scaling"],
            "workbook_reference_values": wb_refs,
            "warnings": sorted(set(warnings)),
        })

    defaults = [
        {
            "default_parameter_id": d.default_parameter_id,
            "parameter_key": d.parameter_key,
            "value": str(d.value),
            "unit": d.unit,
            "source": d.source,
        }
        for d in DefaultParameter.objects.all().order_by("parameter_key", "default_parameter_id")
    ]
    from src.cost_engine.parameters import PARAMETER_UNITS, VALID_SOURCE_TYPES

    return {
        "revision_id": rev.revision_id,
        "version_id": manifest["version_id"],
        "review_status": rev.review_status,
        "parameter_units": dict(PARAMETER_UNITS),
        "valid_source_types": sorted(VALID_SOURCE_TYPES),
        "components": recommendations,
        "available_default_parameters": defaults,
    }


def _parse_strict_non_neg_int(raw: Any) -> int:
    if isinstance(raw, bool):
        raise ParameterValidationError("affected_entities cannot be boolean.")
    try:
        d = Decimal(str(raw))
    except InvalidOperation as exc:
        raise ParameterValidationError(f"Invalid affected_entities value: {raw!r}") from exc
    if not d.is_finite() or d < 0 or d != int(d):
        raise ParameterValidationError(
            f"affected_entities must be a non-negative integer without fractional part, got {raw!r}"
        )
    return int(d)


def create_parameter_configuration(
    *,
    revision: KnowledgeRevision,
    scenario_name: str,
    values: list[dict[str, Any]],
    storage: Optional[ArtifactStorage] = None,
) -> ParameterConfiguration:
    """P06: Validate target_uri in revision KG, strict int affected_entities & authoritative DefaultParameter."""
    store = storage or ArtifactStorage()
    kg_path = store.verify_file_hash(revision.kg_reference, revision.snapshot_hash)
    manifest = get_revision_manifest(revision, store)
    version_id = manifest["version_id"]

    # Collect valid CostComponent URIs directly from the revision's KG
    g = Graph().parse(kg_path)
    valid_comp_uris: set[str] = set()
    for cls_name in ("CostComponent", "AdministrativeCost", "InvestmentCost", "FeeCost", "LegalRiskCost", "InformalCost"):
        valid_comp_uris.update(str(s) for s in g.subjects(RDF.type, CCES_NS[cls_name]))

    normalized_items: list[dict[str, Any]] = []
    engine_specs: list[ParameterValueSpec] = []
    seen_pairs: set[tuple[str, str]] = set()

    for item in values:
        target_uri = item.get("target_uri", "")
        if target_uri not in valid_comp_uris:
            raise ParameterValidationError(
                f"INVALID_TARGET_URI: {target_uri!r} is not a CostComponent in revision {revision.revision_id}"
            )

        dp: Optional[DefaultParameter] = None
        if item.get("default_parameter_id"):
            dp = DefaultParameter.objects.get(pk=item["default_parameter_id"])
            # Authoritatively enforce DB DefaultParameter fields (reject client mismatch)
            if item.get("parameter_key") and item["parameter_key"] != dp.parameter_key:
                raise ParameterValidationError("parameter_key does not match referenced DefaultParameter.")
            if item.get("unit") and item["unit"] != dp.unit:
                raise ParameterValidationError("unit does not match referenced DefaultParameter.")
            if item.get("value") is not None and Decimal(str(item["value"])) != dp.value:
                raise ParameterValidationError("value does not match referenced DefaultParameter.")
            pkey = dp.parameter_key
            unit = dp.unit
            source = dp.source
            raw_val: Any = dp.value
            ptype = "DEFAULT_PARAMETER"
        else:
            pkey = item.get("parameter_key", "")
            unit = item.get("unit", "")
            source = item.get("source", "")
            raw_val = item.get("value")
            ptype = item.get("parameter_type", "USER_SCENARIO")

        pair = (target_uri, pkey)
        if pair in seen_pairs:
            raise ParameterValidationError(f"Duplicate (target_uri, parameter_key): {pair}")
        seen_pairs.add(pair)

        parsed_decimal: Optional[Decimal] = None
        if raw_val is not None:
            if pkey == "affected_entities":
                int_val = _parse_strict_non_neg_int(raw_val)
                parsed_decimal = Decimal(int_val)
                spec_val: Decimal | int = int_val
            else:
                try:
                    parsed_decimal = Decimal(str(raw_val))
                except InvalidOperation as exc:
                    raise ParameterValidationError(f"Invalid decimal value for {pkey}: {raw_val!r}") from exc
                spec_val = parsed_decimal
            engine_specs.append(
                ParameterValueSpec(
                    target_uri=target_uri,
                    parameter_key=pkey,
                    value=spec_val,
                    unit=unit,
                    source_type=ptype if ptype in ("WORKBOOK_REFERENCE", "DEFAULT_PARAMETER", "USER_SCENARIO") else "USER_SCENARIO",
                    parameter_source=source,
                )
            )
        else:
            # Validate key & unit even when value is None (Unknown)
            from src.cost_engine.parameters import PARAMETER_UNITS
            if pkey not in PARAMETER_UNITS or unit != PARAMETER_UNITS[pkey]:
                raise ParameterValidationError(f"Invalid parameter_key/unit for null value: {pkey!r}/{unit!r}")

        normalized_items.append({
            "default_parameter": dp,
            "target_uri": target_uri,
            "parameter_key": pkey,
            "value": parsed_decimal,
            "unit": unit,
            "source": source or "Unknown",
            "parameter_type": ptype,
        })

    validate_parameter_configuration(
        EngineParamConfig(config_id="precheck", version_id=version_id, values=tuple(engine_specs))
    )

    with transaction.atomic():
        cfg = ParameterConfiguration.objects.create(
            configuration_id=_new_id("cfg"),
            revision=revision,
            scenario_name=scenario_name,
        )
        for ni in normalized_items:
            ParameterValue.objects.create(
                parameter_value_id=_new_id("pv"),
                configuration=cfg,
                default_parameter=ni["default_parameter"],
                target_uri=ni["target_uri"],
                parameter_key=ni["parameter_key"],
                value=ni["value"],
                unit=ni["unit"],
                source=ni["source"],
                parameter_type=ni["parameter_type"],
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

    if mode == MODE_PRODUCTION and rev.review_status != "CONFIRMED":
        CalculationRun.objects.create(
            calculation_run_id=_new_id("calc"),
            configuration=config,
            execution_status="BLOCKED_REVIEW_GATE",
            result_status=None,
            formula_version="CCES_SCM_v1.0",
        )
        raise ReviewGateError(
            f"PRODUCTION calculation blocked: KnowledgeRevision {rev.revision_id} is {rev.review_status}."
        )

    # P01: Verify and load review_decisions.json for CONFIRMED revisions (block PRODUCTION if missing/tampered)
    review_decisions_map: Optional[dict[str, str]] = None
    meta_ref = manifest.get("confirmed_metadata_reference") if rev.review_status == "CONFIRMED" else manifest["metadata_reference"]
    if rev.review_status == "CONFIRMED":
        rd_ref = manifest.get("review_decisions_reference")
        cm_ref = manifest.get("confirmed_metadata_reference")
        if not rd_ref or not cm_ref:
            raise ReviewGateError(
                f"CONFIRMED revision {rev.revision_id} is missing review_decisions_reference or confirmed_metadata_reference."
            )
        try:
            cm_obj = json.loads(store.resolve_ref(cm_ref).read_text(encoding="utf-8"))
            expected_rd_sha = cm_obj.get("review_decisions_sha256")
            if not expected_rd_sha:
                raise ReviewGateError(f"confirmed_metadata missing review_decisions_sha256 for {rev.revision_id}.")
            rd_path = store.verify_file_hash(rd_ref, expected_rd_sha)
            rd_obj = json.loads(rd_path.read_text(encoding="utf-8"))
        except ReviewGateError:
            raise
        except Exception as exc:
            raise ReviewGateError(
                f"Review decisions artifact missing or tampered for {rev.revision_id}: {exc}"
            ) from exc

        if (
            rd_obj.get("revision_id") != rev.revision_id
            or rd_obj.get("analysis_run_id") != rev.analysis_run_id
            or rd_obj.get("snapshot_hash") != rev.snapshot_hash
        ):
            raise ReviewGateError(
                f"Review decisions identity mismatch for revision {rev.revision_id}."
            )
        review_decisions_map = {
            d["provision_id"]: d["decision"]
            for d in (rd_obj.get("decisions") or [])
            if isinstance(d, dict) and d.get("provision_id") and d.get("decision")
        }

    calc_id = _new_id("calc")
    calc = CalculationRun.objects.create(
        calculation_run_id=calc_id,
        configuration=config,
        execution_status="RUNNING",
        result_status=None,
        formula_version="CCES_SCM_v1.0",
    )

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
                review_decisions_by_provision=review_decisions_map,
            )
        )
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
