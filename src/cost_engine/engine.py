"""CCES Task 12 — Traceable Compliance Cost Engine (SCM Eq. 7–10).

Inherits OWL property reading, SCM formulas, and CostEstimate traceability from
VieCCE `src/core/step5_store.py` & `src/core/step6_calculate.py`, while enforcing:
- Strict Decimal arithmetic (no float money rounding drift; xsd:decimal in OWL).
- Production Review Gate (rejects unconfirmed Draft KG in PRODUCTION mode).
- Separate TECHNICAL_PREVIEW mode clearly stamped PREVIEW_UNCONFIRMED.
- Immutable per-run CostParameter snapshots (never mutable GlobalParam_2026).
- Zero placeholder CostEstimates; UNRESOLVED/FAILED/NOT_EXECUTED/missing data
  are NEVER coerced to No Cost or 0.
- Shared CostComponent allocation checks (ALLOCATION_REQUIRED when unallocated).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
from typing import Any, Optional

from owlready2 import World, declare_datatype
from rdflib import Graph, Namespace, RDF

from .parameters import (
    ParameterConfiguration,
    ParameterValueSpec,
    validate_parameter_configuration,
)

CCES_NS = Namespace("https://example.org/cces/ontology#")
FORMULA_VERSION = "CCES_SCM_v1.0"
ROUNDING_POLICY = "Exact Decimal intermediate arithmetic; final VND rounded via ROUND_HALF_UP to integer VND (Decimal('1'))."

MODE_PRODUCTION = "PRODUCTION"
MODE_TECHNICAL_PREVIEW = "TECHNICAL_PREVIEW"

BASIS_PER_EVENT_PER_ENTITY = "PER_EVENT_PER_ENTITY"
BASIS_ONE_TIME_PER_ENTITY = "ONE_TIME_PER_ENTITY"
BASIS_ANNUAL_PER_ENTITY = "ANNUAL_PER_ENTITY"
BASIS_PER_EVENT_POPULATION = "PER_EVENT_POPULATION"
BASIS_ANNUAL_POPULATION = "ANNUAL_POPULATION"

VALID_BASES = frozenset({
    BASIS_PER_EVENT_PER_ENTITY,
    BASIS_ONE_TIME_PER_ENTITY,
    BASIS_ANNUAL_PER_ENTITY,
    BASIS_PER_EVENT_POPULATION,
    BASIS_ANNUAL_POPULATION,
})

RESULT_COMPLETE = "Complete"
RESULT_PARTIAL = "Partial"
RESULT_NO_COST = "No Cost"
RESULT_INSUFFICIENT_DATA = "Insufficient Data"


class ReviewGateError(PermissionError):
    """Raised when PRODUCTION calculation is attempted on an unconfirmed Draft KG."""


class _AnyURI(str):
    pass


for _cls, _iri in (
    (_AnyURI, "http://www.w3.org/2001/XMLSchema#anyURI"),
    (Decimal, "http://www.w3.org/2001/XMLSchema#decimal"),
):
    try:
        declare_datatype(_cls, _iri, _cls, str)
    except ValueError:
        pass


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().lower()


def _round_vnd(val: Decimal) -> Decimal:
    return val.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


@dataclass(frozen=True)
class CalculationRequest:
    inferred_owl_path: Path | str
    inferred_metadata_path: Path | str
    diagnostics_path: Path | str
    sidecar_path: Path | str
    parameter_config: ParameterConfiguration
    calculation_run_id: str
    output_dir: Path | str
    mode: str = MODE_PRODUCTION
    requested_basis: str = BASIS_ANNUAL_POPULATION
    knowledge_revision_id: Optional[str] = None
    formula_version: str = FORMULA_VERSION


@dataclass(frozen=True)
class CalculationResult:
    calculation_run_id: str
    version_id: str
    mode: str
    execution_status: str  # SUCCEEDED | BLOCKED_REVIEW_GATE | FAILED
    result_status: str  # Complete | Partial | No Cost | Insufficient Data
    requested_basis: str
    calculated_owl_path: Optional[Path]
    summary_path: Path
    inferred_input_sha256: str
    calculated_owl_sha256: Optional[str]
    estimates: list[dict[str, Any]]
    aggregation: dict[str, Any]
    diagnostics: list[dict[str, Any]]


class CostEngineService:
    """Backend-callable SCM Compliance Cost Engine (VieCCE Eq. 7–10 adapted for CCES)."""

    def calculate(self, req: CalculationRequest) -> CalculationResult:
        if req.mode not in (MODE_PRODUCTION, MODE_TECHNICAL_PREVIEW):
            raise ValueError(f"Unsupported calculation mode: {req.mode!r}")
        if req.requested_basis not in VALID_BASES:
            raise ValueError(f"Unsupported requested_basis: {req.requested_basis!r}")

        in_owl = Path(req.inferred_owl_path).resolve()
        in_meta_p = Path(req.inferred_metadata_path).resolve()
        in_diag_p = Path(req.diagnostics_path).resolve()
        in_sidecar_p = Path(req.sidecar_path).resolve()
        out_dir = Path(req.output_dir).resolve()

        in_meta = json.loads(in_meta_p.read_text(encoding="utf-8"))
        in_diag = json.loads(in_diag_p.read_text(encoding="utf-8"))
        in_sidecar = json.loads(in_sidecar_p.read_text(encoding="utf-8"))

        version_id = in_meta["version_id"]
        if req.parameter_config.version_id != version_id:
            raise ValueError(
                f"Version scope mismatch: KG is {version_id!r}, parameter_config is {req.parameter_config.version_id!r}"
            )

        before_sha = sha256_file(in_owl)
        if before_sha != in_meta.get("inferred_graph_sha256"):
            raise ValueError(
                f"Inferred KG SHA-256 mismatch: expected {in_meta.get('inferred_graph_sha256')}, got {before_sha}"
            )

        # Knowledge Review Gate (Section 9)
        is_confirmed = (
            in_meta.get("review_status") == "CONFIRMED"
            and in_meta.get("analyst_confirmed") is True
        )
        if req.mode == MODE_PRODUCTION:
            if not is_confirmed or not req.knowledge_revision_id:
                raise ReviewGateError(
                    f"PRODUCTION calculation rejected for {version_id}: "
                    f"review_status={in_meta.get('review_status')!r}, "
                    f"analyst_confirmed={in_meta.get('analyst_confirmed')!r}, "
                    f"knowledge_revision_id={req.knowledge_revision_id!r}. "
                    "Use confirmed KnowledgeRevision or switch to TECHNICAL_PREVIEW."
                )

        param_warnings = validate_parameter_configuration(req.parameter_config)

        out_owl = out_dir / f"calculated_kg_{version_id}_{req.calculation_run_id}.owl"
        out_summary = out_dir / f"calculation_summary_{version_id}_{req.calculation_run_id}.json"
        for p in (out_owl, out_summary):
            if p.exists():
                raise FileExistsError(f"Refusing to overwrite existing CalculationRun output: {p}")
        out_dir.mkdir(parents=True, exist_ok=True)

        # Read inferred graph & component classifications directly from OWL (never hard-coded)
        g_in = Graph().parse(in_owl)
        comp_set = set()
        for cls_name in ("CostComponent", "AdministrativeCost", "InvestmentCost", "FeeCost"):
            comp_set.update(g_in.subjects(RDF.type, CCES_NS[cls_name]))
        components = sorted(comp_set, key=str)
        sidecar_by_proc = {
            link["procedure_uri"]: link
            for link in in_sidecar.get("sidecar_links", [])
            if link.get("procedure_uri")
        }
        dedup_procs = in_diag.get("preserved_non_component_cases", {}).get("shared_dedup_procedures", [])
        dedup_prov_ids = {d.get("provision_id") for d in dedup_procs if d.get("provision_id")}

        world = World()
        estimates_out: list[dict[str, Any]] = []
        comp_diagnostics: list[dict[str, Any]] = []
        param_snapshots: list[dict[str, Any]] = []

        # Aggregation buckets strictly separated by (basis, time_basis)
        agg_buckets: dict[str, Decimal] = {}

        try:
            onto = world.get_ontology(str(in_owl)).load()

            with onto:
                for comp_uri in components:
                    comp_str = str(comp_uri)
                    comp_name = comp_str.split("#")[-1]
                    comp_ind = onto.search_one(iri=comp_str)
                    proc_uri = next(g_in.subjects(CCES_NS.hasCostComponent, comp_uri), None)
                    proc_ind = onto.search_one(iri=str(proc_uri)) if proc_uri else None
                    sc_link = sidecar_by_proc.get(str(proc_uri), {}) if proc_uri else {}
                    prov_id = sc_link.get("provision_id")

                    # Read inferred cost subclass directly from graph
                    cost_types = sorted(
                        str(o).split("#")[-1]
                        for _, _, o in g_in.triples((comp_uri, RDF.type, None))
                        if str(o).split("#")[-1] in ("AdministrativeCost", "InvestmentCost", "FeeCost")
                    )

                    if not cost_types:
                        comp_diagnostics.append({
                            "component_uri": comp_str,
                            "procedure_uri": str(proc_uri) if proc_uri else None,
                            "provision_id": prov_id,
                            "inferred_cost_class": None,
                            "status": RESULT_INSUFFICIENT_DATA,
                            "reason": "UNRESOLVED_COMPONENT: Pellet did not infer AdministrativeCost, InvestmentCost, or FeeCost.",
                            "estimate_created": False,
                        })
                        continue

                    cost_class = cost_types[0]
                    bound = req.parameter_config.values_for_target(comp_str)
                    warnings: list[str] = []

                    # Check shared-basis allocation requirement (e.g. V1_ND135_2_7_6_0 Mẫu số 04)
                    if prov_id in dedup_prov_ids and comp_str not in req.parameter_config.allocation_rules:
                        warnings.append(
                            "ALLOCATION_REQUIRED: shared document basis across multiple Procedures; "
                            "shared preparation vs per-agency submission allocation unconfirmed."
                        )

                    # Read grounded frequency from KG (only periodic frequencies have frequencyPerYear)
                    kg_freq: Optional[Decimal] = None
                    if proc_uri:
                        freq_uri = g_in.value(proc_uri, CCES_NS.hasFrequency)
                        if freq_uri:
                            f_lit = g_in.value(freq_uri, CCES_NS.frequencyPerYear)
                            if f_lit is not None:
                                kg_freq = Decimal(str(f_lit.toPython()))

                    f_spec = bound.get("frequency_per_year")
                    freq_val: Optional[Decimal] = (
                        Decimal(str(f_spec.value)) if f_spec is not None else kg_freq
                    )
                    n_spec = bound.get("affected_entities")
                    n_val: Optional[int] = int(n_spec.value) if n_spec is not None else None

                    used_specs: list[ParameterValueSpec] = []
                    unit_cost: Optional[Decimal] = None
                    formula_parts: list[str] = []
                    missing_params: list[str] = []

                    if cost_class == "AdministrativeCost":
                        w_s = bound.get("hourly_wage")
                        tp_s = bound.get("preparation_time_hours")
                        tt_s = bound.get("travel_time_hours")
                        sc_s = bound.get("service_cost")
                        for k, s in (
                            ("hourly_wage", w_s),
                            ("preparation_time_hours", tp_s),
                            ("travel_time_hours", tt_s),
                            ("service_cost", sc_s),
                        ):
                            if s is None:
                                missing_params.append(k)
                            else:
                                used_specs.append(s)
                        if not missing_params:
                            w = Decimal(str(w_s.value))
                            tp = Decimal(str(tp_s.value))
                            tt = Decimal(str(tt_s.value))
                            sc = Decimal(str(sc_s.value))
                            # Eq. (7): C_admin = (t_prep + t_travel) * w + C_service
                            unit_cost = (tp + tt) * w + sc
                            formula_parts.append(
                                f"C_admin = ({tp} + {tt}) * {w} + {sc} = {unit_cost} VND"
                            )

                    elif cost_class == "InvestmentCost":
                        inv_s = bound.get("investment_amount")
                        if inv_s is None:
                            missing_params.append("investment_amount")
                        else:
                            used_specs.append(inv_s)
                            unit_cost = Decimal(str(inv_s.value))
                            formula_parts.append(f"C_investment (one-time) = {unit_cost} VND")

                    elif cost_class == "FeeCost":
                        # Grounded officialFeeVND from KG takes precedence; never promote fee_amount to officialFeeVND
                        kg_fee_lit = g_in.value(comp_uri, CCES_NS.officialFeeVND)
                        fee_s = bound.get("fee_amount")
                        if kg_fee_lit is not None:
                            unit_cost = Decimal(str(kg_fee_lit.toPython()))
                            formula_parts.append(f"C_fee (from KG officialFeeVND) = {unit_cost} VND")
                        elif fee_s is not None:
                            used_specs.append(fee_s)
                            unit_cost = Decimal(str(fee_s.value))
                            formula_parts.append(f"C_fee (from configured fee_amount) = {unit_cost} VND")
                        else:
                            missing_params.append("officialFeeVND_or_fee_amount")

                    if unit_cost is None:
                        comp_diagnostics.append({
                            "component_uri": comp_str,
                            "procedure_uri": str(proc_uri) if proc_uri else None,
                            "provision_id": prov_id,
                            "inferred_cost_class": cost_class,
                            "status": RESULT_INSUFFICIENT_DATA,
                            "missing_parameters": missing_params,
                            "warnings": warnings,
                            "estimate_created": False,
                        })
                        continue

                    # Determine achievable calculation basis (never fabricate f or N; never multiply one-time Investment by f)
                    actual_basis: str
                    time_basis: str
                    pop_scope: str
                    final_amount: Decimal
                    is_annual_amount = False

                    if cost_class == "InvestmentCost":
                        # InvestmentCost is one-time: NEVER multiply by annual frequency f
                        if req.requested_basis in (BASIS_ANNUAL_POPULATION, BASIS_PER_EVENT_POPULATION) and n_val is not None:
                            used_specs.append(n_spec)
                            final_amount = unit_cost * Decimal(n_val)
                            actual_basis = BASIS_PER_EVENT_POPULATION
                            time_basis = "ONE_TIME_EVENT"
                            pop_scope = f"POPULATION(N={n_val})"
                            formula_parts.append(f"C_once_pop = {unit_cost} * {n_val} = {final_amount} VND")
                        else:
                            final_amount = unit_cost
                            actual_basis = BASIS_ONE_TIME_PER_ENTITY
                            time_basis = "ONE_TIME_PER_ENTITY"
                            pop_scope = "SINGLE_ENTITY"
                            if req.requested_basis in (BASIS_ANNUAL_POPULATION, BASIS_PER_EVENT_POPULATION):
                                missing_params.append("affected_entities")
                                warnings.append("DOWNGRADED_BASIS: missing affected_entities -> ONE_TIME_PER_ENTITY")
                    else:
                        # AdministrativeCost / FeeCost: Eq. (8) C_unit = C * f; Eq. (9) C_annual = N * C_unit
                        if req.requested_basis == BASIS_ANNUAL_POPULATION and freq_val is not None and n_val is not None:
                            if f_spec is not None:
                                used_specs.append(f_spec)
                            used_specs.append(n_spec)
                            final_amount = unit_cost * freq_val * Decimal(n_val)
                            actual_basis = BASIS_ANNUAL_POPULATION
                            time_basis = "ANNUAL"
                            pop_scope = f"POPULATION(N={n_val})"
                            is_annual_amount = True
                            formula_parts.append(f"C_annual = {unit_cost} * {freq_val} * {n_val} = {final_amount} VND/year")
                        elif req.requested_basis in (BASIS_ANNUAL_POPULATION, BASIS_ANNUAL_PER_ENTITY) and freq_val is not None:
                            if f_spec is not None:
                                used_specs.append(f_spec)
                            final_amount = unit_cost * freq_val
                            actual_basis = BASIS_ANNUAL_PER_ENTITY
                            time_basis = "ANNUAL"
                            pop_scope = "SINGLE_ENTITY"
                            is_annual_amount = True
                            formula_parts.append(f"C_unit_annual = {unit_cost} * {freq_val} = {final_amount} VND/year")
                            if req.requested_basis == BASIS_ANNUAL_POPULATION:
                                missing_params.append("affected_entities")
                                warnings.append("DOWNGRADED_BASIS: missing affected_entities -> ANNUAL_PER_ENTITY")
                        elif req.requested_basis == BASIS_PER_EVENT_POPULATION and n_val is not None:
                            used_specs.append(n_spec)
                            final_amount = unit_cost * Decimal(n_val)
                            actual_basis = BASIS_PER_EVENT_POPULATION
                            time_basis = "PER_EVENT"
                            pop_scope = f"POPULATION(N={n_val})"
                            formula_parts.append(f"C_event_pop = {unit_cost} * {n_val} = {final_amount} VND/event")
                        else:
                            final_amount = unit_cost
                            actual_basis = BASIS_PER_EVENT_PER_ENTITY
                            time_basis = "PER_EVENT"
                            pop_scope = "SINGLE_ENTITY"
                            if req.requested_basis in (BASIS_ANNUAL_POPULATION, BASIS_ANNUAL_PER_ENTITY):
                                if freq_val is None:
                                    missing_params.append("frequency_per_year")
                                if req.requested_basis == BASIS_ANNUAL_POPULATION and n_val is None:
                                    missing_params.append("affected_entities")
                                warnings.append(
                                    f"DOWNGRADED_BASIS: missing {','.join(missing_params)} -> PER_EVENT_PER_ENTITY"
                                )

                    rounded_amount = _round_vnd(final_amount)
                    comp_status = (
                        RESULT_COMPLETE
                        if (actual_basis == req.requested_basis and not warnings)
                        else RESULT_PARTIAL
                    )
                    if req.mode == MODE_TECHNICAL_PREVIEW:
                        calc_status_label = f"PREVIEW_UNCONFIRMED:{comp_status}"
                    else:
                        calc_status_label = comp_status

                    # Create immutable per-run CostParameter snapshot individual in OWL
                    run_tag = f"{req.calculation_run_id}_{_short_hash(comp_str)}"
                    param_ind = onto.CostParameter(f"ParamSnap_{version_id}_{run_tag}")
                    param_ind.parameterType = [
                        ",".join(sorted({s.parameter_type for s in used_specs})) or "KG_Native"
                    ]
                    param_ind.parameterSource = [
                        "; ".join(sorted({s.parameter_source for s in used_specs})) or "Inferred_KG"
                    ]
                    for s in used_specs:
                        if s.parameter_key == "hourly_wage":
                            param_ind.hourlyWage = [Decimal(str(s.value))]
                        elif s.parameter_key == "preparation_time_hours":
                            param_ind.preparationTimeHours = [Decimal(str(s.value))]
                        elif s.parameter_key == "travel_time_hours":
                            param_ind.travelTimeHours = [Decimal(str(s.value))]
                        elif s.parameter_key == "service_cost":
                            param_ind.serviceCost = [Decimal(str(s.value))]
                        elif s.parameter_key == "fee_amount":
                            param_ind.feeAmount = [Decimal(str(s.value))]
                        elif s.parameter_key == "investment_amount":
                            param_ind.investmentAmount = [Decimal(str(s.value))]
                        elif s.parameter_key == "frequency_per_year":
                            param_ind.frequencyUsed = [Decimal(str(s.value))]
                        elif s.parameter_key == "affected_entities":
                            param_ind.affectedEntities = [int(s.value)]

                    # Create CostEstimate individual (only when genuinely quantified)
                    est_ind = onto.CostEstimate(f"Est_{version_id}_{run_tag}")
                    if proc_ind is not None:
                        proc_ind.hasCostEstimate.append(est_ind)
                    if comp_ind is not None:
                        est_ind.estimatesComponent.append(comp_ind)
                    est_ind.usesCostParameter.append(param_ind)
                    est_ind.costAmount = [rounded_amount]
                    if is_annual_amount:
                        est_ind.annualCostAmount = [rounded_amount]
                    else:
                        est_ind.onceCostAmount = [rounded_amount]
                    est_ind.currency = [req.parameter_config.currency]
                    est_ind.calculationFormula = [" | ".join(formula_parts)]
                    est_ind.calculationRunId = [req.calculation_run_id]
                    est_ind.knowledgeRevisionId = [
                        req.knowledge_revision_id or f"DRAFT_UNCONFIRMED_{version_id}"
                    ]
                    est_ind.calculationStatus = [calc_status_label]
                    est_ind.calculationBasis = [actual_basis]
                    est_ind.formulaVersion = [req.formula_version]

                    bucket_key = f"{actual_basis}|{time_basis}"
                    agg_buckets[bucket_key] = agg_buckets.get(bucket_key, Decimal("0")) + rounded_amount

                    est_record = {
                        "estimate_uri": est_ind.iri,
                        "parameter_snapshot_uri": param_ind.iri,
                        "component_uri": comp_str,
                        "procedure_uri": str(proc_uri) if proc_uri else None,
                        "provision_id": prov_id,
                        "inferred_cost_class": cost_class,
                        "calculation_basis": actual_basis,
                        "time_basis": time_basis,
                        "population_scope": pop_scope,
                        "amount": str(rounded_amount),
                        "currency": req.parameter_config.currency,
                        "formula": " | ".join(formula_parts),
                        "formula_version": req.formula_version,
                        "calculation_status": calc_status_label,
                        "warnings": warnings,
                        "missing_parameters": missing_params,
                        "parameters_used": [
                            {
                                "key": s.parameter_key,
                                "value": str(s.value),
                                "unit": s.unit,
                                "source_type": s.source_type,
                                "source": s.parameter_source,
                            }
                            for s in used_specs
                        ],
                    }
                    estimates_out.append(est_record)
                    param_snapshots.append({
                        "parameter_snapshot_uri": param_ind.iri,
                        "target_component_uri": comp_str,
                        "parameters": est_record["parameters_used"],
                    })
                    comp_diagnostics.append({
                        "component_uri": comp_str,
                        "procedure_uri": str(proc_uri) if proc_uri else None,
                        "provision_id": prov_id,
                        "inferred_cost_class": cost_class,
                        "status": comp_status,
                        "warnings": warnings,
                        "missing_parameters": missing_params,
                        "estimate_created": True,
                        "estimate_uri": est_ind.iri,
                    })

            # Save calculated OWL & reopen to verify serialization integrity
            onto.save(file=str(out_owl), format="rdfxml")
            calc_sha = sha256_file(out_owl)
            reopened = World()
            try:
                reopened.get_ontology(str(out_owl)).load()
            finally:
                reopened.close()
        finally:
            world.close()

        if sha256_file(in_owl) != before_sha:
            raise RuntimeError(f"Inferred input KG modified unexpectedly: {in_owl}")

        # Determine overall result_status (never confuse Insufficient Data / UNRESOLVED / FAILED with No Cost)
        preserved_diag = in_diag.get("preserved_non_component_cases", {}).get("diagnostics", [])
        has_blocked_or_failed = any(
            d.get("status") in ("FAILED_EXTRACTION", "NOT_EXECUTED", "BLOCKED_MISSING_CONTEXT_CROSS_REFERENCE")
            for d in preserved_diag
        )
        has_unquantified = any(not d.get("estimate_created") for d in comp_diagnostics) or bool(dedup_procs)
        all_complete = (
            bool(estimates_out)
            and not has_unquantified
            and not has_blocked_or_failed
            and all(d.get("status") == RESULT_COMPLETE for d in comp_diagnostics)
        )

        if not components and not has_blocked_or_failed and is_confirmed:
            overall_result = RESULT_NO_COST
        elif not estimates_out:
            overall_result = RESULT_INSUFFICIENT_DATA
        elif all_complete:
            overall_result = RESULT_COMPLETE
        else:
            overall_result = RESULT_PARTIAL

        aggregation = {
            "version_id": version_id,
            "currency": req.parameter_config.currency,
            "scope_note": (
                "MVP scope: AdministrativeCost, InvestmentCost, FeeCost only; "
                "LegalRiskCost and InformalCost excluded. Buckets separated by basis/time_basis (never mixed)."
            ),
            "totals_by_basis": {k: str(v) for k, v in sorted(agg_buckets.items())},
            "rounding_policy": ROUNDING_POLICY,
        }

        summary_payload = {
            "calculation_run_id": req.calculation_run_id,
            "version_id": version_id,
            "analysis_run_id": in_meta.get("analysis_run_id"),
            "knowledge_revision_id": req.knowledge_revision_id,
            "mode": req.mode,
            "is_official_confirmed_result": (req.mode == MODE_PRODUCTION and is_confirmed),
            "review_status": in_meta.get("review_status"),
            "analyst_confirmed": in_meta.get("analyst_confirmed"),
            "execution_status": "SUCCEEDED",
            "result_status": overall_result,
            "requested_basis": req.requested_basis,
            "formula_version": req.formula_version,
            "parameter_config_id": req.parameter_config.config_id,
            "parameter_warnings": param_warnings,
            "inferred_input_sha256": before_sha,
            "calculated_owl_sha256": calc_sha,
            "calculated_owl_file": out_owl.name,
            "estimates_count": len(estimates_out),
            "estimates": estimates_out,
            "parameter_snapshots": param_snapshots,
            "aggregation": aggregation,
            "component_diagnostics": comp_diagnostics,
            "preserved_non_component_cases": in_diag.get("preserved_non_component_cases", {}),
            "calculated_utc": datetime.now(timezone.utc).isoformat(),
        }
        out_summary.write_text(json.dumps(summary_payload, ensure_ascii=False, indent=2), encoding="utf-8")

        return CalculationResult(
            calculation_run_id=req.calculation_run_id,
            version_id=version_id,
            mode=req.mode,
            execution_status="SUCCEEDED",
            result_status=overall_result,
            requested_basis=req.requested_basis,
            calculated_owl_path=out_owl,
            summary_path=out_summary,
            inferred_input_sha256=before_sha,
            calculated_owl_sha256=calc_sha,
            estimates=estimates_out,
            aggregation=aggregation,
            diagnostics=comp_diagnostics,
        )
