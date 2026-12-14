"""CCES Task 13 — Reporting, Dashboard Data Contract & Safe JSON/CSV Export Service.

Backend-callable service designed for direct Django integration in Task 14:
- generate_report(input_ref)
- trace_cost_estimate(input_ref, estimate_uri)
- query_provisions(input_ref, ...)
- query_cost_components(input_ref, ...)
- build_subgraph(input_ref, root_uri=None)
- export_report(report, output_dir, graph_payload=None)
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any, Optional

from rdflib import Graph, RDF

from src.cost_engine.engine import SUPPORTED_FORMULA_VERSIONS, sha256_file

from .graph_explorer import GraphExplorerBuilder
from .sparql_queries import CCES_NS, SPARQLQueryService

_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


class ReportIntegrityError(ValueError):
    """Raised when calculated KG, summary, run IDs, or snapshot hashes fail integrity verification."""


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize CSV formula injection (Excel/Calc) on untrusted text while preserving UTF-8."""
    if value is None:
        return ""
    s = str(value)
    if s and s[0] in _CSV_FORMULA_PREFIXES:
        return "'" + s
    return s


@dataclass(frozen=True)
class ReportInputRef:
    calculated_owl_path: Path | str
    calculation_summary_path: Path | str
    version_id: str
    calculation_run_id: str
    analysis_run_id: str
    parameter_config_id: str
    knowledge_revision_id: Optional[str] = None
    classification_diagnostics_path: Optional[Path | str] = None


def _canonical_sha256(obj: Any) -> str:
    return hashlib.sha256(
        json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest().lower()


class ReportingService:
    """Validates CalculationRun integrity and serves SPARQL, Traceability, Graph & Exports."""

    def _load_and_verify(
        self, input_ref: ReportInputRef
    ) -> tuple[Graph, dict[str, Any], Optional[dict[str, Any]], str]:
        owl_p = Path(input_ref.calculated_owl_path).resolve()
        sum_p = Path(input_ref.calculation_summary_path).resolve()
        if not owl_p.is_file() or not sum_p.is_file():
            raise FileNotFoundError(f"Missing calculated OWL or summary file: {owl_p}, {sum_p}")

        summary = json.loads(sum_p.read_text(encoding="utf-8"))
        actual_sha = sha256_file(owl_p)
        if actual_sha != summary.get("calculated_owl_sha256"):
            raise ReportIntegrityError(
                f"Calculated OWL SHA-256 mismatch: expected {summary.get('calculated_owl_sha256')}, got {actual_sha}"
            )
        if summary.get("version_id") != input_ref.version_id:
            raise ReportIntegrityError(
                f"Version mismatch: expected {input_ref.version_id!r}, got {summary.get('version_id')!r}"
            )
        if summary.get("calculation_run_id") != input_ref.calculation_run_id:
            raise ReportIntegrityError(
                f"CalculationRun mismatch: expected {input_ref.calculation_run_id!r}, got {summary.get('calculation_run_id')!r}"
            )
        if summary.get("analysis_run_id") != input_ref.analysis_run_id:
            raise ReportIntegrityError(
                f"AnalysisRun mismatch: expected {input_ref.analysis_run_id!r}, got {summary.get('analysis_run_id')!r}"
            )
        if summary.get("parameter_config_id") != input_ref.parameter_config_id:
            raise ReportIntegrityError(
                f"ParameterConfiguration mismatch: expected {input_ref.parameter_config_id!r}, "
                f"got {summary.get('parameter_config_id')!r}"
            )
        if input_ref.knowledge_revision_id is not None and summary.get("knowledge_revision_id") != input_ref.knowledge_revision_id:
            raise ReportIntegrityError(
                f"KnowledgeRevision mismatch: expected {input_ref.knowledge_revision_id!r}, "
                f"got {summary.get('knowledge_revision_id')!r}"
            )
        if summary.get("formula_version") not in SUPPORTED_FORMULA_VERSIONS:
            raise ReportIntegrityError(f"Unsupported formula_version: {summary.get('formula_version')!r}")

        # Re-verify canonical parameter_config_snapshot_sha256
        cfg_snap = summary.get("parameter_config_snapshot")
        expected_cfg_sha = summary.get("parameter_config_snapshot_sha256")
        if cfg_snap is None or not expected_cfg_sha:
            raise ReportIntegrityError("Missing parameter_config_snapshot or its SHA-256 in summary")
        actual_cfg_sha = _canonical_sha256(cfg_snap)
        if actual_cfg_sha != expected_cfg_sha:
            raise ReportIntegrityError(
                f"Parameter config snapshot SHA-256 mismatch: expected {expected_cfg_sha}, got {actual_cfg_sha}"
            )

        g = Graph().parse(owl_p)
        # Reject mixed legal versions or mixed CalculationRuns in the RDF graph
        ver_ids = {str(o) for o in g.objects(None, CCES_NS.versionId)}
        if ver_ids and ver_ids != {input_ref.version_id}:
            raise ReportIntegrityError(f"Graph mixes multiple/unexpected versions: {ver_ids}")
        run_ids = {str(o) for o in g.objects(None, CCES_NS.calculationRunId)}
        if run_ids and run_ids != {input_ref.calculation_run_id}:
            raise ReportIntegrityError(f"Graph mixes multiple/unexpected CalculationRuns: {run_ids}")

        class_diag = None
        if input_ref.classification_diagnostics_path is not None:
            cd_p = Path(input_ref.classification_diagnostics_path).resolve()
            if cd_p.is_file():
                class_diag = json.loads(cd_p.read_text(encoding="utf-8"))
                if class_diag.get("version_id") != input_ref.version_id:
                    raise ReportIntegrityError(
                        f"Classification diagnostics version_id mismatch: {class_diag.get('version_id')!r}"
                    )
                if class_diag.get("analysis_run_id") and class_diag["analysis_run_id"] != input_ref.analysis_run_id:
                    raise ReportIntegrityError(
                        f"Classification diagnostics analysis_run_id mismatch: {class_diag.get('analysis_run_id')!r}"
                    )
                if (
                    class_diag.get("inferred_snapshot_sha256")
                    and summary.get("inferred_input_sha256")
                    and class_diag["inferred_snapshot_sha256"] != summary["inferred_input_sha256"]
                ):
                    raise ReportIntegrityError("Classification diagnostics inferred_snapshot_sha256 mismatch")

        # Cross-check OWL estimates against calculation_summary (amount, currency, component, basis)
        owl_ests = {
            e["estimate_uri"]: e
            for e in SPARQLQueryService(g).query_cost_estimates(calculation_run_id=input_ref.calculation_run_id)
        }
        sum_ests = {e["estimate_uri"]: e for e in summary.get("estimates", [])}
        if set(owl_ests.keys()) != set(sum_ests.keys()):
            raise ReportIntegrityError(
                f"Estimate URI set mismatch between OWL ({len(owl_ests)}) and summary ({len(sum_ests)})"
            )
        for uri, oe in owl_ests.items():
            se = sum_ests[uri]
            if (
                str(oe.get("amount")) != str(se.get("amount"))
                or oe.get("currency") != se.get("currency")
                or oe.get("component_uri") != se.get("component_uri")
                or oe.get("calculation_basis") != se.get("calculation_basis")
            ):
                raise ReportIntegrityError(f"Estimate field mismatch between OWL and summary for {uri}")

        return g, summary, class_diag, actual_sha

    def query_provisions(
        self, input_ref: ReportInputRef, *, provision_code: Optional[str] = None
    ) -> list[dict[str, Any]]:
        g, _, _, _ = self._load_and_verify(input_ref)
        return SPARQLQueryService(g).query_provisions(
            provision_code=provision_code, version_id=input_ref.version_id
        )

    def query_cost_components(
        self,
        input_ref: ReportInputRef,
        *,
        cost_type: Optional[str] = None,
        procedure_uri: Optional[str] = None,
    ) -> list[dict[str, Any]]:
        g, _, _, _ = self._load_and_verify(input_ref)
        return SPARQLQueryService(g).query_cost_components(
            cost_type=cost_type, procedure_uri=procedure_uri
        )

    def trace_cost_estimate(self, input_ref: ReportInputRef, estimate_uri: str) -> dict[str, Any]:
        g, summary, class_diag, _ = self._load_and_verify(input_ref)
        sum_by_uri = {e["estimate_uri"]: e for e in summary.get("estimates", [])}
        diag_by_comp = {
            c["component_uri"]: c.get("rule_condition_diagnostics")
            for c in (class_diag.get("components", []) if class_diag else [])
        }
        sum_est = sum_by_uri.get(estimate_uri)
        comp_uri = sum_est.get("component_uri") if sum_est else None
        return SPARQLQueryService(g).trace_cost_estimate(
            estimate_uri,
            summary_estimate=sum_est,
            classification_diag=diag_by_comp.get(comp_uri) if comp_uri else None,
        )

    def build_subgraph(
        self, input_ref: ReportInputRef, *, root_uri: Optional[str] = None
    ) -> dict[str, Any]:
        g, summary, _, _ = self._load_and_verify(input_ref)
        is_preview = not bool(summary.get("is_official_confirmed_result"))
        return GraphExplorerBuilder(g).build_subgraph(
            root_uri=root_uri,
            version_id=input_ref.version_id,
            review_status=summary.get("review_status") or "DRAFT_PENDING_REVIEW",
            is_preview=is_preview,
        )

    def generate_report(self, input_ref: ReportInputRef) -> dict[str, Any]:
        g, summary, class_diag, owl_sha = self._load_and_verify(input_ref)
        sparql = SPARQLQueryService(g)
        docs = sparql.query_documents()
        provisions = sparql.query_provisions(version_id=input_ref.version_id)
        components = sparql.query_cost_components()
        estimates_rdf = sparql.query_cost_estimates(calculation_run_id=input_ref.calculation_run_id)

        sum_by_uri = {e["estimate_uri"]: e for e in summary.get("estimates", [])}
        diag_by_comp = {
            c["component_uri"]: c.get("rule_condition_diagnostics")
            for c in (class_diag.get("components", []) if class_diag else [])
        }

        traced_estimates = [
            sparql.trace_cost_estimate(
                e["estimate_uri"],
                summary_estimate=sum_by_uri.get(e["estimate_uri"]),
                classification_diag=diag_by_comp.get(e["component_uri"]),
            )
            for e in estimates_rdf
        ]

        # Classification & quantification distributions from actual queried data
        class_dist: dict[str, int] = {}
        for comp in components:
            cls_label = comp["inferred_cost_classes"][0] if comp["inferred_cost_classes"] else "UNRESOLVED"
            class_dist[cls_label] = class_dist.get(cls_label, 0) + 1

        quant_dist: dict[str, int] = {}
        missing_param_counts: dict[str, int] = {}
        allocation_warnings: list[dict[str, Any]] = []
        unresolved_components: list[dict[str, Any]] = []
        for cd in summary.get("component_diagnostics", []):
            st = cd.get("status", "UNKNOWN")
            quant_dist[st] = quant_dist.get(st, 0) + 1
            for mp in cd.get("missing_parameters", []):
                missing_param_counts[mp] = missing_param_counts.get(mp, 0) + 1
            for w in cd.get("warnings", []):
                if "ALLOCATION_" in w:
                    allocation_warnings.append({
                        "provision_id": cd.get("provision_id"),
                        "component_uri": cd.get("component_uri"),
                        "warning": w,
                    })
            if cd.get("inferred_cost_class") is None:
                unresolved_components.append(cd)

        is_preview = not bool(summary.get("is_official_confirmed_result"))
        preserved = summary.get("preserved_non_component_cases", {})

        dashboard_data = {
            "version_id": input_ref.version_id,
            "is_preview_unconfirmed": is_preview,
            "result_status": summary["result_status"],
            "component_level_estimates": summary["aggregation"]["component_level_estimates"],
            "cost_classification_counts": class_dist,
            "quantification_status_counts": quant_dist,
            "missing_parameter_counts": missing_param_counts,
            "unresolved_and_blocked_cases": {
                "unresolved_components": unresolved_components,
                "blocked_or_failed_provisions": preserved.get("diagnostics", []),
                "shared_dedup_procedures": preserved.get("shared_dedup_procedures", []),
            },
            "comparable_subtotals": summary["aggregation"]["comparable_subtotals"],
            "confirmed_population_aggregates": summary["aggregation"]["confirmed_population_aggregates"],
            "non_aggregatable_estimates": summary["aggregation"]["non_aggregatable_estimates"],
        }

        limitations = [
            "MVP scope quantifies AdministrativeCost, InvestmentCost, and FeeCost only.",
            "Do NOT aggregate across different legal versions (V1, V2, V3 are mutually replacing).",
        ]
        if is_preview:
            limitations.insert(0, "PREVIEW_UNCONFIRMED: Technical preview on unconfirmed Draft KG; NOT official legal cost.")

        return {
            "report_metadata": {
                "generated_utc": datetime.now(timezone.utc).isoformat(),
                "version_id": input_ref.version_id,
                "calculation_run_id": input_ref.calculation_run_id,
                "analysis_run_id": input_ref.analysis_run_id,
                "knowledge_revision_id": summary.get("knowledge_revision_id"),
                "parameter_config_id": input_ref.parameter_config_id,
                "parameter_config_snapshot_sha256": summary["parameter_config_snapshot_sha256"],
                "calculated_owl_sha256": owl_sha,
                "formula_version": summary["formula_version"],
                "mode": summary["mode"],
                "review_status": summary["review_status"],
                "analyst_confirmed": summary["analyst_confirmed"],
                "is_preview_unconfirmed": is_preview,
                "execution_status": summary["execution_status"],
                "result_status": summary["result_status"],
            },
            "legal_documents": docs,
            "provisions_in_graph_count": len(provisions),
            "cost_estimates": traced_estimates,
            "parameter_summaries": summary.get("parameter_snapshots", []),
            "aggregation": summary["aggregation"],
            "classification_distribution": class_dist,
            "missing_parameters": missing_param_counts,
            "unresolved_components": unresolved_components,
            "blocked_failed_not_executed_provisions": preserved.get("diagnostics", []),
            "shared_basis_allocation_warnings": allocation_warnings,
            "scope_completeness_warnings": (
                ["SCOPE_INCOMPLETE_OR_UNCONFIRMED"] if is_preview or summary["result_status"] != "Complete" else []
            ),
            "limitations": limitations,
            "dashboard_data": dashboard_data,
        }

    def export_report(
        self,
        report: dict[str, Any],
        output_dir: Path | str,
        *,
        graph_payload: Optional[dict[str, Any]] = None,
    ) -> dict[str, Path]:
        out_dir = Path(output_dir).resolve()
        ver = report["report_metadata"]["version_id"]
        run_id = report["report_metadata"]["calculation_run_id"]

        json_p = out_dir / f"report_{ver}_{run_id}.json"
        csv_p = out_dir / f"estimates_{ver}_{run_id}.csv"
        graph_p = out_dir / f"graph_{ver}_{run_id}.json"
        targets = [json_p, csv_p] + ([graph_p] if graph_payload is not None else [])
        for p in targets:
            if p.exists():
                raise FileExistsError(f"Refusing to overwrite existing report file: {p}")

        out_dir.mkdir(parents=True, exist_ok=True)
        export_report_json(report, json_p)
        export_estimates_csv(report, csv_p)
        paths = {"json_report": json_p, "csv_estimates": csv_p}
        if graph_payload is not None:
            export_report_json(graph_payload, graph_p)
            paths["graph_json"] = graph_p
        return paths


def export_report_json(payload: dict[str, Any], path: Path) -> Path:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def export_estimates_csv(report: dict[str, Any], path: Path) -> Path:
    meta = report["report_metadata"]
    fieldnames = [
        "version_id",
        "calculation_run_id",
        "mode",
        "is_preview_unconfirmed",
        "provision_code",
        "cost_component_uri",
        "cost_estimate_uri",
        "cost_type",
        "amount",
        "currency",
        "calculation_basis",
        "time_basis",
        "review_status",
        "result_status",
        "formula",
        "warnings",
        "missing_parameters",
    ]
    warn_by_comp = {
        w["component_uri"]: w["warning"]
        for w in report.get("shared_basis_allocation_warnings", [])
    }
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for est in report.get("cost_estimates", []):
            comp_uri = (est.get("cost_component") or {}).get("uri")
            est_warnings = list(est.get("warnings") or [])
            if comp_uri in warn_by_comp and warn_by_comp[comp_uri] not in est_warnings:
                est_warnings.append(warn_by_comp[comp_uri])
            row = {
                "version_id": meta["version_id"],
                "calculation_run_id": meta["calculation_run_id"],
                "mode": meta.get("mode", ""),
                "is_preview_unconfirmed": "PREVIEW_UNCONFIRMED" if meta.get("is_preview_unconfirmed") else "CONFIRMED",
                "provision_code": (est.get("legal_provision") or {}).get("provision_code"),
                "cost_component_uri": comp_uri,
                "cost_estimate_uri": est.get("estimate_uri"),
                "cost_type": est.get("cost_type"),
                "amount": est.get("amount"),
                "currency": est.get("currency"),
                "calculation_basis": est.get("calculation_basis"),
                "time_basis": est.get("time_basis"),
                "review_status": meta["review_status"],
                "result_status": meta["result_status"],
                "formula": est.get("formula"),
                "warnings": " | ".join(est_warnings),
                "missing_parameters": ", ".join(est.get("missing_parameters") or []),
            }
            writer.writerow({k: sanitize_csv_cell(v) for k, v in row.items()})
    return path
