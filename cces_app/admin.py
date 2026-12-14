"""Django Admin configuration enforcing CCES immutability & history protection (UC09)."""
from __future__ import annotations

from django.contrib import admin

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


@admin.register(LegalDocument)
class LegalDocumentAdmin(admin.ModelAdmin):
    list_display = ("document_version_id", "document_id", "version_id", "document_number")
    search_fields = ("document_version_id", "document_number", "title")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(LegalProvision)
class LegalProvisionAdmin(admin.ModelAdmin):
    list_display = ("provision_id", "document_version", "provision_code", "provision_status")
    list_filter = ("provision_status", "document_version")
    search_fields = ("provision_id", "provision_code", "provision_text")

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DefaultParameter)
class DefaultParameterAdmin(admin.ModelAdmin):
    list_display = ("default_parameter_id", "parameter_key", "value", "unit", "source")
    search_fields = ("default_parameter_id", "parameter_key", "source")


@admin.register(AnalysisRun)
class AnalysisRunAdmin(admin.ModelAdmin):
    list_display = ("analysis_run_id", "document_version", "processing_status", "created_at")
    list_filter = ("processing_status",)
    readonly_fields = ("analysis_run_id", "document_version", "analysis_scope", "processing_status", "created_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(KnowledgeRevision)
class KnowledgeRevisionAdmin(admin.ModelAdmin):
    list_display = ("revision_id", "analysis_run", "review_status", "schema_version", "created_at")
    list_filter = ("review_status",)
    readonly_fields = ("revision_id", "analysis_run", "kg_reference", "snapshot_hash", "schema_version", "review_status", "created_at")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ParameterConfiguration)
class ParameterConfigurationAdmin(admin.ModelAdmin):
    list_display = ("configuration_id", "revision", "scenario_name", "created_at")
    readonly_fields = ("configuration_id", "revision", "created_at")

    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.is_locked():
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ParameterValue)
class ParameterValueAdmin(admin.ModelAdmin):
    list_display = ("parameter_value_id", "configuration", "target_uri", "parameter_key", "value", "unit")
    list_filter = ("parameter_key", "parameter_type")

    def has_change_permission(self, request, obj=None):
        if obj is not None and obj.configuration.is_locked():
            return False
        return super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CalculationRun)
class CalculationRunAdmin(admin.ModelAdmin):
    list_display = ("calculation_run_id", "configuration", "execution_status", "result_status", "formula_version", "created_at")
    list_filter = ("execution_status", "result_status")
    readonly_fields = (
        "calculation_run_id",
        "configuration",
        "execution_status",
        "result_status",
        "formula_version",
        "result_reference",
        "report_reference",
        "created_at",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
