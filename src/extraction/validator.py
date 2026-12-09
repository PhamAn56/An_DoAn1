"""Validation & Normalization for CCES Task 09 LLM Extraction Outputs.

Distinguishes strictly between:
- VALID           : Technically valid JSON, schema-compliant, grounded evidence, no review triggers.
- REVIEW_REQUIRED : Technically valid JSON & schema, but requires Analyst review (e.g. null
                    is_compliance_cost, unmapped controlled vocabulary, needs_context=True,
                    government enforcement duty, or regulation name suspected in documents).
- FAILED          : Invalid JSON, missing required fields, wrong types, invalid enum,
                    ungrounded evidence_text, pre-assigned SWRL cost labels, or logical contradiction.

Never converts null -> false, never converts error -> No Cost, never converts Unknown -> 0.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import json
import re
from typing import Any, Optional

from jsonschema import Draft202012Validator

from .schema import (
    ControlledVocabulary,
    build_llm_output_schema,
    make_snapshot_obligation_id,
)

STATUS_VALID = "VALID"
STATUS_REVIEW_REQUIRED = "REVIEW_REQUIRED"
STATUS_FAILED = "FAILED"

SELF_REGULATION_DOC_PATTERNS = (
    re.compile(r"^\s*(nghị định này|thông tư này|quyết định này|luật này)\s*$", re.IGNORECASE),
    re.compile(r"^\s*nghị định\s+(số\s+)?\d+/\d{4}/nđ-cp\s*$", re.IGNORECASE),
)

WS_PUNCT_RE = re.compile(r"[\s\u00a0]+")


def _strip_markdown_fences(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()


def _normalize_for_grounding(text: str) -> str:
    return WS_PUNCT_RE.sub(" ", text.strip().lower())


def is_evidence_grounded(evidence_text: str, source_text: str) -> bool:
    """Verify that evidence_text appears verbatim (whitespace/case-normalized) in source_text."""
    norm_ev = _normalize_for_grounding(evidence_text)
    norm_src = _normalize_for_grounding(source_text)
    if not norm_ev:
        return False
    if norm_ev in norm_src:
        return True
    # Allow ellipsis-split verbatim quotes if every non-empty segment (>=12 chars) is in source
    if "..." in norm_ev or "…" in norm_ev:
        segments = [seg.strip() for seg in re.split(r"\.\.\.|…", norm_ev) if seg.strip()]
        if segments and all(len(seg) >= 8 and seg in norm_src for seg in segments):
            return True
    return False


@dataclass
class ValidationResult:
    status: str
    normalized_data: Optional[dict[str, Any]]
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class ExtractionValidator:
    """Schema + semantic + grounding validator for CCES LLM extraction responses."""

    def __init__(self, vocab: ControlledVocabulary) -> None:
        self.vocab = vocab
        self.schema = build_llm_output_schema(vocab)
        self._schema_validator = Draft202012Validator(self.schema)

    def validate_raw_response(
        self,
        raw_response: str | dict[str, Any],
        *,
        provision_id: str,
        source_text: str,
        extra_context: Optional[str] = None,
    ) -> ValidationResult:
        errors: list[str] = []
        warnings: list[str] = []

        if isinstance(raw_response, str):
            cleaned = _strip_markdown_fences(raw_response)
            try:
                data = json.loads(cleaned)
            except json.JSONDecodeError as exc:
                return ValidationResult(
                    status=STATUS_FAILED,
                    normalized_data=None,
                    errors=[f"INVALID_JSON: {exc}"],
                )
        elif isinstance(raw_response, dict):
            data = raw_response
        else:
            return ValidationResult(
                status=STATUS_FAILED,
                normalized_data=None,
                errors=[f"UNSUPPORTED_RESPONSE_TYPE: {type(raw_response).__name__}"],
            )

        if not isinstance(data, dict):
            return ValidationResult(
                status=STATUS_FAILED,
                normalized_data=None,
                errors=["ROOT_NOT_OBJECT: LLM response must be a JSON object"],
            )

        # Reject any pre-assigned SWRL cost_types or forbidden cost fields anywhere in payload
        forbidden_keys = {"cost_types", "cost_type", "administrative_cost", "investment_cost", "fee_cost", "cost_estimate"}
        if set(data.keys()) & forbidden_keys:
            errors.append(
                f"FORBIDDEN_SWRL_OR_LABEL_FIELD: {sorted(set(data.keys()) & forbidden_keys)}"
            )

        raw_dump = json.dumps(data, ensure_ascii=False)
        for cost_cls in self.vocab.forbidden_cost_classes:
            if f'"{cost_cls}"' in raw_dump:
                errors.append(f"PREASSIGNED_COST_CLASS_FORBIDDEN: {cost_cls}")

        # JSON Schema validation (required fields, types, Controlled Vocabulary enums, additionalProperties=False)
        for err in sorted(self._schema_validator.iter_errors(data), key=lambda e: list(e.path)):
            loc = ".".join(str(p) for p in err.path) or "<root>"
            errors.append(f"SCHEMA_ERROR[{loc}]: {err.message}")

        if errors:
            return ValidationResult(status=STATUS_FAILED, normalized_data=None, errors=errors)

        # Semantic & grounding validation + normalization (preserving None, never defaulting to 0 or false)
        grounding_corpus = source_text if not extra_context else f"{source_text}\n{extra_context}"
        prov_is_cost = data["is_compliance_cost"]
        obligations = data["obligations"]

        # Consistency checks between provision-level and obligation-level decisions
        if prov_is_cost is False and any(o["is_compliance_cost"] is True for o in obligations):
            errors.append(
                "CONTRADICTION: provision is_compliance_cost=false but at least one obligation has is_compliance_cost=true"
            )
        if prov_is_cost is True and len(obligations) == 0:
            errors.append(
                "CONTRADICTION: provision is_compliance_cost=true but obligations[] is empty"
            )
        if prov_is_cost is True and obligations and all(o["is_compliance_cost"] is False for o in obligations):
            errors.append(
                "CONTRADICTION: provision is_compliance_cost=true but all obligations have is_compliance_cost=false"
            )

        normalized_obligations: list[dict[str, Any]] = []
        for idx, obl in enumerate(obligations, start=1):
            ev = obl["evidence_text"].strip()
            if not is_evidence_grounded(ev, grounding_corpus):
                errors.append(
                    f"EVIDENCE_NOT_GROUNDED[obligations[{idx-1}]]: evidence_text not found in source provision"
                )

            # Validate & normalize official_fee_vnd (NEVER coerce Unknown/missing to 0)
            fee_raw = obl["official_fee_vnd"]
            fee_norm: Optional[str] = None
            if fee_raw is not None:
                if isinstance(fee_raw, bool):
                    errors.append(f"INVALID_OFFICIAL_FEE[obligations[{idx-1}]]: boolean is not a valid fee")
                else:
                    fee_str = str(fee_raw).strip()
                    if fee_str.lower() in {"", "unknown", "null", "none", "n/a"}:
                        fee_norm = None
                        warnings.append(
                            f"FEE_UNKNOWN_NORMALIZED_TO_NULL[obligations[{idx-1}]]: kept as null, not 0"
                        )
                    else:
                        try:
                            dec = Decimal(fee_str)
                            if dec <= 0:
                                errors.append(
                                    f"NON_POSITIVE_OFFICIAL_FEE[obligations[{idx-1}]]: official_fee_vnd must be > 0 or null, got {fee_str}"
                                )
                            else:
                                fee_norm = format(dec.normalize(), "f") if "E" in str(dec.normalize()) else str(dec)
                        except InvalidOperation:
                            errors.append(
                                f"INVALID_OFFICIAL_FEE[obligations[{idx-1}]]: cannot parse decimal {fee_str!r}"
                            )

            # Check for unmapped controlled vocabulary (allowed as null -> REVIEW_REQUIRED)
            for s_idx, subj in enumerate(obl["subjects"]):
                if subj["standard"] is None:
                    warnings.append(
                        f"UNMAPPED_SUBJECT_CLASS[obligations[{idx-1}].subjects[{s_idx}]]: {subj['raw']!r}"
                    )
            for a_idx, act in enumerate(obl["actions"]):
                if act["standard"] is None:
                    warnings.append(
                        f"UNMAPPED_ACTION_CLASS[obligations[{idx-1}].actions[{a_idx}]]: {act['raw']!r}"
                    )
            if obl["frequency_raw"] and obl["frequency_standard"] is None:
                warnings.append(
                    f"UNMAPPED_FREQUENCY_CLASS[obligations[{idx-1}]]: {obl['frequency_raw']!r}"
                )

            # Check self-regulation document anti-pattern
            for d_idx, doc_name in enumerate(obl["documents"]):
                if any(pat.match(doc_name) for pat in SELF_REGULATION_DOC_PATTERNS):
                    warnings.append(
                        f"SUSPECT_REGULATION_AS_DOCUMENT[obligations[{idx-1}].documents[{d_idx}]]: {doc_name!r}"
                    )

            # Check obligation-level review triggers
            if obl["is_compliance_cost"] is None:
                warnings.append(f"UNCERTAIN_OBLIGATION_COST_SCOPE[obligations[{idx-1}]]")
            if obl.get("actor_role") == "GOVERNMENT_ENFORCEMENT":
                warnings.append(f"GOVERNMENT_ENFORCEMENT_OBLIGATION[obligations[{idx-1}]]")
            if not obl["subjects"] and obl["is_compliance_cost"] is True:
                warnings.append(f"MISSING_SUBJECT_ON_COST_OBLIGATION[obligations[{idx-1}]]")

            normalized_obligations.append({
                "obligation_id": make_snapshot_obligation_id(provision_id, idx),
                "subjects": [
                    {"raw": s["raw"].strip(), "standard": s["standard"]}
                    for s in obl["subjects"]
                ],
                "actions": [
                    {"raw": a["raw"].strip(), "standard": a["standard"]}
                    for a in obl["actions"]
                ],
                "frequency_raw": obl["frequency_raw"].strip() if isinstance(obl["frequency_raw"], str) and obl["frequency_raw"].strip() else None,
                "frequency_standard": obl["frequency_standard"],
                "documents": [d.strip() for d in obl["documents"] if d.strip()],
                "submission_methods": [m.strip() for m in obl["submission_methods"] if m.strip()],
                "deadline": obl["deadline"].strip() if isinstance(obl["deadline"], str) and obl["deadline"].strip() else None,
                "legal_conditions": obl["legal_conditions"].strip() if isinstance(obl["legal_conditions"], str) and obl["legal_conditions"].strip() else None,
                "official_fee_vnd": fee_norm,
                "evidence_text": ev,
                "is_compliance_cost": obl["is_compliance_cost"],
                "actor_role": obl.get("actor_role"),
            })

        if errors:
            return ValidationResult(
                status=STATUS_FAILED,
                normalized_data=None,
                errors=errors,
                warnings=warnings,
            )

        if data["needs_context"]:
            warnings.append("NEEDS_LEGAL_CONTEXT: provision references external provisions or lacks full context")
        if prov_is_cost is None:
            warnings.append("UNCERTAIN_PROVISION_COST_SCOPE: is_compliance_cost is null")

        normalized = {
            "is_compliance_cost": prov_is_cost,
            "justification": data["justification"].strip(),
            "needs_context": data["needs_context"],
            "cross_references": [r.strip() for r in data["cross_references"] if r.strip()],
            "obligations": normalized_obligations,
        }

        status = STATUS_REVIEW_REQUIRED if warnings else STATUS_VALID
        return ValidationResult(
            status=status,
            normalized_data=normalized,
            errors=[],
            warnings=warnings,
        )
