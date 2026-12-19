#!/usr/bin/env bash
# Render diagram sources (docs/diagrams/**/*.py) to SVG, next to each source.
#
# The diagrams are drawn with diagrams-as-code (pure Python, no Graphviz).
# This helper finds the library in one of three ways, in this order:
#
#   1. $DIAGRAMS_AS_CODE  a checkout of the library (run with `uv run --project`)
#   2. an installed `diagrams_as_code` Python package (python3 -m diagrams_as_code)
#   3. a `diagrams-as-code` executable on PATH
#
# Usage:
#   docs/diagrams/render.sh                      render every diagram
#   docs/diagrams/render.sh architecture         render one subdirectory
#   docs/diagrams/render.sh path/to/script.py    render one script
#   docs/diagrams/render.sh --check              render to a scratch copy and fail
#                                                if any committed SVG is stale
#   docs/diagrams/render.sh --lint [paths]       also report visual defects
#   docs/diagrams/render.sh --formats svg,png    override output formats (default svg)
#
# Paths are relative to docs/diagrams/ or absolute. Exit status is 0 on
# success, 1 on a render failure or (with --check) stale output, 2 when the
# library cannot be found.

set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CHECK=0
LINT=0
FORMATS="svg"
TARGETS=()

while [ $# -gt 0 ]; do
  case "$1" in
    --check) CHECK=1 ;;
    --lint) LINT=1 ;;
    --formats)
      shift
      FORMATS="${1:?--formats needs a value, for example svg,png}"
      ;;
    -h | --help)
      sed -n '2,24p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    -*)
      echo "render.sh: unknown option: $1" >&2
      exit 2
      ;;
    *) TARGETS+=("$1") ;;
  esac
  shift
done

# --- locate the library -------------------------------------------------------
DAC=()
if [ -n "${DIAGRAMS_AS_CODE:-}" ]; then
  if [ ! -f "$DIAGRAMS_AS_CODE/pyproject.toml" ]; then
    echo "render.sh: DIAGRAMS_AS_CODE=$DIAGRAMS_AS_CODE is not a diagrams-as-code checkout" >&2
    exit 2
  fi
  command -v uv > /dev/null || {
    echo "render.sh: uv is required when DIAGRAMS_AS_CODE is set" >&2
    exit 2
  }
  DAC=(uv run --quiet --project "$DIAGRAMS_AS_CODE" diagrams-as-code)
elif python3 -c "import diagrams_as_code" 2> /dev/null; then
  DAC=(python3 -m diagrams_as_code)
elif command -v diagrams-as-code > /dev/null; then
  DAC=(diagrams-as-code)
else
  cat >&2 << 'EOF'
render.sh: cannot find diagrams-as-code. Either

  git clone https://github.com/bsommers/diagrams-as-code
  export DIAGRAMS_AS_CODE=/path/to/diagrams-as-code     (needs uv)

or install the package into the active environment.
EOF
  exit 2
fi

# --- resolve targets ----------------------------------------------------------
if [ ${#TARGETS[@]} -eq 0 ]; then
  TARGETS=("$HERE")
fi
ABS=()
for t in "${TARGETS[@]}"; do
  if [ -e "$t" ]; then
    ABS+=("$(cd "$(dirname "$t")" && pwd)/$(basename "$t")")
  elif [ -e "$HERE/$t" ]; then
    ABS+=("$HERE/$t")
  else
    echo "render.sh: no such path: $t" >&2
    exit 2
  fi
done

# uv changes nothing about the working directory with --project, but scripts
# may be given relative to it, so always pass absolute paths.
run_render() { # run_render <outdir-or-empty> <paths...>
  local out="$1"
  shift
  if [ -n "$out" ]; then
    "${DAC[@]}" render --format "$FORMATS" --out "$out" "$@"
  else
    "${DAC[@]}" render --format "$FORMATS" "$@"
  fi
}

status=0

if [ "$LINT" -eq 1 ]; then
  "${DAC[@]}" lint "${ABS[@]}" || status=1
fi

if [ "$CHECK" -eq 0 ]; then
  run_render "" "${ABS[@]}" || status=1
  exit "$status"
fi

# --check: render each target into a scratch dir, compare with what is committed.
SCRATCH="$(mktemp -d "${TMPDIR:-/tmp}/diagrams-check.XXXXXX")"
trap 'rm -rf "$SCRATCH"' EXIT
stale=0
for p in "${ABS[@]}"; do
  if [ -d "$p" ]; then
    run_render "$SCRATCH/out" "$p" > /dev/null || status=1
    while IFS= read -r -d '' fresh; do
      rel="${fresh#"$SCRATCH"/out/}"
      if ! cmp -s "$fresh" "$p/$rel"; then
        disp="${p#"$HERE"}"
        echo "stale: docs/diagrams${disp:+$disp}/$rel" >&2
        stale=1
      fi
    done < <(find "$SCRATCH/out" -type f -name '*.svg' -print0)
  else
    run_render "$SCRATCH/file" "$p" > /dev/null || status=1
    for fresh in "$SCRATCH"/file/*.svg; do
      [ -e "$fresh" ] || continue
      cmp -s "$fresh" "$(dirname "$p")/$(basename "$fresh")" || {
        echo "stale: ${p#"$HERE"/}" >&2
        stale=1
      }
    done
    rm -rf "$SCRATCH/file"
  fi
done
[ "$stale" -eq 0 ] || status=1
exit "$status"
