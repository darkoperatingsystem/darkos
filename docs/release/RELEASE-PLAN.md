# Release plan: DarkOS v3.0.0

Status: draft for the orchestrator and owner. Nothing here has been committed, tagged or pushed.

## 1. Version proposal

**Version: `3.0.0`** (tag `v3.0.0`; approved by the owner). Current `darkos.__version__` is `2.46.0`; the latest tag is `v2.45.0` (`2.46.0` was bumped in source and changelog but never tagged).

Analysis of `git log v2.45.0..HEAD` (111 commits, 0 with a `BREAKING CHANGE` footer):

| Conventional type | Commits | Notes |
| :--- | ---: | :--- |
| `feat` | 37 | New commands and subsystems: `darkos make/build/bootstrap/steer/watch/runs`, run budgets, language profiles and the Rust profile, dependency-aware plans, plan amendment, steering constraints, red-thread alignment (M69), signed CI receipts, local CI |
| `fix` | 22 | Mostly fixes to the same new features (dogfood findings), plus gate-hardening |
| `docs` | 22 | Constitution reconciliation, capability grading, generated doc facts |
| `refactor` | 11 | Bounded contexts moved out of `control/` with alias shims |
| `test` / `chore` / merges | 19 | |

Reasoning:

- Features are additive, which alone would mean a minor bump (`2.47.0`).
- The changelog records three entries tagged *breaking* that change behaviour of the public Python and runtime surface, so SemVer requires a major bump: fail-closed isolation (`get_executor("auto")` raises `IsolationUnavailable`; host execution needs `DARKOS_ALLOW_HOST_EXEC=1`), removal of substrate `auto_build` parameters, and PostOffice envelopes without `ts`/`nonce` now rejected.
- It is also the first public release, so resetting expectations at a clean major is cheap. If the owner decides these are internal-only changes, the fallback is `2.47.0`; the steps below are identical apart from the number.
- Tag-ordering note: tags such as `v2.9.0` (a dual tag on the `v2.45.0` commit) sort after `v2.45.0` under a plain lexical sort (`v2.9.0` > `v2.45.0`). Use `git tag --sort=-v:refname` or `sort -V`, never plain `sort`, when finding the latest tag.

## 2. Pre-release steps (ordered)

Each step is a gate: stop on failure. Run gates on the Linux build host (not a laptop), from a clean checkout of the release branch.

1. **Freeze scope.** Branch `release/prep` contains B3.4 (PR #10 pending); merge or drop it first so the tag lands on `main`.
2. **Version bump (src, owner step).** Set `__version__ = "3.0.0"` in `src/darkos/__init__.py` (single source; `pyproject.toml` reads it). Then run `uv run darkos docs generate` to refresh the generated facts block in `README.md`. This must land in the same commit as the changelog heading: `test/test_darkos.py::test_darkos_metadata` fails while `__version__` and the newest `## [vX.Y.Z]` heading in `docs/CHANGELOG.md` differ (it currently fails on this branch for that reason, by design of this plan).
3. **Content gates.**
   - `python3 scripts/release/scan_sensitive.py` (A2; path as announced on the board): zero findings, and every must-fix item in `docs/release/SENSITIVE-CONTENT.md` closed. Includes excluding or archiving `planning/`, `journal/`, `review/`, `artifacts/`, `security-reports/` and `graphs/` as A1/A2 decide.
   - `python3 scripts/release/check_links.py --exclude 'planning/*'`: zero broken (see `docs/release/LINKS.md`).
   - `python3 scripts/release/check_links.py --external --exclude 'planning/*'` once the repository is public: review failures by hand (rate limits and auth walls give false positives).
4. **`./scripts/local_ci.sh`** (full, not `--fast`; add `--matrix` for Python 3.12-3.15 before a release). It contains these sub-gates, all must pass:
   - locked dependency sync (`uv sync --locked`) and darklang build;
   - ruff/mypy count ratchet (`scripts/ci_ratchet.py`, baseline `ci/ratchet-baseline.json`; counts may only go down);
   - import contracts (`lint-imports`, `.importlinter`);
   - pytest with the coverage floor (`fail_under = 86`) and the native tier required (`DARKOS_REQUIRE_NATIVE`);
   - factory compliance (`scripts/verify_factory_compliance.sh .`);
   - capability manifest (`darkos capabilities --verify --run-commands`, which covers `docs/capabilities.json` and `docs/CAPABILITIES.md`);
   - changelog sync (`darkos changelog verify`) and docs truth (`darkos docs verify`).
5. **Signed CI receipt.** `darkos approve` into a protected target needs a receipt for the exact tree (`docs/CI_RECEIPTS.md`); produce it from the passing full run.
6. **Supply chain (A8).** SBOM and license audit in `docs/release/SBOM.md`, `docs/release/LICENSES.md`: no copyleft or unknown licenses unresolved; `uv.lock` matches the SBOM; `pip-audit` clean or findings accepted in writing.
7. **GitHub settings (A9).** Branch protection, issue templates, security policy, Pages (A7) configured per `docs/release/GITHUB-SETTINGS.md`.
8. **Final review.** Read the rendered README, ROADMAP, CHANGELOG section and manual entry page once as a new user; run the README quick start verbatim in a fresh clone.

## 3. Release steps

Performed by the owner or orchestrator, in this order:

1. Commit the version bump, changelog heading, README facts and any gate fixes: `chore(release): cut release v3.0.0`.
2. Re-run step 4 on the exact commit; merge to `main`.
3. `git tag -a v3.0.0 -m "DarkOS v3.0.0"` on the merge commit; `git push origin main v3.0.0`.
4. Create the GitHub release from the draft notes below: `gh release create v3.0.0 --title "DarkOS v3.0.0" --notes-file <notes.md>`; attach the SBOM files from `docs/release/sbom/` if A8 produces them.
5. Confirm the Pages site (A7) deployed and the README links resolve on GitHub.
6. Open `## [Unreleased]` for the next cycle (already present in the changelog).

Rollback: if a gate fails after tagging and before announcement, delete the tag and release (`gh release delete v3.0.0 --cleanup-tag`) and fix forward; never move a published tag.

## 4. GitHub release notes (draft)

> **DarkOS v3.0.0: first public release**
>
> DarkOS turns a prose spec into a tested, reviewable branch: it drafts and seals a structured intent, synthesizes acceptance tests, and has a sandboxed coding agent build the program in isolated worktrees under token, time and call budgets. A human merges the result.
>
> **Highlights**
> - `darkos make`, `build` and `bootstrap`; agents run in an offline `cvm` sandbox on your subscription login.
> - Run-wide budgets (`--budget-time`, `--budget-tokens`); an overrun exits 3 with a partial report.
> - Language profiles: Python and Rust.
> - Dependency-aware plans that amend, split and accept REQ-traced steering constraints mid-run (`darkos steer --req`, `darkos watch --plan`).
> - Red-thread alignment: sealed intent anchor, provenance ledger, drift sentinel, `darkos align`.
> - Signed CI receipts gate `darkos approve`; isolation fails closed.
> - Honest capability grades: 6 of 70 capabilities are operational; the rest are labelled with their evidence.
>
> **Breaking changes**
> - Isolation fails closed: no silent host execution; set `DARKOS_ALLOW_HOST_EXEC=1` or `allow_host=True` to opt in.
> - Substrate `auto_build` parameters removed.
> - PostOffice envelopes need `ts` and `nonce`; peers need synchronized clocks.
> - Compat shims in `control/` and legacy provider status keys are removed in the next release.
>
> **Get started:** see the [README](https://github.com/darkoperatingsystem/darkos/blob/v3.0.0/README.md) quick start and the [user manual](https://github.com/darkoperatingsystem/darkos/blob/v3.0.0/docs/manual/README.md). Full details in the [changelog](https://github.com/darkoperatingsystem/darkos/blob/v3.0.0/docs/CHANGELOG.md). Known limits and next steps: [ROADMAP](https://github.com/darkoperatingsystem/darkos/blob/v3.0.0/ROADMAP.md).

## 5. Blockers

Items marked **open** block the tag. Last refreshed from the notes board: see the dated list at the end of this section.

| # | Blocker | Owner | Status |
| ---: | :--- | :--- | :--- |
| 1 | License: Apache-2.0, chosen by the owner. `LICENSE` added; `pyproject.toml` and `src/darklang/Cargo.toml` declare it. | owner / A8 | closed |
| 2 | Version 3.0.0, approved by the owner. `__version__` and the `## [v3.0.0]` changelog heading set together (step 2). | owner | closed |
| 3 | `README.md` links to `docs/manual/README.md`, `docs/architecture/README.md`, `CONTRIBUTING.md` and `SECURITY.md`; `darkos docs verify` (part of `local_ci.sh`) fails until A3, A4 and A9 land those files. | A3, A4, A9 | open |
| 4 | Internal trees (`planning/`, `journal/`, `review/`, `artifacts/`, `security-reports/`, `graphs/`) contain 80+ broken relative links and, per A1, private fleet data; A2 decides what leaves the public tree. | A1, A2 | open |
| 5 | `docs/report/DARK_SOFTWARE_FACTORY_TECHNICAL_REPORT.md`: 20 table-of-contents anchors do not match GitHub slugs (emoji heading prefix produces a leading `-`); and `docs/plans/OPTION_C_...` and `docs/superpowers/REPLAY_PLAYBOOK.md` have broken file links (see `LINKS.md`). A1 also proposes moving `docs/report/` to `docs/papers/`, `docs/plans/*` and `docs/PRODUCTION_READINESS_PLAN.md` to an archive: README and ROADMAP links must be updated if that happens. | A1, orchestrator | open |
| 6 | A2 must-fix list and `scan_sensitive.py` result, and A8 SBOM and license result, were not on the board when this plan was last refreshed. | A2, A8 | open (unknown) |
| 6a | Contact for `CODE_OF_CONDUCT.md` and `SECURITY.md`: `bil@bilism.org`, acknowledgement target 5 business days (owner, 2026-12-19). | owner (A9) | closed |
| 6b | A6: coverage is 86.74% line coverage, 0.74 points above the 86% floor, so any new untested code can fail the gate; the native tier (33 tests) skips silently outside `local_ci.sh`. Run the release gate only through `local_ci.sh` (it sets `DARKOS_REQUIRE_NATIVE`) and add `--matrix`. | A6 | mitigated by step 4 |
| 7 | No test/lint/import-linter workflow in `.github/workflows/`. Owner decided 2026-12-19: CI stays local (`local_ci.sh`) for now; the README and CONTRIBUTING say so. | owner | closed (local CI) |
| 8 | Plan B exit (real-client multi-module dogfood) is not done. It does not block the tag, but the release notes must keep B3 labelled as E1 evidence. | owner | tracked in ROADMAP |

Notes-board blockers are appended below at the last refresh.

<!-- BOARD-BLOCKERS -->
