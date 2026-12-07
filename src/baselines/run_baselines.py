"""Compatibility entry point: always use the reviewed baseline protocol."""
import runpy
from pathlib import Path

if __name__ == "__main__":
    print("Using run_reviewed_baselines.py; the legacy evaluator has been retired.", flush=True)
    runpy.run_path(str(Path(__file__).with_name("run_reviewed_baselines.py")), run_name="__main__")
