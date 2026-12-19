#!/usr/bin/env bash
# ==============================================================================
# init_factory_repo.sh
# Bootstraps any repository with Dark Software Factory standards, context
# directory (.planning/), templates, and living documentation.
#
# DEPRECATED: Use 'darkos init' or 'scripts/bootstrap_repo.sh' directly.
# This wrapper forwards to bootstrap_repo.sh while preserving fallback behavior.
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo >&2 "⚠️  [DEPRECATION NOTICE] 'scripts/init_factory_repo.sh' is deprecated. Use 'darkos init' or 'scripts/bootstrap_repo.sh' instead."

if [[ -x "${SCRIPT_DIR}/bootstrap_repo.sh" ]]; then
  exec "${SCRIPT_DIR}/bootstrap_repo.sh" "$@"
fi

REPO_ROOT="${1:-$(pwd)}"
FACTORY_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

echo "🚀 Initializing Dark Software Factory standards in: ${REPO_ROOT}"

# 1. Create standard directory layout
mkdir -p "${REPO_ROOT}/.planning/intent"
mkdir -p "${REPO_ROOT}/.planning/codebase"
mkdir -p "${REPO_ROOT}/.planning/plans"
mkdir -p "${REPO_ROOT}/.planning/playbooks"
mkdir -p "${REPO_ROOT}/.security-reports"
mkdir -p "${REPO_ROOT}/docs/superpowers/plans"
mkdir -p "${REPO_ROOT}/scripts"

# 2. Copy core context templates if not already present
if [[ ! -f "${REPO_ROOT}/.planning/INTENT.md" ]]; then
  echo "🎯 Creating .planning/INTENT.md..."
  cp "${FACTORY_DIR}/templates/INTENT_TEMPLATE.md" "${REPO_ROOT}/.planning/INTENT.md"
fi

if [[ ! -f "${REPO_ROOT}/.planning/PROJECT.md" ]]; then
  echo "📄 Creating .planning/PROJECT.md..."
  cp "${FACTORY_DIR}/templates/PROJECT_PURPOSE_TEMPLATE.md" "${REPO_ROOT}/.planning/PROJECT.md"
fi

if [[ ! -f "${REPO_ROOT}/.planning/ROADMAP.md" ]]; then
  echo "🗺️  Creating .planning/ROADMAP.md..."
  cp "${FACTORY_DIR}/templates/ROADMAP_TEMPLATE.md" "${REPO_ROOT}/.planning/ROADMAP.md"
fi

if [[ ! -f "${REPO_ROOT}/.planning/STATE.md" ]]; then
  echo "📍 Creating .planning/STATE.md..."
  cp "${FACTORY_DIR}/templates/STATE_TEMPLATE.md" "${REPO_ROOT}/.planning/STATE.md"
fi

# 3. Copy codebase map templates
for map_file in ARCHITECTURE.md DATA_FLOW.md CONVENTIONS.md TESTING.md; do
  if [[ ! -f "${REPO_ROOT}/.planning/codebase/${map_file}" ]]; then
    echo "🗺️  Initializing .planning/codebase/${map_file}..."
    touch "${REPO_ROOT}/.planning/codebase/${map_file}"
  fi
done

# 4. Copy Replay Playbook template
if [[ ! -f "${REPO_ROOT}/docs/superpowers/REPLAY_PLAYBOOK.md" ]]; then
  echo "📖 Creating docs/superpowers/REPLAY_PLAYBOOK.md..."
  cp "${FACTORY_DIR}/templates/REPLAY_PLAYBOOK_TEMPLATE.md" "${REPO_ROOT}/docs/superpowers/REPLAY_PLAYBOOK.md"
fi

# 5. Copy Pull Request template
mkdir -p "${REPO_ROOT}/.github"
if [[ ! -f "${REPO_ROOT}/.github/pull_request_template.md" ]]; then
  echo "📋 Creating .github/pull_request_template.md..."
  cp "${FACTORY_DIR}/templates/PULL_REQUEST_TEMPLATE.md" "${REPO_ROOT}/.github/pull_request_template.md"
fi

echo "✅ Dark Factory structure successfully initialized in ${REPO_ROOT}."
echo "👉 Next steps: Complete .planning/PROJECT.md and .planning/STATE.md to establish initial context."
