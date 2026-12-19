#!/usr/bin/env bash
# ==============================================================================
# build_cvm_iso.sh
# Builds bootable live ISO appliance for DarkOS CVM (Standard 41).
# ==============================================================================
set -euo pipefail

OUTPUT="${1:-darkos-cvm.iso}"
FACTORY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "💿 [DarkOS] Building CVM Live ISO Appliance: ${OUTPUT}"

if command -v darkos >/dev/null 2>&1; then
  darkos iso build --output "${OUTPUT}"
elif command -v uv >/dev/null 2>&1; then
  PYTHONPATH="${FACTORY_DIR}/src" uv run python3 -m darkos.cli iso build --output "${OUTPUT}"
else
  PYTHONPATH="${FACTORY_DIR}/src" python3 -m darkos.cli iso build --output "${OUTPUT}"
fi

