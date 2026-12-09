"""Task 09 Phase B — Controlled 10-Provision Actual LLM Pilot Runner (Google Gemini Default).

Enforces:
- Provider-independent client factory (defaults to LLM_PROVIDER=gemini; supports deepseek optionally).
- Pre-flight model availability check via GET /models (tracked separately from generation requests).
- Never silently switches to a paid/pro model if requested Flash model is unavailable.
- Single-version AnalysisRun scopes (separate run per V1_ND135, V2_ND58_PRE, V3_ND58_POST243).
- 1-provision smoke test (V1_ND135_2_7_6_0) BEFORE running the remaining 9 provisions sequentially.
- Hard API budget cap (max_total_calls=30 generation requests across entire pilot, incl. retries).
- Outputs stored strictly in .gitignore'd local directory (tmp/task09_pilot_*).
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.extraction import (
    DatasetLoader,
    ExtractionCache,
    ExtractionClientConfig,
    ExtractionService,
    LLMClientError,
    OFFICIAL_DATASET_SHA256,
    STATUS_FAILED,
    create_extraction_client,
    load_controlled_vocabulary,
)

TBOX_PATH = PROJECT_ROOT / "ontology" / "cces_tbox_v1" / "generated" / "cces_tbox.owl"
EXPECTED_TBOX_SHA256 = "fbc98063017195aa6729044ef90aa8c11477ba72e08dddf199ee200c95cf7051"
PILOT_SELECTION_PATH = Path(__file__).resolve().parent / "pilot_selection.json"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().lower()


def main() -> int:
    ap = argparse.ArgumentParser(description="Run Task 09 Phase B 10-provision LLM Pilot")
    ap.add_argument("--provider", type=str, default="", help="LLM provider (defaults to LLM_PROVIDER env or gemini)")
    ap.add_argument("--model", type=str, default="", help="Model ID (defaults to GEMINI_MODEL/DEEPSEEK_MODEL env)")
    ap.add_argument("--out-dir", type=Path, default=PROJECT_ROOT / "tmp" / "task09_pilot_gemini_01")
    ap.add_argument("--cache-dir", type=Path, default=PROJECT_ROOT / "tmp" / "task09_pilot_cache")
    ap.add_argument("--max-total-calls", type=int, default=30)
    ap.add_argument("--max-retries", type=int, default=2)
    args = ap.parse_args()

    out_dir = args.out_dir.resolve()
    if out_dir.exists():
        raise SystemExit(f"Refusing to overwrite existing pilot output dir: {out_dir}")

    tbox_sha = sha256_file(TBOX_PATH)
    if tbox_sha != EXPECTED_TBOX_SHA256:
        raise SystemExit(f"TBox SHA-256 mismatch: {tbox_sha}")

    pilot_spec = json.loads(PILOT_SELECTION_PATH.read_text(encoding="utf-8"))
    workbook = PROJECT_ROOT / pilot_spec["workbook"]
    loader = DatasetLoader(workbook, expected_sha256=OFFICIAL_DATASET_SHA256)
    vocab = load_controlled_vocabulary(TBOX_PATH)

    cfg = ExtractionClientConfig(
        provider=args.provider,
        model_name=args.model,
        temperature=0.0,
        max_tokens=4096,
        timeout_seconds=60.0,
        max_retries=args.max_retries,
        max_total_calls=args.max_total_calls,
    )
    client = create_extraction_client(cfg, env_file=PROJECT_ROOT / ".env")

    # 1. Pre-flight check: verify API key & available models (tracked separately from generation calls)
    try:
        available_models = client.list_available_models()
    except LLMClientError as exc:
        print(f"BLOCKED ({client.provider}): {exc}", file=sys.stderr)
        return 2

    print(f"Provider: {client.provider} | Requested model: {client.model_name}", flush=True)
    print(f"Available models ({len(available_models)}): {available_models[:15]}", flush=True)
    if client.model_name not in available_models:
        print(
            f"BLOCKED: Requested model {client.model_name!r} not in available models. "
            "Not switching automatically to a paid/pro model.",
            file=sys.stderr,
        )
        return 2

    service = ExtractionService(
        client=client,
        vocab=vocab,
        cache=ExtractionCache(args.cache_dir),
        raw_output_dir=out_dir / "raw_responses",
    )

    # Group strictly by version_id (separate single-version AnalysisRun per legal version)
    by_version: dict[str, list[str]] = defaultdict(list)
    for item in pilot_spec["provisions"]:
        by_version[item["version_id"]].append(item["provision_id"])

    # 2. Smoke test on first provision (V1_ND135_2_7_6_0)
    smoke_item = pilot_spec["provisions"][0]
    smoke_prov = loader.select_provisions(
        version_id=smoke_item["version_id"],
        provision_ids=[smoke_item["provision_id"]],
    )[0]
    run_ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    analysis_run_ids = {v: f"pilot_ar_{v}_{run_ts}" for v in sorted(by_version)}
    extraction_run_ids = {v: f"pilot_er_{v}_{run_ts}" for v in sorted(by_version)}

    print(f"\n[SMOKE TEST] {smoke_prov.provision_id} ({smoke_prov.version_id})...", flush=True)
    smoke_res = service.extract_provision(
        smoke_prov,
        analysis_run_id=analysis_run_ids[smoke_prov.version_id],
        extraction_run_id=extraction_run_ids[smoke_prov.version_id],
    )
    print(f"[SMOKE TEST] status={smoke_res['validation_status']} errors={smoke_res['validation_errors']}", flush=True)
    if smoke_res["validation_status"] == STATUS_FAILED:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "smoke_test_failure.json").write_text(
            json.dumps(smoke_res, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print("STOPPED: Smoke test FAILED; remaining 9 provisions were NOT called.", file=sys.stderr)
        return 1

    # 3. Sequential extraction of remaining 9 provisions (each scoped to its single-version AnalysisRun)
    all_records = [smoke_res]
    for item in pilot_spec["provisions"][1:]:
        prov = loader.select_provisions(
            version_id=item["version_id"],
            provision_ids=[item["provision_id"]],
        )[0]
        rec = service.extract_provision(
            prov,
            analysis_run_id=analysis_run_ids[prov.version_id],
            extraction_run_id=extraction_run_ids[prov.version_id],
        )
        all_records.append(rec)
        print(
            f"[PILOT] {prov.provision_id} ({prov.version_id}) -> {rec['validation_status']} "
            f"(cache_hit={rec['metadata']['cache_hit']}, warnings={len(rec['validation_warnings'])})",
            flush=True,
        )
        # Stop immediately on quota/auth errors so we never burn further requests
        if any("QUOTA_EXCEEDED" in e or "AUTH_ERROR" in e for e in rec["validation_errors"]):
            print("STOPPED: Quota or authentication error encountered.", file=sys.stderr)
            break

    out_dir.mkdir(parents=True, exist_ok=True)
    usage_summary = {
        "pilot_id": pilot_spec["pilot_id"],
        "executed_utc": datetime.now(timezone.utc).isoformat(),
        "provider": client.provider,
        "requested_model": client.model_name,
        "actual_models": sorted({r["metadata"]["actual_model"] for r in all_records if r["metadata"]["actual_model"]}),
        "model_list_calls": getattr(client, "model_list_calls", 0),
        "total_generation_requests": client.total_api_calls,
        "total_retries": client.total_retries,
        "cache_hits": sum(1 for r in all_records if r["metadata"]["cache_hit"]),
        "analysis_runs_by_version": analysis_run_ids,
        "provisions_processed": len(all_records),
        "token_usage": {
            "prompt_tokens": sum((r["metadata"]["usage"].get("prompt_tokens") or 0) for r in all_records),
            "completion_tokens": sum((r["metadata"]["usage"].get("completion_tokens") or 0) for r in all_records),
            "total_tokens": sum((r["metadata"]["usage"].get("total_tokens") or 0) for r in all_records),
        },
        "workbook_sha256_verified": sha256_file(workbook),
        "tbox_sha256_verified": sha256_file(TBOX_PATH),
    }
    validation_report = {
        "counts": {
            "VALID": sum(1 for r in all_records if r["validation_status"] == "VALID"),
            "REVIEW_REQUIRED": sum(1 for r in all_records if r["validation_status"] == "REVIEW_REQUIRED"),
            "FAILED": sum(1 for r in all_records if r["validation_status"] == "FAILED"),
        },
        "by_provision": [
            {
                "provision_id": r["metadata"]["provision_id"],
                "version_id": r["metadata"]["version_id"],
                "analysis_run_id": r["metadata"]["analysis_run_id"],
                "validation_status": r["validation_status"],
                "is_compliance_cost": r["extraction"]["is_compliance_cost"] if r["extraction"] else None,
                "obligations_count": len(r["extraction"]["obligations"]) if r["extraction"] else 0,
                "warnings": r["validation_warnings"],
                "errors": r["validation_errors"],
            }
            for r in all_records
        ],
    }

    (out_dir / "pilot_extraction_results.json").write_text(
        json.dumps({"usage_summary": usage_summary, "records": all_records}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (out_dir / "pilot_validation_report.json").write_text(
        json.dumps(validation_report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "api_usage_summary.json").write_text(
        json.dumps(usage_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\n=== PILOT COMPLETE ===")
    print(json.dumps(usage_summary, ensure_ascii=False, indent=2))
    print(json.dumps(validation_report["counts"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
