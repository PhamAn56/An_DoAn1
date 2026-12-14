"""CCES Phase 3 Web Application Page Views (Django Templates + Session Auth)."""
from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie

from .views import _is_admin, _is_analyst_or_admin


def _base_ctx(request, active_nav: str, page_title: str, breadcrumb: list[tuple[str, str | None]], **extra):
    user = request.user
    roles = sorted(user.groups.values_list("name", flat=True)) if user.is_authenticated else []
    ctx = {
        "active_nav": active_nav,
        "page_title": page_title,
        "breadcrumb": breadcrumb,
        "user_roles": roles,
        "primary_role": "Quản trị viên" if _is_admin(user) else ("Chuyên viên phân tích" if _is_analyst_or_admin(user) else "Người dùng"),
        "is_cces_admin": _is_admin(user),
    }
    ctx.update(extra)
    return ctx


@ensure_csrf_cookie
def login_page(request):
    if request.user.is_authenticated:
        return redirect("cces-dashboard")
    raw_next = (request.GET.get("next") or "/").strip()
    safe_next = raw_next if (raw_next.startswith("/") and not raw_next.startswith("//") and "\\" not in raw_next) else "/"
    return render(request, "cces/auth/login.html", {"next_url": safe_next})


@login_required
@ensure_csrf_cookie
def dashboard_page(request):
    return render(
        request,
        "cces/dashboard/index.html",
        _base_ctx(request, "dashboard", "Tổng quan", [("Tổng quan", None)]),
    )


@login_required
@ensure_csrf_cookie
def documents_page(request):
    return render(
        request,
        "cces/documents/index.html",
        _base_ctx(request, "documents", "Văn bản pháp luật", [("Tổng quan", "/"), ("Văn bản pháp luật", None)]),
    )


@login_required
@ensure_csrf_cookie
def analyses_page(request, analysis_run_id: str | None = None):
    return render(
        request,
        "cces/analyses/workspace.html",
        _base_ctx(
            request,
            "analyses",
            "Phiên phân tích",
            [("Tổng quan", "/"), ("Phiên phân tích", None)],
            initial_run_id=analysis_run_id or "",
        ),
    )


@login_required
@ensure_csrf_cookie
def review_page(request, revision_id: str | None = None):
    return render(
        request,
        "cces/review/index.html",
        _base_ctx(
            request,
            "review",
            "Rà soát tri thức",
            [("Tổng quan", "/"), ("Rà soát tri thức", None)],
            initial_revision_id=revision_id or "",
        ),
    )


@login_required
@ensure_csrf_cookie
def parameters_page(request, revision_id: str | None = None):
    return render(
        request,
        "cces/parameters/index.html",
        _base_ctx(
            request,
            "parameters",
            "Tham số chi phí",
            [("Tổng quan", "/"), ("Tham số chi phí", None)],
            initial_revision_id=revision_id or "",
        ),
    )


@login_required
@ensure_csrf_cookie
def results_page(request, calculation_run_id: str | None = None):
    return render(
        request,
        "cces/results/index.html",
        _base_ctx(
            request,
            "results",
            "Kết quả & Ước tính chi phí",
            [("Tổng quan", "/"), ("Kết quả & Báo cáo", None)],
            initial_calc_id=calculation_run_id or "",
        ),
    )


@login_required
@ensure_csrf_cookie
def trace_page(request, calculation_run_id: str):
    return render(
        request,
        "cces/results/trace.html",
        _base_ctx(
            request,
            "results",
            "Truy vết chi phí",
            [("Tổng quan", "/"), ("Kết quả & Báo cáo", "/results/"), ("Truy vết chi phí", None)],
            calculation_run_id=calculation_run_id,
            initial_estimate_uri=request.GET.get("estimate_uri", ""),
        ),
    )


@login_required
@ensure_csrf_cookie
def graph_page(request, calculation_run_id: str | None = None):
    return render(
        request,
        "cces/graph/explorer.html",
        _base_ctx(
            request,
            "graph",
            "Khám phá đồ thị tri thức",
            [("Tổng quan", "/"), ("Khám phá đồ thị", None)],
            initial_calc_id=calculation_run_id or "",
            initial_root_uri=request.GET.get("root_uri", ""),
        ),
    )


@login_required
@ensure_csrf_cookie
def reports_page(request):
    return render(
        request,
        "cces/reporting/history.html",
        _base_ctx(
            request,
            "reports",
            "Báo cáo & Lịch sử phân tích",
            [("Tổng quan", "/"), ("Báo cáo & Lịch sử", None)],
        ),
    )
