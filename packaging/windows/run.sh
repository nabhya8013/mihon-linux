#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ "${MSYSTEM:-}" != UCRT64 ]]; then
  echo "Run this script in the MSYS2 UCRT64 terminal." >&2
  exit 1
fi
venv_python=.venv-windows/bin/python
if [[ ! -x "$venv_python" ]]; then
  venv_python=.venv-windows/Scripts/python.exe
fi
exec "$venv_python" run.py "$@"
