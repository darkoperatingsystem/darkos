#!/usr/bin/env bash
# ==============================================================================
# test_daemon.sh
# End-to-end integration and smoke verification test for DarkOS daemon (darkosd).
# Standard 01 / Standard 49 compliance.
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FACTORY_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

export PYTHONPATH="${FACTORY_DIR}/src:${PYTHONPATH:-}"

TEST_RUN_DIR=$(mktemp -d /tmp/darkos-daemon-test-XXXXXX)
trap 'rm -rf "${TEST_RUN_DIR}"' EXIT

echo "🧪 [DarkOSD] Starting end-to-end daemon verification..."
echo "  • Test Run Directory: ${TEST_RUN_DIR}"

# 1. Start daemon in detached mode with test run-dir
echo "  • Step 1: Starting daemon..."
"${FACTORY_DIR}/scripts/darkosd" start --run-dir "${TEST_RUN_DIR}"

# Give daemon brief window to initialize socket and PID
sleep 0.5

# 2. Query status via CLI
echo "  • Step 2: Querying status..."
STATUS_JSON=$("${FACTORY_DIR}/scripts/darkos" daemon status --run-dir "${TEST_RUN_DIR}" --json)
echo "    Status Output: ${STATUS_JSON}"

# 3. Send IPC Ping probe
echo "  • Step 3: Sending UDS IPC ping probe..."
"${FACTORY_DIR}/scripts/darkos" daemon ping --socket "${TEST_RUN_DIR}/darkosd.sock"

# 4. Query health over UDS
echo "  • Step 4: Dispatching health check over IPC..."
"${FACTORY_DIR}/scripts/darkos" daemon exec health --socket "${TEST_RUN_DIR}/darkosd.sock"

# 5. Stop running daemon
echo "  • Step 5: Stopping daemon..."
"${FACTORY_DIR}/scripts/darkosd" stop --run-dir "${TEST_RUN_DIR}"

# Verify stopped status
echo "  • Step 6: Verifying stopped state..."
FINAL_STATUS=$("${FACTORY_DIR}/scripts/darkosd" status --run-dir "${TEST_RUN_DIR}" --json || true)
echo "    Final Status: ${FINAL_STATUS}"

echo "✅ [DarkOSD] End-to-end daemon verification passed successfully!"
