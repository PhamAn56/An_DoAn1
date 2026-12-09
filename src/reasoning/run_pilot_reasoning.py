"""Task 11 — Run Actual Pellet SWRL Reasoning on the 3 Task 10 Draft KG snapshots."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.reasoning import run_pilot_reasoning


def main() -> int:
    ap = argparse.ArgumentParser(description="Run Actual Pellet SWRL Reasoning on 3 Draft KG snapshots")
    ap.add_argument("--draft-dir", type=Path, default=PROJECT_ROOT / "tmp" / "task10_draft_kg_pilot_01")
    ap.add_argument("--out-dir", type=Path, default=PROJECT_ROOT / "tmp" / "task11_inferred_kg_pilot_01")
    args = ap.parse_args()

    results = run_pilot_reasoning(draft_kg_dir=args.draft_dir, output_dir=args.out_dir)
    summary = {
        ver: {
            "status": res.status,
            "inferred_owl": str(res.inferred_owl_path) if res.inferred_owl_path else None,
            "inferred_sha256": res.inferred_sha256,
            "counts": res.counts,
        }
        for ver, res in results.items()
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if all(r.status == "SUCCEEDED" for r in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
