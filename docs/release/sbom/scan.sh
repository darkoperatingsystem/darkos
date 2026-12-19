#!/usr/bin/env bash
# Regenerate the vulnerability-scan inputs and raw outputs under docs/release/sbom/scans/.
#
# Requires: uv, cargo-deny, network access (PyPI JSON API, api.osv.dev, RustSec advisory DB).
# Exit status is 0 when the scans ran, even if they found advisories; read
# scans/vulnerability-summary.md (python3 docs/release/sbom/vuln_summary.py) for the verdict.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
OUT="$HERE/scans"
PIP_AUDIT="pip-audit==2.10.1"
mkdir -p "$OUT"
cd "$ROOT"

# 1. Pin sets. Duplicate pins that differ only by Python branch (e.g. filelock 4.1.0 for
#    python<3.11, 4.2.12 for >=3.11) cannot be resolved together, so audit them separately.
#    Markers are stripped; the branch split is kept by the file names.
uv export --frozen --all-groups --all-extras --no-emit-project --no-hashes --no-header --no-annotate \
  | grep -v '^-e' > "$OUT/requirements-all.txt"
uv export --frozen --no-dev --no-emit-project --no-hashes --no-header --no-annotate \
  | grep -v '^-e' > "$OUT/requirements-runtime.txt"
grep -v "< '3.11'" "$OUT/requirements-all.txt" | sed 's/ *;.*$//' | sort -u > "$OUT/pins-py311plus.txt"
grep -v ">= '3.11'" "$OUT/requirements-all.txt" | sed 's/ *;.*$//' | sort -u > "$OUT/pins-py310.txt"

# 2. pip-audit against the PyPI service (default) and OSV.
for branch in py311plus py310; do
  uvx --from "$PIP_AUDIT" pip-audit -r "$OUT/pins-$branch.txt" --no-deps --progress-spinner off \
    -f json -o "$OUT/pip-audit-$branch.json" >/dev/null 2>&1 || true
  uvx --from "$PIP_AUDIT" pip-audit -r "$OUT/pins-$branch.txt" --no-deps --progress-spinner off \
    --vulnerability-service osv -f json -o "$OUT/pip-audit-$branch-osv.json" >/dev/null 2>&1 || true
done

# 3. cargo-deny: RustSec advisories and license list for the darklang crate.
(
  cd src/darklang
  cargo deny --format json check advisories 2>&1 >/dev/null | grep -v '"type":"log"' > "$OUT/cargo-deny-advisories.jsonl" || true
  cargo deny --format json list > "$OUT/cargo-deny-licenses.txt" 2>/dev/null || true
)

# 4. Strip upstream advisory prose from the raw pip-audit JSON. The description fields quote
#    example paths and accounts from third-party advisories; IDs, aliases, packages and fix
#    versions (all vuln_summary.py needs) are kept. Re-check with a leak grep before publishing.
python3 - "$OUT"/pip-audit-*.json <<'PY'
import json, sys
for path in sys.argv[1:]:
    with open(path) as fh:
        data = json.load(fh)
    for dep in data.get("dependencies", []):
        for vuln in dep.get("vulns", []):
            vuln.pop("description", None)
    with open(path, "w") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")
PY

echo "scan inputs and raw outputs written to docs/release/sbom/scans/"
echo "next: python3 docs/release/sbom/vuln_summary.py"
