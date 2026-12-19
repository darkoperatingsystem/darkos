#!/usr/bin/env bash
# ==============================================================================
# build_cvm_image.sh
# Builds hermetic DarkOS CVM / Appliance container image (Standard 41).
# ==============================================================================
set -euo pipefail

TAG="${1:-darkos/cvm:latest}"
FACTORY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "📦 [DarkOS] Building CVM Container Image: ${TAG}"

if command -v darkos >/dev/null 2>&1; then
  darkos image build --tag "${TAG}" --context "${FACTORY_DIR}"
elif command -v uv >/dev/null 2>&1; then
  PYTHONPATH="${FACTORY_DIR}/src" uv run python3 -m darkos.cli image build --tag "${TAG}" --context "${FACTORY_DIR}"
else
  PYTHONPATH="${FACTORY_DIR}/src" python3 -m darkos.cli image build --tag "${TAG}" --context "${FACTORY_DIR}"
fi

