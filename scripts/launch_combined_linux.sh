#!/usr/bin/env bash
set -euo pipefail
export PHYSIMESH_BETA_STATE="${PHYSIMESH_BETA_STATE:-$HOME/.local/state/physimesh-combined}"
cd "$(dirname "$0")/.."
exec bash scripts/launch_beta.sh
