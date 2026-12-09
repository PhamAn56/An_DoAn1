"""Normalized Extraction Contract Validator (Task 10 input boundary).

Distinguishes:
1. LLM Output Schema (raw JSON from Gemini, without backend-assigned obligation_id).
2. Normalized Extraction Contract (backend envelope with metadata, obligation_id,
   validation_status, source_text_hash, and Controlled Vocabulary checks).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Optional

from src.extraction.schema import (
    ACTOR_ROLES,
    ControlledVocabulary,
    VALIDATION_STATUSES,
    load_controlled_vocabulary,
)
def _normalize_ws(text: str) -> str:
    return " ".join(text.split()).lower()

REQUIRED_METADATA_FIELDS = (
    "document_id",
    "version_id",
    "provision_id",
    "provision_code",
    "legal_reference",
    "provision_status",
    "analysis_run_id",
    "extraction_run_id",
    "prompt_version",
    "schema_version",
    "source_text_hash",
)


class NormalizedContractError(ValueError):
    """Raised when a normalized extraction record violates the Task 10 input contract."""


@dataclass(frozen=True)
class ContractCheckResult:
    valid: bool
    errors: tuple[str, ...]
    warnings: tuple[str, ...]


class NormalizedExtractionValidator:
    """Validates normalized extraction envelopes before Draft KG construction."""

    def __init__(self, vocab: Optional[ControlledVocabulary] = None) -> None:
        self.vocab = vocab or load_controlled_vocabulary()
        self._subjects = set(self.vocab.subjects)
        self._actions = set(self.vocab.actions)
        self._frequencies = set(self.vocab.frequencies)
        self._forbidden_costs = set(self.vocab.forbidden_cost_classes)

    def validate_record(
        self,
        record: dict[str, Any],
        *,
        expected_version_id: Optional[str] = None,
        source_text: Optional[str] = None,
        seen_obligation_ids: Optional[set[str]] = None,
    ) -> ContractCheckResult:
        errors: list[str] = []
        warnings: list[str] = []

        if not isinstance(record, dict):
            return ContractCheckResult(False, ("Record must be a JSON object",), ())

        meta = record.get("metadata")
        if not isinstance(meta, dict):
            return ContractCheckResult(False, ("Missing or invalid 'metadata' object",), ())

        for field in REQUIRED_METADATA_FIELDS:
            val = meta.get(field)
            if not isinstance(val, str) or not val.strip():
                errors.append(f"MISSING_OR_EMPTY_METADATA: {field}")

        if expected_version_id and meta.get("version_id") != expected_version_id:
            errors.append(
                f"VERSION_MISMATCH: expected {expected_version_id!r}, got {meta.get('version_id')!r}"
            )

        status = record.get("validation_status")
        if status not in VALIDATION_STATUSES:
            errors.append(f"INVALID_VALIDATION_STATUS: {status!r}")

        ext = record.get("extraction")
        if status == "FAILED":
            if ext is not None:
                warnings.append("FAILED_RECORD_HAS_EXTRACTION_PAYLOAD")
            return ContractCheckResult(len(errors) == 0, tuple(errors), tuple(warnings))

        if not isinstance(ext, dict):
            errors.append("MISSING_EXTRACTION_PAYLOAD_FOR_NON_FAILED_RECORD")
            return ContractCheckResult(False, tuple(errors), tuple(warnings))

        if "cost_types" in ext:
            errors.append("FORBIDDEN_PREASSIGNED_COST_TYPES")

        obligations = ext.get("obligations")
        if not isinstance(obligations, list):
            errors.append("MISSING_OBLIGATIONS_LIST")
            return ContractCheckResult(False, tuple(errors), tuple(warnings))

        src_norm = _normalize_ws(source_text) if source_text else None
        for idx, ob in enumerate(obligations):
            if not isinstance(ob, dict):
                errors.append(f"OBLIGATION_NOT_OBJECT[{idx}]")
                continue

            obl_id = ob.get("obligation_id")
            if not isinstance(obl_id, str) or not obl_id.strip():
                errors.append(f"MISSING_OBLIGATION_ID[{idx}]")
            elif seen_obligation_ids is not None:
                if obl_id in seen_obligation_ids:
                    errors.append(f"DUPLICATE_OBLIGATION_ID: {obl_id}")
                else:
                    seen_obligation_ids.add(obl_id)

            if "cost_types" in ob or "cost_component_class" in ob:
                errors.append(f"FORBIDDEN_COST_CLASS_IN_OBLIGATION[{obl_id or idx}]")

            role = ob.get("actor_role")
            if role is not None and role not in ACTOR_ROLES:
                errors.append(f"INVALID_ACTOR_ROLE[{obl_id or idx}]: {role!r}")

            for s_idx, subj in enumerate(ob.get("subjects") or []):
                std = subj.get("standard") if isinstance(subj, dict) else None
                if std is not None and std not in self._subjects:
                    errors.append(f"INVALID_SUBJECT_CV[{obl_id or idx}][{s_idx}]: {std!r}")

            for a_idx, act in enumerate(ob.get("actions") or []):
                std = act.get("standard") if isinstance(act, dict) else None
                if std is not None and std not in self._actions:
                    errors.append(f"INVALID_ACTION_CV[{obl_id or idx}][{a_idx}]: {std!r}")

            freq_std = ob.get("frequency_standard")
            if freq_std is not None and freq_std not in self._frequencies:
                errors.append(f"INVALID_FREQUENCY_CV[{obl_id or idx}]: {freq_std!r}")

            fee = ob.get("official_fee_vnd")
            if fee is not None:
                if not isinstance(fee, (int, float)) or isinstance(fee, bool) or fee <= 0:
                    errors.append(f"INVALID_OFFICIAL_FEE_VND[{obl_id or idx}]: {fee!r}")

            ev = ob.get("evidence_text")
            if not isinstance(ev, str) or not ev.strip():
                errors.append(f"MISSING_EVIDENCE_TEXT[{obl_id or idx}]")
            elif src_norm is not None and _normalize_ws(ev) not in src_norm:
                errors.append(f"EVIDENCE_NOT_GROUNDED[{obl_id or idx}]")

        return ContractCheckResult(len(errors) == 0, tuple(errors), tuple(warnings))


def validate_normalized_batch(
    records: Iterable[dict[str, Any]],
    *,
    expected_version_id: Optional[str] = None,
    source_texts_by_provision: Optional[dict[str, str]] = None,
    vocab: Optional[ControlledVocabulary] = None,
) -> list[ContractCheckResult]:
    """Validate an entire single-version batch, enforcing unique obligation_id across records."""
    validator = NormalizedExtractionValidator(vocab=vocab)
    seen_ids: set[str] = set()
    results: list[ContractCheckResult] = []
    for rec in records:
        pid = (rec.get("metadata") or {}).get("provision_id")
        src = source_texts_by_provision.get(pid) if (source_texts_by_provision and pid) else None
        res = validator.validate_record(
            rec,
            expected_version_id=expected_version_id,
            source_text=src,
            seen_obligation_ids=seen_ids,
        )
        if not res.valid:
            raise NormalizedContractError(
                f"Contract validation failed for {pid!r}: {'; '.join(res.errors)}"
            )
        results.append(res)
    return results
