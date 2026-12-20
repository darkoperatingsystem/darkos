#!/usr/bin/env bash
# Publish a darkos release to the public downstream through a pull request.
#
# Exports a committed upstream ref with export_public.py (sensitive-content and
# link gates on), commits it to a new release branch that starts from the public
# base branch, pushes that branch, and optionally opens the pull request.
# Tag the merge commit and create the GitHub release after the PR merges.
#
# Usage:
#   scripts/release/publish_public.sh VERSION [--ref REF] [--branch BRANCH]
#       [--message MSG] [--base BRANCH] [--repo URL] [--author "Name <email>"]
#       [--out DIR] [--open-pr]
#
# Example:
#   scripts/release/publish_public.sh 3.1.0 --ref main --open-pr
#
# Environment defaults: DARKOS_PUBLIC_REPO, DARKOS_PUBLIC_BASE. The author is required:
# --author or DARKOS_PUBLIC_AUTHOR (kept out of the script so no address ships in it).
set -euo pipefail

usage() { sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }

[[ $# -ge 1 ]] || usage 2
[[ $1 == -h || $1 == --help ]] && usage 0
version=${1#v}; shift

ref=main
repo=${DARKOS_PUBLIC_REPO:-https://github.com/darkoperatingsystem/darkos.git}
author=${DARKOS_PUBLIC_AUTHOR:-}
base=${DARKOS_PUBLIC_BASE:-main}
branch="release/v$version"
message="DarkOS v$version"
out=""
open_pr=0

while [[ $# -gt 0 ]]; do
  case $1 in
    --ref) ref=$2; shift 2 ;;
    --branch) branch=$2; shift 2 ;;
    --message) message=$2; shift 2 ;;
    --base) base=$2; shift 2 ;;
    --repo) repo=$2; shift 2 ;;
    --author) author=$2; shift 2 ;;
    --out) out=$2; shift 2 ;;
    --open-pr) open_pr=1; shift ;;
    -h|--help) usage 0 ;;
    *) echo "publish_public: unknown argument $1" >&2; usage 2 ;;
  esac
done

[[ -n $author ]] || { echo "publish_public: set --author \"Name <email>\" or DARKOS_PUBLIC_AUTHOR" >&2; exit 2; }
root=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
if [[ -z $out ]]; then
  out=$(mktemp -d "${TMPDIR:-/tmp}/darkos-export.XXXXXX")
  trap 'rm -rf "$out"' EXIT
fi

python3 "$root/scripts/release/export_public.py" --ref "$ref" --out "$out" \
  --publish "$repo" --branch "$branch" --base "$base" \
  --message "$message" --author "$author"

if [[ $open_pr -eq 1 ]]; then
  slug=${repo#https://github.com/}; slug=${slug%.git}
  gh pr create -R "$slug" --base "$base" --head "$branch" --title "$message" \
    --body "Public export of upstream \`$ref\` for v$version. After merging, tag the merge commit v$version and create the GitHub release."
fi
