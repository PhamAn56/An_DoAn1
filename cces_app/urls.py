"""API URL routing for CCES Backend (Section 17)."""
from __future__ import annotations

from django.urls import path

from . import views

urlpatterns = [
    # Session authentication (P09)
    path("auth/login/", views.auth_login, name="api-auth-login"),
    path("auth/logout/", views.auth_logout, name="api-auth-logout"),
    path("auth/me/", views.auth_me, name="api-auth-me"),
    path("dashboard-summary/", views.dashboard_summary, name="api-dashboard-summary"),
    # Legal documents
    path("documents/", views.documents_list, name="api-documents-list"),
    path("documents/<str:document_version_id>/provisions/", views.document_provisions, name="api-document-provisions"),
    # Analysis runs
    path("analysis-runs/", views.analysis_runs_collection, name="api-analysis-runs"),
    path("analysis-runs/<str:analysis_run_id>/", views.analysis_run_detail, name="api-analysis-run-detail"),
    path("analysis-runs/<str:analysis_run_id>/prepare/", views.analysis_run_prepare, name="api-analysis-run-prepare"),
    path("analysis-runs/<str:analysis_run_id>/revisions/", views.analysis_run_revisions, name="api-analysis-run-revisions"),
    # Knowledge review
    path("knowledge-revisions/<str:revision_id>/", views.knowledge_revision_detail, name="api-revision-detail"),
    path("knowledge-revisions/<str:revision_id>/obligations/", views.knowledge_revision_obligations, name="api-revision-obligations"),
    path("knowledge-revisions/<str:revision_id>/review/", views.knowledge_revision_review, name="api-revision-review"),
    path("knowledge-revisions/<str:revision_id>/confirm/", views.knowledge_revision_confirm, name="api-revision-confirm"),
    path("knowledge-revisions/<str:revision_id>/parameter-recommendations/", views.knowledge_revision_parameter_recommendations, name="api-revision-param-recommendations"),
    # Parameters
    path("default-parameters/", views.default_parameters_collection, name="api-default-parameters"),
    path("parameter-configurations/", views.parameter_configurations_create, name="api-param-configs-create"),
    path("parameter-configurations/<str:configuration_id>/", views.parameter_configuration_detail, name="api-param-config-detail"),
    # Calculation & Reporting
    path("calculation-runs/", views.calculation_runs_collection, name="api-calculation-runs"),
    path("calculation-runs/<str:calculation_run_id>/", views.calculation_run_detail, name="api-calculation-run-detail"),
    path("calculation-runs/<str:calculation_run_id>/report/", views.calculation_run_report, name="api-calculation-run-report"),
    path("calculation-runs/<str:calculation_run_id>/trace/", views.calculation_run_trace, name="api-calculation-run-trace"),
    path("calculation-runs/<str:calculation_run_id>/graph/", views.calculation_run_graph, name="api-calculation-run-graph"),
    path("calculation-runs/<str:calculation_run_id>/dashboard/", views.calculation_run_dashboard, name="api-calculation-run-dashboard"),
    path("calculation-runs/<str:calculation_run_id>/export/", views.calculation_run_export, name="api-calculation-run-export"),
]
