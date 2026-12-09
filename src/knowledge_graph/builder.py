"""Draft/Asserted Knowledge Graph Builder for CCES (Task 10).

Reuses individual-creation, property-mapping, and RDF/XML serialization techniques
from VieCCE `src/core/step3_map_data.py`, adapted to:
- Load the official CCES TBox (`cces_tbox.owl` v1.0.0) instead of `create_ontology()`.
- Isolate each `AnalysisRun` and `version_id` into its own OWL World & snapshot.
- Preserve provenance, `ExtractionRecord`, `needs_context`, `GOVERNMENT_ENFORCEMENT`,
  missing frequencies/fees (never defaulted to OneTimeFrequency or 0), and
  non-duplicate, unclassified `CostComponent` instances ready for Task 11 Pellet SWRL.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Optional
import unicodedata

from owlready2 import World, declare_datatype

from src.extraction.dataset_loader import DatasetLoader, OFFICIAL_DATASET_SHA256
from src.extraction.schema import ONTOLOGY_SCHEMA_VERSION, load_controlled_vocabulary

from .contract import validate_normalized_batch

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TBOX_PATH = (
    PROJECT_ROOT / "ontology" / "cces_tbox_v1" / "generated" / "cces_tbox.owl"
)
EXPECTED_TBOX_SHA256 = "fbc98063017195aa6729044ef90aa8c11477ba72e08dddf199ee200c95cf7051"

# Periodic frequencies only (never default OneTimeFrequency or AdHocFrequency to 1/year)
FREQ_PER_YEAR: dict[str, Decimal] = {
    "AnnualFrequency": Decimal("1.0"),
    "QuarterlyFrequency": Decimal("4.0"),
    "MonthlyFrequency": Decimal("12.0"),
}

_ADMIN_ACTIONS = frozenset({
    "DisclosureAction",
    "FilingAction",
    "InspectionAction",
    "PermitApplicationAction",
    "RecordKeepingAction",
    "RegistrationAction",
    "ReportingAction",
    "TrainingAction",
})


class AnyURI(str):
    """Python str wrapper mapped to xsd:anyURI for Owlready2 serialization."""


try:
    declare_datatype(AnyURI, "http://www.w3.org/2001/XMLSchema#anyURI", AnyURI, str)
except ValueError:
    pass  # Already declared in this Python process

try:
    declare_datatype(Decimal, "http://www.w3.org/2001/XMLSchema#decimal", Decimal, str)
except ValueError:
    pass  # Already declared in this Python process


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().lower()


def safe_name(s: Optional[str], *, max_len: int = 48) -> Optional[str]:
    """Reused & hardened from VieCCE step3_map_data.safe_name() for ASCII-safe, collision-free IRIs."""
    if not s:
        return None
    raw = s.strip()
    norm = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", norm).strip("_") or "item"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8]
    return f"{cleaned[:max_len]}_{digest}"


def _is_pure_cross_reference_obligation(ext: dict[str, Any], ob: dict[str, Any]) -> bool:
    """Detect LLM over-inference on a pure cross-reference provision lacking standalone basis."""
    if not ext.get("needs_context") or not ext.get("cross_references"):
        return False
    has_docs = bool(ob.get("documents"))
    has_fee = ob.get("official_fee_vnd") is not None
    has_invest = any(
        (a.get("standard") == "InvestmentAction") for a in (ob.get("actions") or [])
    )
    return not (has_docs or has_fee or has_invest)


@dataclass(frozen=True)
class DraftKGBuildResult:
    version_id: str
    analysis_run_id: str
    owl_path: Path
    metadata_path: Path
    sidecar_path: Path
    asserted_graph_sha256: str
    stats: dict[str, Any]


def build_draft_kg_for_version(
    *,
    version_id: str,
    records: list[dict[str, Any]],
    loader: DatasetLoader,
    output_dir: Path | str,
    tbox_path: Path | str = DEFAULT_TBOX_PATH,
    expected_tbox_sha256: str = EXPECTED_TBOX_SHA256,
    not_executed_provisions: Optional[list[dict[str, Any]]] = None,
    analyst_confirmed: bool = False,
) -> DraftKGBuildResult:
    """Build an isolated Draft/Asserted KG snapshot for a single version_id & AnalysisRun."""
    tbox = Path(tbox_path)
    actual_tbox_sha = sha256_file(tbox)
    if expected_tbox_sha256 and actual_tbox_sha != expected_tbox_sha256.lower():
        raise ValueError(
            f"TBox SHA-256 mismatch: expected {expected_tbox_sha256}, got {actual_tbox_sha}"
        )

    out_dir = Path(output_dir)
    owl_path = out_dir / f"draft_kg_{version_id}.owl"
    meta_path = out_dir / f"draft_kg_{version_id}_metadata.json"
    sidecar_path = out_dir / f"draft_kg_{version_id}_sidecar.json"
    for p in (owl_path, meta_path, sidecar_path):
        if p.exists():
            raise FileExistsError(f"Refusing to overwrite existing snapshot artifact: {p}")

    vocab = load_controlled_vocabulary(tbox)
    source_texts = {
        (r.get("metadata") or {}).get("provision_id"): loader.get_provision(
            (r.get("metadata") or {})["provision_id"]
        ).provision_text
        for r in records
        if (r.get("metadata") or {}).get("provision_id")
    }
    validate_normalized_batch(
        records,
        expected_version_id=version_id,
        source_texts_by_provision=source_texts,
        vocab=vocab,
    )

    run_ids = {
        (r.get("metadata") or {}).get("analysis_run_id")
        for r in records
    }
    if len(run_ids) != 1:
        raise ValueError(f"Snapshot for {version_id} must have exactly 1 analysis_run_id, got {run_ids}")
    analysis_run_id = next(iter(run_ids))

    world = World()
    onto = world.get_ontology(str(tbox.resolve())).load()

    created_docs: dict[str, Any] = {}
    created_shared_docs: dict[str, Any] = {}
    created_shared_sms: dict[str, Any] = {}
    sidecar_links: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []

    counts = {
        "provisions_in_scope": len(records) + len(not_executed_provisions or []),
        "provisions_succeeded_extraction": 0,
        "provisions_failed_extraction": 0,
        "provisions_not_executed": len(not_executed_provisions or []),
        "obligations_total_input": 0,
        "procedures_mapped": 0,
        "obligations_excluded_government_enforcement": 0,
        "obligations_blocked_missing_context": 0,
        "obligations_needs_review": 0,
        "cost_components_created": 0,
    }

    with onto:
        for rec in records:
            meta = rec["metadata"]
            prov_id = meta["provision_id"]
            doc_id = meta["document_id"]
            prov_rec = loader.get_provision(prov_id)
            doc_rec = loader.documents[doc_id]

            # RegulatoryDocument (scoped by version_id so IRIs never collide across versions)
            doc_uri = f"RegDoc_{version_id}_{safe_name(doc_id)}"
            if doc_uri not in created_docs:
                doc_ind = onto.RegulatoryDocument(doc_uri)
                doc_ind.documentNumber = [doc_rec.document_number]
                doc_ind.documentTitle = [doc_rec.document_title]
                if doc_rec.source_url and re.match(r"^https?://", doc_rec.source_url.strip()):
                    doc_ind.sourceURL = [AnyURI(doc_rec.source_url.strip())]
                created_docs[doc_uri] = doc_ind
            else:
                doc_ind = created_docs[doc_uri]

            # LegalProvision
            prov_uri = f"Prov_{version_id}_{safe_name(prov_id)}"
            prov_ind = onto.LegalProvision(prov_uri)
            prov_ind.provisionCode = [prov_rec.provision_code]
            prov_ind.provisionText = [prov_rec.provision_text]
            prov_ind.versionId = [version_id]
            prov_ind.legalReference = [prov_rec.legal_reference]
            prov_ind.provisionStatus = [prov_rec.provision_status]
            doc_ind.containsProvision.append(prov_ind)

            if rec["validation_status"] == "FAILED":
                counts["provisions_failed_extraction"] += 1
                diagnostics.append({
                    "provision_id": prov_id,
                    "version_id": version_id,
                    "status": "FAILED_EXTRACTION",
                    "no_cost_assumed": False,
                    "errors": rec.get("validation_errors", []),
                })
                continue

            counts["provisions_succeeded_extraction"] += 1
            ext = rec["extraction"]

            # ExtractionRecord (immutable LLM provenance)
            ext_uri = f"ExtRec_{version_id}_{safe_name(prov_id)}_{safe_name(meta['extraction_run_id'])}"
            ext_ind = onto.ExtractionRecord(ext_uri)
            ext_ind.modelName = [str(meta.get("actual_model") or meta.get("model_name") or "unknown")]
            ext_ind.justificationText = [ext["justification"]]
            ext_ind.analysisRunId = [analysis_run_id]
            ext_ind.extractionRunId = [meta["extraction_run_id"]]
            ext_ind.promptVersion = [meta["prompt_version"]]
            if isinstance(ext.get("is_compliance_cost"), bool):
                ext_ind.extractionDecision = [ext["is_compliance_cost"]]

            # Track shared document bases within the same provision (e.g. Mẫu số 04 in V1_ND135_2_7_6_0)
            provision_doc_usage: dict[str, int] = {}
            for ob in ext.get("obligations", []):
                if ob.get("actor_role") == "REGULATED_ENTITY":
                    for d in ob.get("documents") or []:
                        provision_doc_usage[d] = provision_doc_usage.get(d, 0) + 1

            seen_shared_doc_basis_in_prov: set[str] = set()

            for ob in ext.get("obligations", []):
                counts["obligations_total_input"] += 1
                obl_id = ob["obligation_id"]
                role = ob.get("actor_role")

                # 1. Government enforcement obligations -> preserve in sidecar/diagnostics, no CostComponent
                if role == "GOVERNMENT_ENFORCEMENT":
                    counts["obligations_excluded_government_enforcement"] += 1
                    diagnostics.append({
                        "provision_id": prov_id,
                        "obligation_id": obl_id,
                        "status": "EXCLUDED_GOVERNMENT_ENFORCEMENT",
                        "cost_component_created": False,
                        "reason": "Government enforcement duty excluded from regulated-entity compliance cost.",
                    })
                    sidecar_links.append({
                        "provision_id": prov_id,
                        "obligation_id": obl_id,
                        "actor_role": role,
                        "kg_mapped": False,
                        "raw_obligation": ob,
                    })
                    continue

                # 2. Pure cross-reference lacking context -> do NOT materialize confirmed Procedure/CostComponent
                if _is_pure_cross_reference_obligation(ext, ob):
                    counts["obligations_blocked_missing_context"] += 1
                    counts["obligations_needs_review"] += 1
                    diagnostics.append({
                        "provision_id": prov_id,
                        "obligation_id": obl_id,
                        "status": "BLOCKED_MISSING_CONTEXT_CROSS_REFERENCE",
                        "cost_component_created": False,
                        "cross_references": ext.get("cross_references", []),
                        "reason": "Provision only cross-references another article; LLM FilingAction not materialized.",
                    })
                    sidecar_links.append({
                        "provision_id": prov_id,
                        "obligation_id": obl_id,
                        "needs_context": True,
                        "cross_references": ext.get("cross_references", []),
                        "kg_mapped": False,
                        "review_status": "REVIEW_REQUIRED",
                    })
                    continue

                # 3. Map Procedure (ComplianceObligation) for REGULATED_ENTITY / MIXED
                proc_uri = f"Proc_{version_id}_{safe_name(obl_id)}"
                proc_ind = onto.Procedure(proc_uri)
                prov_ind.createsObligation.append(proc_ind)
                proc_ind.derivedFromProvision.append(prov_ind)
                proc_ind.extractedBy.append(ext_ind)
                counts["procedures_mapped"] += 1

                if ob.get("deadline"):
                    proc_ind.deadline = [ob["deadline"]]
                if ob.get("legal_conditions"):
                    proc_ind.legalConditionText = [ob["legal_conditions"]]
                # Never set isImpactful blindly in Draft KG unless analyst_confirmed=True
                if analyst_confirmed and isinstance(ob.get("is_compliance_cost"), bool):
                    proc_ind.isImpactful = [ob["is_compliance_cost"]]

                # Subjects (linked directly to this Procedure only — no Cartesian product)
                review_flags: list[str] = []
                for s_idx, subj in enumerate(ob.get("subjects") or []):
                    std = subj.get("standard")
                    if std:
                        cls = getattr(onto, std)
                        s_uri = f"Subj_{version_id}_{safe_name(obl_id)}_{s_idx}"
                        s_ind = cls(s_uri)
                        if subj.get("raw"):
                            s_ind.subjectText = [subj["raw"]]
                        proc_ind.hasSubject.append(s_ind)
                        if std == "Hybrid":
                            review_flags.append("HYBRID_SUBJECT_NEEDS_REVIEW")
                    else:
                        review_flags.append("UNMAPPED_SUBJECT_CLASS")

                # Actions
                act_inds_by_std: list[tuple[str, Any]] = []
                for a_idx, act in enumerate(ob.get("actions") or []):
                    std = act.get("standard")
                    if std:
                        cls = getattr(onto, std)
                        a_uri = f"Act_{version_id}_{safe_name(obl_id)}_{a_idx}"
                        a_ind = cls(a_uri)
                        if act.get("raw"):
                            a_ind.actionText = [act["raw"]]
                        proc_ind.hasAction.append(a_ind)
                        act_inds_by_std.append((std, a_ind))
                    else:
                        review_flags.append("UNMAPPED_ACTION_CLASS")

                # Frequency (ONLY when grounded; never default OneTimeFrequency)
                freq_std = ob.get("frequency_standard")
                if freq_std:
                    f_cls = getattr(onto, freq_std)
                    f_uri = f"Freq_{version_id}_{safe_name(obl_id)}"
                    f_ind = f_cls(f_uri)
                    if freq_std in FREQ_PER_YEAR:
                        f_ind.frequencyPerYear = [FREQ_PER_YEAR[freq_std]]
                    proc_ind.hasFrequency.append(f_ind)

                # Documents (deduplicated within version_id by document text so shared forms share URI)
                doc_inds: list[tuple[str, Any]] = []
                for d_name in ob.get("documents") or []:
                    d_uri = f"Doc_{version_id}_{safe_name(d_name)}"
                    if d_uri not in created_shared_docs:
                        d_ind = onto.Document(d_uri)
                        d_ind.rdfs_comment = [d_name]
                        created_shared_docs[d_uri] = d_ind
                    else:
                        d_ind = created_shared_docs[d_uri]
                    proc_ind.usesDocument.append(d_ind)
                    doc_inds.append((d_name, d_ind))

                # SubmissionMethods
                for sm_name in ob.get("submission_methods") or []:
                    sm_uri = f"SM_{version_id}_{safe_name(sm_name)}"
                    if sm_uri not in created_shared_sms:
                        sm_ind = onto.SubmissionMethod(sm_uri)
                        sm_ind.rdfs_comment = [sm_name]
                        created_shared_sms[sm_uri] = sm_ind
                    else:
                        sm_ind = created_shared_sms[sm_uri]
                    proc_ind.hasSubmissionMethod.append(sm_ind)

                # CostComponent Granularity (Section 11: unclassified, non-duplicate, separated by independent basis)
                cc_counter = 0

                def _new_cc(suffix: str) -> Any:
                    nonlocal cc_counter
                    cc_counter += 1
                    cc_ind = onto.CostComponent(f"CC_{version_id}_{safe_name(obl_id)}_{cc_counter}_{suffix}")
                    cc_ind.evidenceText = [ob["evidence_text"]]
                    proc_ind.hasCostComponent.append(cc_ind)
                    counts["cost_components_created"] += 1
                    return cc_ind

                # A. Independent InvestmentAction components
                invest_acts = [a_ind for std, a_ind in act_inds_by_std if std == "InvestmentAction"]
                for idx_inv, a_ind in enumerate(invest_acts, 1):
                    cc = _new_cc(f"inv{idx_inv}")
                    cc.costBasisAction.append(a_ind)

                # B. FeePaymentAction component (only attach officialFeeVND if > 0; never default 0)
                fee_acts = [a_ind for std, a_ind in act_inds_by_std if std == "FeePaymentAction"]
                if fee_acts or ob.get("official_fee_vnd") is not None:
                    cc = _new_cc("fee")
                    for a_ind in fee_acts:
                        cc.costBasisAction.append(a_ind)
                    if ob.get("official_fee_vnd") is not None:
                        cc.officialFeeVND = [Decimal(str(ob["official_fee_vnd"]))]
                    else:
                        review_flags.append("MISSING_OFFICIAL_FEE_VND")

                # C. Administrative / document-based component (avoid duplicate components for shared forms)
                admin_acts = [a_ind for std, a_ind in act_inds_by_std if std in _ADMIN_ACTIONS]
                if doc_inds or admin_acts:
                    unique_docs = [
                        (d_name, d_ind)
                        for d_name, d_ind in doc_inds
                        if d_name not in seen_shared_doc_basis_in_prov
                    ]
                    shared_docs = [
                        d_name for d_name, _ in doc_inds if provision_doc_usage.get(d_name, 0) > 1
                    ]
                    if doc_inds and not unique_docs:
                        # All documents already covered by an earlier obligation's component in this provision
                        review_flags.append(f"SHARED_DOCUMENT_BASIS_DEDUP:{','.join(shared_docs)}")
                    else:
                        cc = _new_cc("admin")
                        for d_name, d_ind in unique_docs:
                            cc.costBasisDocument.append(d_ind)
                            if provision_doc_usage.get(d_name, 0) > 1:
                                seen_shared_doc_basis_in_prov.add(d_name)
                        for a_ind in admin_acts:
                            cc.costBasisAction.append(a_ind)
                        if not doc_inds:
                            review_flags.append("NO_DOCUMENT_BASIS_FOR_C01")

                if role == "MIXED" or ext.get("needs_context") or rec["validation_status"] == "REVIEW_REQUIRED":
                    review_flags.append(f"VALIDATION_{rec['validation_status']}")

                if review_flags:
                    counts["obligations_needs_review"] += 1

                sidecar_links.append({
                    "provision_id": prov_id,
                    "obligation_id": obl_id,
                    "procedure_uri": proc_ind.iri,
                    "extraction_record_uri": ext_ind.iri,
                    "actor_role": role,
                    "kg_mapped": True,
                    "review_flags": sorted(set(review_flags)),
                    "needs_context": ext.get("needs_context", False),
                    "cross_references": ext.get("cross_references", []),
                    "analyst_confirmed": analyst_confirmed,
                })

        for ne in not_executed_provisions or []:
            diagnostics.append({
                "provision_id": ne["provision_id"],
                "version_id": version_id,
                "status": "NOT_EXECUTED",
                "no_cost_assumed": False,
                "reason": ne.get("reason", "Stopped before calling due to prior quota error."),
            })

    out_dir.mkdir(parents=True, exist_ok=True)
    onto.save(file=str(owl_path), format="rdfxml")
    asserted_sha = sha256_file(owl_path)

    sidecar_payload = {
        "version_id": version_id,
        "analysis_run_id": analysis_run_id,
        "schema_version": ONTOLOGY_SCHEMA_VERSION,
        "analyst_confirmed": analyst_confirmed,
        "sidecar_links": sidecar_links,
        "diagnostics": diagnostics,
    }
    sidecar_path.write_text(json.dumps(sidecar_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    meta_payload = {
        "snapshot_type": "DRAFT_ASSERTED_KG",
        "analysis_run_id": analysis_run_id,
        "document_ids": sorted({r["metadata"]["document_id"] for r in records}),
        "version_id": version_id,
        "schema_version": ONTOLOGY_SCHEMA_VERSION,
        "tbox_sha256": actual_tbox_sha,
        "dataset_sha256": loader.actual_sha256,
        "extraction_input_sha256": hashlib.sha256(
            json.dumps(records, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest().lower(),
        "asserted_graph_sha256": asserted_sha,
        "review_status": "CONFIRMED" if analyst_confirmed else "DRAFT_PENDING_REVIEW",
        "counts": counts,
        "warnings": sorted({w for r in records for w in r.get("validation_warnings", [])}),
        "source_references": [r["metadata"]["provision_id"] for r in records],
        "sidecar_file": sidecar_path.name,
        "created_utc": datetime.now(timezone.utc).isoformat(),
    }
    meta_path.write_text(json.dumps(meta_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    return DraftKGBuildResult(
        version_id=version_id,
        analysis_run_id=analysis_run_id,
        owl_path=owl_path,
        metadata_path=meta_path,
        sidecar_path=sidecar_path,
        asserted_graph_sha256=asserted_sha,
        stats=counts,
    )


def build_pilot_draft_kgs(
    *,
    pilot_results_path: Path | str,
    pilot_selection_path: Path | str,
    workbook_path: Path | str,
    output_dir: Path | str,
    tbox_path: Path | str = DEFAULT_TBOX_PATH,
) -> dict[str, DraftKGBuildResult]:
    """Group Task 09 actual pilot results strictly by version_id and build 3 isolated Draft KGs."""
    pilot_data = json.loads(Path(pilot_results_path).read_text(encoding="utf-8"))
    selection = json.loads(Path(pilot_selection_path).read_text(encoding="utf-8"))
    loader = DatasetLoader(workbook_path, expected_sha256=OFFICIAL_DATASET_SHA256)

    records_by_ver: dict[str, list[dict[str, Any]]] = {}
    seen_pids: set[str] = set()
    for rec in pilot_data["records"]:
        ver = rec["metadata"]["version_id"]
        records_by_ver.setdefault(ver, []).append(rec)
        seen_pids.add(rec["metadata"]["provision_id"])

    not_exec_by_ver: dict[str, list[dict[str, Any]]] = {}
    for item in selection["provisions"]:
        if item["provision_id"] not in seen_pids:
            not_exec_by_ver.setdefault(item["version_id"], []).append({
                "provision_id": item["provision_id"],
                "reason": "Not executed because pilot stopped on HTTP 429 QUOTA_EXCEEDED at provision #9.",
            })

    out_root = Path(output_dir)
    results: dict[str, DraftKGBuildResult] = {}
    for ver in sorted(records_by_ver):
        results[ver] = build_draft_kg_for_version(
            version_id=ver,
            records=records_by_ver[ver],
            loader=loader,
            output_dir=out_root / ver,
            tbox_path=tbox_path,
            not_executed_provisions=not_exec_by_ver.get(ver),
            analyst_confirmed=False,
        )
    return results
