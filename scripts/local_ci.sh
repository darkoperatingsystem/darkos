#!/usr/bin/env bash
# Local CI (A+ roadmap M74). Hosted GitHub CI is off; run this before pushing.
#
#   ./scripts/local_ci.sh            full gate on the project Python
#   ./scripts/local_ci.sh --matrix   also run the test suite on Python 3.12-3.15
#   ./scripts/local_ci.sh --fast     skip coverage, the darklang build and the native tier
#
# Native tier (uplift PLAN 0.2): tests marked @pytest.mark.native skip with a
# reason when their binary is missing. Here the darklang binary is built and
# DARKOS_REQUIRE_NATIVE=darklang turns a missing binary into a failure, so the
# native tier cannot be skipped silently. Add ontofire/ontologic to
# DARKOS_REQUIRE_NATIVE when ONTOFIRE_BIN / ONTOLOGIC_BIN are set.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO_ROOT}"

MATRIX=0
FAST=0
for arg in "$@"; do
  case "$arg" in
    --matrix) MATRIX=1 ;;
    --fast) FAST=1 ;;
    -h|--help) sed -n '2,6p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

step() { printf '\n==> %s\n' "$*"; }

step "locked dependency sync"
uv sync --locked

# The darklang bridge tests need the native binary. Build it (never under
# /tmp; default is the gitignored repo-relative target/ directory, Standard 22)
# and point the bridge at it.
if [[ -z "${DARKLANG_BIN:-}" && $FAST -eq 0 ]]; then
  if command -v cargo >/dev/null 2>&1; then
    step "build darklang"
    export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-${REPO_ROOT}/target/cargo}"
    cargo build --quiet --release --manifest-path src/darklang/Cargo.toml
    export DARKLANG_BIN="${CARGO_TARGET_DIR}/release/darklang"
  else
    echo "cargo not found: the full gate needs darklang (install cargo or set DARKLANG_BIN)" >&2
    exit 1
  fi
fi
if [[ $FAST -eq 0 ]]; then
  REQUIRE="darklang"
  [[ -n "${ONTOFIRE_BIN:-}" ]] && REQUIRE="${REQUIRE},ontofire"
  [[ -n "${ONTOLOGIC_BIN:-}" ]] && REQUIRE="${REQUIRE},ontologic"
  export DARKOS_REQUIRE_NATIVE="${DARKOS_REQUIRE_NATIVE:-${REQUIRE}}"
fi

step "ruff + mypy ratchet"
uv run python scripts/ci_ratchet.py

step "import contracts"
PYTHONPATH=src uv run lint-imports --no-cache

step "tests"
if [[ $FAST -eq 1 ]]; then
  uv run pytest -q
else
  # Floor comes from [tool.coverage.report] fail_under in pyproject.toml.
  uv run pytest -q --cov=darkos --cov-report=
fi

if [[ $FAST -eq 0 ]]; then
  # Report-only until three consecutive weekly runs are green (uplift PLAN 0.2).
  SEED="${DARKOS_TEST_SHUFFLE_SEED:-$RANDOM}"
  step "tests in randomized order (seed ${SEED}, report-only)"
  if ! DARKOS_TEST_SHUFFLE_SEED="${SEED}" uv run pytest -q -p no:cacheprovider; then
    echo "REPORT-ONLY: randomized-order run failed with seed ${SEED}" >&2
  fi
fi

if [[ $MATRIX -eq 1 ]]; then
  for py in 3.12 3.13 3.14 3.15; do
    step "tests on Python ${py}"
    uv run --isolated --python "${py}" --group dev pytest -q -p no:cacheprovider
  done
fi

step "factory compliance"
./scripts/verify_factory_compliance.sh .

step "capabilities manifest"
uv run darkos capabilities --verify --run-commands

step "changelog sync"
uv run darkos changelog verify

step "docs truth"
uv run darkos docs verify

printf '\nlocal CI passed\n'
