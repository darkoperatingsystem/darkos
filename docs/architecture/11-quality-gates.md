# 11. Quality gates

[← Architecture index](README.md)

DarkOS's rule for its own code is the rule it applies to generated code: a gate that cannot fail does not count. Hosted CI is off for this repository's history; the gate is a script you run before you push (`scripts/local_ci.sh`), and for merges into DarkOS itself the signed receipt (page 7) proves it was run on the exact tree.

## `scripts/local_ci.sh`

Flags: `--fast` (skip coverage, the DarkLang build and the native tier) and `--matrix` (also run the tests on Python 3.10, 3.11, 3.12 and 3.13). Steps, in order, stopping at the first failure:

| Step | What it checks |
|---|---|
| Locked dependency sync | `uv sync --locked`: the lockfile is current |
| Build DarkLang | `cargo build --release` of `src/darklang`, then sets `DARKLANG_BIN` and `DARKOS_REQUIRE_NATIVE`. A missing native binary is a **failure**, not a silent skip |
| Ruff and mypy ratchet | `scripts/ci_ratchet.py` compares per-code counts to `ci/ratchet-baseline.json`. Counts may fall, never rise |
| Import contracts | `lint-imports` against `.importlinter` (page 1) |
| Tests with coverage | `pytest --cov=darkos`; the floor is `fail_under = 86` in `pyproject.toml` |
| Randomised-order run | Same suite, shuffled with a printed seed. **Report-only** until three consecutive weekly runs are green |
| Matrix (optional) | Python 3.10 to 3.13 |
| Factory compliance | `scripts/verify_factory_compliance.sh` (11 gates, below) |
| Capabilities manifest | `darkos capabilities --verify --run-commands` runs each capability's verification command |
| Changelog sync | `darkos changelog verify` |
| Docs truth | `darkos docs verify` (generated docs, such as `TENETS.md`, must match their source) |

## The ratchet

Existing ruff and mypy findings are tolerated but counted per rule code in `ci/ratchet-baseline.json`. A change that adds a finding fails; a change that removes some must lower the baseline. This makes "zero warnings" a direction of travel, not a claim. Ruff checks rules `E4, E7, E9, F, B` at line length 120; mypy targets Python 3.10.

## Coverage

The enforced floor is 86%. [ADR-0002](../adr/0002-human-authority-and-autonomy-by-domain.md) states the target (90% statement, 85% branch) and that the floor rises one point per milestone. The floor, not the target, is what the gate enforces; documents must say so.

## Import contracts

`.importlinter` has two contracts (page 1): the core must not import `daemon`, `commands` or `cli`; and `cli > commands > daemon` as layers. `test/test_architecture_fitness.py` repeats the check with an AST scan so it holds even where `lint-imports` is not run.

## Compliance gates (`scripts/verify_factory_compliance.sh`)

The script audits a repository against the factory's standards and prints `N/11 structural gates passed`. The gates are:

1. Context and state memory: `planning/PROJECT.md`, `ROADMAP.md`, `STATE.md`, `planning/codebase/` exist.
2. Living documentation suite (README and companions).
3. Insecure shell pattern audit (Standard 05).
4. Relative-pathing and portability audit (Standard 22).
5. Closed-loop hookback and harmony (Standard 26), including `planning/factory.config.json`.
6. Constitutional alignment (Standard 40): at least 48 tenets counted in `FACTORY_INSTRUCTIONS.md` (it has 50).
7. GSD independence (Tenet 37).
8. Prototypical template isolation (Standard 42).
9. Consolidated changelog and documentation (Standard 44).
10. Capability manifest and registry (Standard 45).
11. Standards catalog monotonicity: numbered files in `standards/` have no duplicate prefixes and no gaps (51 numbered standards today, plus a README).

Several gates read files under `planning/` and the root `FACTORY_INSTRUCTIONS.md`. If the public release moves or removes those working files, this script and the gates that depend on it must change in the same commit, or `local_ci.sh` and the release packager (which also runs this script) will fail. `test/test_constitution_consistency.py` separately checks that facts such as the coverage floor and the merge authority agree across the normative documents.

## Test suite

About 1,950 test functions in 218 files under `test/`. Tests marked `native` need the DarkLang binary and are required (not skipped) in the full gate. The pipeline's own acceptance tests for generated projects are a different thing: they are written and locked at phase 3 (page 2).

## What the gates do not prove

- Passing the capability verification commands shows that a mechanism works as tested. It is the reason capabilities are graded `MECHANISM_VERIFIED`, not `OPERATIONAL`, until they have run on real work (see the README's maturity section).
- Coverage is a statement-coverage floor, not a measure of test quality.
- The randomised-order run is report-only, so order-dependent tests can still pass the gate.
