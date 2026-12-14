"""Web UI URL routing for CCES Phase 3 (Screens 01–10)."""
from __future__ import annotations

from django.urls import path

from . import web_views

urlpatterns = [
    path("login/", web_views.login_page, name="cces-login"),
    path("", web_views.dashboard_page, name="cces-dashboard"),
    path("documents/", web_views.documents_page, name="cces-documents"),
    path("analyses/", web_views.analyses_page, name="cces-analyses"),
    path("analyses/<str:analysis_run_id>/", web_views.analyses_page, name="cces-analysis-detail"),
    path("review/", web_views.review_page, name="cces-review"),
    path("review/<str:revision_id>/", web_views.review_page, name="cces-review-detail"),
    path("parameters/", web_views.parameters_page, name="cces-parameters"),
    path("parameters/<str:revision_id>/", web_views.parameters_page, name="cces-parameters-detail"),
    path("results/", web_views.results_page, name="cces-results"),
    path("results/<str:calculation_run_id>/", web_views.results_page, name="cces-results-detail"),
    path("trace/<str:calculation_run_id>/", web_views.trace_page, name="cces-trace"),
    path("graph/", web_views.graph_page, name="cces-graph"),
    path("graph/<str:calculation_run_id>/", web_views.graph_page, name="cces-graph-detail"),
    path("reports/", web_views.reports_page, name="cces-reports"),
]
