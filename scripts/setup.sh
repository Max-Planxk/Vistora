#!/usr/bin/env bash
# Create/reuse a virtual environment, install dependencies, and build artifacts.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [[ ! -x .venv/bin/python ]]; then
  "${PYTHON_BIN:-python3}" -m venv .venv
fi
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/bootstrap.py "$@"
printf '\nReady. Start the app with:\n  source .venv/bin/activate\n  python -m uvicorn vistora.api:app --reload\n'
