#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ -x .venv/bin/python ]]; then
    runner_python=.venv/bin/python
elif [[ -f .venv/Scripts/python.exe ]]; then
    runner_python=.venv/Scripts/python.exe
else
    echo "Create .venv and install requirements.txt first." >&2
    exit 1
fi
exec "$runner_python" -X utf8 run_all.py "$@"
