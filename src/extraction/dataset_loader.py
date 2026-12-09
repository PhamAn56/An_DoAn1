"""Stage 1 Dataset Loader for Legal_Compliance_Dataset_v2.xlsx.

Reads Legal_Documents and Legal_Provisions directly from the official workbook
without modifying it and WITHOUT exposing Data_Annotation or Cost_Parameters
to the extraction pipeline (strict anti-label-leakage boundary).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import re
from pathlib import Path
from typing import Iterable, Optional

import openpyxl

OFFICIAL_DATASET_SHA256 = "00666de1721c65d73892851f0dc1da8c2bbd0e851ff3995ed840d2a05e0cf51b"

REQUIRED_SHEETS = ("Legal_Documents", "Legal_Provisions", "Data_Annotation", "Cost_Parameters")
REQUIRED_DOC_COLUMNS = (
    "document_id",
    "document_number",
    "document_title",
    "issued_date",
    "effective_date",
    "legal_status",
    "legal_relationship",
    "source_url",
)
REQUIRED_PROV_COLUMNS = (
    "provision_id",
    "document_id",
    "version_id",
    "provision_code",
    "provision_text",
    "change_type",
    "related_provision_id",
    "legal_reference",
    "provision_status",
)

# Forbidden annotation/parameter fields that must NEVER be attached to extraction inputs
FORBIDDEN_ANNOTATION_FIELDS = frozenset({
    "administrative_cost",
    "investment_cost",
    "fee_cost",
    "is_compliance_cost",
    "justification",
    "subjects",
    "actions",
    "frequency",
    "document",
    "submission_methods",
    "deadline",
    "review_status",
    "include_in_cost_calculation",
    "legal_conditions",
    "action_relationships",
    "fee_amount",
    "investment_amount",
    "hourly_wage",
})

CROSS_REF_PATTERN = re.compile(
    r"(theo quy định tại|dẫn chiếu|quy định tại\s+(?:điểm|khoản|Điều)|thực hiện theo\s+(?:điểm|khoản|Điều))",
    flags=re.IGNORECASE,
)


class DatasetIntegrityError(ValueError):
    """Raised when workbook hash, sheets, headers, IDs, or foreign keys fail validation."""


def _clean_cell(val) -> Optional[str]:
    if val is None:
        return None
    text = str(val).strip()
    if not text or text.lower() in {"nan", "none", "unknown"}:
        return None
    return text


def compute_file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().lower()


def compute_text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest().lower()


@dataclass(frozen=True)
class LegalDocumentRecord:
    document_id: str
    document_number: str
    document_title: str
    issued_date: Optional[str]
    effective_date: Optional[str]
    legal_status: str
    legal_relationship: Optional[str]
    source_url: Optional[str]

    @property
    def is_reference_only(self) -> bool:
        return self.legal_status.strip().lower() == "reference_consolidated"


@dataclass(frozen=True)
class LegalProvisionRecord:
    provision_id: str
    document_id: str
    version_id: str
    provision_code: str
    provision_text: str
    change_type: Optional[str]
    related_provision_id: Optional[str]
    legal_reference: Optional[str]
    provision_status: str
    source_text_hash: str
    context_notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def is_active(self) -> bool:
        return self.provision_status.strip().lower() == "active"

    @property
    def is_repealed(self) -> bool:
        return self.provision_status.strip().lower() == "repealed"

    def to_extraction_input(self) -> dict:
        """Return ONLY source legal fields safe for LLM input (zero label leakage)."""
        return {
            "document_id": self.document_id,
            "version_id": self.version_id,
            "provision_id": self.provision_id,
            "provision_code": self.provision_code,
            "provision_text": self.provision_text,
            "legal_reference": self.legal_reference,
            "provision_status": self.provision_status,
            "source_text_hash": self.source_text_hash,
            "context_notes": list(self.context_notes),
        }


class DatasetLoader:
    """Read-only loader & validator for the CCES 4-sheet workbook."""

    def __init__(
        self,
        workbook_path: Path | str,
        expected_sha256: Optional[str] = OFFICIAL_DATASET_SHA256,
        long_provision_threshold: int = 1200,
    ) -> None:
        self.workbook_path = Path(workbook_path)
        self.expected_sha256 = expected_sha256.lower() if expected_sha256 else None
        self.long_provision_threshold = long_provision_threshold
        self.actual_sha256: str = ""
        self.sheet_counts: dict[str, int] = {}
        self.documents: dict[str, LegalDocumentRecord] = {}
        self.provisions: dict[str, LegalProvisionRecord] = {}
        self._load()

    def _load(self) -> None:
        if not self.workbook_path.is_file():
            raise DatasetIntegrityError(f"Workbook not found: {self.workbook_path}")

        self.actual_sha256 = compute_file_sha256(self.workbook_path)
        if self.expected_sha256 and self.actual_sha256 != self.expected_sha256:
            raise DatasetIntegrityError(
                f"Workbook SHA-256 mismatch: expected {self.expected_sha256}, got {self.actual_sha256}"
            )

        wb = openpyxl.load_workbook(self.workbook_path, read_only=True, data_only=True)
        try:
            missing_sheets = [s for s in REQUIRED_SHEETS if s not in wb.sheetnames]
            if missing_sheets:
                raise DatasetIntegrityError(f"Missing required sheet(s): {missing_sheets}")

            for sheet_name in REQUIRED_SHEETS:
                ws = wb[sheet_name]
                rows = list(ws.iter_rows(values_only=True))
                non_empty = [r for r in rows[1:] if any(cell is not None and str(cell).strip() != "" for cell in r)]
                self.sheet_counts[sheet_name] = len(non_empty)

            self._load_documents(wb["Legal_Documents"])
            self._load_provisions(wb["Legal_Provisions"])
        finally:
            wb.close()

    def _load_documents(self, ws) -> None:
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            raise DatasetIntegrityError("Legal_Documents sheet is empty")
        header = [str(c).strip() if c is not None else "" for c in rows[0]]
        missing = [c for c in REQUIRED_DOC_COLUMNS if c not in header]
        if missing:
            raise DatasetIntegrityError(f"Legal_Documents missing columns: {missing}")

        for row_idx, raw_row in enumerate(rows[1:], start=2):
            if not any(cell is not None and str(cell).strip() != "" for cell in raw_row):
                continue
            row = dict(zip(header, raw_row))
            doc_id = _clean_cell(row.get("document_id"))
            if not doc_id:
                raise DatasetIntegrityError(f"Legal_Documents row {row_idx} missing document_id")
            if doc_id in self.documents:
                raise DatasetIntegrityError(f"Duplicate document_id in Legal_Documents: {doc_id}")
            self.documents[doc_id] = LegalDocumentRecord(
                document_id=doc_id,
                document_number=_clean_cell(row.get("document_number")) or "",
                document_title=_clean_cell(row.get("document_title")) or "",
                issued_date=_clean_cell(row.get("issued_date")),
                effective_date=_clean_cell(row.get("effective_date")),
                legal_status=_clean_cell(row.get("legal_status")) or "Unknown",
                legal_relationship=_clean_cell(row.get("legal_relationship")),
                source_url=_clean_cell(row.get("source_url")),
            )

    def _load_provisions(self, ws) -> None:
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            raise DatasetIntegrityError("Legal_Provisions sheet is empty")
        header = [str(c).strip() if c is not None else "" for c in rows[0]]
        missing = [c for c in REQUIRED_PROV_COLUMNS if c not in header]
        if missing:
            raise DatasetIntegrityError(f"Legal_Provisions missing columns: {missing}")

        for row_idx, raw_row in enumerate(rows[1:], start=2):
            if not any(cell is not None and str(cell).strip() != "" for cell in raw_row):
                continue
            row = dict(zip(header, raw_row))
            prov_id = _clean_cell(row.get("provision_id"))
            doc_id = _clean_cell(row.get("document_id"))
            version_id = _clean_cell(row.get("version_id"))
            prov_code = _clean_cell(row.get("provision_code"))
            # Preserve exact source text without stripping internal structure
            raw_text = row.get("provision_text")
            prov_text = str(raw_text).strip() if raw_text is not None else ""

            if not prov_id:
                raise DatasetIntegrityError(f"Legal_Provisions row {row_idx} missing provision_id")
            if prov_id in self.provisions:
                raise DatasetIntegrityError(f"Duplicate provision_id in Legal_Provisions: {prov_id}")
            if not doc_id or doc_id not in self.documents:
                raise DatasetIntegrityError(
                    f"Provision {prov_id} references unknown document_id: {doc_id!r}"
                )
            if not version_id:
                raise DatasetIntegrityError(f"Provision {prov_id} missing version_id")
            if not prov_text:
                raise DatasetIntegrityError(f"Provision {prov_id} has empty provision_text")

            legal_ref = _clean_cell(row.get("legal_reference"))
            prov_status = _clean_cell(row.get("provision_status")) or "Unknown"

            notes: list[str] = []
            if len(prov_text) > self.long_provision_threshold:
                notes.append(f"LONG_PROVISION:{len(prov_text)}_chars")
            if CROSS_REF_PATTERN.search(prov_text):
                notes.append("CONTAINS_CROSS_REFERENCE")
            if legal_ref and "REVIEW:" in legal_ref:
                notes.append("SOURCE_TEXT_MARKED_ABBREVIATED_REVIEW")
            if prov_status.lower() == "repealed":
                notes.append("PROVISION_REPEALED")

            self.provisions[prov_id] = LegalProvisionRecord(
                provision_id=prov_id,
                document_id=doc_id,
                version_id=version_id,
                provision_code=prov_code or "",
                provision_text=prov_text,
                change_type=_clean_cell(row.get("change_type")),
                related_provision_id=_clean_cell(row.get("related_provision_id")),
                legal_reference=legal_ref,
                provision_status=prov_status,
                source_text_hash=compute_text_sha256(prov_text),
                context_notes=tuple(notes),
            )

    def list_documents(self, include_reference: bool = True) -> list[LegalDocumentRecord]:
        docs = list(self.documents.values())
        if not include_reference:
            docs = [d for d in docs if not d.is_reference_only]
        return docs

    def list_versions(self) -> list[str]:
        return sorted({p.version_id for p in self.provisions.values()})

    def get_provision(self, provision_id: str) -> LegalProvisionRecord:
        if provision_id not in self.provisions:
            raise KeyError(f"Unknown provision_id: {provision_id}")
        return self.provisions[provision_id]

    def select_provisions(
        self,
        *,
        version_id: Optional[str] = None,
        document_id: Optional[str] = None,
        provision_ids: Optional[Iterable[str]] = None,
        include_repealed: bool = False,
        allow_multi_version: bool = False,
    ) -> list[LegalProvisionRecord]:
        """Select provisions while enforcing single-version AnalysisRun scoping by default."""
        if version_id is None and provision_ids is None:
            raise ValueError(
                "Must specify version_id (single-version AnalysisRun scope) or explicit provision_ids."
            )

        if provision_ids is not None:
            selected = [self.get_provision(pid) for pid in provision_ids]
            if version_id is not None:
                selected = [p for p in selected if p.version_id == version_id]
        else:
            selected = [p for p in self.provisions.values() if p.version_id == version_id]

        if document_id is not None:
            if document_id not in self.documents:
                raise KeyError(f"Unknown document_id: {document_id}")
            selected = [p for p in selected if p.document_id == document_id]

        if not include_repealed:
            selected = [p for p in selected if p.is_active]

        versions_found = {p.version_id for p in selected}
        if len(versions_found) > 1 and not allow_multi_version:
            raise ValueError(
                f"Multi-version scope blocked by default (found {sorted(versions_found)}). "
                "One AnalysisRun must belong to one legal version; pass allow_multi_version=True only for isolated inspection."
            )
        return selected
