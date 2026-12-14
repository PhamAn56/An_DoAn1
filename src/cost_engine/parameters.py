"""Cost Parameter Loader, Target-URI Binding, and Strict Decimal Validator (Task 12).

Reads sheet `Cost_Parameters` (56 rows) from `Legal_Compliance_Dataset_v2.xlsx`
without mutating the workbook. Preserves `Unknown` / empty as `None` (distinct
from explicit numeric `0`), validates units/currency/conflicts/allocation rules,
deep-freezes configuration snapshots, and mirrors Phase 1 ERD
`ParameterConfiguration` + `ParameterValue(target_uri, parameter_key)`.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping, Optional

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

VALID_SOURCE_TYPES = frozenset({"WORKBOOK_REFERENCE", "DEFAULT_PARAMETER", "USER_SCENARIO", "KG_ASSERTED"})
VALID_ALLOCATION_METHODS = frozenset({
    "SHARED_PREPARATION_ONLY",
    "PROPORTIONAL_SPLIT",
    "FULL_ASSIGNED_WITH_BASIS",
})
UNKNOWN_TOKENS = frozenset({"", "unknown", "n/a", "na", "none", "null", "chưa xác định", "-"})


class ParameterValidationError(ValueError):
    """Raised when a ParameterConfiguration contains invalid, conflicting, or negative values."""


def _deep_freeze(obj: Any) -> Any:
    """Recursively freeze dicts/lists so callers cannot mutate configuration after creation."""
    if isinstance(obj, Mapping):
        return MappingProxyType({k: _deep_freeze(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return tuple(_deep_freeze(v) for v in obj)
    return copy.deepcopy(obj)


def _to_jsonable(obj: Any) -> Any:
    if isinstance(obj, Mapping):
        return {str(k): _to_jsonable(v) for k, v in sorted(obj.items(), key=lambda kv: str(kv[0]))}
    if isinstance(obj, (list, tuple)):
        return [_to_jsonable(v) for v in obj]
    if isinstance(obj, Decimal):
        return str(obj)
    return obj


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
    source_type: str  # WORKBOOK_REFERENCE | DEFAULT_PARAMETER | USER_SCENARIO | KG_ASSERTED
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
    allocation_rules: Mapping[str, Any] = field(default_factory=dict)
    description: str = ""

    def __post_init__(self) -> None:
        # P05: Deep-freeze values & allocation_rules so external mutations cannot alter config state
        object.__setattr__(self, "values", tuple(self.values))
        object.__setattr__(self, "allocation_rules", _deep_freeze(self.allocation_rules or {}))

    def lookup(self, target_uri: str, parameter_key: str) -> Optional[ParameterValueSpec]:
        for spec in self.values:
            if spec.target_uri == target_uri and spec.parameter_key == parameter_key:
                return spec
        return None

    def values_for_target(self, target_uri: str) -> dict[str, ParameterValueSpec]:
        return {s.parameter_key: s for s in self.values if s.target_uri == target_uri}

    def to_canonical_snapshot(self) -> tuple[dict[str, Any], str]:
        """Return deterministic canonical snapshot dict and its SHA-256 hash."""
        snap = {
            "config_id": self.config_id,
            "version_id": self.version_id,
            "currency": self.currency,
            "description": self.description,
            "values": [
                {
                    "target_uri": s.target_uri,
                    "parameter_key": s.parameter_key,
                    "value": str(s.value),
                    "unit": s.unit,
                    "currency": s.currency,
                    "source_type": s.source_type,
                    "parameter_type": s.parameter_type,
                    "parameter_source": s.parameter_source,
                    "notes": s.notes,
                }
                for s in sorted(self.values, key=lambda x: (x.target_uri, x.parameter_key))
            ],
            "allocation_rules": _to_jsonable(self.allocation_rules),
        }
        digest = hashlib.sha256(
            json.dumps(snap, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest().lower()
        return snap, digest


def is_valid_approved_allocation_rule(component_uri: str, rule: Any) -> tuple[bool, str]:
    """P04: Validate content, target, method, basis, and approval of an allocation rule."""
    if not isinstance(rule, Mapping) or not rule:
        return False, "Allocation rule must be a non-empty mapping"
    if rule.get("approved") is not True:
        return False, "Allocation rule is not explicitly approved (approved != True)"
    method = rule.get("method")
    if method not in VALID_ALLOCATION_METHODS:
        return False, f"Invalid allocation method: {method!r}"
    basis = rule.get("basis")
    if not isinstance(basis, str) or not basis.strip():
        return False, "Allocation rule missing non-empty 'basis'"
    target = rule.get("target_component_uri")
    if target != component_uri:
        return False, f"Allocation rule target_component_uri {target!r} != {component_uri!r}"
    if method == "PROPORTIONAL_SPLIT":
        share = parse_optional_decimal(rule.get("share"))
        if share is None or share <= 0 or share > 1:
            return False, f"PROPORTIONAL_SPLIT requires 0 < share <= 1, got {rule.get('share')!r}"
    return True, "OK"


def validate_parameter_configuration(config: ParameterConfiguration) -> list[str]:
    """Validate units, non-negativity, currency consistency, allocation rules, and conflicts."""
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
        # P06: Reject currency contradicting VND unit
        if "VND" in expected_unit:
            if config.currency != "VND":
                raise ParameterValidationError(
                    f"Config currency {config.currency!r} conflicts with VND unit {expected_unit!r}"
                )
            if spec.currency and spec.currency != config.currency:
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

    # P04: Validate allocation_rules structure (do not silently accept empty/malformed dicts)
    for comp_uri, rule in config.allocation_rules.items():
        ok, reason = is_valid_approved_allocation_rule(comp_uri, rule)
        if not ok:
            warnings.append(f"INVALID_OR_UNAPPROVED_ALLOCATION_RULE:{comp_uri}:{reason}")

    return warnings
