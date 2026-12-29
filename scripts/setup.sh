#!/usr/bin/env bash
set -euo pipefail
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest -q
printf '%s\n' 'Ready: .venv/bin/uvicorn app.main:app --reload'