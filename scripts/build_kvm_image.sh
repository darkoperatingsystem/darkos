#!/usr/bin/env bash
# ==============================================================================
# build_kvm_image.sh
# Builds hermetic DarkOS KVM / QEMU virtual disk appliance (Standard 46).
# ==============================================================================
set -euo pipefail

FACTORY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "📦 [DarkOS] Building KVM Virtual Disk Appliance (Standard 46)"

if command -v darkos >/dev/null 2>&1; then
  darkos kvm build "$@"
elif command -v uv >/dev/null 2>&1; then
  PYTHONPATH="${FACTORY_DIR}/src" uv run python3 -m darkos.cli kvm build "$@"
else
  PYTHONPATH="${FACTORY_DIR}/src" python3 -m darkos.cli kvm build "$@"
fi

