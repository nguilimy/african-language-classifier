#!/usr/bin/env bash
# One-time setup on macOS / Linux / Colab: creates .venv with the tested package versions.
#   bash setup.sh            (pinned versions)
#   bash setup.sh --latest   (newest compatible versions)
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
REQ=requirements-lock.txt; [ "${1:-}" = "--latest" ] && REQ=requirements.txt
.venv/bin/python -m pip install -r "$REQ"
.venv/bin/python -m pytest -q tests/test_data.py
echo "Done. Start the app with: .venv/bin/python -m uvicorn webapp.server:app --port 8000"
