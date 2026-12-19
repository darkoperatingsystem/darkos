#!/usr/bin/env bash
# ==============================================================================
# bootstrap_repo.sh
# Universal Dark Software Factory Operational Bootstrapper.
# Compliant with Standard 26 (Operational Bootstrap) & Standard 42 (PTIA).
# Uses Prototypical Template Isolation: delegates all scaffolding and parameter
# projection to darkos init / RepositoryScaffolder without embedded code heredocs.
# ==============================================================================
set -euo pipefail

TARGET_REPO="${1:-$(pwd)}"
PROJECT_NAME="${2:-$(basename "${TARGET_REPO}")}"
PROJECT_DESC="${3:-Autonomous Dark Software Factory Operational Node}"
TIER="${4:-60}"
EXECUTOR="${5:-docker}"

FACTORY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# OS / Subsystem Detection
OS_TYPE="$(uname -s 2>/dev/null || echo "Unknown")"
IS_WSL=false
if [[ -f /proc/version ]] && grep -qi "microsoft" /proc/version; then
  IS_WSL=true
fi

echo "🚀 [DarkOS] Bootstrapping Operational Factory Node (Standard 42 PTIA)"
echo "  • Target Repository : ${TARGET_REPO}"
echo "  • Project Name      : ${PROJECT_NAME}"
echo "  • Poset Stratum     : Tier ${TIER}"
echo "  • Sandbox Engine    : ${EXECUTOR}"
echo "  • Host Platform     : ${OS_TYPE} (WSL: ${IS_WSL})"
echo "  • Agent Agnosticism : AGY, Claude, Cursor, Pi, OpenCode, Codex"
echo "------------------------------------------------------------------"

# 1. Prefer Python-native DarkOS CLI bootstrapper
if command -v darkos >/dev/null 2>&1; then
  darkos init "${TARGET_REPO}" \
    --name "${PROJECT_NAME}" \
    --desc "${PROJECT_DESC}" \
    --tier "${TIER}" \
    --executor "${EXECUTOR}"
elif [[ -f "${FACTORY_DIR}/src/darkos/cli.py" ]]; then
  if command -v uv >/dev/null 2>&1; then
    PYTHONPATH="${FACTORY_DIR}/src" uv run python3 -m darkos.cli init "${TARGET_REPO}" \
      --name "${PROJECT_NAME}" \
      --desc "${PROJECT_DESC}" \
      --tier "${TIER}" \
      --executor "${EXECUTOR}"
  else
    PYTHONPATH="${FACTORY_DIR}/src" python3 -m darkos.cli init "${TARGET_REPO}" \
      --name "${PROJECT_NAME}" \
      --desc "${PROJECT_DESC}" \
      --tier "${TIER}" \
      --executor "${EXECUTOR}"
  fi
else
  # 2. Direct execution via python inline runner loading isolated templates
  PY_RUNNER="python3"
  if command -v uv >/dev/null 2>&1; then
    PY_RUNNER="uv run python3"
  fi
  $PY_RUNNER -c "
import sys
from pathlib import Path
sys.path.insert(0, '${FACTORY_DIR}/src')
from darkos.control.init import RepositoryScaffolder
res = RepositoryScaffolder.bootstrap_repository(
    target_path='${TARGET_REPO}',
    name='${PROJECT_NAME}',
    desc='${PROJECT_DESC}',
    stratum_tier=int('${TIER}'),
    executor='${EXECUTOR}',
    factory_dir=Path('${FACTORY_DIR}')
)
if res.errors:
    print(f'❌ Scaffolding errors: {res.errors}', file=sys.stderr)
    sys.exit(1)
print(f'✅ Scaffolding complete: {len(res.files_created)} files projected from archetypes.')
"
fi

echo "------------------------------------------------------------------"
echo "🎉 Node bootstrap complete: Compliant with Standard 26 & Standard 42."
