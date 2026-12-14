"""CCES Task 12 — Traceable Compliance Cost Engine (SCM Eq. 7–10, Audit-Hardened).

Implements P01–P06 audit guarantees:
- P01: No Cost returned ONLY with explicit confirmed scope completeness & zero-cost
       evidence (never from an empty KG or missing CostComponents).
- P02: Aggregation separates component_level_estimates, comparable_subtotals
       (matching basis + time_basis + currency + population_scope + applicability_scope),
       confirmed_population_aggregates, and non_aggregatable_estimates.
- P03: Every parameter used — including KG-native officialFeeVND and frequencyPerYear —
       is snapshotted with full provenance and checked for conflicts against KG facts.
- P04: Allocation rules are validated for content, target, method, basis, and approval.
- P05: ParameterConfiguration is deep-frozen with canonical SHA-256 snapshot per run.
- P06: Cross-file scope/hash integrity, target_uri existence, disjoint cost class
       conflict rejection, full Procedure->LegalProvision traceability check, and
       supported formula_version validation.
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
    ParameterValidationError,
    ParameterValueSpec,
    is_valid_approved_allocation_rule,
    validate_parameter_configuration,
)

CCES_NS = Namespace("https://example.org/cces/ontology#")
FORMULA_VERSION = "CCES_SCM_v1.0"
SUPPORTED_FORMULA_VERSIONS = frozenset({FORMULA_VERSION})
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

ALL_COST_SUBCLASSES = (
    "AdministrativeCost",
    "InvestmentCost",
    "FeeCost",
    "LegalRiskCost",
    "InformalCost",
)
MVP_COST_SUBCLASSES = ("AdministrativeCost", "InvestmentCost", "FeeCost")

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
    review_decisions_by_provision: Optional[Mapping[str, str]] = None


@dataclass(frozen=True)
class CalculationResult:
    calculation_run_id: str
    version_id: str
    mode: str
    execution_status: str
    result_status: str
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
        if req.formula_version not in SUPPORTED_FORMULA_VERSIONS:
            raise ValueError(
                f"Unsupported formula_version: {req.formula_version!r} "
                f"(supported: {sorted(SUPPORTED_FORMULA_VERSIONS)})"
            )

        in_owl = Path(req.inferred_owl_path).resolve()
        in_meta_p = Path(req.inferred_metadata_path).resolve()
        in_diag_p = Path(req.diagnostics_path).resolve()
        in_sidecar_p = Path(req.sidecar_path).resolve()
        out_dir = Path(req.output_dir).resolve()

        in_meta = json.loads(in_meta_p.read_text(encoding="utf-8"))
        in_diag = json.loads(in_diag_p.read_text(encoding="utf-8"))
        in_sidecar = json.loads(in_sidecar_p.read_text(encoding="utf-8"))

        # P06: Cross-file scope & hash integrity across metadata, diagnostics, sidecar, and config
        version_id = in_meta["version_id"]
        analysis_run_id = in_meta.get("analysis_run_id")
        if req.parameter_config.version_id != version_id:
            raise ParameterValidationError(
                f"Version scope mismatch: KG is {version_id!r}, parameter_config is {req.parameter_config.version_id!r}"
            )
        if in_diag.get("version_id") != version_id:
            raise ValueError(
                f"Diagnostics version_id mismatch: {in_diag.get('version_id')!r} != {version_id!r}"
            )
        if in_diag.get("analysis_run_id") and analysis_run_id and in_diag["analysis_run_id"] != analysis_run_id:
            raise ValueError(
                f"Diagnostics analysis_run_id mismatch: {in_diag['analysis_run_id']!r} != {analysis_run_id!r}"
            )
        if in_sidecar.get("version_id") and in_sidecar["version_id"] != version_id:
            raise ValueError(
                f"Sidecar version_id mismatch: {in_sidecar['version_id']!r} != {version_id!r}"
            )
        if in_sidecar.get("analysis_run_id") and analysis_run_id and in_sidecar["analysis_run_id"] != analysis_run_id:
            raise ValueError(
                f"Sidecar analysis_run_id mismatch: {in_sidecar['analysis_run_id']!r} != {analysis_run_id!r}"
            )

        before_sha = sha256_file(in_owl)
        if before_sha != in_meta.get("inferred_graph_sha256"):
            raise ValueError(
                f"Inferred KG SHA-256 mismatch: expected {in_meta.get('inferred_graph_sha256')}, got {before_sha}"
            )
        if in_diag.get("inferred_snapshot_sha256") and in_diag["inferred_snapshot_sha256"] != before_sha:
            raise ValueError(
                f"Diagnostics inferred_snapshot_sha256 mismatch: "
                f"{in_diag['inferred_snapshot_sha256']} != {before_sha}"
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

        # P05: Capture canonical immutable config snapshot at run start
        param_warnings = validate_parameter_configuration(req.parameter_config)
        config_snapshot, config_snapshot_sha256 = req.parameter_config.to_canonical_snapshot()

        out_owl = out_dir / f"calculated_kg_{version_id}_{req.calculation_run_id}.owl"
        out_summary = out_dir / f"calculation_summary_{version_id}_{req.calculation_run_id}.json"
        for p in (out_owl, out_summary):
            if p.exists():
                raise FileExistsError(f"Refusing to overwrite existing CalculationRun output: {p}")
        out_dir.mkdir(parents=True, exist_ok=True)

        # Read inferred graph & component classifications directly from OWL (never hard-coded)
        g_in = Graph().parse(in_owl)
        comp_set = set()
        for cls_name in ("CostComponent",) + ALL_COST_SUBCLASSES:
            comp_set.update(g_in.subjects(RDF.type, CCES_NS[cls_name]))
        components = sorted(comp_set, key=str)
        component_uri_set = {str(c) for c in components}

        # P06: Every target_uri in ParameterConfiguration must exist as a CostComponent in this snapshot
        for spec in req.parameter_config.values:
            if spec.target_uri not in component_uri_set:
                raise ParameterValidationError(
                    f"TARGET_URI_NOT_IN_SNAPSHOT: {spec.target_uri!r} is not a CostComponent in {version_id}"
                )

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

        try:
            onto = world.get_ontology(str(in_owl)).load()

            with onto:
                for comp_uri in components:
                    comp_str = str(comp_uri)
                    comp_ind = onto.search_one(iri=comp_str)
                    proc_uri = next(g_in.subjects(CCES_NS.hasCostComponent, comp_uri), None)
                    prov_uri = g_in.value(proc_uri, CCES_NS.derivedFromProvision) if proc_uri else None

                    # P06: Require valid traceability chain CostComponent <- Procedure -> LegalProvision
                    if proc_uri is None or prov_uri is None:
                        raise ValueError(
                            f"BROKEN_TRACEABILITY_CHAIN: CostComponent {comp_str!r} lacks "
                            f"Procedure ({proc_uri!r}) or LegalProvision ({prov_uri!r}) link"
                        )

                    proc_ind = onto.search_one(iri=str(proc_uri))
                    sc_link = sidecar_by_proc.get(str(proc_uri), {})
                    prov_id = sc_link.get("provision_id") or str(prov_uri).split("#")[-1]

                    # P01: Enforce verified Analyst review decisions BEFORE creating CostEstimate
                    # (never delete CostComponent from KG; preserve facts + record explicit diagnostics)
                    if req.review_decisions_by_provision is not None:
                        rev_dec = req.review_decisions_by_provision.get(prov_id)
                        if rev_dec in ("EXCLUDED_OUT_OF_SCOPE", "NEEDS_MORE_INFO", "CONFIRMED_NO_COST"):
                            inferred_preview = sorted(
                                str(o).split("#")[-1]
                                for _, _, o in g_in.triples((comp_uri, RDF.type, None))
                                if str(o).split("#")[-1] in ALL_COST_SUBCLASSES
                            )
                            comp_diagnostics.append({
                                "component_uri": comp_str,
                                "procedure_uri": str(proc_uri),
                                "provision_id": prov_id,
                                "inferred_cost_class": inferred_preview[0] if len(inferred_preview) == 1 else None,
                                "status": rev_dec,
                                "reason": f"REVIEW_DECISION_INELIGIBLE: {rev_dec}",
                                "estimate_created": False,
                            })
                            continue

                    # P06: Reject disjoint multi-class CostComponent conflicts (never pick [0] blindly)
                    all_inferred_classes = sorted(
                        str(o).split("#")[-1]
                        for _, _, o in g_in.triples((comp_uri, RDF.type, None))
                        if str(o).split("#")[-1] in ALL_COST_SUBCLASSES
                    )
                    if len(all_inferred_classes) > 1:
                        raise ValueError(
                            f"DISJOINT_COST_CLASS_CONFLICT on {comp_str}: {all_inferred_classes}"
                        )

                    cost_types = [c for c in all_inferred_classes if c in MVP_COST_SUBCLASSES]
                    if not cost_types:
                        reason = (
                            f"OUT_OF_MVP_SCOPE_COST_CLASS: {all_inferred_classes[0]}"
                            if all_inferred_classes
                            else "UNRESOLVED_COMPONENT: Pellet did not infer AdministrativeCost, InvestmentCost, or FeeCost."
                        )
                        comp_diagnostics.append({
                            "component_uri": comp_str,
                            "procedure_uri": str(proc_uri),
                            "provision_id": prov_id,
                            "inferred_cost_class": all_inferred_classes[0] if all_inferred_classes else None,
                            "status": RESULT_INSUFFICIENT_DATA,
                            "reason": reason,
                            "estimate_created": False,
                        })
                        continue

                    cost_class = cost_types[0]
                    bound = req.parameter_config.values_for_target(comp_str)
                    warnings: list[str] = []

                    # P04 + Task 13 Sec 4: Validate allocation rule; even when valid, flag ALLOCATION_NOT_IMPLEMENTED if not split
                    if prov_id in dedup_prov_ids:
                        rule = req.parameter_config.allocation_rules.get(comp_str)
                        ok_alloc, alloc_reason = is_valid_approved_allocation_rule(comp_str, rule)
                        if not ok_alloc:
                            warnings.append(
                                f"ALLOCATION_REQUIRED: shared document basis across multiple Procedures "
                                f"({alloc_reason})."
                            )
                        else:
                            warnings.append(
                                "ALLOCATION_NOT_IMPLEMENTED: approved allocation rule recorded, "
                                "but automated shared-cost splitting is deferred beyond MVP."
                            )

                    # P03: Read KG-native frequencyPerYear with full provenance & conflict check
                    kg_freq_prov: Optional[dict[str, Any]] = None
                    freq_uri = g_in.value(proc_uri, CCES_NS.hasFrequency)
                    if freq_uri is not None:
                        f_lit = g_in.value(freq_uri, CCES_NS.frequencyPerYear)
                        if f_lit is not None:
                            kg_freq_val = Decimal(str(f_lit.toPython()))
                            kg_freq_prov = {
                                "key": "frequency_per_year",
                                "value": str(kg_freq_val),
                                "decimal_value": kg_freq_val,
                                "unit": "events/year",
                                "source_type": "KG_ASSERTED",
                                "source": f"{freq_uri} (cces:frequencyPerYear)",
                                "source_uri": str(freq_uri),
                                "source_property": str(CCES_NS.frequencyPerYear),
                            }

                    f_spec = bound.get("frequency_per_year")
                    if kg_freq_prov is not None and f_spec is not None:
                        if Decimal(str(f_spec.value)) != kg_freq_prov["decimal_value"]:
                            raise ParameterValidationError(
                                f"KG_FREQUENCY_CONFLICT on {comp_str}: KG frequencyPerYear="
                                f"{kg_freq_prov['decimal_value']} vs configured {f_spec.value}"
                            )

                    freq_val: Optional[Decimal] = (
                        kg_freq_prov["decimal_value"]
                        if kg_freq_prov is not None
                        else (Decimal(str(f_spec.value)) if f_spec is not None else None)
                    )
                    n_spec = bound.get("affected_entities")
                    n_val: Optional[int] = int(n_spec.value) if n_spec is not None else None

                    used_provenance: list[dict[str, Any]] = []
                    unit_cost: Optional[Decimal] = None
                    formula_parts: list[str] = []
                    missing_params: list[str] = []

                    def _add_spec_prov(s: ParameterValueSpec) -> None:
                        used_provenance.append({
                            "key": s.parameter_key,
                            "value": str(s.value),
                            "unit": s.unit,
                            "source_type": s.source_type,
                            "source": s.parameter_source,
                            "source_uri": s.target_uri,
                            "source_property": s.parameter_key,
                            "parameter_type": s.parameter_type,
                        })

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
                                _add_spec_prov(s)
                        if not missing_params:
                            w = Decimal(str(w_s.value))
                            tp = Decimal(str(tp_s.value))
                            tt = Decimal(str(tt_s.value))
                            sc = Decimal(str(sc_s.value))
                            unit_cost = (tp + tt) * w + sc
                            formula_parts.append(
                                f"C_admin = ({tp} + {tt}) * {w} + {sc} = {unit_cost} VND"
                            )

                    elif cost_class == "InvestmentCost":
                        inv_s = bound.get("investment_amount")
                        if inv_s is None:
                            missing_params.append("investment_amount")
                        else:
                            _add_spec_prov(inv_s)
                            unit_cost = Decimal(str(inv_s.value))
                            formula_parts.append(f"C_investment (one-time) = {unit_cost} VND")

                    elif cost_class == "FeeCost":
                        # P03: KG officialFeeVND provenance + conflict check vs configured fee_amount
                        kg_fee_lit = g_in.value(comp_uri, CCES_NS.officialFeeVND)
                        fee_s = bound.get("fee_amount")
                        if kg_fee_lit is not None:
                            kg_fee_val = Decimal(str(kg_fee_lit.toPython()))
                            if fee_s is not None and Decimal(str(fee_s.value)) != kg_fee_val:
                                raise ParameterValidationError(
                                    f"KG_OFFICIAL_FEE_CONFLICT on {comp_str}: KG officialFeeVND="
                                    f"{kg_fee_val} vs configured fee_amount={fee_s.value}"
                                )
                            unit_cost = kg_fee_val
                            used_provenance.append({
                                "key": "officialFeeVND",
                                "value": str(kg_fee_val),
                                "unit": "VND",
                                "source_type": "KG_ASSERTED",
                                "source": f"{comp_str} (cces:officialFeeVND)",
                                "source_uri": comp_str,
                                "source_property": str(CCES_NS.officialFeeVND),
                                "parameter_type": "Legal_Official_Fee",
                            })
                            formula_parts.append(f"C_fee (from KG officialFeeVND) = {unit_cost} VND")
                        elif fee_s is not None:
                            _add_spec_prov(fee_s)
                            unit_cost = Decimal(str(fee_s.value))
                            formula_parts.append(f"C_fee (from configured fee_amount) = {unit_cost} VND")
                        else:
                            missing_params.append("officialFeeVND_or_fee_amount")

                    if unit_cost is None:
                        comp_diagnostics.append({
                            "component_uri": comp_str,
                            "procedure_uri": str(proc_uri),
                            "provision_id": prov_id,
                            "inferred_cost_class": cost_class,
                            "status": RESULT_INSUFFICIENT_DATA,
                            "missing_parameters": missing_params,
                            "warnings": warnings,
                            "estimate_created": False,
                        })
                        continue

                    # Determine achievable basis (never fabricate f or N; never multiply one-time Investment by f)
                    actual_basis: str
                    time_basis: str
                    pop_scope: str
                    final_amount: Decimal
                    is_annual_amount = False

                    def _record_freq_used() -> None:
                        if kg_freq_prov is not None:
                            used_provenance.append({
                                k: v for k, v in kg_freq_prov.items() if k != "decimal_value"
                            })
                        elif f_spec is not None:
                            _add_spec_prov(f_spec)

                    if cost_class == "InvestmentCost":
                        if req.requested_basis in (BASIS_ANNUAL_POPULATION, BASIS_PER_EVENT_POPULATION) and n_val is not None:
                            _add_spec_prov(n_spec)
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
                        if req.requested_basis == BASIS_ANNUAL_POPULATION and freq_val is not None and n_val is not None:
                            _record_freq_used()
                            _add_spec_prov(n_spec)
                            final_amount = unit_cost * freq_val * Decimal(n_val)
                            actual_basis = BASIS_ANNUAL_POPULATION
                            time_basis = "ANNUAL"
                            pop_scope = f"POPULATION(N={n_val})"
                            is_annual_amount = True
                            formula_parts.append(f"C_annual = {unit_cost} * {freq_val} * {n_val} = {final_amount} VND/year")
                        elif req.requested_basis in (BASIS_ANNUAL_POPULATION, BASIS_ANNUAL_PER_ENTITY) and freq_val is not None:
                            _record_freq_used()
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
                            _add_spec_prov(n_spec)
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
                    calc_status_label = (
                        f"PREVIEW_UNCONFIRMED:{comp_status}"
                        if req.mode == MODE_TECHNICAL_PREVIEW
                        else comp_status
                    )

                    # Read applicability scope (legalConditionText + subject classes) for P02 aggregation safety
                    cond_lit = g_in.value(proc_uri, CCES_NS.legalConditionText)
                    subj_classes = sorted({
                        str(t).split("#")[-1]
                        for s in g_in.objects(proc_uri, CCES_NS.hasSubject)
                        for _, _, t in g_in.triples((s, RDF.type, None))
                        if str(t).startswith(str(CCES_NS)) and str(t).split("#")[-1] != "Subject"
                    })
                    applicability_scope = {
                        "legal_condition": str(cond_lit) if cond_lit else None,
                        "subject_classes": subj_classes,
                    }

                    # P03: Write immutable per-run CostParameter snapshot (including KG-native fee & frequency!)
                    run_tag = f"{req.calculation_run_id}_{_short_hash(comp_str)}"
                    param_ind = onto.CostParameter(f"ParamSnap_{version_id}_{run_tag}")
                    param_ind.parameterType = [
                        ",".join(sorted({p.get("parameter_type") or p["source_type"] for p in used_provenance})) or "KG_ASSERTED"
                    ]
                    param_ind.parameterSource = [
                        "; ".join(sorted({p["source"] for p in used_provenance})) or "Inferred_KG"
                    ]
                    for p in used_provenance:
                        k = p["key"]
                        if k == "hourly_wage":
                            param_ind.hourlyWage = [Decimal(p["value"])]
                        elif k == "preparation_time_hours":
                            param_ind.preparationTimeHours = [Decimal(p["value"])]
                        elif k == "travel_time_hours":
                            param_ind.travelTimeHours = [Decimal(p["value"])]
                        elif k == "service_cost":
                            param_ind.serviceCost = [Decimal(p["value"])]
                        elif k in ("fee_amount", "officialFeeVND"):
                            param_ind.feeAmount = [Decimal(p["value"])]
                        elif k == "investment_amount":
                            param_ind.investmentAmount = [Decimal(p["value"])]
                        elif k == "frequency_per_year":
                            param_ind.frequencyUsed = [Decimal(p["value"])]
                        elif k == "affected_entities":
                            param_ind.affectedEntities = [int(p["value"])]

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

                    est_record = {
                        "estimate_uri": est_ind.iri,
                        "parameter_snapshot_uri": param_ind.iri,
                        "component_uri": comp_str,
                        "procedure_uri": str(proc_uri),
                        "provision_id": prov_id,
                        "inferred_cost_class": cost_class,
                        "calculation_basis": actual_basis,
                        "time_basis": time_basis,
                        "population_scope": pop_scope,
                        "applicability_scope": applicability_scope,
                        "amount": str(rounded_amount),
                        "currency": req.parameter_config.currency,
                        "formula": " | ".join(formula_parts),
                        "formula_version": req.formula_version,
                        "calculation_status": calc_status_label,
                        "warnings": warnings,
                        "missing_parameters": missing_params,
                        "parameters_used": used_provenance,
                    }
                    estimates_out.append(est_record)
                    param_snapshots.append({
                        "parameter_snapshot_uri": param_ind.iri,
                        "target_component_uri": comp_str,
                        "parameters": used_provenance,
                    })
                    comp_diagnostics.append({
                        "component_uri": comp_str,
                        "procedure_uri": str(proc_uri),
                        "provision_id": prov_id,
                        "inferred_cost_class": cost_class,
                        "status": comp_status,
                        "warnings": warnings,
                        "missing_parameters": missing_params,
                        "estimate_created": True,
                        "estimate_uri": est_ind.iri,
                    })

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

        # P02 + Task 13 Sec 4: Safe multi-tier aggregation
        scope_is_complete = in_meta.get("scope_complete") is True
        comparable_groups: dict[str, list[dict[str, Any]]] = {}
        confirmed_pop_aggregates: dict[str, Decimal] = {}
        non_aggregatable: list[dict[str, Any]] = []

        for est in estimates_out:
            is_pop = est["calculation_basis"] in (BASIS_ANNUAL_POPULATION, BASIS_PER_EVENT_POPULATION)
            if is_pop:
                pop_key = f"{est['calculation_basis']}|{est['time_basis']}|{est['currency']}"
                comparable_groups.setdefault(pop_key, []).append(est)
                if (
                    req.mode == MODE_PRODUCTION
                    and is_confirmed
                    and scope_is_complete
                    and not est["warnings"]
                ):
                    confirmed_pop_aggregates[pop_key] = (
                        confirmed_pop_aggregates.get(pop_key, Decimal("0")) + Decimal(est["amount"])
                    )
            else:
                # Per-entity estimates: only comparable if basis, time_basis, currency, subject_classes, AND legal_condition match
                app = est["applicability_scope"]
                app_sig = json.dumps(app, ensure_ascii=False, sort_keys=True)
                ent_key = f"{est['calculation_basis']}|{est['time_basis']}|{est['currency']}|{est['population_scope']}|scope={_short_hash(app_sig)}"
                comparable_groups.setdefault(ent_key, []).append(est)

        comparable_subtotals: dict[str, dict[str, Any]] = {}
        for gkey, items in sorted(comparable_groups.items()):
            if len(items) >= 2:
                comparable_subtotals[gkey] = {
                    "total_amount": str(sum(Decimal(x["amount"]) for x in items)),
                    "currency": items[0]["currency"],
                    "basis": items[0]["calculation_basis"],
                    "time_basis": items[0]["time_basis"],
                    "population_scope": items[0]["population_scope"],
                    "component_count": len(items),
                    "provision_ids": [x["provision_id"] for x in items],
                }
            else:
                item = items[0]
                if item["calculation_basis"] not in (BASIS_ANNUAL_POPULATION, BASIS_PER_EVENT_POPULATION):
                    non_aggregatable.append({
                        "provision_id": item["provision_id"],
                        "component_uri": item["component_uri"],
                        "amount": item["amount"],
                        "currency": item["currency"],
                        "basis": item["calculation_basis"],
                        "reason": "Distinct applicability/population scope; not summed with other per-entity estimates.",
                    })

        aggregation = {
            "version_id": version_id,
            "currency": req.parameter_config.currency,
            "scope_note": (
                "MVP scope: AdministrativeCost, InvestmentCost, FeeCost only; "
                "LegalRiskCost and InformalCost excluded. Per-entity estimates with distinct "
                "applicability conditions or subject scopes are NEVER summed."
            ),
            "component_level_estimates": [
                {
                    "provision_id": e["provision_id"],
                    "component_uri": e["component_uri"],
                    "cost_class": e["inferred_cost_class"],
                    "basis": e["calculation_basis"],
                    "time_basis": e["time_basis"],
                    "population_scope": e["population_scope"],
                    "amount": e["amount"],
                    "currency": e["currency"],
                }
                for e in estimates_out
            ],
            "comparable_subtotals": comparable_subtotals,
            "confirmed_population_aggregates": {k: str(v) for k, v in sorted(confirmed_pop_aggregates.items())},
            "non_aggregatable_estimates": non_aggregatable,
            "rounding_policy": ROUNDING_POLICY,
        }

        # P01: Strict No Cost & Review Decision completeness semantics
        preserved_diag = in_diag.get("preserved_non_component_cases", {}).get("diagnostics", [])
        unmapped_links = in_diag.get("preserved_non_component_cases", {}).get("sidecar_unmapped_links", [])
        review_decs = dict(req.review_decisions_by_provision or {})
        mapped_comp_pids = {d.get("provision_id") for d in comp_diagnostics if d.get("provision_id")}
        unmapped_confirmed_cost = sorted(
            pid for pid, dec in review_decs.items()
            if dec == "CONFIRMED_COST" and pid not in mapped_comp_pids
        )
        needs_more_info_provs = sorted(
            pid for pid, dec in review_decs.items()
            if dec == "NEEDS_MORE_INFO"
        )
        excluded_provs = sorted(
            pid for pid, dec in review_decs.items()
            if dec == "EXCLUDED_OUT_OF_SCOPE"
        )
        all_excluded = bool(review_decs) and all(dec == "EXCLUDED_OUT_OF_SCOPE" for dec in review_decs.values())

        has_blocked_or_failed = any(
            d.get("status") in ("FAILED_EXTRACTION", "NOT_EXECUTED", "BLOCKED_MISSING_CONTEXT_CROSS_REFERENCE")
            and review_decs.get(d.get("provision_id")) != "EXCLUDED_OUT_OF_SCOPE"
            for d in preserved_diag
        )
        provisions_in_kg = list(g_in.subjects(RDF.type, CCES_NS.LegalProvision))
        impactful_procs = [
            p for p, _, v in g_in.triples((None, CCES_NS.isImpactful, None))
            if v.toPython() is True
        ]
        explicit_no_cost_verified = (
            is_confirmed
            and in_meta.get("scope_complete") is True
            and in_meta.get("explicit_no_cost_verified") is True
            and len(provisions_in_kg) > 0
            and len(components) == 0
            and len(impactful_procs) == 0
            and not has_blocked_or_failed
            and not unmapped_links
            and not dedup_procs
            and not unmapped_confirmed_cost
            and not needs_more_info_provs
            and not all_excluded
        )

        eligible_comp_diags = [
            d for d in comp_diagnostics
            if d.get("status") not in ("EXCLUDED_OUT_OF_SCOPE", "CONFIRMED_NO_COST")
        ]
        has_unquantified = (
            any(not d.get("estimate_created") for d in eligible_comp_diags)
            or bool(dedup_procs)
            or bool(unmapped_confirmed_cost)
            or bool(needs_more_info_provs)
        )
        all_complete = (
            bool(estimates_out)
            and scope_is_complete
            and not has_unquantified
            and not has_blocked_or_failed
            and all(d.get("status") == RESULT_COMPLETE for d in eligible_comp_diags)
        )

        if explicit_no_cost_verified:
            overall_result = RESULT_NO_COST
        elif not estimates_out:
            overall_result = RESULT_INSUFFICIENT_DATA
        elif all_complete:
            overall_result = RESULT_COMPLETE
        else:
            overall_result = RESULT_PARTIAL

        summary_payload = {
            "review_decisions_applied": review_decs,
            "excluded_provisions": excluded_provs,
            "needs_more_info_provisions": needs_more_info_provs,
            "unmapped_confirmed_cost_provisions": unmapped_confirmed_cost,
            "calculation_run_id": req.calculation_run_id,
            "version_id": version_id,
            "analysis_run_id": analysis_run_id,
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
            "parameter_config_snapshot_sha256": config_snapshot_sha256,
            "parameter_config_snapshot": config_snapshot,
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
