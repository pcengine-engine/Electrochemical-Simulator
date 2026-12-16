#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
beta_base="${PHYSIMESH_INSTALL_PYTHON:-python3.12}"
beta_venv="${PHYSIMESH_BETA_VENV:-.venv}"
"$beta_base" - <<'PY'
import platform
import sys

if sys.version_info[:2] != (3, 12) or sys.platform != "linux" or platform.machine() != "x86_64":
    raise SystemExit("Beta requires Linux x86_64 and Python 3.12.")
PY
command -v prlimit >/dev/null || { echo 'Install util-linux (prlimit) first.' >&2; exit 1; }
"$beta_base" -m venv "$beta_venv"
"$beta_venv/bin/python" -m pip install --require-hashes -r verification/current_qualification/requirements-api-linux-py312.txt
"$beta_venv/bin/python" -m pip check
