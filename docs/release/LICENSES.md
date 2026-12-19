# Licenses and attribution

Scope: darkos 3.0.0 on branch `release/prep` (base `9976f88`). Facts come from `docs/release/sbom/darkos.cdx.json`, PyPI and crates.io license metadata, the LICENSE files inside the wheels checked for this report, and `cargo deny list`. Regenerate with the steps in [SBOM.md](SBOM.md).

**Status: release-ready for licensing.** darkos is licensed under Apache-2.0. No third-party license conflict was found.

## 1. darkos's own license

| Check | Result |
|---|---|
| `LICENSE` at repo root | Apache License 2.0, copyright 2026 Bill Sommers. |
| `pyproject.toml` license metadata | `license = "Apache-2.0"`, `license-files = ["LICENSE"]` (PEP 639; build-system pin raised to `setuptools>=77`). |
| `src/darklang/Cargo.toml` | `license = "Apache-2.0"`. |
| `standards/07_RELEASES_AND_PACKAGING.md:18` | Expects a `LICENSE` file: satisfied. |

All third-party licenses below are permissive and compatible with Apache-2.0.

## 2. Python runtime (shipped in the wheel and sdist)

| Component | Version | License (SPDX) | Source of license | Attribution |
|---|---|---|---|---|
| cryptography | 50.0.1 | `Apache-2.0 OR BSD-3-Clause` | PyPI expression | Keep notices. Choose one; shipping both texts is simplest. |
| cffi | 2.1.1 | `MIT-0` | Wheel LICENSE checked: "MIT No Attribution" | No notice required. |
| pycparser | 3.0 | `BSD-3-Clause` | PyPI expression | Keep copyright and disclaimer. |
| typing-extensions | 4.16.0 | `PSF-2.0` | PyPI expression | Keep notice. |

All four are permissive. Their marker-free audit is clean (see SBOM.md).

## 3. Python optional extras and dev/security tooling (not in the wheel)

- `fast` / `ontology` extra: `pyoxigraph` 0.5.11, `MIT OR Apache-2.0` (PyPI classifiers).
- `dev` group and `dev`/`test`/`security` extras: 54 packages, all permissive except two weak-copyleft entries:
  - `certifi` 2026.10.23, MPL-2.0, reached through `security` (`pip-audit` → `requests` → `certifi`).
  - `pathspec` 1.1.1, MPL-2.0, reached through `dev` (`mypy`).

  MPL-2.0 is file-level copyleft. Unmodified use creates no obligation beyond source availability for the MPL-covered files, which PyPI already hosts. No release action is needed unless these are vendored or modified.
- Licenses verified inside wheels for this report: `colorama` 0.4.6 BSD-3-Clause (its three-clause text), `grimp` 3.20 and `import-linter` 2.17 BSD-2-Clause.
- No GPL, LGPL, or AGPL package appears in any Python pin set.

## 4. Rust crates (`src/darklang`, `darklang-core` binary)

| Crate | Version | License |
|---|---|---|
| serde, serde_core, serde_derive, serde_json, syn, thiserror, thiserror-impl, quote, proc-macro2, itoa | see SBOM | `MIT OR Apache-2.0` (10 crates) |
| memchr | 2.8.3 | `Unlicense OR MIT` |
| zmij | 1.0.23 | `MIT` |
| unicode-ident | 1.0.26 | `(MIT OR Apache-2.0) AND Unicode-3.0` |
| darklang-core | 2.0.0 | first-party, undeclared (see §1) |

Permissive set. `cargo deny list` agrees with the crates.io license data for all 13 third-party crates. `Unicode-3.0` requires its notice to be kept.

## 5. Container images and OS packages (not verified)

| Item | Source | Status |
|---|---|---|
| `python:3.11-slim` | `docker/Dockerfile.appliance`, `docker/Dockerfile.cvm` | Tag only, no digest. Image contents not inspected. |
| `rust:1.83-bookworm` | `docker/Dockerfile.cvm-rust` | Tag only. Not inspected. |
| apt: `bash`, `coreutils`, `xorriso` | Dockerfile.appliance | Expected GPL-3.0-or-later per Debian metadata. |
| apt: `git` | Dockerfile.appliance, Dockerfile.cvm, Dockerfile.cvm-rust | Expected GPL-2.0-only. |
| apt: `ca-certificates`, `curl`, `build-essential` | Dockerfiles | Mixed; check `/usr/share/doc/<pkg>/copyright` in a built image. |

These are expected from Debian metadata and have not been verified against a built image. Copyleft is flagged for review. Running GPL tools inside a container is ordinary aggregation. Distributing the image, however, requires GPL notices and a source offer for those packages. Before any image is published, run `dpkg-query` and the copyright files inside it and record the result here.

Python packages installed by the Dockerfiles without pins (`pytest`, `pytest-asyncio`, `flake8`, `mypy`, `black`, `uv`) are not in `uv.lock`. Their licenses are expected to be permissive (MIT, BSD, or Apache-2.0), but they have not been checked. Pin them if the image ships.

## 6. External programs (invoked, not distributed)

`git`, `docker`, `podman`, `cvm`, `claude`, `agy`, `cursor-agent`, `codex`, `cargo`, `rustc`, `rustfmt`, `clippy-driver`, `uv`, `gh`, `cosign`, `xorriso`, `grub-mkrescue`, `qemu-img`, `mke2fs`, and the optional sibling checkouts `ontologic` and `ontofire` are used at runtime but not shipped with darkos. Each keeps its own license, which applies to the user's installation. darkos makes no license claim about them. The full list with source references is in `docs/release/sbom/gen_sbom.py` (`EXTERNAL_TOOLS`).

`z3` is not an external program. It appears only as a keyword in `src/darkos/assimilate/triage.py:33`.

## 7. Attribution: is a NOTICE file needed?

- No NOTICE or third-party notices file exists in the repo.
- A source-only release that ships no third-party code needs no NOTICE. Licenses still belong in the docs.
- A wheel, sdist, container image, or Rust binary does redistribute third-party code. It must keep the BSD-3-Clause, PSF-2.0, MIT, Apache-2.0, and Unicode-3.0 notices, and the image must carry the GPL material in §5.
- Recommendation: add a `THIRD-PARTY-NOTICES` file, generated at release time from the SBOM plus each package's license text, and ship it in the wheel and the image. This is a release-plan item for A5 or the orchestrator. The current SBOM generator writes the license table (`docs/release/sbom/licenses-table.md`) but not full license texts.

## 8. Conflicts and unknowns

- **Copyleft conflict with darkos's code: none found.** No strong-copyleft package is present in Python or Rust. Weak copyleft: MPL-2.0 in dev/security tooling only.
- **License conflict between dependencies: none found.** All dependency licenses are permissive or weak-copyleft tooling.
- **Unknown license: darkos itself (§1).** All third-party packages in the SBOM have a license, either from PyPI or crates.io metadata or a checked wheel. Apt packages and Docker base images have none recorded (§5).
- **PyPI metadata discrepancies:** `grimp` and `import-linter` have classifier-only metadata with a "BSD 2-Clause" text. Both were confirmed in their wheels. `colorama` is classifier-only and was overridden after reading its wheel text.
