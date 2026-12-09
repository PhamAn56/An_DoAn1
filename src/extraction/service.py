"""CCES Extraction Service (Backend-callable + optional local CLI).

Orchestrates Stage 1 (DatasetLoader) -> Stage 2 (LLM Client + Cache) -> Validation & Normalization.
Produces immutable per-run JSON envelopes ready for Task 10 KG mapping, capturing actual model,
token usage, attempts/retries, raw response artifacts, and validation diagnostics.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Iterable, Optional
import uuid

from .client import (
    ExtractionCache,
    ExtractionClientConfig,
    ExtractionLLMProtocol,
    LLMClientError,
    LLMCompletionResult,
    OpenAICompatibleExtractionClient,
    compute_cache_key,
)
from .dataset_loader import DatasetLoader, LegalProvisionRecord
from .prompt import PROMPT_VERSION, build_system_prompt, build_user_prompt
from .schema import (
    ControlledVocabulary,
    EXTRACTION_SCHEMA_VERSION,
    ONTOLOGY_SCHEMA_VERSION,
    load_controlled_vocabulary,
)
from .validator import STATUS_FAILED, ExtractionValidator


class ExtractionService:
    """Reusable extraction service callable from Django views/services or local CLI."""

    def __init__(
        self,
        *,
        client: ExtractionLLMProtocol,
        vocab: Optional[ControlledVocabulary] = None,
        cache: Optional[ExtractionCache] = None,
        raw_output_dir: Optional[Path | str] = None,
        prompt_version: str = PROMPT_VERSION,
        schema_version: str = EXTRACTION_SCHEMA_VERSION,
    ) -> None:
        self.vocab = vocab or load_controlled_vocabulary()
        self.client = client
        self.cache = cache
        self.raw_output_dir = Path(raw_output_dir) if raw_output_dir else None
        self.prompt_version = prompt_version
        self.schema_version = schema_version
        self.system_prompt = build_system_prompt(self.vocab)
        self.validator = ExtractionValidator(self.vocab)

    def extract_provision(
        self,
        provision: LegalProvisionRecord,
        *,
        extraction_run_id: Optional[str] = None,
        analysis_run_id: Optional[str] = None,
        extra_context: Optional[str] = None,
        use_cache: bool = True,
    ) -> dict[str, Any]:
        run_id = extraction_run_id or f"ext_{uuid.uuid4().hex[:12]}"
        provider = getattr(self.client, "provider", "unknown")
        user_prompt = build_user_prompt(provision, extra_context=extra_context)
        cache_key = compute_cache_key(
            provider=provider,
            provision_id=provision.provision_id,
            version_id=provision.version_id,
            source_text_hash=provision.source_text_hash,
            model_name=self.client.model_name,
            prompt_version=self.prompt_version,
            schema_version=self.schema_version,
            context_text=extra_context,
            temperature=self.client.temperature,
        )

        cache_hit = False
        raw_response: Optional[str] = None
        api_error: Optional[str] = None
        actual_model: Optional[str] = None
        response_id: Optional[str] = None
        usage = {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None}
        attempts = 0
        retries = 0
        request_status = "FAILED"

        if use_cache and self.cache is not None:
            cached = self.cache.get(cache_key)
            if cached is not None and "raw_response" in cached:
                raw_response = cached["raw_response"]
                actual_model = cached.get("actual_model", cached.get("model_name"))
                response_id = cached.get("response_id")
                usage = cached.get("usage", usage)
                cache_hit = True
                request_status = "CACHED"

        if raw_response is None:
            try:
                if hasattr(self.client, "extract_with_metadata"):
                    res: LLMCompletionResult = self.client.extract_with_metadata(
                        self.system_prompt,
                        user_prompt,
                        response_schema=self.validator.schema,
                    )
                    raw_response = res.content
                    actual_model = res.actual_model
                    response_id = res.response_id
                    usage = {
                        "prompt_tokens": res.prompt_tokens,
                        "completion_tokens": res.completion_tokens,
                        "total_tokens": res.total_tokens,
                    }
                    attempts = res.attempts
                    retries = res.retries
                else:
                    raw_response = self.client.extract_raw(self.system_prompt, user_prompt)
                    actual_model = self.client.model_name
                    attempts = 1
                request_status = "SUCCEEDED"
                if use_cache and self.cache is not None:
                    self.cache.put(
                        cache_key,
                        {
                            "provider": provider,
                            "provision_id": provision.provision_id,
                            "version_id": provision.version_id,
                            "model_name": self.client.model_name,
                            "actual_model": actual_model,
                            "response_id": response_id,
                            "usage": usage,
                            "prompt_version": self.prompt_version,
                            "schema_version": self.schema_version,
                            "raw_response": raw_response,
                        },
                    )
            except LLMClientError as exc:
                api_error = str(exc)
                request_status = "API_ERROR"

        raw_artifact_path: Optional[str] = None
        if self.raw_output_dir is not None and raw_response is not None:
            self.raw_output_dir.mkdir(parents=True, exist_ok=True)
            rf = self.raw_output_dir / f"{provision.provision_id}__{run_id}.json"
            if not rf.exists():
                rf.write_text(
                    json.dumps(
                        {
                            "provider": provider,
                            "provision_id": provision.provision_id,
                            "version_id": provision.version_id,
                            "extraction_run_id": run_id,
                            "analysis_run_id": analysis_run_id,
                            "requested_model": self.client.model_name,
                            "actual_model": actual_model,
                            "response_id": response_id,
                            "cache_key": cache_key,
                            "cache_hit": cache_hit,
                            "usage": usage,
                            "raw_response": raw_response,
                            "captured_utc": datetime.now(timezone.utc).isoformat(),
                        },
                        ensure_ascii=False,
                        indent=2,
                    ),
                    encoding="utf-8",
                )
            raw_artifact_path = str(rf)

        envelope: dict[str, Any] = {
            "metadata": {
                "document_id": provision.document_id,
                "version_id": provision.version_id,
                "provision_id": provision.provision_id,
                "provision_code": provision.provision_code,
                "legal_reference": provision.legal_reference,
                "provision_status": provision.provision_status,
                "analysis_run_id": analysis_run_id,
                "extraction_run_id": run_id,
                "prompt_version": self.prompt_version,
                "schema_version": self.schema_version,
                "ontology_schema_version": ONTOLOGY_SCHEMA_VERSION,
                "provider": provider,
                "model_name": self.client.model_name,
                "actual_model": actual_model,
                "response_id": response_id,
                "request_status": request_status,
                "attempts": attempts,
                "retries": retries,
                "usage": usage,
                "source_text_hash": provision.source_text_hash,
                "cache_key": cache_key,
                "cache_hit": cache_hit,
                "raw_response_file": raw_artifact_path,
                "context_notes": list(provision.context_notes),
                "extracted_utc": datetime.now(timezone.utc).isoformat(),
            },
            "validation_status": STATUS_FAILED,
            "validation_errors": [],
            "validation_warnings": [],
            "extraction": None,
        }

        if api_error is not None:
            envelope["validation_errors"] = [f"API_ERROR: {api_error}"]
            return envelope

        assert raw_response is not None
        val = self.validator.validate_raw_response(
            raw_response,
            provision_id=provision.provision_id,
            source_text=provision.provision_text,
            extra_context=extra_context,
        )
        envelope["validation_status"] = val.status
        envelope["validation_errors"] = val.errors
        envelope["validation_warnings"] = val.warnings
        envelope["extraction"] = val.normalized_data
        return envelope

    def extract_batch(
        self,
        provisions: Iterable[LegalProvisionRecord],
        *,
        extraction_run_id: Optional[str] = None,
        analysis_run_id: Optional[str] = None,
        output_path: Optional[Path | str] = None,
        use_cache: bool = True,
    ) -> dict[str, Any]:
        run_id = extraction_run_id or f"ext_{uuid.uuid4().hex[:12]}"
        if output_path is not None:
            out_file = Path(output_path)
            if out_file.exists():
                raise FileExistsError(
                    f"Refusing to overwrite existing extraction run output: {out_file}"
                )
        else:
            out_file = None

        records = [
            self.extract_provision(
                prov,
                extraction_run_id=run_id,
                analysis_run_id=analysis_run_id,
                use_cache=use_cache,
            )
            for prov in provisions
        ]
        total_prompt = sum((r["metadata"]["usage"].get("prompt_tokens") or 0) for r in records)
        total_completion = sum((r["metadata"]["usage"].get("completion_tokens") or 0) for r in records)
        total_tokens = sum((r["metadata"]["usage"].get("total_tokens") or 0) for r in records)

        summary = {
            "extraction_run_id": run_id,
            "analysis_run_id": analysis_run_id,
            "prompt_version": self.prompt_version,
            "schema_version": self.schema_version,
            "ontology_schema_version": ONTOLOGY_SCHEMA_VERSION,
            "provider": getattr(self.client, "provider", "unknown"),
            "requested_model": self.client.model_name,
            "actual_models": sorted({r["metadata"]["actual_model"] for r in records if r["metadata"]["actual_model"]}),
            "total": len(records),
            "counts": {
                "VALID": sum(1 for r in records if r["validation_status"] == "VALID"),
                "REVIEW_REQUIRED": sum(1 for r in records if r["validation_status"] == "REVIEW_REQUIRED"),
                "FAILED": sum(1 for r in records if r["validation_status"] == "FAILED"),
            },
            "cache_hits": sum(1 for r in records if r["metadata"]["cache_hit"]),
            "api_attempts": sum(r["metadata"]["attempts"] for r in records),
            "api_retries": sum(r["metadata"]["retries"] for r in records),
            "token_usage": {
                "prompt_tokens": total_prompt,
                "completion_tokens": total_completion,
                "total_tokens": total_tokens,
            },
            "records": records,
        }

        if out_file is not None:
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        return summary


def main() -> int:
    ap = argparse.ArgumentParser(description="CCES Task 09 Local Extraction CLI")
    ap.add_argument("--workbook", type=Path, required=True)
    ap.add_argument("--version-id", type=str, default=None)
    ap.add_argument("--provision-ids", nargs="+", default=None)
    ap.add_argument("--allow-multi-version", action="store_true")
    ap.add_argument("--model", type=str, default="")
    ap.add_argument("--max-retries", type=int, default=2)
    ap.add_argument("--max-total-calls", type=int, default=None)
    ap.add_argument("--cache-dir", type=Path, default=Path("tmp/extraction_cache"))
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    loader = DatasetLoader(args.workbook)
    provs = loader.select_provisions(
        version_id=args.version_id,
        provision_ids=args.provision_ids,
        allow_multi_version=args.allow_multi_version,
    )
    cfg = ExtractionClientConfig(
        model_name=args.model,
        max_retries=args.max_retries,
        max_total_calls=args.max_total_calls,
    )
    client = OpenAICompatibleExtractionClient(cfg)
    service = ExtractionService(client=client, cache=ExtractionCache(args.cache_dir))
    result = service.extract_batch(provs, output_path=args.out)
    print(json.dumps({k: v for k, v in result.items() if k != "records"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
