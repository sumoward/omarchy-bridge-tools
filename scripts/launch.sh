#!/usr/bin/env bash
# Launch Omarchy Bridge Tools locally (no pip install required).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-python3}"

if command -v omarchy-bridge-tools >/dev/null 2>&1; then
    exec omarchy-bridge-tools "$@"
fi

export PYTHONPATH="${REPO_ROOT}/src${PYTHONPATH:+:${PYTHONPATH}}"
exec "${PYTHON_BIN}" -m omarchy_bridge_tools "$@"
