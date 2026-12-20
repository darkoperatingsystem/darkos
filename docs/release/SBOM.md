# SBOM and dependency audit

Scope: darkos 3.0.4 (regenerated for the v3.0.4 release; earlier scans: 2.46.0 at `9976f88`). `uv.lock` changed for v3.0.4 (dependency updates), so every scan was re-run on 2026-12-20. License findings are in [LICENSES.md](LICENSES.md). The release-blocking items are in §5.

Artifacts (all under `docs/release/sbom/`):

| File | What it is |
|---|---|
| `darkos.cdx.json` | CycloneDX 1.6 SBOM (validated against the 1.6 schema). |
| `licenses-table.md` | Per-component license table, generated from the SBOM. |
| `license-cache.json` | PyPI and crates.io license metadata used by the generator. |
| `gen_sbom.py` | Stdlib generator for the SBOM and license table. |
| `scan.sh` | Regenerates the scan inputs and raw advisory output in `scans/`. |
| `vuln_summary.py` | Turns `scans/` into `scans/vulnerability-summary.md` (CVSS 3.1 scores from OSV). |
| `scans/` | Pin sets, pip-audit JSON (PyPI and OSV services), cargo-deny output, vulnerability summary. |

SPDX output was not produced. No SPDX tool is installed, and CycloneDX covers the same data.

## 1. How it was produced

Tool check: `python3 ~/src/swe-skills-2/scripts/tool-registry.py search sbom` returned no matches. `syft`, `cyclonedx-py`, `cyclonedx-cli`, `grype`, and `osv-scanner` are not installed. `pip-audit` and `cargo-deny` are the only scanners used. The SBOM is therefore produced by a stdlib script that reads `uv.lock`, `src/darklang/Cargo.lock`, and `docker/Dockerfile.*`.

Commands (run from the repo root):

```bash
# 1. Scan inputs and raw advisories (needs uv, cargo-deny, network). About 30 s.
docs/release/sbom/scan.sh
python3 docs/release/sbom/vuln_summary.py

# 2. SBOM and license table (fetch refreshes the license cache from PyPI and crates.io)
python3 docs/release/sbom/gen_sbom.py --fetch-licenses --license-table

# 3. Check the committed SBOM is current (ignores timestamp, serialNumber, git commit)
python3 docs/release/sbom/gen_sbom.py --check

# 4. Schema validation (validation extra of the pinned library)
uv pip install 'cyclonedx-python-lib[validation]==11.12.0'
python3 -c 'from cyclonedx.validation.json import JsonStrictValidator as V; from cyclonedx.schema import SchemaVersion as S; import sys; e=V(S.V1_6).validate_str(open("docs/release/sbom/darkos.cdx.json").read()); print("OK" if e is None else e); sys.exit(e is not None)'
```

Tool versions: `pip-audit` 2.10.1 (pinned in `scan.sh`), `cargo-deny` 0.22.3, `uv` 0.8.17 (`uv export --frozen`), `cyclonedx-python-lib` 11.12.0 (validation only). Advisory sources: PyPI JSON API, the OSV API (`api.osv.dev`), the RustSec database (via cargo-deny), and crates.io.

Scan notes:

- `scan.sh` audits two pin sets, `pins-py311plus.txt` and `pins-py310.txt`, because older locks pinned some packages differently below Python 3.11. With `requires-python >= 3.12` the lock has no such split, and the two sets are now identical. Each was run through the PyPI service and the OSV service. Both services list the same advisory IDs for each set.
- Environment markers are stripped in the pin sets, so every platform's dependencies are audited.
- The SBOM's runtime/optional/dev scope is computed by BFS over the `uv.lock` dependency graph from the `darkos` entry (runtime dependencies, each extra, each dependency group). Markers are ignored in the scope computation, so a package that is runtime on any platform counts as runtime.

The v3.0.4 scans ran on the remote Linux build host.

## 2. Counts

| Category | Count | Notes |
|---|---|---|
| Components, total | 102 | Python 58, Rust 14, Docker images 2, apt 7, external tools 21. |
| Python locked (`uv.lock`) | 52 | 3 runtime; the rest optional (extras, dev, test or security tooling). The Python 3.10-only pins of the 2.46.0 scan are gone (`requires-python >= 3.12`). |
| Python, dev group (`[dependency-groups] dev`) | 27 (2.46.0 scan) | Includes packages that also belong to an extra. |
| Python, `security` extra (`pip-audit`, `bandit`) | 36 (2.46.0 scan) | Includes overlaps with the dev group. |
| Python, unpinned in `docker/Dockerfile.*` | 6 | `black`, `flake8`, `mypy`, `pytest`, `pytest-asyncio`, `uv`. Not in the lock, so not in the audit. |
| Rust, third-party crates (`src/darklang/Cargo.lock`) | 13 | All required (`Cargo.toml` has no dev-dependencies). Plus `darklang-core` (first-party). |
| Docker base images | 2 | `python:3.11-slim` (Dockerfile.appliance, Dockerfile.cvm), `rust:1.99-bookworm` (Dockerfile.cvm-rust). Tag only, no digest. |
| apt packages | 7 | `bash`, `build-essential`, `ca-certificates`, `coreutils`, `curl`, `git`, `xorriso`. Unversioned. |
| External programs invoked at runtime | 21 | `git` required; 20 optional. Evidence per tool in the BOM (`darkos:evidence`). |
| Dependency edges | 87 | Across 67 refs. |

License confidence (components with a license): 38 normalized from SPDX expressions, 9 SPDX ids from raw text, 17 from trove classifiers, 1 manual override (`colorama`, verified in wheel), and 1 first-party (`darklang-core`, Apache-2.0). No Python or Rust pin is missing license data.

The SBOM has no GitHub Actions. The release worktree contains none (only `.github/pull_request_template.md`). `.github/workflows/pages.yml` exists on the `main` checkout but not on `release/prep`; A7 owns it. Its pinned actions, for when it lands on this branch:

| Action | Version (commit SHA pinned) |
|---|---|
| `actions/checkout` | v7.0.1 |
| `actions/setup-node` | v7.2.0 |
| `actions/configure-pages` | v6.0.0 |
| `actions/upload-pages-artifact` | v5.0.0 |
| `actions/deploy-pages` | v5.0.1 |

No vendored third-party code was found: no `vendor/`, `third_party/`, or bundled license files in the tree.

## 3. Vulnerabilities

Full tables: [`scans/vulnerability-summary.md`](sbom/scans/vulnerability-summary.md). CVSS 3.1 base scores are computed from the vector in each OSV record. No severity was taken from an unverified source.

| Package (where) | Advisories | Highest | Fixed in | Blocking? |
|---|---|---|---|---|
| `filelock` 4.7.0 (`security` extra → `pip-audit` → `cachecontrol`) | 0 | — | — | No. Was 4.2.12 with 30 advisories (fixed in `49f45f3`); the 4.1.0 pin for Python <3.11, with 44 advisories, left the lock when `requires-python` became `>= 3.12`. |
| `serde_json` 1.0.157 (Rust, direct dependency of `darklang-core`) | 0 | — | — | No. Was 1.0.151 with RUSTSEC-2026-0649, -0650, -0659; fixed in `49f45f3`. |
| `serde`, `serde_core`, `serde_derive` 1.0.230 (Rust) | 0 | — | — | No. Was yanked 1.0.229; fixed in `49f45f3`. |
| Runtime Python (`cryptography` 51.0.1, `cffi` 2.1.1, `pycparser` 3.0, `typing-extensions` 4.16.0) | 0 | — | — | No. Checked with markers ignored. |

No open advisory in any Python pin set or Rust crate (v3.0.4 scan).

Not scanned, and why:

- Docker images and apt packages. No image scanner (`grype`, `trivy`) is installed, and no image is built in this run. Run one on the built image before release.
- The six unpinned `pip` installs in the Dockerfiles. They are not in the lock, so they are not in the audit. Pin them, or scan the built image.

## 4. Licenses

See [LICENSES.md](LICENSES.md). Summary:

- No GPL, LGPL, or AGPL package in any Python pin or Rust crate.
- MPL-2.0 (weak copyleft) in `certifi` and `pathspec`, both dev or security tooling only. Neither is shipped in the wheel.
- All other dependency licenses are permissive. No conflicts among them.
- darkos's own license is missing (blocking, §5).
- Container OS packages (`bash`, `coreutils`, `git`, `xorriso`) are GPL by Debian metadata. Not verified in a built image.

## 5. Findings for the release plan

Posted to the notes board in `docs/release/COORDINATION.md` for A5.

| # | Severity | Finding | Proposed action | Owner |
|---|---|---|---|---|
| 1 | RESOLVED | Was: no license. Owner chose Apache-2.0: `LICENSE` added, `license`/`license-files` in `pyproject.toml` (`setuptools>=77`), `license` in `Cargo.toml`; `cargo deny` reports `darklang-core` as Apache-2.0. | None. | Owner. |
| 2 | RESOLVED | Was: `filelock` 4.1.0 (Python <3.11 pin): CVE-2026-112940, CVSS 7.1, through the optional `security` extra. Python 3.10 support was dropped (`requires-python >= 3.12`); the lock resolves 4.7.0 only. | None. | Owner. |
| 3 | RESOLVED | Was: `serde_json` 1.0.151 with RUSTSEC-2026-0649, -0650, -0659. Now 1.0.157. | None. | Orchestrator (`49f45f3`). |
| 4 | RESOLVED | Was: yanked `serde` family 1.0.229. Now 1.0.230. | None. | Orchestrator (`49f45f3`). |
| 5 | MEDIUM | Docker: base images tag-only; `pip install` lines unpinned; `docker/Dockerfile.appliance` runs `` `pip install -e /opt/darkos/ 2>/dev/null \|\| true` `` which hides install failures. | Pin digests and versions. Remove the `\|\| true` or make failure visible. | A2 and A6 to review; orchestrator to apply. |
| 6 | MEDIUM | No NOTICE or third-party license file. Wheels, images and binaries redistribute BSD-3, PSF, MIT, Apache-2.0 and Unicode-3.0 code. | Generate `THIRD-PARTY-NOTICES` at release time. | A5 (release plan). |
| 7 | LOW | Container OS packages are GPL by Debian metadata, not verified. | Inspect the built image; record in LICENSES.md §5 before publishing an image. | Orchestrator. |

## 6. Limitations

- Scope and vulnerabilities come from lockfiles and Dockerfiles. Built artifacts (wheel contents, image layers, compiled binary) were not inspected.
- Environment markers are ignored in the scope computation (conservative), so the optional/runtime split for `typing-extensions` and similar packages is an upper bound.
- Advisory data is a point-in-time snapshot taken on 2026-12-20.
- External-program evidence is grep-based. Run-time invocations behind feature flags may be missed.

## 7. Regeneration (release checklist)

Run from the repo root, after the lockfiles are final and before tagging:

```bash
docs/release/sbom/scan.sh                                   # refresh scans/ (needs network)
python3 docs/release/sbom/vuln_summary.py                   # refresh scans/vulnerability-summary.md
python3 docs/release/sbom/gen_sbom.py --fetch-licenses --license-table
python3 docs/release/sbom/gen_sbom.py --check               # must print "SBOM up to date"
```

Release gates to check from the output:

- `scans/vulnerability-summary.md`: no HIGH or CRITICAL advisory open against a runtime package (`cryptography`, `cffi`, `pycparser`, `typing-extensions`, or the Rust crates).
- `darkos.cdx.json`: `metadata.component.properties` shows `license-status: declared`. Until finding 1 is resolved it reads `UNDECLARED`.
- `licenses-table.md`: no `UNKNOWN` in a third-party row.
- The GitHub Actions table in §2 matches `.github/workflows/*.yml` on the release branch.
