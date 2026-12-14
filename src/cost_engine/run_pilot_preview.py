"""Task 12 — Run Actual Pilot Technical Preview on the 3 Task 11 Inferred KGs.

Uses grounded rows from `Cost_Parameters` in `Legal_Compliance_Dataset_v2.xlsx`,
explicitly bound by `target_uri` (never blindly copying provision-level params to
multiple components), in `TECHNICAL_PREVIEW` mode (`PREVIEW_UNCONFIRMED`).
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.cost_engine import (
    BASIS_ANNUAL_POPULATION,
    CalculationRequest,
    CostEngineService,
    MODE_TECHNICAL_PREVIEW,
    ParameterConfiguration,
    WorkbookParameterLoader,
)


def main() -> int:
    ap = argparse.ArgumentParser(description="Run Task 12 Actual Pilot Technical Preview")
    ap.add_argument("--inferred-dir", type=Path, default=PROJECT_ROOT / "tmp" / "task11_inferred_kg_pilot_03")
    ap.add_argument("--draft-dir", type=Path, default=PROJECT_ROOT / "tmp" / "task11_draft_kg_pilot_02")
    ap.add_argument("--workbook", type=Path, default=PROJECT_ROOT / "data" / "input" / "Legal_Compliance_Dataset_v2.xlsx")
    ap.add_argument("--out-dir", type=Path, default=PROJECT_ROOT / "tmp" / "task12_cost_engine_pilot_01")
    args = ap.parse_args()

    param_loader = WorkbookParameterLoader(args.workbook)
    engine = CostEngineService()
    run_ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    all_summaries = {}

    for ver in ("V1_ND135", "V2_ND58_PRE", "V3_ND58_POST243"):
        inf_v = args.inferred_dir / ver
        draft_v = args.draft_dir / ver
        diag = json.loads((inf_v / f"classification_diagnostics_{ver}.json").read_text(encoding="utf-8"))

        # Explicit target_uri binding ONLY when provision has a single classified CostComponent
        comps_by_prov: dict[str, list[dict]] = {}
        for comp in diag.get("components", []):
            pid = comp.get("provision_id")
            if pid:
                comps_by_prov.setdefault(pid, []).append(comp)

        specs = []
        for pid, comps in comps_by_prov.items():
            row = param_loader.get(pid)
            if row is None or len(comps) != 1:
                continue  # Never blindly copy provision-level params across multiple components
            comp = comps[0]
            if comp.get("classification_status") != "CLASSIFIED":
                continue  # Never bind workbook params to UNRESOLVED components
            specs.extend(row.to_target_specs(comp["component_uri"]))

        cfg = ParameterConfiguration(
            config_id=f"preview_cfg_{ver}_{run_ts}",
            version_id=ver,
            currency="VND",
            values=tuple(specs),
            description=f"Grounded workbook Cost_Parameters preview binding for {ver} (single-component provisions only).",
        )
        res = engine.calculate(
            CalculationRequest(
                inferred_owl_path=inf_v / f"inferred_kg_{ver}.owl",
                inferred_metadata_path=inf_v / f"inferred_kg_{ver}_metadata.json",
                diagnostics_path=inf_v / f"classification_diagnostics_{ver}.json",
                sidecar_path=draft_v / f"draft_kg_{ver}_sidecar.json",
                parameter_config=cfg,
                calculation_run_id=f"calc_preview_{ver}_{run_ts}",
                output_dir=args.out_dir / ver,
                mode=MODE_TECHNICAL_PREVIEW,
                requested_basis=BASIS_ANNUAL_POPULATION,
            )
        )
        all_summaries[ver] = {
            "mode": res.mode,
            "execution_status": res.execution_status,
            "result_status": res.result_status,
            "estimates_count": len(res.estimates),
            "component_level_estimates": res.aggregation["component_level_estimates"],
            "comparable_subtotals": res.aggregation["comparable_subtotals"],
            "non_aggregatable_estimates": res.aggregation["non_aggregatable_estimates"],
            "summary_path": str(res.summary_path),
        }

    (args.out_dir / "pilot_preview_summary.json").write_text(
        json.dumps(all_summaries, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(all_summaries, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
