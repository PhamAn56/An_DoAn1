"""Private Local Artifact Storage Service (Task 14 Milestone B).

All KG snapshots, extraction outputs, diagnostics, and reports are stored under
`settings.CCES_ARTIFACT_ROOT` (never exposed via static/media URLs).
Enforces server-generated safe IDs, strict path-traversal rejection, SHA-256
verification on read, and immutable non-overwriting writes.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
from typing import Any

from django.conf import settings

_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")


class ArtifactSecurityError(ValueError):
    """Raised on path traversal, unsafe identifier, or hash mismatch."""


def validate_safe_id(value: str, label: str = "id") -> str:
    if not isinstance(value, str) or not _SAFE_ID_RE.match(value) or ".." in value:
        raise ArtifactSecurityError(f"Unsafe {label}: {value!r}")
    return value


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().lower()


class ArtifactStorage:
    """Server-side private artifact repository organized by Run / Revision / Calculation."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root or settings.CCES_ARTIFACT_ROOT).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def resolve_ref(self, rel_ref: str) -> Path:
        if not rel_ref or rel_ref.startswith(("/", "\\")) or ".." in Path(rel_ref).parts:
            raise ArtifactSecurityError(f"Invalid artifact reference: {rel_ref!r}")
        if re.match(r"^[A-Za-z]:", rel_ref):
            raise ArtifactSecurityError(f"Absolute Windows path forbidden: {rel_ref!r}")
        resolved = (self.root / rel_ref).resolve()
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise ArtifactSecurityError(f"Path traversal blocked: {rel_ref!r}") from exc
        return resolved

    def to_rel_ref(self, path: Path) -> str:
        resolved = path.resolve()
        rel = resolved.relative_to(self.root)
        return rel.as_posix()

    def revision_dir(self, revision_id: str) -> Path:
        validate_safe_id(revision_id, "revision_id")
        return self.root / "revisions" / revision_id

    def calculation_dir(self, calculation_run_id: str) -> Path:
        validate_safe_id(calculation_run_id, "calculation_run_id")
        return self.root / "calculations" / calculation_run_id

    def report_dir(self, calculation_run_id: str) -> Path:
        validate_safe_id(calculation_run_id, "calculation_run_id")
        return self.root / "reports" / calculation_run_id

    def copy_immutable(self, src: Path, dst_rel: str) -> tuple[str, str]:
        dst = self.resolve_ref(dst_rel)
        if dst.exists():
            raise FileExistsError(f"Refusing to overwrite existing artifact: {dst_rel}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        return dst_rel, sha256_file(dst)

    def write_json_immutable(self, dst_rel: str, payload: dict[str, Any]) -> tuple[str, str]:
        dst = self.resolve_ref(dst_rel)
        if dst.exists():
            raise FileExistsError(f"Refusing to overwrite existing artifact: {dst_rel}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return dst_rel, sha256_file(dst)

    def verify_file_hash(self, rel_ref: str, expected_sha256: str) -> Path:
        path = self.resolve_ref(rel_ref)
        if not path.is_file():
            raise FileNotFoundError(f"Artifact not found: {rel_ref}")
        actual = sha256_file(path)
        if actual != expected_sha256.lower():
            raise ArtifactSecurityError(
                f"Artifact hash mismatch for {rel_ref}: expected {expected_sha256}, got {actual}"
            )
        return path
