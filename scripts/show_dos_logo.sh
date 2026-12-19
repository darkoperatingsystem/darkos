#!/usr/bin/env bash
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FACTORY_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

if command -v darkos >/dev/null 2>&1; then
  exec darkos logo "$@"
elif [[ -f "${FACTORY_DIR}/src/darkos/cli.py" ]]; then
  export PYTHONPATH="${FACTORY_DIR}/src:${PYTHONPATH:-}"
  if command -v uv >/dev/null 2>&1; then
    exec uv run python3 -m darkos.cli logo "$@"
  else
    exec python3 -m darkos.cli logo "$@"
  fi
else
  cat "${FACTORY_DIR}/assets/logo.ascii"
fi
