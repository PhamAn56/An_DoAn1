"""CCES Task 11 — Pellet SWRL Reasoning Service (Backend-callable).

Reuses Pellet invocation, Windows classpath relative-path handling, and isolated
World save/reopen verification from `src/core/step4_labeling.py` and
`ontology/cces_tbox_v1/run_cces_reasoner_tests.py`.
"""
from __future__ import annotations

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
from typing import Any, Optional

from owlready2 import OwlReadyInconsistentOntologyError, World, sync_reasoner_pellet
import owlready2.reasoning as _owl_reasoning
from rdflib import Graph, Namespace, OWL, RDF

CCES_NS = Namespace("https://example.org/cces/ontology#")
SCHEMA_VERSION = "1.0.0"
COST_SUBCLASSES = (
    "AdministrativeCost",
    "InvestmentCost",
    "FeeCost",
    "LegalRiskCost",
    "InformalCost",
)
COST_CLASS_URIS = frozenset(CCES_NS[c] for c in COST_SUBCLASSES)

STATUS_CLASSIFIED = "CLASSIFIED"
STATUS_UNRESOLVED = "UNRESOLVED"
STATUS_REJECTED_INCONSISTENT = "REJECTED_INCONSISTENT"
STATUS_FAILED = "FAILED"

_PELLET_CP_NORMALIZED = False


def _ensure_windows_pellet_classpath() -> None:
    """Windows JVM cannot resolve absolute Unicode paths in -cp (e.g. Vietnamese folder names)."""
    global _PELLET_CP_NORMALIZED
    if os.name == "nt" and not _PELLET_CP_NORMALIZED:
        parts = _owl_reasoning._PELLET_CLASSPATH.split(os.pathsep)
        _owl_reasoning._PELLET_CLASSPATH = os.pathsep.join(
            os.path.relpath(p) if os.path.isabs(p) else p for p in parts
        )
        _PELLET_CP_NORMALIZED = True


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().lower()


def _assert_no_legacy_iris(g: Graph, label: str) -> None:
    for s, p, o in g:
        for term in (s, p, o):
            if "viecce.owl" in str(term):
                raise ValueError(f"Legacy VieCCE IRI detected in {label}: {term}")


def _extract_cost_types(g: Graph, components: set[Any]) -> dict[str, list[str]]:
    found: dict[str, set[str]] = {str(c): set() for c in components}
    for s, _, o in g.triples((None, RDF.type, None)):
        if s in components and o in COST_CLASS_URIS:
            found[str(s)].add(str(o).split("#")[-1])
    return {k: sorted(v) for k, v in found.items()}


def _diagnose_swrl_conditions(g: Graph, proc_uri: Any, comp_uri: Any) -> dict[str, Any]:
    """RDFLib structural diagnostic for C01–C03 conditions (NOT a formal Pellet proof)."""
    docs = [str(o) for o in g.objects(comp_uri, CCES_NS.costBasisDocument)]
    proc_uses_docs = {str(o) for o in g.objects(proc_uri, CCES_NS.usesDocument)}
    c01_match = bool(docs) and any(d in proc_uses_docs for d in docs)

    acts = list(g.objects(comp_uri, CCES_NS.costBasisAction))
    proc_acts = set(g.objects(proc_uri, CCES_NS.hasAction))
    c02_match = any(
        (a in proc_acts) and ((a, RDF.type, CCES_NS.InvestmentAction) in g)
        for a in acts
    )

    fees = [o.toPython() for o in g.objects(comp_uri, CCES_NS.officialFeeVND)]
    c03_match = any(isinstance(f, (int, float)) or getattr(f, "__float__", None) and float(f) > 0 for f in fees)
    # Exact check > 0
    c03_match = False
    for f in fees:
        try:
            if float(f) > 0:
                c03_match = True
        except (TypeError, ValueError):
            pass

    matched_rules: list[str] = []
    if c01_match:
        matched_rules.append("C01_AdministrativeCost")
    if c02_match:
        matched_rules.append("C02_InvestmentCost")
    if c03_match:
        matched_rules.append("C03_FeeCost")

    missing_bases: list[str] = []
    if not c01_match:
        missing_bases.append("C01: missing costBasisDocument linked to Procedure.usesDocument")
    if not c02_match:
        missing_bases.append("C02: missing costBasisAction of type InvestmentAction")
    if not c03_match:
        missing_bases.append("C03: missing officialFeeVND > 0")

    return {
        "matched_rule_conditions": matched_rules,
        "missing_bases": missing_bases if not matched_rules else [],
        "diagnostic_note": "RDFLib structural rule-condition check only; classification comes from Pellet.",
    }


@dataclass(frozen=True)
class ReasoningConfig:
    infer_property_values: bool = True
    # False by default: Owlready2 0.47's Pellet DATAPROPVAL parser breaks on multiline/bracketed provisionText literals;
    # C01-C03 only infer CostComponent rdf:type classes.
    infer_data_property_values: bool = False
    debug_level: int = 2
    expected_tbox_sha256: Optional[str] = None


@dataclass(frozen=True)
class ReasoningResult:
    version_id: str
    analysis_run_id: str
    status: str  # SUCCEEDED | REJECTED_INCONSISTENT | FAILED
    inferred_owl_path: Optional[Path]
    metadata_path: Optional[Path]
    diagnostics_path: Path
    log_path: Path
    asserted_sha256: str
    inferred_sha256: Optional[str]
    counts: dict[str, int]
    error: Optional[str] = None


class ReasoningService:
    """Runs Actual Pellet SWRL Reasoning on an isolated Draft/Asserted KG snapshot."""

    def __init__(self, config: Optional[ReasoningConfig] = None) -> None:
        self.config = config or ReasoningConfig()

    def reason_snapshot(
        self,
        *,
        asserted_owl_path: Path | str,
        metadata_path: Path | str,
        sidecar_path: Path | str,
        output_dir: Path | str,
    ) -> ReasoningResult:
        owl_in = Path(asserted_owl_path).resolve()
        meta_in = Path(metadata_path).resolve()
        sidecar_in = Path(sidecar_path).resolve()
        out_dir = Path(output_dir).resolve()

        if not owl_in.is_file() or not meta_in.is_file() or not sidecar_in.is_file():
            raise FileNotFoundError("Missing asserted OWL, metadata, or sidecar input file")

        meta = json.loads(meta_in.read_text(encoding="utf-8"))
        sidecar = json.loads(sidecar_in.read_text(encoding="utf-8"))
        version_id = meta["version_id"]
        analysis_run_id = meta["analysis_run_id"]

        before_sha = sha256_file(owl_in)
        if before_sha != meta.get("asserted_graph_sha256"):
            raise ValueError(
                f"Asserted KG SHA-256 mismatch for {version_id}: "
                f"expected {meta.get('asserted_graph_sha256')}, got {before_sha}"
            )

        out_owl = out_dir / f"inferred_kg_{version_id}.owl"
        out_meta = out_dir / f"inferred_kg_{version_id}_metadata.json"
        out_diag = out_dir / f"classification_diagnostics_{version_id}.json"
        out_log = out_dir / f"pellet_reasoner_{version_id}.log"
        for p in (out_owl, out_meta, out_diag, out_log):
            if p.exists():
                raise FileExistsError(f"Refusing to overwrite existing inferred artifact: {p}")
        out_dir.mkdir(parents=True, exist_ok=True)

        # Pre-flight RDFLib validation on asserted graph
        asserted_g = Graph().parse(owl_in)
        _assert_no_legacy_iris(asserted_g, f"asserted:{version_id}")
        versions = {str(o) for o in asserted_g.objects(None, OWL.versionInfo)}
        if SCHEMA_VERSION not in versions:
            raise ValueError(f"Expected schema version {SCHEMA_VERSION}, found {versions}")

        components = set(asserted_g.subjects(RDF.type, CCES_NS.CostComponent))
        preassigned = _extract_cost_types(asserted_g, components)
        if any(preassigned.values()):
            raise ValueError(f"Preassigned CostComponent types forbidden in asserted KG: {preassigned}")
        if list(asserted_g.subjects(RDF.type, CCES_NS.CostEstimate)):
            raise ValueError("Asserted KG must not contain CostEstimate individuals")

        _ensure_windows_pellet_classpath()
        world = World()
        log_buf = io.StringIO()
        inferred_sha: Optional[str] = None
        component_diagnostics: list[dict[str, Any]] = []
        counts = {
            "total_cost_components": len(components),
            "CLASSIFIED": 0,
            "AdministrativeCost": 0,
            "InvestmentCost": 0,
            "FeeCost": 0,
            "UNRESOLVED": 0,
            "REJECTED_INCONSISTENT": 0,
            "FAILED": 0,
        }

        try:
            onto = world.get_ontology(str(owl_in)).load()
            try:
                with onto, redirect_stdout(log_buf), redirect_stderr(log_buf):
                    sync_reasoner_pellet(
                        [onto],
                        infer_property_values=self.config.infer_property_values,
                        infer_data_property_values=self.config.infer_data_property_values,
                        debug=self.config.debug_level,
                    )
            except OwlReadyInconsistentOntologyError as exc:
                out_log.write_text(log_buf.getvalue() + f"\nINCONSISTENT: {exc}\n", encoding="utf-8")
                counts["REJECTED_INCONSISTENT"] = 1
                diag_payload = {
                    "version_id": version_id,
                    "analysis_run_id": analysis_run_id,
                    "reasoner_status": STATUS_REJECTED_INCONSISTENT,
                    "asserted_snapshot_sha256": before_sha,
                    "inferred_snapshot_sha256": None,
                    "review_status": "DRAFT_PENDING_REVIEW",
                    "analyst_confirmed": False,
                    "error": repr(exc),
                    "counts": counts,
                }
                out_diag.write_text(json.dumps(diag_payload, ensure_ascii=False, indent=2), encoding="utf-8")
                return ReasoningResult(
                    version_id=version_id,
                    analysis_run_id=analysis_run_id,
                    status=STATUS_REJECTED_INCONSISTENT,
                    inferred_owl_path=None,
                    metadata_path=None,
                    diagnostics_path=out_diag,
                    log_path=out_log,
                    asserted_sha256=before_sha,
                    inferred_sha256=None,
                    counts=counts,
                    error=repr(exc),
                )
            except Exception as exc:
                out_log.write_text(log_buf.getvalue() + f"\nREASONER_ERROR: {exc}\n", encoding="utf-8")
                counts["FAILED"] = 1
                diag_payload = {
                    "version_id": version_id,
                    "analysis_run_id": analysis_run_id,
                    "reasoner_status": STATUS_FAILED,
                    "asserted_snapshot_sha256": before_sha,
                    "inferred_snapshot_sha256": None,
                    "review_status": "DRAFT_PENDING_REVIEW",
                    "analyst_confirmed": False,
                    "error": repr(exc),
                    "counts": counts,
                }
                out_diag.write_text(json.dumps(diag_payload, ensure_ascii=False, indent=2), encoding="utf-8")
                return ReasoningResult(
                    version_id=version_id,
                    analysis_run_id=analysis_run_id,
                    status=STATUS_FAILED,
                    inferred_owl_path=None,
                    metadata_path=None,
                    diagnostics_path=out_diag,
                    log_path=out_log,
                    asserted_sha256=before_sha,
                    inferred_sha256=None,
                    counts=counts,
                    error=repr(exc),
                )

            inferred_mem_g = world.as_rdflib_graph()
            inferred_types = _extract_cost_types(inferred_mem_g, components)

            # Save inferred OWL & reopen in a fresh World (NO re-reasoning) to confirm persistence
            onto.save(file=str(out_owl), format="rdfxml")
            inferred_sha = sha256_file(out_owl)
            disk_g = Graph().parse(out_owl)
            _assert_no_legacy_iris(disk_g, f"inferred:{version_id}")

            reopened = World()
            try:
                reopened.get_ontology(str(out_owl)).load()
                persisted_types = _extract_cost_types(reopened.as_rdflib_graph(), components)
            finally:
                reopened.close()

            if persisted_types != inferred_types:
                raise RuntimeError(
                    f"Inference persistence mismatch after save/reopen: {persisted_types} != {inferred_types}"
                )

            # Build per-component diagnostics with full provenance
            sidecar_by_proc = {
                link.get("procedure_uri"): link
                for link in sidecar.get("sidecar_links", [])
                if link.get("procedure_uri")
            }

            for comp_uri in sorted(components, key=str):
                comp_str = str(comp_uri)
                cls_list = persisted_types.get(comp_str, [])
                proc_uri = next(disk_g.subjects(CCES_NS.hasCostComponent, comp_uri), None)
                prov_uri = disk_g.value(proc_uri, CCES_NS.derivedFromProvision) if proc_uri else None
                sc_link = sidecar_by_proc.get(str(proc_uri), {}) if proc_uri else {}
                swrl_diag = _diagnose_swrl_conditions(disk_g, proc_uri, comp_uri) if proc_uri else {}

                if len(cls_list) == 1:
                    c_status = STATUS_CLASSIFIED
                    counts["CLASSIFIED"] += 1
                    cls_name = cls_list[0]
                    if cls_name in counts:
                        counts[cls_name] += 1
                elif len(cls_list) == 0:
                    c_status = STATUS_UNRESOLVED
                    counts["UNRESOLVED"] += 1
                else:
                    raise RuntimeError(f"Unexpected multi-class disjoint state on {comp_str}: {cls_list}")

                ev_lit = disk_g.value(comp_uri, CCES_NS.evidenceText)
                fee_lit = disk_g.value(comp_uri, CCES_NS.officialFeeVND)
                component_diagnostics.append({
                    "component_uri": comp_str,
                    "procedure_uri": str(proc_uri) if proc_uri else None,
                    "provision_uri": str(prov_uri) if prov_uri else None,
                    "provision_id": sc_link.get("provision_id"),
                    "obligation_id": sc_link.get("obligation_id"),
                    "inferred_cost_classes": cls_list,
                    "classification_status": c_status,
                    "rule_condition_diagnostics": swrl_diag,
                    "evidence_text": str(ev_lit) if ev_lit else None,
                    "cost_basis_documents": [str(o) for o in disk_g.objects(comp_uri, CCES_NS.costBasisDocument)],
                    "cost_basis_actions": [str(o) for o in disk_g.objects(comp_uri, CCES_NS.costBasisAction)],
                    "official_fee_vnd": str(fee_lit) if fee_lit else None,
                    "review_flags": sc_link.get("review_flags", []),
                    "reasoner_status": "PELLET_CONSISTENT",
                    "asserted_snapshot_sha256": before_sha,
                    "inferred_snapshot_sha256": inferred_sha,
                })
        finally:
            world.close()

        after_sha = sha256_file(owl_in)
        if after_sha != before_sha:
            raise RuntimeError(f"Asserted input file mutated unexpectedly: {owl_in}")

        out_log.write_text(log_buf.getvalue(), encoding="utf-8")

        diag_payload = {
            "version_id": version_id,
            "analysis_run_id": analysis_run_id,
            "reasoner": "Pellet (owlready2.sync_reasoner_pellet)",
            "reasoner_status": "CONSISTENT",
            "review_status": "DRAFT_PENDING_REVIEW",
            "analyst_confirmed": False,
            "asserted_snapshot_sha256": before_sha,
            "inferred_snapshot_sha256": inferred_sha,
            "counts": counts,
            "components": component_diagnostics,
            "preserved_non_component_cases": {
                "sidecar_unmapped_links": [
                    link for link in sidecar.get("sidecar_links", []) if not link.get("kg_mapped")
                ],
                "shared_dedup_procedures": [
                    link for link in sidecar.get("sidecar_links", [])
                    if any("SHARED_DOCUMENT_BASIS_DEDUP" in f for f in link.get("review_flags", []))
                ],
                "diagnostics": sidecar.get("diagnostics", []),
            },
        }
        out_diag.write_text(json.dumps(diag_payload, ensure_ascii=False, indent=2), encoding="utf-8")

        inferred_meta = {
            **meta,
            "snapshot_type": "DRAFT_INFERRED_KG",
            "inferred_graph_sha256": inferred_sha,
            "reasoner": "Pellet 2.3.1 (owlready2)",
            "reasoner_status": "CONSISTENT",
            "review_status": "DRAFT_PENDING_REVIEW",
            "analyst_confirmed": False,
            "classification_counts": counts,
            "diagnostics_file": out_diag.name,
            "reasoner_log_file": out_log.name,
            "reasoned_utc": datetime.now(timezone.utc).isoformat(),
        }
        out_meta.write_text(json.dumps(inferred_meta, ensure_ascii=False, indent=2), encoding="utf-8")

        return ReasoningResult(
            version_id=version_id,
            analysis_run_id=analysis_run_id,
            status="SUCCEEDED",
            inferred_owl_path=out_owl,
            metadata_path=out_meta,
            diagnostics_path=out_diag,
            log_path=out_log,
            asserted_sha256=before_sha,
            inferred_sha256=inferred_sha,
            counts=counts,
        )


def run_pilot_reasoning(
    *,
    draft_kg_dir: Path | str,
    output_dir: Path | str,
    versions: tuple[str, ...] = ("V1_ND135", "V2_ND58_PRE", "V3_ND58_POST243"),
) -> dict[str, ReasoningResult]:
    """Run Actual Pellet Reasoning on the 3 isolated Task 10 Draft KG snapshots."""
    draft_root = Path(draft_kg_dir)
    out_root = Path(output_dir)
    service = ReasoningService()
    results: dict[str, ReasoningResult] = {}

    for ver in versions:
        ver_dir = draft_root / ver
        results[ver] = service.reason_snapshot(
            asserted_owl_path=ver_dir / f"draft_kg_{ver}.owl",
            metadata_path=ver_dir / f"draft_kg_{ver}_metadata.json",
            sidecar_path=ver_dir / f"draft_kg_{ver}_sidecar.json",
            output_dir=out_root / ver,
        )

    summary = {
        "executed_utc": datetime.now(timezone.utc).isoformat(),
        "review_status": "DRAFT_PENDING_REVIEW",
        "analyst_confirmed": False,
        "by_version": {
            ver: {
                "analysis_run_id": res.analysis_run_id,
                "status": res.status,
                "asserted_sha256": res.asserted_sha256,
                "inferred_sha256": res.inferred_sha256,
                "counts": res.counts,
            }
            for ver, res in results.items()
        },
    }
    (out_root / "pilot_reasoning_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return results
