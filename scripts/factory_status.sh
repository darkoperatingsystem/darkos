#!/usr/bin/env bash
# ==============================================================================
# factory_status.sh
# Real-Time Telemetry Dashboard for Dark Software Factory Operations.
#
# DEPRECATED: Use 'darkos status' directly. This wrapper forwards to the native
# DarkOS CLI cockpit while preserving standalone fallback functionality.
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FACTORY_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

# If darkos CLI is available, forward directly to darkos status
if command -v darkos >/dev/null 2>&1; then
  echo >&2 "⚠️  [DEPRECATION NOTICE] 'scripts/factory_status.sh' is deprecated. Use 'darkos status' directly."
  exec darkos status "$@"
elif [[ -f "${FACTORY_DIR}/src/darkos/cli.py" ]]; then
  echo >&2 "⚠️  [DEPRECATION NOTICE] 'scripts/factory_status.sh' is deprecated. Use 'darkos status' directly."
  export PYTHONPATH="${FACTORY_DIR}/src:${PYTHONPATH:-}"
  if command -v uv >/dev/null 2>&1; then
    exec uv run python3 -m darkos.cli status "$@"
  else
    exec python3 -m darkos.cli status "$@"
  fi
fi

# Fallback standalone bash dashboard if run in an environment without DarkOS python package
REPO_ROOT="${1:-$(pwd)}"

# ANSI Colors & Formatting
CYAN='\033[0;36m'
BRIGHT_CYAN='\033[1;36m'
PURPLE='\033[0;35m'
BRIGHT_PURPLE='\033[1;35m'
GREEN='\033[0;32m'
BRIGHT_GREEN='\033[1;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
WHITE='\033[1;37m'
GRAY='\033[0;90m'
NC='\033[0m' # No Color
BOLD='\033[1m'

clear_screen() {
  printf "\033[H\033[2J"
}

render_header() {
  echo -e "${BRIGHT_PURPLE}╔══════════════════════════════════════════════════════════════════════════════════╗${NC}"
  echo -e "${BRIGHT_PURPLE}║${NC}   ${BRIGHT_CYAN}⚡ DARK SOFTWARE FACTORY OPERATIONAL TELEMETRY COCKPIT ⚡${NC}                 ${BRIGHT_PURPLE}║${NC}"
  echo -e "${BRIGHT_PURPLE}╚══════════════════════════════════════════════════════════════════════════════════╝${NC}"
  echo -e "${GRAY}Repository:${NC} ${WHITE}${REPO_ROOT}${NC}  │  ${GRAY}Time:${NC} ${WHITE}$(date -u +"%Y-%m-%d %H:%M:%S UTC")${NC}"
  echo ""
}

render_intent_box() {
  echo -e "${BOLD}${CYAN}🎯 [STAGE 0] INTENT & GO-AHEAD STATUS${NC}"
  echo -e "${GRAY}──────────────────────────────────────────────────────────────────────────────────${NC}"
  if [[ -f "${REPO_ROOT}/.planning/INTENT.md" ]]; then
    head -n 12 "${REPO_ROOT}/.planning/INTENT.md" | sed 's/^/  /'
  elif [[ -d "${REPO_ROOT}/.planning/intent" ]]; then
    local latest_intent
    latest_intent=$(find "${REPO_ROOT}/.planning/intent" -name "*.md" | sort -r | head -n 1)
    if [[ -n "$latest_intent" ]]; then
      head -n 8 "$latest_intent" | sed 's/^/  /'
    fi
  else
    echo -e "  ${YELLOW}⚠️  No .planning/INTENT.md found. Intent tracking pending.${NC}"
  fi
  echo ""
}

render_state_box() {
  echo -e "${BOLD}${PURPLE}📍 [STAGE 1+] ACTIVE OPERATIONAL STATE (LIGHTS-OUT SWARM)${NC}"
  echo -e "${GRAY}──────────────────────────────────────────────────────────────────────────────────${NC}"
  if [[ -f "${REPO_ROOT}/.planning/STATE.md" ]]; then
    grep -E '^\*\*(Last Updated|Active Milestone|Active Phase|Current Status):' "${REPO_ROOT}/.planning/STATE.md" | sed 's/^/  /' || true
    echo ""
    echo -e "  ${BOLD}${WHITE}Immediate Next Actions:${NC}"
    grep -E '^[0-9]+\. \[[ x]\]' "${REPO_ROOT}/.planning/STATE.md" | sed 's/^/    /' || true
  else
    echo -e "  ${RED}❌ No .planning/STATE.md found.${NC}"
  fi
  echo ""
}

render_health_box() {
  echo -e "${BOLD}${GREEN}🧪 FACTORY VERIFICATION & SECURITY HEALTH${NC}"
  echo -e "${GRAY}──────────────────────────────────────────────────────────────────────────────────${NC}"
  
  # Git branch & status
  local branch
  branch=$(git -C "${REPO_ROOT}" branch --show-current 2>/dev/null || echo "detached/none")
  local commit_count
  commit_count=$(git -C "${REPO_ROOT}" rev-list --count HEAD 2>/dev/null || echo "0")
  local latest_commit
  latest_commit=$(git -C "${REPO_ROOT}" log -1 --oneline 2>/dev/null || echo "no commits")
  
  echo -e "  ${GRAY}Git Branch:${NC} ${WHITE}${branch}${NC}  │  ${GRAY}Commits:${NC} ${WHITE}${commit_count}${NC}  │  ${GRAY}Head:${NC} ${WHITE}${latest_commit}${NC}"
  
  # Compliance status
  if [[ -x "${REPO_ROOT}/scripts/verify_factory_compliance.sh" ]]; then
    if "${REPO_ROOT}/scripts/verify_factory_compliance.sh" "${REPO_ROOT}" > /dev/null 2>&1; then
      echo -e "  ${GRAY}Factory Compliance:${NC} ${BRIGHT_GREEN}✅ STRUCTURE CHECK PASS (11/11 present)${NC}"
    else
      echo -e "  ${GRAY}Factory Compliance:${NC} ${YELLOW}⚠️  DEFECTS DETECTED${NC}"
    fi
  fi
  echo ""
}

# Main Execution
render_header
render_intent_box
render_state_box
render_health_box
echo -e "${GRAY}──────────────────────────────────────────────────────────────────────────────────${NC}"
echo -e "${BRIGHT_CYAN}Mode: Human Spectator Dashboard │ Swarm: Autonomous Active │ Status: Operational${NC}"
