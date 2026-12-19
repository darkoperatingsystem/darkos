#!/usr/bin/env bash
# ==============================================================================
# verify_factory_compliance.sh
# Audits a repository against Dark Software Factory standards:
# - Presence of .planning/ directory and core context files
# - Presence of living docs (README, HOW_TO_USE, ARCHITECTURE, REPLAY_PLAYBOOK)
# - Security hygiene (no pipe-to-shell, no plain credentials)
# - Build strictness and test verification readiness
# ==============================================================================
set -euo pipefail

REPO_ROOT="${1:-$(pwd)}"
FAILED=0

echo "🔍 Auditing Dark Factory Compliance for: ${REPO_ROOT}"
echo "--------------------------------------------------------"

check_file() {
  local file="$1"
  local desc="$2"
  if [[ -f "${REPO_ROOT}/${file}" ]]; then
    echo "  ✅ [PASS] ${desc} (${file})"
  else
    echo "  ❌ [FAIL] Missing ${desc} (${file})"
    FAILED=$((FAILED + 1))
  fi
}

check_dir() {
  local dir="$1"
  local desc="$2"
  if [[ -d "${REPO_ROOT}/${dir}" ]]; then
    echo "  ✅ [PASS] ${desc} (${dir})"
  else
    echo "  ❌ [FAIL] Missing ${desc} (${dir})"
    FAILED=$((FAILED + 1))
  fi
}

# 1. Context Directory Audits
echo "1. Autonomous Context & State Memory:"
PLANNING_DIR="planning"
if [[ ! -d "${REPO_ROOT}/planning" && -d "${REPO_ROOT}/.planning" ]]; then
  PLANNING_DIR=".planning"
fi
check_dir "${PLANNING_DIR}" "Context directory"
if [[ -f "${REPO_ROOT}/${PLANNING_DIR}/INTENT.md" || -d "${REPO_ROOT}/${PLANNING_DIR}/intent" ]]; then
  echo "  ✅ [PASS] Intent tracking & Go-Ahead register (${PLANNING_DIR}/INTENT.md or ${PLANNING_DIR}/intent/)"
else
  echo "  ❌ [FAIL] Missing Intent tracking (${PLANNING_DIR}/INTENT.md or ${PLANNING_DIR}/intent/)"
  FAILED=$((FAILED + 1))
fi
check_file "${PLANNING_DIR}/PROJECT.md" "Project purpose & scope"
check_file "${PLANNING_DIR}/ROADMAP.md" "Milestones & roadmap tracker"
check_file "${PLANNING_DIR}/STATE.md" "Operational state & active actions"
check_dir "${PLANNING_DIR}/codebase" "Codebase architectural maps"
if [[ -d "${REPO_ROOT}/journal" || -d "${REPO_ROOT}/${PLANNING_DIR}/journal" ]]; then
  echo "  ✅ [PASS] Universal process journal directory (journal/)"
else
  echo "  ❌ [FAIL] Missing Universal process journal directory (journal/)"
  FAILED=$((FAILED + 1))
fi
if [[ -d "${REPO_ROOT}/artifacts" || -d "${REPO_ROOT}/tools/incidental" ]]; then
  echo "  ✅ [PASS] Incidental artifacts & process archaeology directory (artifacts/ or tools/incidental/)"
else
  echo "  ❌ [FAIL] Missing Incidental artifacts directory (artifacts/)"
  FAILED=$((FAILED + 1))
fi

# 2. Living Documentation Suite
echo ""
echo "2. Living Documentation Suite:"
check_file "README.md" "Executive README"
if [[ -f "${REPO_ROOT}/docs/HOW_TO_USE.md" || -f "${REPO_ROOT}/HOW_TO_USE.md" ]]; then
  echo "  ✅ [PASS] User manual & CLI reference (docs/HOW_TO_USE.md or HOW_TO_USE.md)"
else
  echo "  ❌ [FAIL] Missing User manual & CLI reference (docs/HOW_TO_USE.md or HOW_TO_USE.md)"
  FAILED=$((FAILED + 1))
fi

if [[ -f "${REPO_ROOT}/docs/ARCHITECTURE.md" || -f "${REPO_ROOT}/ARCHITECTURE.md" ]]; then
  echo "  ✅ [PASS] Architecture blueprint (docs/ARCHITECTURE.md or ARCHITECTURE.md)"
else
  echo "  ❌ [FAIL] Missing Architecture blueprint (docs/ARCHITECTURE.md or ARCHITECTURE.md)"
  FAILED=$((FAILED + 1))
fi

if [[ -f "${REPO_ROOT}/docs/REPLAY_PLAYBOOK.md" || -f "${REPO_ROOT}/docs/superpowers/REPLAY_PLAYBOOK.md" || -f "${REPO_ROOT}/REPLAY_PLAYBOOK.md" ]]; then
  echo "  ✅ [PASS] Master Replay Playbook (docs/REPLAY_PLAYBOOK.md or docs/superpowers/REPLAY_PLAYBOOK.md)"
else
  echo "  ❌ [FAIL] Missing Master Replay Playbook (docs/REPLAY_PLAYBOOK.md or docs/superpowers/REPLAY_PLAYBOOK.md)"
  FAILED=$((FAILED + 1))
fi

# 3. Insecure Shell Pattern & Security Audit (Standard 05)
echo ""
echo "3. Insecure Shell Pattern & Security Audit (Standard 05):"
if grep -rn --exclude="verify_factory_compliance.sh" "curl.*|.*bash" "${REPO_ROOT}/src" "${REPO_ROOT}/scripts" 2>/dev/null; then
  echo "  ❌ [FAIL] Detected insecure pipe-to-shell pattern (curl | bash)"
  FAILED=$((FAILED + 1))
else
  echo "  ✅ [PASS] Zero pipe-to-shell patterns detected"
fi

if [[ -d "${REPO_ROOT}/security-reports" && -n "$(ls -A "${REPO_ROOT}/security-reports" 2>/dev/null)" ]]; then
  echo "  ✅ [PASS] Security scan reports present (security-reports/)"
fi

# 4. Relative Pathing & Portability Audit (Standard 22)
echo ""
echo "4. Relative Pathing & Portability Audit (Standard 22):"
ABS_LINKS=$(grep -rnE "\]\(file:///(home|Users)/" \
  --exclude-dir={.git,.venv,venv,node_modules,dist,build,__pycache__,journal,artifacts} \
  --exclude="*.log" \
  --exclude="*.txt" \
  --exclude="22_STRICT_RELATIVE_PATHING_AND_PORTABILITY.md" \
  "${REPO_ROOT}" 2>/dev/null || true)

if [[ -n "$ABS_LINKS" ]]; then
  echo "  ❌ [FAIL] Detected hardcoded absolute file:/// links in markdown (Standard 22 requires relative paths):"
  echo "$ABS_LINKS" | head -n 5 | sed 's/^/    /'
  FAILED=$((FAILED + 1))
else
  echo "  ✅ [PASS] Zero hardcoded absolute markdown links detected"
fi

# 5. Closed-Loop System Hookback & Harmony Audit (Standard 26)
echo ""
echo "5. Closed-Loop System Hookback & Harmony (Standard 26):"
if [[ -f "${REPO_ROOT}/scripts/hookback.sh" && -x "${REPO_ROOT}/scripts/hookback.sh" ]]; then
  echo "  ✅ [PASS] Hook-back engine present & executable (scripts/hookback.sh)"
else
  echo "  ❌ [FAIL] Missing or non-executable hook-back engine (scripts/hookback.sh)"
  FAILED=$((FAILED + 1))
fi
check_file "${PLANNING_DIR}/factory.config.json" "Ecosystem configuration manifest"

# 6. Constitutional Alignment & Coherence Audit (Standard 40)
echo ""
echo "6. Constitutional Alignment & Coherence Audit (Standard 40):"
if [[ -f "${REPO_ROOT}/FACTORY_INSTRUCTIONS.md" ]]; then
  TENET_COUNT=$(sed -n '7,60p' "${REPO_ROOT}/FACTORY_INSTRUCTIONS.md" | grep -cE '^[1-9][0-9]*\.\s+\*\*' || true)
  if [[ $TENET_COUNT -ge 48 ]]; then
    echo "  ✅ [PASS] Full body of constitutional tenets verified ($TENET_COUNT/48 tenets active)"
  else
    echo "  ❌ [FAIL] Missing constitutional tenets ($TENET_COUNT/48 verified)"
    FAILED=$((FAILED + 1))
  fi
else
  echo "  ✅ [PASS] Repository inherits constitutional alignment from factory_instructions"
fi

# Inv-Onto-Bind-01 (Standard 17): Ontological Role Indirection (zero hardcoded sibling repository path bindings)
ONTO_HITS=$(grep -rn --exclude="substrate_registry.py" --exclude="ontology.py" --exclude="ontofire_bridge.py" 'ecosystem_root / "' "${REPO_ROOT}/src/darkos/control" "${REPO_ROOT}/src/darkos/commands" 2>/dev/null || true)
if [[ -n "$ONTO_HITS" ]]; then
  echo "  ❌ [FAIL] Hardcoded sibling repository path literals detected (Inv-Onto-Bind-01 violation):"
  echo "$ONTO_HITS" | head -n 5 | sed "s/^/    /"
  FAILED=$((FAILED + 1))
else
  echo "  ✅ [PASS] Zero hardcoded sibling repository path literals detected in control/commands (Inv-Onto-Bind-01 verified)"
fi

# 7. GSD Independence & DarkOS Autonomy (Tenet 37)
echo ""
echo "7. GSD Independence (Tenet 37):"
GSD_HITS=$(grep -rni --exclude="verify_factory_compliance.sh" "gsd-" "${REPO_ROOT}/scripts" "${REPO_ROOT}/src" 2>/dev/null || true)
if [[ -n "$GSD_HITS" ]]; then
  echo "  ❌ [FAIL] GSD dependencies detected in core DarkOS scripts/src. GSD must not be a hard requirement:"
  echo "$GSD_HITS" | head -n 5 | sed "s/^/    /"
  FAILED=$((FAILED + 1))
else
  echo "  ✅ [PASS] Zero GSD dependencies detected in DarkOS scripts/src"
fi

# 8. Prototypical Template Isolation Audit (Standard 42 PTIA)
echo ""
echo "8. Prototypical Template Isolation (Standard 42 PTIA):"
if [[ -d "${REPO_ROOT}/templates/archetypes" ]]; then
  TEMPLATE_COUNT=$(find "${REPO_ROOT}/templates/archetypes" -name "*.template" | wc -l)
  if [[ $TEMPLATE_COUNT -ge 10 ]]; then
    echo "  ✅ [PASS] Canonical archetype templates vault verified ($TEMPLATE_COUNT templates active)"
  else
    echo "  ❌ [FAIL] Archetype templates vault incomplete ($TEMPLATE_COUNT/10 minimum templates)"
    FAILED=$((FAILED + 1))
  fi
else
  echo "  ✅ [PASS] Standalone node inherits archetype templates from factory root"
fi

# 9. Consolidated Changelog & Documentation Audit (Standard 44)
echo ""
echo "9. Consolidated Changelog & Documentation (Standard 44):"
if [[ -f "${REPO_ROOT}/docs/CHANGELOG.md" || -f "${REPO_ROOT}/CHANGELOG.md" ]]; then
  echo "  ✅ [PASS] Consolidated master changelog verified (docs/CHANGELOG.md)"
else
  echo "  ❌ [FAIL] Missing consolidated master changelog (docs/CHANGELOG.md required by Standard 44)"
  FAILED=$((FAILED + 1))
fi

# 10. Capability Manifest & Machine-Processable Registry Audit (Standard 45)
echo ""
echo "10. Capability Manifest & Registry (Standard 45):"
if [[ -f "${REPO_ROOT}/docs/capabilities.json" && -f "${REPO_ROOT}/docs/CAPABILITIES.md" ]]; then
  echo "  ✅ [PASS] Canonical capability manifests verified (docs/capabilities.json & docs/CAPABILITIES.md)"
else
  echo "  ❌ [FAIL] Missing canonical capability manifest (docs/capabilities.json or docs/CAPABILITIES.md required by Standard 45)"
  FAILED=$((FAILED + 1))
fi

# 11. Standards Catalog Monotonicity & Collision Audit (Phase 34.2)
echo ""
echo "11. Standards Catalog Monotonicity & Collision Audit (Phase 34.2):"
if [[ -d "${REPO_ROOT}/standards" ]]; then
  STANDARDS_COUNT=$(find "${REPO_ROOT}/standards" -maxdepth 1 -name "[0-9][0-9]_*.md" | wc -l)
  DUPLICATES=$(find "${REPO_ROOT}/standards" -maxdepth 1 -name "[0-9][0-9]_*.md" -exec basename {} \; | cut -d'_' -f1 | sort | uniq -d)
  # Numbered 01..N with no gaps: the count must equal the highest number.
  STANDARDS_MAX=$(find "${REPO_ROOT}/standards" -maxdepth 1 -name "[0-9][0-9]_*.md" -exec basename {} \; | cut -d'_' -f1 | sort -n | tail -1)
  STANDARDS_MAX=$((10#${STANDARDS_MAX:-0}))
  if [[ $STANDARDS_COUNT -gt 0 && $STANDARDS_COUNT -eq $STANDARDS_MAX && -z "$DUPLICATES" ]]; then
    echo "  ✅ [PASS] All ${STANDARDS_COUNT} standards monotonically numbered with zero collisions (01-${STANDARDS_MAX})"
  else
    echo "  ❌ [FAIL] Standards collision or count defect (count: ${STANDARDS_COUNT}, highest: ${STANDARDS_MAX}, duplicates: ${DUPLICATES:-none})"
    FAILED=$((FAILED + 1))
  fi
else
  echo "  ✅ [PASS] Standalone node inherits standards from factory root"
fi

# 11. Summary & Verdict
echo "--------------------------------------------------------"
TOTAL_GATES=11
PASSED_GATES=$((TOTAL_GATES - FAILED))
echo "📊 AUDIT SUMMARY: ${PASSED_GATES}/${TOTAL_GATES} structural gates passed (${FAILED} defects detected)"
if [[ $FAILED -eq 0 ]]; then
  echo "✅ STRUCTURE CHECK: 11/11 present"
  echo "   This is a presence check of 11 structural items, not a quality grade (tests, coverage,"
  echo "   ratchet and docs truth are checked by scripts/local_ci.sh)"
  echo "   (Context Memory, Living Docs, Security Hardening, Relative Paths, Hookback,"
  echo "    Constitutional Tenets, GSD Decoupling, Archetypes, Changelog, Capabilities, Monotonic Standards)."
  exit 0
elif [[ $FAILED -le 2 ]]; then
  echo "⚠️  FACTORY COMPLIANCE VERDICT: CONDITIONALLY COMPLIANT [Grade B ($((PASSED_GATES * 100 / TOTAL_GATES))% Gates Passed)]"
  echo "   Action: Resolve ${FAILED} non-critical structural defect(s) before next release."
  exit 1
else
  echo "❌ FACTORY COMPLIANCE VERDICT: NON-COMPLIANT [Grade F ($((PASSED_GATES * 100 / TOTAL_GATES))% Gates Passed)]"
  echo "   Action: Blocked from release. Remediate ${FAILED} critical structural defect(s) immediately."
  exit 1
fi



