#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
if command -v python3.12 >/dev/null 2>&1; then
    exec python3.12 install_physimesh.py "$@"
fi
exec python3 install_physimesh.py "$@"
