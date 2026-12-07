"""Run VieCCE and its reviewed three-class baseline evaluation."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent


def build_steps(args):
    steps = []
    if not args.skip_extract:
        steps.append(("LLM extraction", ["src/core/step2_extract.py"]))
    for label, script in [
        ("Prepare structured data", "src/utils/step2_5_split_data.py"),
        ("Build ontology", "src/core/step3_map_data.py"),
        ("Infer cost types", "src/core/step4_labeling.py"),
        ("Store parameters", "src/core/step5_store.py"),
        ("Calculate costs", "src/core/step6_calculate.py"),
        ("Write traceability report", "src/core/step7_8_report_traceability.py"),
        ("Audit traceability", "src/utils/audit_traceability.py"),
    ]:
        steps.append((label, [script]))
    if not args.skip_baselines:
        command = ["src/baselines/run_reviewed_baselines.py", "--model", args.baseline_model]
        if args.allow_api:
            command.append("--allow-api")
        steps.append(("Evaluate reviewed baselines, validate and write reports", command))
    return steps


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-extract", action="store_true", help="Reuse data/output/output.xlsx; do not call the extraction API")
    parser.add_argument("--skip-baselines", action="store_true", help="Run the cost pipeline only; existing baseline results are not refreshed")
    parser.add_argument("--allow-api", action="store_true", help="Allow missing LLM baseline requests (extraction is controlled separately by --skip-extract)")
    parser.add_argument("--baseline-model", default="deepseek-chat", help="Baseline API model; must match the request cache for cache-only replay")
    parser.add_argument("--dry-run", action="store_true", help="Print commands without executing or changing outputs")
    args = parser.parse_args()
    if args.allow_api and args.skip_baselines:
        parser.error("--allow-api cannot be combined with --skip-baselines")
    steps = build_steps(args)
    if args.dry_run:
        for label, command in steps:
            print(f"{label}: {subprocess.list2cmdline([sys.executable, '-X', 'utf8', *command])}")
        return 0
    required = [ROOT / "data/input/dataset.xlsx"]
    if args.skip_extract:
        required.append(ROOT / "data/output/output.xlsx")
    for path in required:
        if not path.is_file():
            parser.error(f"Missing input: {path}")
    if not args.skip_extract:
        print("Extraction will call the API and replace saved extraction outputs.", flush=True)
    if args.skip_baselines:
        print("Baseline results will NOT be updated; do not treat old scores as this run's results.", flush=True)
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    started = time.monotonic()
    for label, command in steps:
        print(f"\n{label}", flush=True)
        result = subprocess.run([sys.executable, "-X", "utf8", "-u", *command], cwd=ROOT, env=env)
        if result.returncode:
            print(f"Stopped at: {label}. Outputs from earlier steps may have been updated.", file=sys.stderr)
            return result.returncode
    print(f"\nCompleted in {time.monotonic()-started:.1f}s. See result/Traceable_Report.md.")
    if not args.skip_baselines:
        print("Baseline source: result/baselines_reviewed/results.json; table: result/Model_Comparison.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
