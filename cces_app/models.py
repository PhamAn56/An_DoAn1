"""Official 8-Table Logical ERD Models (7 Business FKs) for CCES SQLite (`DS-APP`).

Strictly separates relational workflow/config/run metadata (SQLite) from
semantic legal/cost entities (`Subject`, `Procedure`, `CostComponent`, `CostEstimate`),
which remain exclusively in OWL/RDF Knowledge Graph snapshots (`DS-KG`).
"""
from __future__ import annotations

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models

from src.cost_engine.parameters import PARAMETER_UNITS

PROCESSING_STATUS_CHOICES = [
    ("PENDING", "Pending"),
    ("RUNNING", "Running"),
    ("READY", "Ready for Analyst Review"),
    ("FAILED", "Failed"),
]

REVIEW_STATUS_CHOICES = [
    ("DRAFT_PENDING_REVIEW", "Draft Pending Review"),
    ("CONFIRMED", "Confirmed"),
    ("SUPERSEDED", "Superseded"),
    ("REJECTED_INCONSISTENT", "Rejected Inconsistent"),
]

EXECUTION_STATUS_CHOICES = [
    ("PENDING", "Pending"),
    ("RUNNING", "Running"),
    ("SUCCEEDED", "Succeeded"),
    ("FAILED", "Failed"),
    ("BLOCKED_REVIEW_GATE", "Blocked by Review Gate"),
]

RESULT_STATUS_CHOICES = [
    ("Complete", "Complete"),
    ("Partial", "Partial"),
    ("No Cost", "No Cost"),
    ("Insufficient Data", "Insufficient Data"),
]


class LegalDocument(models.Model):
    """Table 1: LegalDocument (one row per legal document version scope)."""

    document_version_id = models.CharField(max_length=128, primary_key=True)
    document_id = models.CharField(max_length=64, db_index=True)
    version_id = models.CharField(max_length=64, db_index=True)
    document_number = models.CharField(max_length=128)
    title = models.TextField()
    source_url = models.URLField(max_length=500, blank=True, default="")

    class Meta:
        db_table = "legal_document"
        constraints = [
            models.UniqueConstraint(
                fields=["document_id", "version_id"],
                name="uq_legal_document_doc_version",
            )
        ]

    def clean(self) -> None:
        if self.pk and LegalDocument.objects.filter(pk=self.pk).exists():
            old = LegalDocument.objects.get(pk=self.pk)
            if AnalysisRun.objects.filter(document_version_id=self.pk).exists():
                if (
                    old.document_id != self.document_id
                    or old.version_id != self.version_id
                    or old.document_number != self.document_number
                    or old.title != self.title
                ):
                    raise ValidationError(
                        "Cannot mutate LegalDocument already referenced by an AnalysisRun."
                    )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.document_version_id} ({self.document_number})"


class LegalProvision(models.Model):
    """Table 2: LegalProvision (FK 1 -> LegalDocument)."""

    provision_id = models.CharField(max_length=128, primary_key=True)
    document_version = models.ForeignKey(
        LegalDocument,
        db_column="document_version_id",
        on_delete=models.PROTECT,
        related_name="provisions",
    )
    provision_code = models.CharField(max_length=64, db_index=True)
    provision_text = models.TextField()
    provision_status = models.CharField(max_length=64, default="Active")

    class Meta:
        db_table = "legal_provision"

    def clean(self) -> None:
        if self.pk and LegalProvision.objects.filter(pk=self.pk).exists():
            old = LegalProvision.objects.get(pk=self.pk)
            if AnalysisRun.objects.filter(document_version_id=old.document_version_id).exists():
                if (
                    old.document_version_id != self.document_version_id
                    or old.provision_code != self.provision_code
                    or old.provision_text != self.provision_text
                ):
                    raise ValidationError(
                        "Cannot mutate LegalProvision already referenced by an AnalysisRun."
                    )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.provision_id} [{self.provision_status}]"


class AnalysisRun(models.Model):
    """Table 3: AnalysisRun (FK 2 -> LegalDocument; strictly single version scope)."""

    analysis_run_id = models.CharField(max_length=128, primary_key=True)
    document_version = models.ForeignKey(
        LegalDocument,
        db_column="document_version_id",
        on_delete=models.PROTECT,
        related_name="analysis_runs",
    )
    analysis_scope = models.JSONField(default=dict)
    processing_status = models.CharField(
        max_length=32,
        choices=PROCESSING_STATUS_CHOICES,
        default="PENDING",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "analysis_run"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.analysis_run_id} ({self.processing_status})"


class KnowledgeRevision(models.Model):
    """Table 4: KnowledgeRevision (FK 3 -> AnalysisRun; immutable once CONFIRMED)."""

    revision_id = models.CharField(max_length=128, primary_key=True)
    analysis_run = models.ForeignKey(
        AnalysisRun,
        db_column="analysis_run_id",
        on_delete=models.PROTECT,
        related_name="revisions",
    )
    kg_reference = models.CharField(max_length=512)
    snapshot_hash = models.CharField(max_length=64)
    schema_version = models.CharField(max_length=32, default="1.0.0")
    review_status = models.CharField(
        max_length=32,
        choices=REVIEW_STATUS_CHOICES,
        default="DRAFT_PENDING_REVIEW",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "knowledge_revision"
        ordering = ["-created_at"]

    def clean(self) -> None:
        if self.pk and KnowledgeRevision.objects.filter(pk=self.pk).exists():
            old = KnowledgeRevision.objects.get(pk=self.pk)
            if old.review_status == "CONFIRMED":
                if (
                    old.analysis_run_id != self.analysis_run_id
                    or old.kg_reference != self.kg_reference
                    or old.snapshot_hash != self.snapshot_hash
                    or old.schema_version != self.schema_version
                    or old.review_status != self.review_status
                ):
                    raise ValidationError(
                        "Cannot mutate a CONFIRMED KnowledgeRevision in-place; create a new revision."
                    )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.revision_id} [{self.review_status}]"


class DefaultParameter(models.Model):
    """Table 5: DefaultParameter (sourced system defaults managed by Admin)."""

    default_parameter_id = models.CharField(max_length=128, primary_key=True)
    parameter_key = models.CharField(max_length=64, db_index=True)
    value = models.DecimalField(
        max_digits=20,
        decimal_places=4,
        validators=[MinValueValidator(Decimal("0"))],
    )
    unit = models.CharField(max_length=32)
    source = models.TextField()

    class Meta:
        db_table = "default_parameter"

    def clean(self) -> None:
        if self.parameter_key not in PARAMETER_UNITS:
            raise ValidationError(f"Unsupported parameter_key: {self.parameter_key!r}")
        if self.unit != PARAMETER_UNITS[self.parameter_key]:
            raise ValidationError(
                f"Unit mismatch for {self.parameter_key}: expected {PARAMETER_UNITS[self.parameter_key]!r}"
            )
        if not self.source or not self.source.strip():
            raise ValidationError("DefaultParameter requires a non-empty source.")

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.default_parameter_id}: {self.parameter_key}={self.value} {self.unit}"


class ParameterConfiguration(models.Model):
    """Table 6: ParameterConfiguration (FK 4 -> KnowledgeRevision; immutable once used by CalculationRun)."""

    configuration_id = models.CharField(max_length=128, primary_key=True)
    revision = models.ForeignKey(
        KnowledgeRevision,
        db_column="revision_id",
        on_delete=models.PROTECT,
        related_name="parameter_configurations",
    )
    scenario_name = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "parameter_configuration"
        ordering = ["-created_at"]

    def is_locked(self) -> bool:
        return bool(self.pk and self.calculation_runs.exists())

    def clean(self) -> None:
        if self.is_locked():
            raise ValidationError(
                "ParameterConfiguration is immutable once referenced by a CalculationRun."
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.configuration_id} ({self.scenario_name})"


class ParameterValue(models.Model):
    """Table 7: ParameterValue (FK 5 -> ParameterConfiguration, nullable FK 6 -> DefaultParameter)."""

    parameter_value_id = models.CharField(max_length=128, primary_key=True)
    configuration = models.ForeignKey(
        ParameterConfiguration,
        db_column="configuration_id",
        on_delete=models.PROTECT,
        related_name="values",
    )
    default_parameter = models.ForeignKey(
        DefaultParameter,
        db_column="default_parameter_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="derived_values",
    )
    target_uri = models.CharField(max_length=512)
    parameter_key = models.CharField(max_length=64)
    # Nullable: None represents Unknown (NEVER coerced to 0)
    value = models.DecimalField(
        max_digits=20,
        decimal_places=4,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    unit = models.CharField(max_length=32)
    source = models.TextField()
    parameter_type = models.CharField(max_length=64, default="USER_SCENARIO")

    class Meta:
        db_table = "parameter_value"
        constraints = [
            models.UniqueConstraint(
                fields=["configuration", "target_uri", "parameter_key"],
                name="uq_param_value_config_target_key",
            )
        ]

    def clean(self) -> None:
        if self.configuration_id and self.configuration.is_locked():
            raise ValidationError(
                "Cannot create or modify ParameterValue on a locked ParameterConfiguration."
            )
        if self.parameter_key not in PARAMETER_UNITS:
            raise ValidationError(f"Unsupported parameter_key: {self.parameter_key!r}")
        if self.unit != PARAMETER_UNITS[self.parameter_key]:
            raise ValidationError(
                f"Unit mismatch for {self.parameter_key}: expected {PARAMETER_UNITS[self.parameter_key]!r}"
            )
        if self.value is not None and self.parameter_key == "affected_entities":
            if self.value != int(self.value):
                raise ValidationError("affected_entities must be a non-negative integer.")

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.configuration_id and self.configuration.is_locked():
            raise ValidationError("Cannot delete ParameterValue on a locked ParameterConfiguration.")
        return super().delete(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.parameter_value_id}: {self.parameter_key}={self.value}"


class CalculationRun(models.Model):
    """Table 8: CalculationRun (FK 7 -> ParameterConfiguration)."""

    calculation_run_id = models.CharField(max_length=128, primary_key=True)
    configuration = models.ForeignKey(
        ParameterConfiguration,
        db_column="configuration_id",
        on_delete=models.PROTECT,
        related_name="calculation_runs",
    )
    execution_status = models.CharField(
        max_length=32,
        choices=EXECUTION_STATUS_CHOICES,
        default="PENDING",
    )
    result_status = models.CharField(
        max_length=32,
        choices=RESULT_STATUS_CHOICES,
        null=True,
        blank=True,
    )
    formula_version = models.CharField(max_length=64, default="CCES_SCM_v1.0")
    result_reference = models.CharField(max_length=512, blank=True, default="")
    report_reference = models.CharField(max_length=512, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "calculation_run"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.calculation_run_id} [{self.execution_status}/{self.result_status}]"
