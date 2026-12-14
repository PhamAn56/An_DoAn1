"""Cost Parameter Loader, Target-URI Binding, and Strict Decimal Validator (Task 12).

Reads sheet `Cost_Parameters` (56 rows) from `Legal_Compliance_Dataset_v2.xlsx`
without mutating the workbook. Preserves `Unknown` / empty as `None` (distinct
from explicit numeric `0`), validates units/currency/conflicts, and mirrors the
Phase 1 ERD `ParameterConfiguration` + `ParameterValue(target_uri, parameter_key)`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import hashlib
from pathlib import Path
from typing import Any, Optional

import openpyxl

from src.extraction.dataset_loader import OFFICIAL_DATASET_SHA256

EXPECTED_COST_PARAM_HEADERS = (
    "provision_id",
    "frequency_per_year",
    "affected_entities",
    "hourly_wage",
    "preparation_time_hours",
    "travel_time_hours",
    "service_cost",
    "fee_amount",
    "investment_amount",
    "parameter_type",
    "parameter_source",
    "notes",
)

PARAMETER_UNITS: dict[str, str] = {
    "frequency_per_year": "events/year",
    "affected_entities": "entities",
    "hourly_wage": "VND/hour",
    "preparation_time_hours": "hours",
    "travel_time_hours": "hours",
    "service_cost": "VND",
    "fee_amount": "VND",
    "investment_amount": "VND",
}

VALID_SOURCE_TYPES = frozenset({"WORKBOOK_REFERENCE", "DEFAULT_PARAMETER", "USER_SCENARIO"})
UNKNOWN_TOKENS = frozenset({"", "unknown", "n/a", "na", "none", "null", "chưa xác định", "-"})


class ParameterValidationError(ValueError):
    """Raised when a ParameterConfiguration contains invalid, conflicting, or negative values."""


def parse_optional_decimal(raw: Any) -> Optional[Decimal]:
    """Parse numeric cell to Decimal; Unknown/empty -> None (NEVER 0); explicit 0 -> Decimal('0')."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, Decimal):
        if not raw.is_finite():
            raise ParameterValidationError(f"Non-finite Decimal value: {raw!r}")
        return raw
    if isinstance(raw, (int, float)):
        d = Decimal(str(raw))
        if not d.is_finite():
            raise ParameterValidationError(f"Non-finite numeric value: {raw!r}")
        return d
    s = str(raw).strip()
    if s.lower() in UNKNOWN_TOKENS:
        return None
    try:
        d = Decimal(s)
    except InvalidOperation as exc:
        raise ParameterValidationError(f"Invalid decimal parameter value: {raw!r}") from exc
    if not d.is_finite():
        raise ParameterValidationError(f"Non-finite decimal value: {raw!r}")
    return d


def parse_optional_int(raw: Any) -> Optional[int]:
    """Parse integer count (e.g. affected_entities); Unknown/empty -> None (NEVER 1 or 0)."""
    d = parse_optional_decimal(raw)
    if d is None:
        return None
    if d != int(d):
        raise ParameterValidationError(f"Integer parameter cannot be fractional: {raw!r}")
    return int(d)


@dataclass(frozen=True)
class WorkbookParameterRow:
    provision_id: str
    frequency_per_year: Optional[Decimal]
    affected_entities: Optional[int]
    hourly_wage: Optional[Decimal]
    preparation_time_hours: Optional[Decimal]
    travel_time_hours: Optional[Decimal]
    service_cost: Optional[Decimal]
    fee_amount: Optional[Decimal]
    investment_amount: Optional[Decimal]
    parameter_type: Optional[str]
    parameter_source: Optional[str]
    notes: Optional[str]

    def to_target_specs(self, target_uri: str, *, currency: str = "VND") -> list["ParameterValueSpec"]:
        """Convert non-null numeric fields into explicit target_uri-bound ParameterValueSpecs."""
        field_map = {
            "frequency_per_year": self.frequency_per_year,
            "affected_entities": self.affected_entities,
            "hourly_wage": self.hourly_wage,
            "preparation_time_hours": self.preparation_time_hours,
            "travel_time_hours": self.travel_time_hours,
            "service_cost": self.service_cost,
            "fee_amount": self.fee_amount,
            "investment_amount": self.investment_amount,
        }
        specs: list[ParameterValueSpec] = []
        for key, val in field_map.items():
            if val is not None:
                specs.append(
                    ParameterValueSpec(
                        target_uri=target_uri,
                        parameter_key=key,
                        value=val,
                        unit=PARAMETER_UNITS[key],
                        currency=currency if "VND" in PARAMETER_UNITS[key] else None,
                        source_type="WORKBOOK_REFERENCE",
                        parameter_type=self.parameter_type or "Workbook_Row",
                        parameter_source=self.parameter_source or f"Cost_Parameters:{self.provision_id}",
                        notes=self.notes,
                    )
                )
        return specs


class WorkbookParameterLoader:
    """Read-only loader for sheet `Cost_Parameters` in `Legal_Compliance_Dataset_v2.xlsx`."""

    def __init__(
        self,
        workbook_path: Path | str,
        *,
        expected_sha256: Optional[str] = OFFICIAL_DATASET_SHA256,
    ) -> None:
        self.workbook_path = Path(workbook_path)
        if not self.workbook_path.is_file():
            raise FileNotFoundError(f"Workbook not found: {self.workbook_path}")
        self.actual_sha256 = hashlib.sha256(self.workbook_path.read_bytes()).hexdigest().lower()
        if expected_sha256 and self.actual_sha256 != expected_sha256.lower():
            raise ValueError(
                f"Workbook SHA-256 mismatch: expected {expected_sha256}, got {self.actual_sha256}"
            )
        self.rows: dict[str, WorkbookParameterRow] = {}
        self.row_count: int = 0
        self._load()

    def _load(self) -> None:
        wb = openpyxl.load_workbook(self.workbook_path, data_only=True, read_only=True)
        try:
            if "Cost_Parameters" not in wb.sheetnames:
                raise ValueError("Missing sheet 'Cost_Parameters'")
            ws = wb["Cost_Parameters"]
            raw_rows = list(ws.iter_rows(values_only=True))
            if not raw_rows:
                raise ValueError("Empty sheet 'Cost_Parameters'")
            headers = tuple(str(h).strip() if h is not None else "" for h in raw_rows[0])
            if headers != EXPECTED_COST_PARAM_HEADERS:
                raise ValueError(
                    f"Unexpected Cost_Parameters headers: {headers} != {EXPECTED_COST_PARAM_HEADERS}"
                )
            for idx, r in enumerate(raw_rows[1:], start=2):
                if all(v is None for v in r):
                    continue
                d = dict(zip(headers, r))
                pid = str(d["provision_id"]).strip() if d["provision_id"] is not None else ""
                if not pid:
                    raise ValueError(f"Empty provision_id at Cost_Parameters row {idx}")
                if pid in self.rows:
                    raise ValueError(f"Duplicate provision_id in Cost_Parameters: {pid}")
                self.rows[pid] = WorkbookParameterRow(
                    provision_id=pid,
                    frequency_per_year=parse_optional_decimal(d["frequency_per_year"]),
                    affected_entities=parse_optional_int(d["affected_entities"]),
                    hourly_wage=parse_optional_decimal(d["hourly_wage"]),
                    preparation_time_hours=parse_optional_decimal(d["preparation_time_hours"]),
                    travel_time_hours=parse_optional_decimal(d["travel_time_hours"]),
                    service_cost=parse_optional_decimal(d["service_cost"]),
                    fee_amount=parse_optional_decimal(d["fee_amount"]),
                    investment_amount=parse_optional_decimal(d["investment_amount"]),
                    parameter_type=str(d["parameter_type"]).strip() if d["parameter_type"] is not None else None,
                    parameter_source=str(d["parameter_source"]).strip() if d["parameter_source"] is not None else None,
                    notes=str(d["notes"]).strip() if d["notes"] is not None else None,
                )
                self.row_count += 1
        finally:
            wb.close()

    def get(self, provision_id: str) -> Optional[WorkbookParameterRow]:
        return self.rows.get(provision_id)


@dataclass(frozen=True)
class ParameterValueSpec:
    target_uri: str
    parameter_key: str
    value: Decimal | int
    unit: str
    source_type: str  # WORKBOOK_REFERENCE | DEFAULT_PARAMETER | USER_SCENARIO
    parameter_source: str
    parameter_type: str = "Configured"
    currency: Optional[str] = None
    notes: Optional[str] = None


@dataclass(frozen=True)
class ParameterConfiguration:
    config_id: str
    version_id: str
    currency: str = "VND"
    values: tuple[ParameterValueSpec, ...] = ()
    allocation_rules: dict[str, dict[str, Any]] = field(default_factory=dict)
    description: str = ""

    def lookup(self, target_uri: str, parameter_key: str) -> Optional[ParameterValueSpec]:
        for spec in self.values:
            if spec.target_uri == target_uri and spec.parameter_key == parameter_key:
                return spec
        return None

    def values_for_target(self, target_uri: str) -> dict[str, ParameterValueSpec]:
        return {s.parameter_key: s for s in self.values if s.target_uri == target_uri}


def validate_parameter_configuration(config: ParameterConfiguration) -> list[str]:
    """Validate units, non-negativity, currency consistency, and conflict-free target bindings."""
    warnings: list[str] = []
    seen: dict[tuple[str, str], ParameterValueSpec] = {}

    for spec in config.values:
        if spec.parameter_key not in PARAMETER_UNITS:
            raise ParameterValidationError(f"Unsupported parameter_key: {spec.parameter_key!r}")
        if spec.source_type not in VALID_SOURCE_TYPES:
            raise ParameterValidationError(f"Invalid source_type: {spec.source_type!r}")
        expected_unit = PARAMETER_UNITS[spec.parameter_key]
        if spec.unit != expected_unit:
            raise ParameterValidationError(
                f"Unit mismatch for {spec.parameter_key} on {spec.target_uri}: "
                f"expected {expected_unit!r}, got {spec.unit!r}"
            )
        if "VND" in expected_unit and spec.currency and spec.currency != config.currency:
            raise ParameterValidationError(
                f"Currency mismatch for {spec.parameter_key}: expected {config.currency!r}, got {spec.currency!r}"
            )
        if not spec.parameter_source or not spec.parameter_source.strip():
            warnings.append(f"MISSING_SOURCE:{spec.target_uri}:{spec.parameter_key}")

        if spec.parameter_key == "affected_entities":
            if not isinstance(spec.value, int) or isinstance(spec.value, bool) or spec.value < 0:
                raise ParameterValidationError(
                    f"affected_entities must be non-negative int, got {spec.value!r}"
                )
        else:
            d = parse_optional_decimal(spec.value)
            if d is None or d < 0:
                raise ParameterValidationError(
                    f"Parameter {spec.parameter_key} on {spec.target_uri} must be finite >= 0, got {spec.value!r}"
                )

        pair = (spec.target_uri, spec.parameter_key)
        if pair in seen:
            prev = seen[pair]
            if prev.value != spec.value:
                raise ParameterValidationError(
                    f"Conflicting parameter values for {pair}: {prev.value!r} vs {spec.value!r}"
                )
        else:
            seen[pair] = spec

    return warnings
