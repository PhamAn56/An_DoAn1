"""REST-style JSON API Views for CCES Backend (UC01–UC09, Section 17 & 18).

Security guarantees:
- Session authentication required on all endpoints (anonymous -> HTTP 401).
- Role-based authorization via Django Groups ('Analyst', 'Admin') / staff/superuser.
- CSRF protection remains enabled globally via Django CsrfViewMiddleware.
- Never accepts arbitrary server file paths; never leaks stack traces, secrets, or local paths.
"""
from __future__ import annotations

from decimal import Decimal
import json
from typing import Any

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.http import HttpResponse, JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.http import require_GET, require_http_methods

from src.cost_engine import (
    BASIS_ANNUAL_POPULATION,
    MODE_PRODUCTION,
    ParameterValidationError,
    ReviewGateError,
)
from src.reporting import ReportIntegrityError, ReportingService, export_estimates_csv

from .models import (
    AnalysisRun,
    CalculationRun,
    DefaultParameter,
    KnowledgeRevision,
    LegalDocument,
    LegalProvision,
    ParameterConfiguration,
)
from .services import (
    build_report_input_ref_for_calculation,
    confirm_knowledge_revision,
    create_analysis_run,
    create_parameter_configuration,
    execute_calculation_run,
    get_revision_manifest,
    get_revision_obligations,
    get_revision_parameter_recommendations,
    prepare_analysis_run,
    review_knowledge_revision,
)
from .storage import ArtifactSecurityError, ArtifactStorage


def ensure_cces_groups() -> tuple[Group, Group]:
    analyst_grp, _ = Group.objects.get_or_create(name="Analyst")
    admin_grp, _ = Group.objects.get_or_create(name="Admin")
    return analyst_grp, admin_grp


def _is_admin(user) -> bool:
    return bool(user.is_authenticated and (user.is_superuser or user.is_staff or user.groups.filter(name="Admin").exists()))


def _is_analyst_or_admin(user) -> bool:
    return bool(_is_admin(user) or (user.is_authenticated and user.groups.filter(name="Analyst").exists()))


def _require_role(request, *, admin_only: bool = False):
    if not request.user.is_authenticated:
        return JsonResponse({"error_code": "UNAUTHORIZED", "message": "Authentication required."}, status=401)
    if admin_only and not _is_admin(request.user):
        return JsonResponse({"error_code": "FORBIDDEN", "message": "Admin role required."}, status=403)
    if not admin_only and not _is_analyst_or_admin(request.user):
        return JsonResponse({"error_code": "FORBIDDEN", "message": "Analyst or Admin role required."}, status=403)
    return None


def _parse_json_body(request) -> tuple[dict[str, Any] | None, JsonResponse | None]:
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
        if not isinstance(data, dict):
            return None, JsonResponse({"error_code": "BAD_REQUEST", "message": "JSON object required."}, status=400)
        return data, None
    except json.JSONDecodeError:
        return None, JsonResponse({"error_code": "BAD_REQUEST", "message": "Invalid JSON body."}, status=400)


# --- Session Authentication (P09 Frontend Readiness) ---

@require_http_methods(["POST"])
def auth_login(request):
    data, err = _parse_json_body(request)
    if err:
        return err
    user = authenticate(
        request,
        username=str(data.get("username", "")),
        password=str(data.get("password", "")),
    )
    if user is None:
        return JsonResponse({"error_code": "INVALID_CREDENTIALS", "message": "Invalid username or password."}, status=401)
    login(request, user)
    return JsonResponse({
        "username": user.username,
        "roles": sorted(user.groups.values_list("name", flat=True)),
        "is_admin": _is_admin(user),
        "csrf_token": get_token(request),
    })


@require_http_methods(["POST"])
def auth_logout(request):
    logout(request)
    return JsonResponse({"status": "logged_out"})


@require_GET
def auth_me(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error_code": "UNAUTHORIZED", "message": "Authentication required."}, status=401)
    return JsonResponse({
        "username": request.user.username,
        "roles": sorted(request.user.groups.values_list("name", flat=True)),
        "is_admin": _is_admin(request.user),
        "csrf_token": get_token(request),
    })


# --- Legal Documents ---

@require_GET
def documents_list(request):
    if err := _require_role(request):
        return err
    rows = [
        {
            "document_version_id": d.document_version_id,
            "document_id": d.document_id,
            "version_id": d.version_id,
            "document_number": d.document_number,
            "title": d.title,
            "source_url": d.source_url,
            "provision_count": d.provisions.count(),
        }
        for d in LegalDocument.objects.all().order_by("version_id", "document_id")
    ]
    return JsonResponse({"documents": rows})


@require_GET
def document_provisions(request, document_version_id: str):
    if err := _require_role(request):
        return err
    try:
        doc = LegalDocument.objects.get(pk=document_version_id)
    except LegalDocument.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "Document version not found."}, status=404)
    rows = [
        {
            "provision_id": p.provision_id,
            "provision_code": p.provision_code,
            "provision_text": p.provision_text,
            "provision_status": p.provision_status,
        }
        for p in doc.provisions.all().order_by("provision_code")
    ]
    return JsonResponse({"document_version_id": doc.document_version_id, "provisions": rows})


# --- Analysis Runs ---

@require_http_methods(["GET", "POST"])
def analysis_runs_collection(request):
    if err := _require_role(request):
        return err
    if request.method == "GET":
        runs = [
            {
                "analysis_run_id": r.analysis_run_id,
                "document_version_id": r.document_version_id,
                "version_id": r.document_version.version_id,
                "analysis_scope": r.analysis_scope,
                "processing_status": r.processing_status,
                "created_at": r.created_at.isoformat(),
                "revision_count": r.revisions.count(),
            }
            for r in AnalysisRun.objects.select_related("document_version").all()
        ]
        return JsonResponse({"analysis_runs": runs})

    data, err = _parse_json_body(request)
    if err:
        return err
    try:
        run = create_analysis_run(
            document_version_id=data.get("document_version_id", ""),
            provision_ids=data.get("provision_ids") or [],
            source_mode=data.get("source_mode", "CACHE_ONLY"),
        )
        return JsonResponse(
            {
                "analysis_run_id": run.analysis_run_id,
                "document_version_id": run.document_version_id,
                "processing_status": run.processing_status,
            },
            status=201,
        )
    except (LegalDocument.DoesNotExist, ValidationError) as exc:
        return JsonResponse({"error_code": "VALIDATION_ERROR", "message": str(exc)}, status=400)


@require_GET
def analysis_run_detail(request, analysis_run_id: str):
    if err := _require_role(request):
        return err
    try:
        run = AnalysisRun.objects.select_related("document_version").get(pk=analysis_run_id)
    except AnalysisRun.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "AnalysisRun not found."}, status=404)
    return JsonResponse({
        "analysis_run_id": run.analysis_run_id,
        "document_version_id": run.document_version_id,
        "version_id": run.document_version.version_id,
        "analysis_scope": run.analysis_scope,
        "processing_status": run.processing_status,
        "created_at": run.created_at.isoformat(),
        "revisions": [
            {
                "revision_id": rev.revision_id,
                "review_status": rev.review_status,
                "schema_version": rev.schema_version,
                "snapshot_hash": rev.snapshot_hash,
                "created_at": rev.created_at.isoformat(),
            }
            for rev in run.revisions.all()
        ],
    })


@require_http_methods(["POST"])
def analysis_run_prepare(request, analysis_run_id: str):
    if err := _require_role(request):
        return err
    data, err = _parse_json_body(request)
    if err:
        return err
    extraction_mode = str(data.get("extraction_mode", "CACHE_ONLY"))
    if extraction_mode not in ("CACHE_ONLY", "LIVE_EXTRACTION"):
        return JsonResponse(
            {"error_code": "BAD_REQUEST", "message": "extraction_mode must be CACHE_ONLY or LIVE_EXTRACTION."},
            status=400,
        )
    try:
        run = AnalysisRun.objects.get(pk=analysis_run_id)
        # P02: HTTP endpoint ALWAYS enforces Actual Pellet reasoning (never bypassable by client)
        rev = prepare_analysis_run(
            run,
            extraction_mode=extraction_mode,
            run_pellet=True,
        )
        return JsonResponse({
            "analysis_run_id": run.analysis_run_id,
            "processing_status": run.processing_status,
            "revision_id": rev.revision_id,
            "review_status": rev.review_status,
            "snapshot_hash": rev.snapshot_hash,
        })
    except AnalysisRun.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "AnalysisRun not found."}, status=404)
    except (ValidationError, ValueError) as exc:
        return JsonResponse({"error_code": "PREPARE_FAILED", "message": str(exc)}, status=400)


# --- Knowledge Revisions & Analyst Review (UC03) ---

@require_GET
def analysis_run_revisions(request, analysis_run_id: str):
    if err := _require_role(request):
        return err
    if not AnalysisRun.objects.filter(pk=analysis_run_id).exists():
        return JsonResponse({"error_code": "NOT_FOUND", "message": "AnalysisRun not found."}, status=404)
    revs = [
        {
            "revision_id": r.revision_id,
            "review_status": r.review_status,
            "schema_version": r.schema_version,
            "snapshot_hash": r.snapshot_hash,
            "created_at": r.created_at.isoformat(),
        }
        for r in KnowledgeRevision.objects.filter(analysis_run_id=analysis_run_id)
    ]
    return JsonResponse({"analysis_run_id": analysis_run_id, "revisions": revs})


@require_GET
def knowledge_revision_detail(request, revision_id: str):
    if err := _require_role(request):
        return err
    try:
        rev = KnowledgeRevision.objects.select_related("analysis_run__document_version").get(pk=revision_id)
    except KnowledgeRevision.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "KnowledgeRevision not found."}, status=404)
    return JsonResponse({
        "revision_id": rev.revision_id,
        "analysis_run_id": rev.analysis_run_id,
        "version_id": rev.analysis_run.document_version.version_id,
        "review_status": rev.review_status,
        "schema_version": rev.schema_version,
        "snapshot_hash": rev.snapshot_hash,
        "created_at": rev.created_at.isoformat(),
    })


@require_GET
def knowledge_revision_obligations(request, revision_id: str):
    if err := _require_role(request):
        return err
    try:
        rev = KnowledgeRevision.objects.get(pk=revision_id)
        return JsonResponse(get_revision_obligations(rev))
    except KnowledgeRevision.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "KnowledgeRevision not found."}, status=404)
    except (ArtifactSecurityError, FileNotFoundError) as exc:
        return JsonResponse({"error_code": "ARTIFACT_ERROR", "message": str(exc)}, status=409)


@require_http_methods(["POST"])
def knowledge_revision_review(request, revision_id: str):
    if err := _require_role(request):
        return err
    data, err = _parse_json_body(request)
    if err:
        return err
    try:
        rev = KnowledgeRevision.objects.get(pk=revision_id)
        updated = data.get("updated_records")
        if not isinstance(updated, list) or not updated:
            return JsonResponse({"error_code": "BAD_REQUEST", "message": "updated_records list required."}, status=400)
        # P02: HTTP review endpoint ALWAYS refreshes Actual Pellet reasoning
        new_rev = review_knowledge_revision(
            rev,
            updated_records=updated,
            reviewer_username=request.user.username,
            review_notes=str(data.get("review_notes", "")),
            run_pellet=True,
        )
        return JsonResponse(
            {
                "previous_revision_id": rev.revision_id,
                "new_revision_id": new_rev.revision_id,
                "review_status": new_rev.review_status,
                "snapshot_hash": new_rev.snapshot_hash,
            },
            status=201,
        )
    except KnowledgeRevision.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "KnowledgeRevision not found."}, status=404)
    except (ValidationError, ValueError, ArtifactSecurityError) as exc:
        return JsonResponse({"error_code": "REVIEW_ERROR", "message": str(exc)}, status=400)


@require_http_methods(["POST"])
def knowledge_revision_confirm(request, revision_id: str):
    if err := _require_role(request):
        return err
    data, err = _parse_json_body(request)
    if err:
        return err
    try:
        rev = KnowledgeRevision.objects.get(pk=revision_id)
        confirmed = confirm_knowledge_revision(
            rev,
            reviewer_username=request.user.username,
            review_decisions=data.get("review_decisions") or [],
            scope_complete=bool(data.get("scope_complete", False)),
            explicit_no_cost_verified=bool(data.get("explicit_no_cost_verified", False)),
            review_notes=str(data.get("review_notes", "")),
        )
        return JsonResponse({
            "revision_id": confirmed.revision_id,
            "review_status": confirmed.review_status,
            "snapshot_hash": confirmed.snapshot_hash,
        })
    except KnowledgeRevision.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "KnowledgeRevision not found."}, status=404)
    except (ValidationError, ArtifactSecurityError) as exc:
        return JsonResponse({"error_code": "CONFIRMATION_ERROR", "message": str(exc)}, status=400)


@require_GET
def knowledge_revision_parameter_recommendations(request, revision_id: str):
    if err := _require_role(request):
        return err
    try:
        rev = KnowledgeRevision.objects.get(pk=revision_id)
        return JsonResponse(get_revision_parameter_recommendations(rev))
    except KnowledgeRevision.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "KnowledgeRevision not found."}, status=404)
    except (ArtifactSecurityError, ValidationError, FileNotFoundError) as exc:
        return JsonResponse({"error_code": "RECOMMENDATION_ERROR", "message": str(exc)}, status=400)


# --- Default Parameters & Parameter Configurations (UC04, UC09) ---

@require_http_methods(["GET", "POST"])
def default_parameters_collection(request):
    if request.method == "GET":
        if err := _require_role(request):
            return err
        rows = [
            {
                "default_parameter_id": d.default_parameter_id,
                "parameter_key": d.parameter_key,
                "value": str(d.value),
                "unit": d.unit,
                "source": d.source,
            }
            for d in DefaultParameter.objects.all().order_by("parameter_key", "default_parameter_id")
        ]
        return JsonResponse({"default_parameters": rows})

    if err := _require_role(request, admin_only=True):
        return err
    data, err = _parse_json_body(request)
    if err:
        return err
    try:
        dp = DefaultParameter.objects.create(
            default_parameter_id=data["default_parameter_id"],
            parameter_key=data["parameter_key"],
            value=Decimal(str(data["value"])),
            unit=data["unit"],
            source=data["source"],
        )
        return JsonResponse({"default_parameter_id": dp.default_parameter_id}, status=201)
    except (KeyError, ValidationError, ValueError) as exc:
        return JsonResponse({"error_code": "VALIDATION_ERROR", "message": str(exc)}, status=400)


@require_http_methods(["GET", "POST"])
def parameter_configurations_create(request):
    if err := _require_role(request):
        return err
    if request.method == "GET":
        qs = ParameterConfiguration.objects.select_related(
            "revision__analysis_run__document_version"
        ).all()
        rev_filter = request.GET.get("revision_id", "").strip()
        if rev_filter:
            qs = qs.filter(revision_id=rev_filter)
        rows = [
            {
                "configuration_id": cfg.configuration_id,
                "revision_id": cfg.revision_id,
                "analysis_run_id": cfg.revision.analysis_run_id,
                "version_id": cfg.revision.analysis_run.document_version.version_id,
                "review_status": cfg.revision.review_status,
                "scenario_name": cfg.scenario_name,
                "is_locked": cfg.is_locked(),
                "value_count": cfg.values.count(),
                "created_at": cfg.created_at.isoformat(),
            }
            for cfg in qs
        ]
        return JsonResponse({"parameter_configurations": rows})
    data, err = _parse_json_body(request)
    if err:
        return err
    try:
        rev = KnowledgeRevision.objects.get(pk=data.get("revision_id", ""))
        cfg = create_parameter_configuration(
            revision=rev,
            scenario_name=data.get("scenario_name", "Scenario"),
            values=data.get("values") or [],
        )
        return JsonResponse(
            {
                "configuration_id": cfg.configuration_id,
                "revision_id": cfg.revision_id,
                "scenario_name": cfg.scenario_name,
                "value_count": cfg.values.count(),
            },
            status=201,
        )
    except KnowledgeRevision.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "KnowledgeRevision not found."}, status=404)
    except (ValidationError, ParameterValidationError, ValueError) as exc:
        return JsonResponse({"error_code": "PARAMETER_ERROR", "message": str(exc)}, status=400)


@require_GET
def parameter_configuration_detail(request, configuration_id: str):
    if err := _require_role(request):
        return err
    try:
        cfg = ParameterConfiguration.objects.get(pk=configuration_id)
    except ParameterConfiguration.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "ParameterConfiguration not found."}, status=404)
    return JsonResponse({
        "configuration_id": cfg.configuration_id,
        "revision_id": cfg.revision_id,
        "scenario_name": cfg.scenario_name,
        "is_locked": cfg.is_locked(),
        "created_at": cfg.created_at.isoformat(),
        "values": [
            {
                "parameter_value_id": pv.parameter_value_id,
                "target_uri": pv.target_uri,
                "parameter_key": pv.parameter_key,
                "value": str(pv.value) if pv.value is not None else None,
                "unit": pv.unit,
                "source": pv.source,
                "parameter_type": pv.parameter_type,
                "default_parameter_id": pv.default_parameter_id,
            }
            for pv in cfg.values.all()
        ],
    })


# --- Calculation Runs (UC05, UC08) ---

@require_http_methods(["GET", "POST"])
def calculation_runs_collection(request):
    if err := _require_role(request):
        return err
    if request.method == "GET":
        rows = [
            {
                "calculation_run_id": c.calculation_run_id,
                "configuration_id": c.configuration_id,
                "revision_id": c.configuration.revision_id,
                "analysis_run_id": c.configuration.revision.analysis_run_id,
                "version_id": c.configuration.revision.analysis_run.document_version.version_id,
                "execution_status": c.execution_status,
                "result_status": c.result_status,
                "formula_version": c.formula_version,
                "created_at": c.created_at.isoformat(),
            }
            for c in CalculationRun.objects.select_related(
                "configuration__revision__analysis_run__document_version"
            ).all()
        ]
        return JsonResponse({"calculation_runs": rows})

    data, err = _parse_json_body(request)
    if err:
        return err
    try:
        cfg = ParameterConfiguration.objects.select_related("revision").get(
            pk=data.get("configuration_id", "")
        )
        calc = execute_calculation_run(
            config=cfg,
            mode=data.get("mode", MODE_PRODUCTION),
            requested_basis=data.get("requested_basis", BASIS_ANNUAL_POPULATION),
        )
        return JsonResponse(
            {
                "calculation_run_id": calc.calculation_run_id,
                "execution_status": calc.execution_status,
                "result_status": calc.result_status,
                "formula_version": calc.formula_version,
            },
            status=201,
        )
    except ParameterConfiguration.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "ParameterConfiguration not found."}, status=404)
    except ReviewGateError as exc:
        return JsonResponse({"error_code": "REVIEW_GATE_BLOCKED", "message": str(exc)}, status=409)
    except (ParameterValidationError, ValidationError, ValueError) as exc:
        return JsonResponse({"error_code": "CALCULATION_ERROR", "message": str(exc)}, status=400)


@require_GET
def calculation_run_detail(request, calculation_run_id: str):
    if err := _require_role(request):
        return err
    try:
        c = CalculationRun.objects.select_related(
            "configuration__revision__analysis_run__document_version"
        ).get(pk=calculation_run_id)
    except CalculationRun.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "CalculationRun not found."}, status=404)
    return JsonResponse({
        "calculation_run_id": c.calculation_run_id,
        "configuration_id": c.configuration_id,
        "revision_id": c.configuration.revision_id,
        "analysis_run_id": c.configuration.revision.analysis_run_id,
        "version_id": c.configuration.revision.analysis_run.document_version.version_id,
        "execution_status": c.execution_status,
        "result_status": c.result_status,
        "formula_version": c.formula_version,
        "created_at": c.created_at.isoformat(),
    })


# --- Reporting, Traceability, KG Explorer, Dashboard & Export (UC06, UC07) ---

def _get_calc_and_ref(calculation_run_id: str):
    calc = CalculationRun.objects.select_related(
        "configuration__revision__analysis_run__document_version"
    ).get(pk=calculation_run_id)
    return calc, build_report_input_ref_for_calculation(calc)


@require_GET
def calculation_run_report(request, calculation_run_id: str):
    if err := _require_role(request):
        return err
    try:
        _, ref = _get_calc_and_ref(calculation_run_id)
        return JsonResponse(ReportingService().generate_report(ref))
    except CalculationRun.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "CalculationRun not found."}, status=404)
    except (ReportIntegrityError, ArtifactSecurityError, ValidationError) as exc:
        return JsonResponse({"error_code": "INTEGRITY_ERROR", "message": str(exc)}, status=409)


@require_GET
def calculation_run_trace(request, calculation_run_id: str):
    if err := _require_role(request):
        return err
    est_uri = request.GET.get("estimate_uri", "").strip()
    if not est_uri:
        return JsonResponse({"error_code": "BAD_REQUEST", "message": "estimate_uri query param required."}, status=400)
    try:
        _, ref = _get_calc_and_ref(calculation_run_id)
        return JsonResponse(ReportingService().trace_cost_estimate(ref, est_uri))
    except CalculationRun.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "CalculationRun not found."}, status=404)
    except ValueError as exc:
        return JsonResponse({"error_code": "INVALID_TARGET_URI", "message": str(exc)}, status=400)


@require_GET
def calculation_run_graph(request, calculation_run_id: str):
    if err := _require_role(request):
        return err
    root_uri = request.GET.get("root_uri", "").strip() or None
    try:
        _, ref = _get_calc_and_ref(calculation_run_id)
        return JsonResponse(ReportingService().build_subgraph(ref, root_uri=root_uri))
    except CalculationRun.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "CalculationRun not found."}, status=404)
    except ValueError as exc:
        return JsonResponse({"error_code": "INVALID_TARGET_URI", "message": str(exc)}, status=400)


@require_GET
def calculation_run_dashboard(request, calculation_run_id: str):
    if err := _require_role(request):
        return err
    try:
        _, ref = _get_calc_and_ref(calculation_run_id)
        rep = ReportingService().generate_report(ref)
        return JsonResponse(rep["dashboard_data"])
    except CalculationRun.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "CalculationRun not found."}, status=404)
    except (ReportIntegrityError, ArtifactSecurityError, ValidationError) as exc:
        return JsonResponse({"error_code": "INTEGRITY_ERROR", "message": str(exc)}, status=409)


@require_GET
def calculation_run_export(request, calculation_run_id: str):
    if err := _require_role(request):
        return err
    fmt = request.GET.get("format", "json").strip().lower()
    try:
        _, ref = _get_calc_and_ref(calculation_run_id)
        rep = ReportingService().generate_report(ref)
        if fmt == "csv":
            import tempfile
            from pathlib import Path
            with tempfile.TemporaryDirectory() as tmp:
                csv_p = Path(tmp) / "export.csv"
                export_estimates_csv(rep, csv_p)
                content = csv_p.read_text(encoding="utf-8-sig")
            resp = HttpResponse(content, content_type="text/csv; charset=utf-8")
            resp["Content-Disposition"] = f'attachment; filename="estimates_{calculation_run_id}.csv"'
            return resp
        return JsonResponse(rep)
    except CalculationRun.DoesNotExist:
        return JsonResponse({"error_code": "NOT_FOUND", "message": "CalculationRun not found."}, status=404)
    except (ReportIntegrityError, ArtifactSecurityError, ValidationError) as exc:
        return JsonResponse({"error_code": "INTEGRITY_ERROR", "message": str(exc)}, status=409)


@require_GET
def dashboard_summary(request):
    """P04: Semantically accurate, lineage-consistent Dashboard summary (zero double-counting, fast summary reads)."""
    if err := _require_role(request):
        return err

    store = ArtifactStorage()
    doc_records_count = LegalDocument.objects.count()
    version_scopes_count = LegalDocument.objects.values("version_id").distinct().count()
    prov_count = LegalProvision.objects.count()
    run_count = AnalysisRun.objects.count()
    rev_count = KnowledgeRevision.objects.count()

    recent_runs_qs = AnalysisRun.objects.select_related("document_version").order_by("-created_at")[:6]
    recent_runs = []
    artifact_errors: list[str] = []

    for r in recent_runs_qs:
        # Strict revision -> configuration -> calculation lineage (never mix older revision results)
        latest_rev = r.revisions.order_by("-created_at").first()
        latest_cfg = (
            latest_rev.parameter_configurations.order_by("-created_at").first()
            if latest_rev is not None
            else None
        )
        latest_calc = (
            latest_cfg.calculation_runs.order_by("-created_at").first()
            if latest_cfg is not None
            else None
        )
        recent_runs.append({
            "analysis_run_id": r.analysis_run_id,
            "document_version_id": r.document_version_id,
            "version_id": r.document_version.version_id,
            "document_number": r.document_version.document_number,
            "document_title": r.document_version.title,
            "provision_count": len(r.analysis_scope.get("provision_ids") or []),
            "processing_status": r.processing_status,
            "latest_revision_id": latest_rev.revision_id if latest_rev else None,
            "latest_review_status": latest_rev.review_status if latest_rev else None,
            "has_parameter_config": latest_cfg is not None,
            "latest_configuration_id": latest_cfg.configuration_id if latest_cfg else None,
            "latest_calculation_run_id": latest_calc.calculation_run_id if latest_calc else None,
            "latest_result_status": latest_calc.result_status if latest_calc else None,
            "created_at": r.created_at.isoformat(),
        })

    # Active revision classification distribution (unique CostComponents in active scope, ZERO double-counting)
    active_run = recent_runs[0] if recent_runs else None
    active_cost_class_dist: dict[str, int] = {}
    unique_comp_count_active = 0
    chart_scope: dict[str, Any] = {
        "revision_id": None,
        "version_id": None,
        "counting_semantics": "UNIQUE_COST_COMPONENTS_IN_ACTIVE_REVISION",
    }
    if active_run and active_run.get("latest_revision_id"):
        try:
            active_rev = KnowledgeRevision.objects.get(pk=active_run["latest_revision_id"])
            manifest = get_revision_manifest(active_rev, store)
            diag = json.loads(store.resolve_ref(manifest["diagnostics_reference"]).read_text(encoding="utf-8"))
            seen_comp_uris: set[str] = set()
            for c in diag.get("components") or []:
                uri = c.get("component_uri") or c.get("uri")
                if not uri or uri in seen_comp_uris:
                    continue
                seen_comp_uris.add(uri)
                classes = c.get("inferred_cost_classes") or ([c["inferred_type"]] if c.get("inferred_type") else [])
                label = classes[0] if len(classes) == 1 else ("MULTI_LABEL" if len(classes) > 1 else "UNRESOLVED")
                active_cost_class_dist[label] = active_cost_class_dist.get(label, 0) + 1
            unique_comp_count_active = len(seen_comp_uris)
            chart_scope["revision_id"] = active_rev.revision_id
            chart_scope["version_id"] = active_run["version_id"]
        except Exception as exc:
            artifact_errors.append(f"Active revision diagnostics error ({active_run['latest_revision_id']}): {exc}")

    # Count CostEstimate records from the latest CalculationRun per AnalysisRun using fast stored summaries
    quantified_estimates_count = 0
    result_status_counts: dict[str, int] = {}
    latest_calc_summary = None
    seen_analysis_runs: set[str] = set()
    all_calcs = CalculationRun.objects.select_related(
        "configuration__revision__analysis_run__document_version"
    ).order_by("-created_at")

    for c in all_calcs:
        result_status_counts[c.result_status] = result_status_counts.get(c.result_status, 0) + 1
        ar_id = c.configuration.revision.analysis_run_id
        if ar_id in seen_analysis_runs:
            continue
        seen_analysis_runs.add(ar_id)
        try:
            ref = build_report_input_ref_for_calculation(c)
            summary = json.loads(ref.calculation_summary_path.read_text(encoding="utf-8"))
            ests = summary.get("estimates") or summary.get("cost_estimates") or []
            quantified_estimates_count += len(ests)
            if latest_calc_summary is None and ests:
                e0 = ests[0]
                latest_calc_summary = {
                    "calculation_run_id": c.calculation_run_id,
                    "version_id": c.configuration.revision.analysis_run.document_version.version_id,
                    "result_status": c.result_status,
                    "is_preview_unconfirmed": bool(summary.get("is_preview_unconfirmed", summary.get("mode") != "PRODUCTION")),
                    "estimate_count": len(ests),
                    "first_estimate": {
                        "estimate_uri": e0.get("estimate_uri"),
                        "amount": e0.get("amount"),
                        "currency": e0.get("currency", "VND"),
                        "cost_type": e0.get("cost_type"),
                        "calculation_basis": e0.get("actual_basis") or e0.get("calculation_basis"),
                        "provision_code": e0.get("provision_id"),
                        "component_uri": e0.get("component_uri"),
                    },
                }
        except Exception as exc:
            artifact_errors.append(f"Calculation summary error ({c.calculation_run_id}): {exc}")

    return JsonResponse({
        "kpis": {
            "document_versions": doc_records_count,
            "document_version_records": doc_records_count,
            "legal_version_scopes": version_scopes_count,
            "legal_provisions": prov_count,
            "analysis_runs": run_count,
            "knowledge_revisions": rev_count,
            "unique_cost_components_active_scope": unique_comp_count_active,
            "quantified_estimates": quantified_estimates_count,
        },
        "active_run": active_run,
        "recent_runs": recent_runs[:5],
        "chart_scope": chart_scope,
        "cost_class_distribution": active_cost_class_dist,
        "result_status_distribution": result_status_counts,
        "latest_calculation": latest_calc_summary,
        "artifact_errors": artifact_errors,
    })
