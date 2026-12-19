#!/usr/bin/env bash
# ==============================================================================
# darkos-birth.sh
# Autonomous Container & VM First-Boot Birth Script (Standard 41)
# ==============================================================================
set -euo pipefail

WORKSPACE="${1:-/workspace}"
PROJECT_NAME="${2:-${DARKOS_PROJECT_NAME:-dark_node}}"
TIER="${3:-${DARKOS_STRATUM_TIER:-60}}"
EXECUTOR="${4:-${DARKOS_EXECUTOR:-docker}}"

echo "🌱 [DarkOS Birth] Initializing Autonomous Appliance Environment"
echo "  • Workspace : ${WORKSPACE}"
echo "  • Node Name : ${PROJECT_NAME}"
echo "  • Tier      : ${TIER}"

if command -v darkos >/dev/null 2>&1; then
  darkos birth --workspace "${WORKSPACE}" --name "${PROJECT_NAME}" --tier "${TIER}" --executor "${EXECUTOR}" --auto-update
else
  python3 -m darkos.cli birth --workspace "${WORKSPACE}" --name "${PROJECT_NAME}" --tier "${TIER}" --executor "${EXECUTOR}" --auto-update
fi

echo "🎉 [DarkOS Birth] Node is birthed, verified, and operational."
