#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
beta_python="${PHYSIMESH_PYTHON:-.venv/bin/python}"
state="${PHYSIMESH_BETA_STATE:-$PWD/.runtime/beta}"
mkdir -p "$state"
state="$(cd "$state" && pwd)"
export PHYSIMESH_JOB_DB="$state/jobs.sqlite"
export PHYSIMESH_PROJECT_DB="$state/projects.sqlite"
export PHYSIMESH_API_PORT="${PHYSIMESH_API_PORT:-8710}"
export PHYSIMESH_BETA_WORKBENCH=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export PHYSIMESH_API_TOKEN="${PHYSIMESH_API_TOKEN:-$("$beta_python" -c 'import secrets; print(secrets.token_hex(32))')}"
ui_port="${PHYSIMESH_UI_PORT:-8711}"
"$beta_python" -m uvicorn electrochem.api.beta_app:factory --factory \
    --host 127.0.0.1 --port "$PHYSIMESH_API_PORT" --workers 1 >"$state/api.log" 2>&1 &
api_pid=$!
ui_pid=
cleanup() {
    if [[ -n "$ui_pid" ]]; then kill "$ui_pid" 2>/dev/null || true; fi
    kill "$api_pid" 2>/dev/null || true
    wait 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 143' TERM
trap 'exit 130' INT
"$beta_python" - <<'PY'
import os
import time
import httpx

with httpx.Client(trust_env=False, timeout=1) as client:
    base = f"http://127.0.0.1:{os.environ['PHYSIMESH_API_PORT']}"
    for _ in range(240):
        try:
            response = client.get(base + "/v1/status", headers={
                "Authorization": "Bearer " + os.environ["PHYSIMESH_API_TOKEN"]
            })
            if response.status_code == 200:
                break
        except httpx.TransportError:
            pass
        time.sleep(.25)
    else:
        raise SystemExit("Beta API startup failed. Inspect the private api.log.")
PY
"$beta_python" -m streamlit run app_stage7f.py --server.address 127.0.0.1 \
    --server.port "$ui_port" --server.headless true --browser.gatherUsageStats false &
ui_pid=$!
wait -n "$api_pid" "$ui_pid"
