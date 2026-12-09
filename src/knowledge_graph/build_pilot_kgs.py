"""Task 10 — Build 3 isolated Draft/Asserted KG snapshots from actual Task 09 Gemini pilot."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.knowledge_graph import build_pilot_draft_kgs


def main() -> int:
    ap = argparse.ArgumentParser(description="Build 3 isolated Draft KG snapshots from Task 09 pilot")
    ap.add_argument("--out-dir", type=Path, default=PROJECT_ROOT / "tmp" / "task10_draft_kg_pilot_01")
    args = ap.parse_args()

    pilot_results = PROJECT_ROOT / "tmp" / "task09_pilot_gemini_04" / "pilot_extraction_results.json"
    pilot_selection = PROJECT_ROOT / "src" / "extraction" / "pilot_selection.json"
    workbook = PROJECT_ROOT / "data" / "input" / "Legal_Compliance_Dataset_v2.xlsx"
    out_dir = args.out_dir

    results = build_pilot_draft_kgs(
        pilot_results_path=pilot_results,
        pilot_selection_path=pilot_selection,
        workbook_path=workbook,
        output_dir=out_dir,
    )
    summary = {
        ver: {
            "analysis_run_id": res.analysis_run_id,
            "owl_path": str(res.owl_path),
            "asserted_graph_sha256": res.asserted_graph_sha256,
            "stats": res.stats,
        }
        for ver, res in results.items()
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
