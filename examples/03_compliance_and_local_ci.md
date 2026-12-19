# 03 — Environment Diagnostics, Swarm & Local CI

Demonstrates preflight diagnostics, speculative swarm coordination with the post-build ontology hook, the 11-gate factory compliance audit, and the local CI script.

## 1. Environment Diagnostics (`darkos doctor`)

Check Python, `uv`, Rust/Cargo, virtualization tools, `darklang`, and optional extras:

```bash
uv run darkos doctor
```

Useful flags (verified via `uv run darkos doctor --help`):
- `--target-dir`, `-t`: Target repository directory (defaults to cwd).
- `--json`: Output diagnostics as JSON.
- `--strict`: Exit non-zero if any optional tool or substrate path check fails.

Observed output: `Verdict: READY (8/9 checks ok)` (`pyoxigraph` is reported as an optional `WARN` unless `.[fast]` is installed).

## 2. Speculative Swarm Run & `--with-ontology`

Inspect available worker archetypes first:

```bash
uv run darkos swarm status
```

Run a read-only JSON smoke race across speculative workers (does not modify repo files):

```bash
uv run darkos swarm run --task "smoke check" --workers 2 --json
```

Key `darkos swarm run` flags (verified via `uv run darkos swarm run --help`):
- `--task`, `-t` (required): Task description or prompt to synthesize.
- `--workers`, `-w`: Concurrent speculative workers (default: `3`).
- `--timeout`: Race timeout in seconds (default: `10.0`).
- `--causality-token`, `-c`: Traceability token (paired with `darkos swarm preempt -c <token>` and `darkos swarm resume -c <token>`).
- `--with-ontology`: On a winning candidate, invokes `run_post_build_ontology_hook` (`dry_run=False, lint=True`), writing `ontology/product_domain.ttl` and `ontology/product_domain.logic` and linting them:

```bash
# Run in a target project directory when ready to write/update product_domain.*
uv run darkos swarm run --task "Implement health endpoint" --workers 3 --with-ontology
```

## 3. Factory Compliance Audit (11 Gates)

Audit context memory, living docs, security hygiene, relative-path portability, hookback, constitutional tenets, GSD decoupling, archetypes, changelog, capabilities, and monotonic standards:

```bash
./scripts/verify_factory_compliance.sh .
```

Observed verdict: `COMPLIANT (Grade A) - FULLY COMPLIANT [11/11 Invariant Verification]`.

## 4. Full Local CI Gate

Run the local CI script ([scripts/local_ci.sh](../scripts/local_ci.sh)) before pushing so broken builds never consume hosted CI minutes:

```bash
./scripts/local_ci.sh
```

`local_ci.sh` executes in sequence (any failure stops the run):
1. `uv sync --locked`
2. Build the native `darklang` binary with cargo into `$CARGO_TARGET_DIR` (default `target/cargo/` in the repo) and export `DARKLANG_BIN` (skipped with `--fast`, or when `DARKLANG_BIN` is already set)
3. `scripts/ci_ratchet.py`: per-rule ruff and per-code mypy counts may not rise above `ci/ratchet-baseline.json` (tighten with `--update` after fixing)
4. `lint-imports`: contracts in `.importlinter` (core packages never import `daemon`/`commands`/`cli`; `cli > commands > daemon`)
5. `pytest` with coverage; the floor is `[tool.coverage.report] fail_under` in `pyproject.toml`; per-test timeout 600 s
6. `./scripts/verify_factory_compliance.sh .`
7. `uv run darkos capabilities --verify`
8. `uv run darkos changelog verify`

`--matrix` also runs the suite on Python 3.10–3.13; `--fast` skips coverage and the darklang build.

See also: [01 — TDD Repair Loop](./01_tdd_repair_loop.md) | [Examples Index](./README.md)
