"""Task 13 — Run Actual Pilot Reporting, Traceability & Graph Explorer on Task 12 outputs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.reporting import ReportInputRef, ReportingService


def main() -> int:
    ap = argparse.ArgumentParser(description="Run Task 13 Actual Pilot Reporting & Traceability")
    ap.add_argument("--calc-dir", type=Path, default=PROJECT_ROOT / "tmp" / "task12_cost_engine_pilot_02")
    ap.add_argument("--inferred-dir", type=Path, default=PROJECT_ROOT / "tmp" / "task11_inferred_kg_pilot_03")
    ap.add_argument("--out-dir", type=Path, default=PROJECT_ROOT / "tmp" / "task13_reporting_pilot_01")
    args = ap.parse_args()

    service = ReportingService()
    overview = {}

    for ver in ("V1_ND135", "V2_ND58_PRE", "V3_ND58_POST243"):
        ver_dir = args.calc_dir / ver
        sum_files = sorted(ver_dir.glob(f"calculation_summary_{ver}_*.json"))
        if not sum_files:
            raise FileNotFoundError(f"No calculation_summary found in {ver_dir}")
        sum_p = sum_files[-1]
        sum_obj = json.loads(sum_p.read_text(encoding="utf-8"))
        owl_p = ver_dir / sum_obj["calculated_owl_file"]

        ref = ReportInputRef(
            calculated_owl_path=owl_p,
            calculation_summary_path=sum_p,
            version_id=ver,
            calculation_run_id=sum_obj["calculation_run_id"],
            analysis_run_id=sum_obj["analysis_run_id"],
            parameter_config_id=sum_obj["parameter_config_id"],
            knowledge_revision_id=sum_obj.get("knowledge_revision_id"),
            classification_diagnostics_path=args.inferred_dir / ver / f"classification_diagnostics_{ver}.json",
        )
        report = service.generate_report(ref)
        graph_payload = service.build_subgraph(ref)
        exported = service.export_report(report, args.out_dir / ver, graph_payload=graph_payload)

        overview[ver] = {
            "result_status": report["report_metadata"]["result_status"],
            "is_preview_unconfirmed": report["report_metadata"]["is_preview_unconfirmed"],
            "estimates_traced": len(report["cost_estimates"]),
            "all_traces_complete": all(e["trace_complete"] for e in report["cost_estimates"]),
            "amounts": [
                {
                    "provision_code": e["legal_provision"]["provision_code"],
                    "cost_type": e["cost_type"],
                    "amount": e["amount"],
                    "basis": e["calculation_basis"],
                }
                for e in report["cost_estimates"]
            ],
            "comparable_subtotals": report["aggregation"]["comparable_subtotals"],
            "graph_nodes": graph_payload["metadata"]["node_count"],
            "graph_edges": graph_payload["metadata"]["edge_count"],
            "exported_files": {k: str(v) for k, v in exported.items()},
        }

    (args.out_dir / "pilot_reporting_overview.json").write_text(
        json.dumps(overview, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(overview, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
