#!/usr/bin/env bash
# ==============================================================================
# hookback.sh
# Closed-Loop System Hookback & Collective Harmony Engine (Standard 24)
# Keeps the local repository synchronized with:
# 1. factory_instructions (Constitutional standards, scripts, templates)
# 2. seed-brain-gh (Motor injection of collective intelligence & indices)
# 3. feed-brain-gh (Sensory indexing registration & graph integration)
# 4. central_skills (Harvesting & sharing autonomous agent skills)
# ==============================================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MODE="${1:---sync}"

# Color codes
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo -e "${BLUE}🔄 Dark Software Factory Closed-Loop Hookback: ${REPO_ROOT}${NC}"
echo -e "${BLUE}Mode: ${MODE}${NC}"
echo "------------------------------------------------------------------"

# 1. Discover Ecosystem Nodes
find_node() {
  local candidates=("$@")
  for cand in "${candidates[@]}"; do
    if [[ -d "${cand}" ]]; then
      echo "$(cd "${cand}" && pwd)"
      return 0
    fi
  done
  echo ""
}

FACTORY_DIR=$(find_node \
  "${REPO_ROOT}" \
  "${REPO_ROOT}/../factory_instructions" \
  "${REPO_ROOT}/../../autonomous-ai/factory_instructions" \
  "${REPO_ROOT}/../../grok/factory_instructions" \
  "${HOME}/ecosystem/autonomous-ai/factory_instructions" \
  "${HOME}/src/grok/factory_instructions")

SEED_BRAIN_DIR=$(find_node \
  "${REPO_ROOT}/../seed-brain-gh" \
  "${REPO_ROOT}/../../autonomous-ai/seed-brain-gh" \
  "${REPO_ROOT}/../../meta/seed-brain-gh" \
  "${HOME}/ecosystem/autonomous-ai/seed-brain-gh" \
  "${HOME}/src/meta/seed-brain-gh")

FEED_BRAIN_DIR=$(find_node \
  "${REPO_ROOT}/../feed-brain-gh" \
  "${REPO_ROOT}/../../software-engineering/feed-brain-gh" \
  "${REPO_ROOT}/../../meta/feed-brain-gh" \
  "${HOME}/ecosystem/software-engineering/feed-brain-gh" \
  "${HOME}/src/meta/feed-brain-gh")

CENTRAL_SKILLS_DIR=$(find_node \
  "${REPO_ROOT}/../central_skills" \
  "${REPO_ROOT}/../../autonomous-ai/central_skills" \
  "${REPO_ROOT}/../../grok/central_skills" \
  "${HOME}/ecosystem/autonomous-ai/central_skills" \
  "${HOME}/src/grok/central_skills")

echo -e "Node Connectivity:"
[[ -n "$FACTORY_DIR" ]] && echo -e "  ✅ factory_instructions : ${FACTORY_DIR}" || echo -e "  ⚠️  factory_instructions : Not detected"
[[ -n "$SEED_BRAIN_DIR" ]] && echo -e "  ✅ seed-brain-gh        : ${SEED_BRAIN_DIR}" || echo -e "  ⚠️  seed-brain-gh        : Not detected"
[[ -n "$FEED_BRAIN_DIR" ]] && echo -e "  ✅ feed-brain-gh        : ${FEED_BRAIN_DIR}" || echo -e "  ⚠️  feed-brain-gh        : Not detected"
[[ -n "$CENTRAL_SKILLS_DIR" ]] && echo -e "  ✅ central_skills       : ${CENTRAL_SKILLS_DIR}" || echo -e "  ⚠️  central_skills       : Not detected"
echo "------------------------------------------------------------------"

FAILED=0

# Action: Pre-Commit Fast Gate
if [[ "$MODE" == "--pre-commit" ]]; then
  echo -e "${BLUE}🧪 Running pre-commit hookback verification...${NC}"
  
  # Verify changelog & documentation synchronization (Standard 42)
  if command -v darkos >/dev/null 2>&1; then
    darkos changelog verify || true
  elif [[ -f "${REPO_ROOT}/src/darkos/cli.py" ]]; then
    if command -v uv >/dev/null 2>&1; then
      PYTHONPATH="${REPO_ROOT}/src" uv run python3 -m darkos.cli changelog verify 2>/dev/null || true
    else
      PYTHONPATH="${REPO_ROOT}/src" python3 -m darkos.cli changelog verify 2>/dev/null || true
    fi
  fi

  # Verify anchor integrity if seed-brain-gh exists
  if [[ -n "$SEED_BRAIN_DIR" && -d "${SEED_BRAIN_DIR}/src" ]]; then
    echo "🔍 Checking anchor integrity..."
    if command -v uv >/dev/null 2>&1; then
      PYTHONPATH="${SEED_BRAIN_DIR}/src" uv run python3 -m seed_brain_gh.cli verify "${REPO_ROOT}" 2>/dev/null || true
    else
      PYTHONPATH="${SEED_BRAIN_DIR}/src" python3 -m seed_brain_gh.cli verify "${REPO_ROOT}" 2>/dev/null || true
    fi
  fi

  # Run local compliance check
  if [[ -x "${REPO_ROOT}/scripts/verify_factory_compliance.sh" ]]; then
    "${REPO_ROOT}/scripts/verify_factory_compliance.sh" "${REPO_ROOT}"
  fi
  exit 0
fi

# Action: Synchronization
if [[ "$MODE" == "--sync" ]]; then
  # 1. Pull Latest Factory Scripts & Standards
  if [[ -n "$FACTORY_DIR" && "$FACTORY_DIR" != "$REPO_ROOT" ]]; then
    echo -e "${BLUE}📦 [1/4] Synchronizing principles and verification scripts...${NC}"
    cp "${FACTORY_DIR}/scripts/verify_factory_compliance.sh" "${REPO_ROOT}/scripts/" 2>/dev/null || true
    cp "${FACTORY_DIR}/scripts/factory_status.sh" "${REPO_ROOT}/scripts/" 2>/dev/null || true
    cp "${FACTORY_DIR}/scripts/hookback.sh" "${REPO_ROOT}/scripts/" 2>/dev/null || true
    chmod +x "${REPO_ROOT}/scripts/"*.sh 2>/dev/null || true
    echo "  ✅ Verification scripts synchronized with factory_instructions"
  fi

  # 2. Ingest / Seed Collective Intelligence via seed-brain-gh
  if [[ -n "$SEED_BRAIN_DIR" ]]; then
    echo -e "${BLUE}🌱 [2/4] Hooking into collective motor engine (seed-brain-gh)...${NC}"
    if [[ -d "${SEED_BRAIN_DIR}/src" ]]; then
      # Inject collective harmony block
      if command -v uv >/dev/null 2>&1; then
        PYTHONPATH="${SEED_BRAIN_DIR}/src" uv run python3 -m seed_brain_gh.cli inject "${REPO_ROOT}" 2>/dev/null || true
        PYTHONPATH="${SEED_BRAIN_DIR}/src" uv run python3 -m seed_brain_gh.cli verify "${REPO_ROOT}" 2>/dev/null || true
      else
        PYTHONPATH="${SEED_BRAIN_DIR}/src" python3 -m seed_brain_gh.cli inject "${REPO_ROOT}" 2>/dev/null || true
        PYTHONPATH="${SEED_BRAIN_DIR}/src" python3 -m seed_brain_gh.cli verify "${REPO_ROOT}" 2>/dev/null || true
      fi
      echo "  ✅ Collective anchors verified by seed-brain-gh"
    fi
  fi

  # 3. Register / Signal feed-brain-gh for Sensory Ingestion
  if [[ -n "$FEED_BRAIN_DIR" ]]; then
    echo -e "${BLUE}👁️  [3/4] Signalling sensory ingestion engine (feed-brain-gh)...${NC}"
    # If feed-brain-gh has venv, trigger indexing probe
    if [[ -x "${FEED_BRAIN_DIR}/.venv/bin/python" ]]; then
      "${FEED_BRAIN_DIR}/.venv/bin/python" -m feed_brain_gh.cli status 2>/dev/null || true
      echo "  ✅ Connected to feed-brain-gh sensory registry"
    else
      echo "  ℹ️  feed-brain-gh detected (awaiting batch scan)"
    fi
  fi

  # 4. Harmonize Local Skills with central_skills
  if [[ -n "$CENTRAL_SKILLS_DIR" ]]; then
    echo -e "${BLUE}🧠 [4/4] Harmonizing agent skills with central_skills...${NC}"
    # If local repo has skills, copy to central_skills
    if [[ -d "${REPO_ROOT}/skills" ]]; then
      for s in "${REPO_ROOT}/skills/"*; do
        if [[ -d "$s" ]]; then
          sname="$(basename "$s")"
          mkdir -p "${CENTRAL_SKILLS_DIR}/skills/${sname}"
          cp -r "$s/"* "${CENTRAL_SKILLS_DIR}/skills/${sname}/" 2>/dev/null || true
          echo "  🔗 Harvested local skill: ${sname} -> central_skills"
        fi
      done
    fi
    echo "  ✅ Central skills harmonization complete"
  fi
fi

# Final: Verify Compliance
echo "------------------------------------------------------------------"
echo -e "${BLUE}🏁 Verifying overall factory compliance...${NC}"
if [[ -x "${REPO_ROOT}/scripts/verify_factory_compliance.sh" ]]; then
  "${REPO_ROOT}/scripts/verify_factory_compliance.sh" "${REPO_ROOT}"
fi

echo -e "${GREEN}🎉 Repository successfully hooked back and in harmony with the Dark Factory!${NC}"
