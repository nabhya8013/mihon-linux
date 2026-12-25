#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
if [[ "${MSYSTEM:-}" != UCRT64 ]]; then
  echo "Run this script in the MSYS2 UCRT64 terminal." >&2
  exit 1
fi
python -m venv --system-site-packages .venv-windows
venv_python=.venv-windows/bin/python
if [[ ! -x "$venv_python" ]]; then
  venv_python=.venv-windows/Scripts/python.exe
fi
"$venv_python" -m pip install --upgrade pip
# GTK bindings come from MSYS2. curl_cffi is optional on this runtime.
"$venv_python" -m pip install 'requests>=2.31' 'protobuf>=4.21,<5' 'rarfile>=4' 'androguard>=4.1.2' 'keyring>=25'
