#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -d .venv ]; then python3 -m venv .venv || python -m venv .venv; fi
PY=.venv/bin/python
[ -x .venv/Scripts/python.exe ] && PY=.venv/Scripts/python.exe
"$PY" -m pip install -q -r src/requirements.txt
cd src
echo "Hotel Twin: http://127.0.0.1:${PORT:-8000}  (database is seeded on first start)"
exec "../$PY" -m uvicorn backend.main:app --host 127.0.0.1 --port "${PORT:-8000}"
