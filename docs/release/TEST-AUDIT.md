# Test and verification-gate audit (release readiness)

Audit by A6 on branch `release/prep`. Measured on Linux, Python 3.13.7, 2026-12-19, no xdist, no hosted CI. Skills applied: test-coverage, layered-verification-gates, hunting-silent-failures, running-local-ci, designing-exhaustive-test-cases.

## 1. Measured numbers

| Command | Result |
|---|---|
| `uv run pytest test -q -p no:cacheprovider -rs --cov=darkos --cov-report=term-missing` | **2221 passed, 1 failed, 34 skipped, 4 deselected** in 147.6 s; coverage **86.74 %** (34,423 statements, 4,564 missed); floor `fail_under = 86` reached |
| `uv run python scripts/ci_ratchet.py` | ok: ruff 627, mypy 111 (ratchet counts, not zero) |
| `PYTHONPATH=src uv run lint-imports --no-cache` | 2 contracts kept, 0 broken (429 files, 1053 deps) |

Collected: 2260 items from 220 test files (about 1881 test functions, 83 parametrize uses).

The one failure is release-process, not a bug: `test/test_darkos.py::test_darkos_metadata` asserts `darkos.__version__ == newest "## [vX.Y.Z]" heading in docs/CHANGELOG.md`. A5's in-progress changelog heading is `3.0.0`, while `__version__` is `2.46.0`. It clears when the version is bumped in the same commit as the changelog. The gate must be green after that bump (see section 6).

### Coverage per package (sorted worst first; statements / missed / covered)

| Package | Stmts | Miss | Cover |
|---|---|---|---|
| validation | 199 | 44 | 77.9% |
| commands | 5890 | 1216 | 79.4% |
| lang | 315 | 64 | 79.7% |
| discover | 480 | 96 | 80.0% |
| substrates | 197 | 37 | 81.2% |
| (top-level modules) | 681 | 125 | 81.6% |
| seed | 328 | 57 | 82.6% |
| consensus | 798 | 138 | 82.7% |
| daemon | 1265 | 214 | 83.1% |
| make | 948 | 154 | 83.8% |
| assimilate | 888 | 139 | 84.3% |
| skills | 445 | 63 | 85.8% |
| crypto | 859 | 117 | 86.4% |
| ontology | 1501 | 202 | 86.5% |
| mesh | 246 | 32 | 87.0% |
| langs | 500 | 63 | 87.4% |
| quarantine | 657 | 72 | 89.0% |
| control (core engine) | 11079 | 1179 | 89.4% |
| bootstrap | 401 | 42 | 89.5% |
| telemetry | 750 | 77 | 89.7% |
| isolation | 546 | 50 | 90.8% |
| ingest | 863 | 75 | 91.3% |
| supplychain | 663 | 55 | 91.7% |
| evolve | 1279 | 92 | 92.8% |
| feed / remediate / repair / introspect / agents / steer / fleet | 2 to 5 % misses | | 93 to 98% |

Overall 86.74 %. The package roll-up was computed from the term-missing table. Branch coverage is not measured (`--cov-branch` is off), so 86.74 % is line coverage only.

### Twenty least-covered modules, weighted by risk

Risk weight: H = security, money (budget), data-loss or release-path; M = operator-visible; L = optional integration. Ranked by missed lines times risk.

| # | Module | Cover | Miss | Risk | Why it matters |
|---|---|---|---|---|---|
| 1 | `commands/crypto_handlers.py` | 12% | 138 | H | key and identity CLI handlers, almost untested |
| 2 | `control/init.py` | 55% | 100 | H | `darkos init` is the first command a new user runs |
| 3 | `control/registry_server.py` | 76% | 44 | H | network-facing |
| 4 | `commands/approve.py` | 67% | 39 | H | approval and CI receipts: the human gate |
| 5 | `control/dispatcher.py` | 86% | 35 | H | runs commands; many misses are error branches (lines 197-213, 343-369) |
| 6 | `make/preflight.py` | 65% | 47 | H | pre-run safety check for `darkos make` |
| 7 | `consensus/raft_wave_lock.py` | 61% | 39 | H | distributed lock, failure branches |
| 8 | `assimilate/integrator.py` | 65% | 51 | H | merges external code into the tree |
| 9 | `assimilate/quarantine.py` | 75% | 35 | H | quarantine of untrusted code |
| 10 | `control/provisioner.py` | 75% | 37 | M | environment provisioning |
| 11 | `commands/ingest.py` | 80% | 39 | M | ingestion CLI |
| 12 | `commands/intent_cmd.py` | 72% | 37 | M | `intent` and anchor commands (headline feature) |
| 13 | `control/refresh.py` | 49% | 40 | M | refresh command |
| 14 | `orchestrator.py` | 37% | 59 | M | top-level orchestration |
| 15 | `lang/bridge.py` | 44% | 53 | M | darklang bridge, covered only by `native` tests that skip here |
| 16 | `ontology/ontofire_bridge.py` | 33% | 90 | M | skipped without binary |
| 17 | `daemon/k8s_client.py`, `daemon/k8s_operator_daemon.py` | 64% / 75% | 51 / 36 | L | needs a cluster |
| 18 | `commands/skill_cmd.py` | 65% | 54 | M | skill CLI |
| 19 | `langs/rust_profile.py` | 82% | 36 | M | Rust language profile (a release feature) |
| 20 | `commands/ontology_query.py`, `ontology_lifting_cmd.py`, `ontology_corpus.py`, `ontology_reasoner.py` | 15-47% | 34-59 each | L | ontology CLI wrappers |

Also uncovered: `seed/indexer.py` 39%, `discover/inspectors.py` 64%, `validation/fire_drill.py` 55%, `workspace.py` 76%.

The core run path is well covered, which matters most for release: `control/run_budget.py` 98%, `control/budget.py` 98%, `steer/*` 93-100%, `commands/steer_cmd.py` 99%, `evolve/gate_lock.py` 94%, `control/worktree_merge.py` 93%, `control/planner_dag.py` 97%, `control/red_thread.py` 96%, `control/llm_cli.py` 97%.

## 2. Tier completeness

| Tier | Present? | Evidence | Verdict |
|---|---|---|---|
| Unit | Yes | the bulk of 220 files | good |
| Integration | Yes | `test_workspace_integration.py`, `test_red_thread_pipeline_integration.py`, `test_ship_pipeline.py`, `test_worktree_swarm.py` | good |
| System / e2e | Yes | `test_e2e_*.py` (6 files), `test_fire_drill_end_to_end.py`, `test_platform_hybrid_e2e.py`, `test_anchor_pipeline_hash_e2e.py`, `test_autonomous_lifecycle.py` | good; mostly mock-LLM driven |
| Hermetic / native | Yes | `test_hermetic_tiers.py`, 36 `native` marks, `DARKOS_REQUIRE_NATIVE` | good design, but the native tier is skipped here (34 skips) |
| Smoke | **No dedicated tier** | no marker, no `test_*smoke*`; CLI `--help` wiring is covered ad hoc (`test_darkos.py`, `test_thin_commands_characterization.py`) | gap: add a <2 s smoke tier |
| Performance | **None** | no benchmark or latency/memory ratchet | gap (low release risk, say so in the release notes) |
| Stress / concurrency | **Thin** | 20 files touch threads or concurrency (raft, daemon, wave dispatcher); no saturation tests | gap |
| Torture / chaos | Partial | `test_resilience_wave1..4.py`, `test_cross_process_kill_switch.py`, `test_gate_lock_defeats.py`, `test_test_tamper_guard.py`, `test_security_audit_probes.py` | decent for a v-next; no SIGKILL crash recovery of a run dir mid-write |
| Security | Yes | `test_cockpit_security`, `test_daemon_security`, `test_registry_*_security`, `test_command_policy`, `test_dispatcher_no_shell`, `test_enterprise_security_audit` | good |
| Cross-OS | **No** | Linux only; `--matrix` covers Python 3.10 to 3.13 only | gap: macOS and Windows are untested; state this in the release notes |

Only markers: `live` (3 uses, deselected by default), `native` (36), `drill` (2), `tool_lookup` (2). Tiers are file-name conventions, so a single tier cannot be selected.

## 3. Skipped (34) and deselected (4)

All from the `-rs` output:

| Count | Reason | Hiding a real gap? |
|---|---|---|
| 27 | `darklang` binary not found (`test/conftest.py:98`; `DARKLANG_BIN`) | **Yes, locally.** This is the Rust-bridge tier (`lang/bridge.py` at 44%). `local_ci.sh` builds the binary and sets `DARKOS_REQUIRE_NATIVE=darklang` so these cannot skip in the real gate. Release must run them. |
| 6 | `ontofire` binary not found | **Yes.** `ontology/ontofire_bridge.py` is 33% covered. `local_ci.sh` only requires it when `ONTOFIRE_BIN` is set; set it for release or document it as optional. |
| 1 | `test_llm_live.py:20`: opt-in, needs `DARKOS_TEST_LIVE_LLM=1` | No (needs a live model). Run once manually and record it before release. |

Deselected (4, by `addopts = "-m 'not live'"`): `test_llm_cli_live.py` (module-level `live` mark), `test_substrate_live_wire.py:148`, `test_postoffice_signing_contract.py:69`. They need sibling ecosystem checkouts. Run `uv run pytest -m live` once in the release environment, or document the exclusion.

No `xfail` and no `skip` that hides a failure was found. The skips are environment-gated and visible, which is the right design.

## 4. Quality findings

Ranked by release risk.

1. **P0, release-gate hole: version and changelog test fails in this tree** (section 1). Bump `__version__` and the changelog together; re-run.
2. **P1, local verification can silently skip 33 tests.** Anyone running plain `pytest` gets green with the native tier skipped. Only `local_ci.sh` enforces it. The release gate must set `DARKOS_REQUIRE_NATIVE`.
3. **P1, coverage is line-only and 86.74 % is 0.74 points above the floor.** One new untested module can fail the gate. `commands/` (79%) holds the user-facing surface.
4. **P1, `ci_ratchet.py` accepts ruff 627 and mypy 111 findings.** It is a ratchet (no regression), not a clean lint. Say so in the release notes; do not claim "lint clean".
5. **P2, flaky or timing-dependent candidates.** 17 test files call `time.sleep` (33 calls): `test_raft_cluster`, `test_raft_poset`, `test_daemon_core`, `test_wave_dispatcher`, `test_k8s_cluster_deployment`, `test_cvm_agent`, `test_factory_boot*`, `test_steer*`, `test_budget_run`, `test_command_policy`, `test_llm_cli`, `test_resilience_wave2`, `test_capabilities_truth`, `test_boot_test_cmd_timeout`, `test_llm_providers_budget`. All passed in this run; none was observed to flake. The randomized-order run (`DARKOS_TEST_SHUFFLE_SEED`) is report-only in `local_ci.sh` and was not run here, so order-dependence is unproven. Replace sleeps with condition polling or a fake clock where a test needs time.
6. **P2, tests with no assertion** (AST scan, 1881 functions): only 2. `test_langs.py::test_cmd` (a helper named like a test; rename it) and `test_daemon_readiness.py::test_notify_parent_none_is_noop` (asserts "does not raise"; acceptable). Test discipline is good.
7. **P2, mock-heavy tests.** 191 files use mock or Mock and 188 use monkeypatch or MagicMock. Most system/e2e tests drive a mock LLM (`--allow-mock-smt` style), so real-provider behavior is only covered by the opt-in `live` tests. Not a defect; document that the e2e tier is mock-LLM.
8. **P2, a `ResourceWarning` (unclosed sqlite connection) in `test_bulk_sensory_ingester_resilience`**: a real resource leak in the ingester (30 warnings total). Propose closing the connection with `contextlib.closing` in `ingest`.
9. **P3, untested or barely tested CLI commands.** Compared `src/darkos/commands/registry.py` against test references (heuristic: command name in `main([...])`, `darkos <name>`, or the Command class):
   - No dedicated CLI test found: **`hookback`** (the command class has no test; only the shell script `scripts/hookback.sh` is referenced).
   - One incidental reference only: `steer` (6 files, fine), `logo`, `harvest`, `resolve`, `introspect`, `changelog`, `seed`, `sign`, `sbom`, `raft`, `substrate`, `audit`, `refresh`, `inventory`. `crypto_handlers.py` (12%) shows that "referenced" does not mean "exercised".
   - Every other registered command (about 55) has a test reference.
   The three commands users meet first, `init` (control/init.py at 55%), `approve` (67%) and `intent` (72%), have real gaps behind a nominal test.

## 5. Failure-path gaps (budget, steering halt, gate lock, merge conflict)

| Path | Existing tests | Missing |
|---|---|---|
| Budget | `test_budget_run.py` (25), `test_budget_halt_journal.py` (2), `test_llm_providers_budget.py`; `run_budget.py` 98%, `budget.py` 98% | uncovered lines `run_budget.py:153,172,223`; no test that a halt mid-wave leaves the worktree clean and the journal complete after a process kill; no boundary test for budget exactly equal to spend, zero budget, negative budget, or a non-numeric flag |
| Steering halt | `test_steer.py` (14), `test_steer_fixes.py`, `test_plan_steer.py`, `test_cross_process_kill_switch.py`; `steer/run.py` 97% | uncovered `run.py:249-250,259,264-265`; no test of two steerers writing at once; halt requested while a gate is running; steer against a run dir that was deleted |
| Gate lock | `test_gate_lock_defeats.py` (12), `test_evolve_gate_lock.py` (9); `gate_lock.py` 94% | uncovered `gate_lock.py:96-97,206-207,218-220`; stale lock after a crash; lock file with corrupt content; lock on a read-only filesystem |
| Merge conflict | `test_worktree_swarm.py::test_merger_detects_conflict_cleanly`; `worktree_merge.py` 93% | uncovered `worktree_merge.py:196-199` (lock violation after merge: the `reset --hard` rollback path); multi-file conflict; conflict in a protected path; dirty main tree (see the dirty-tree guard); rollback verified by SHA equality |
| Dispatcher | 86% | error branches at `dispatcher.py:197-213,343-369` |

## 6. Gates: local_ci vs a release

`scripts/local_ci.sh` (hosted CI is intentionally off; the only workflow file in the tree is `pages.yml`, for the site). Gates in order:

1. `uv sync --locked`: lockfile is in sync with `pyproject.toml`.
2. Build `darklang` with cargo (skipped with `--fast`; hard failure if cargo is missing) and export `DARKLANG_BIN`; set `DARKOS_REQUIRE_NATIVE` so a missing native binary fails instead of skipping.
3. `scripts/ci_ratchet.py`: ruff and mypy counts must not rise above the recorded baseline.
4. `lint-imports`: two architecture contracts (core must not import daemon, commands or cli; cli > commands > daemon layering).
5. `pytest -q --cov=darkos`: full suite, coverage floor 86 % from `pyproject.toml`.
6. Randomized-order pytest with `DARKOS_TEST_SHUFFLE_SEED` (**report-only**; failure does not stop the gate).
7. Optional `--matrix`: Python 3.10 to 3.13.
8. `scripts/verify_factory_compliance.sh .`: factory standards compliance.
9. `darkos capabilities --verify --run-commands`: capabilities manifest matches the code and its commands actually run.
10. `darkos changelog verify`: changelog sync.
11. `darkos docs verify`: docs truth.

What it does not enforce, and a release should:

| Missing | Why |
|---|---|
| Matrix is optional | release must run Python 3.10 to 3.13 (`requires-python` claims support) |
| Randomized run is report-only | promote to blocking once three green runs are recorded, or run it with a fixed seed at release |
| ontofire and ontologic native tiers optional | require them, or list as untested |
| No `live` tier run | run `pytest -m live` once, record the result |
| No branch coverage, no per-package floor | add `--cov-branch` as report-only; add a floor for `commands/` and `control/` |
| Sensitive-content scan | A2's `scripts/release/scan_sensitive.py` must run clean |
| Link check | A5's `scripts/release/check_links.py` |
| Dependency and license audit, SBOM | A8's outputs (`docs/release/SBOM.md`, `LICENSES.md`); `pip-audit` or equivalent on `uv.lock` |
| Clean-clone run | run the full gate from a fresh `git clone` of the release commit, not the dev tree |
| Version/tag consistency | `__version__`, changelog heading, `pyproject.toml` version and the tag must agree (the failing test above) |
| Docs examples | run every command in `docs/manual/` quickstart in a clean `DARKOS_HOME` |
| Cross-OS | macOS and Windows smoke, or declare Linux-only |

### Recommended release gate (in order, all blocking)

```
uv sync --locked
./scripts/local_ci.sh --matrix                 # includes darklang build, native tier required
ONTOFIRE_BIN=... ./scripts/local_ci.sh         # if the ontofire checkout is available; else record "untested"
uv run pytest -m live -q                       # once, record result
DARKOS_TEST_SHUFFLE_SEED=<fixed> uv run pytest -q -p no:cacheprovider   # blocking at release
python3 scripts/release/scan_sensitive.py      # A2
python3 scripts/release/check_links.py         # A5
# clean clone of the release commit, repeat local_ci.sh
```

Pass criteria: 0 failed, 0 unexplained skips (skips only for `live` and the documented live-LLM test), coverage at or above the floor, ratchet and import contracts green, version, changelog and tag consistent. Evidence (command and output) pasted into the release record, per layered-verification-gates.

## 7. Prioritized gap-closing plan with concrete test cases

Order by risk and cost. "File" is where I propose the test goes (A6 does not edit `test/`).

**P0 (before tagging)**
1. Version/changelog sync: bump `__version__` with the changelog; re-run `test/test_darkos.py`. No new test needed.
2. Run native and live tiers once and record the output (section 6).

**P1 (release quality)**
3. `commands/crypto_handlers.py` (12%), `test/test_crypto_cli.py`: each handler happy path against a temp `DARKOS_KEYSTORE_DIR`; missing key; wrong passphrase; existing key without `--force`; output never prints private key material; non-zero exit codes asserted.
4. `control/init.py` (55%), `test/test_init_cli.py`: init in an empty dir; re-init is idempotent (second run changes nothing); init in a non-git dir; read-only dir gives a typed error and exit code; no path escapes the target.
5. `commands/approve.py` (67%): approve with missing receipt; tampered receipt; approve twice; approve on a red run must refuse.
6. `make/preflight.py` (65%): each preflight check failing in turn (no git, dirty tree, missing profile tool, no budget) gives an exact message and exit code.
7. Budget: `run_budget.py:153,172,223`; add budget equal to spend, zero, negative, `"abc"`; halt mid-wave then assert worktree clean and journal complete; SIGKILL a child run and assert resume or clean refusal.
8. Merge rollback: force a lock violation after merge (`worktree_merge.py:196-199`) and assert `HEAD == pre_wave_sha`, no merged tasks, `error` set; add a multi-file conflict and a conflict in a protected path.
9. Gate lock: stale lock after a crash; corrupt lock file; read-only filesystem (`gate_lock.py:96-97,206-220`).
10. Steering: concurrent steerers; halt while a gate runs; deleted run dir (`steer/run.py:249-265`).
11. Fix the sqlite connection leak in the bulk ingester and make `ResourceWarning` an error for that test (`-W error::ResourceWarning` for the file).

**P2 (confidence)**
12. Smoke tier: add `@pytest.mark.smoke` (register in `pyproject.toml`) for: `import darkos`; `darkos --help`; `--help` for every registered command (parametrize over `CommandRegistry()._commands`); total under 2 s. Wire `local_ci.sh --fast` to run it first. This also closes the `hookback` and incidental-reference gap in one parametrized test.
13. `hookback` command: one test for the CLI path.
14. Raise coverage floor `86 → 88` after items 3 to 6 land (currently 0.74 points of headroom); add `--cov-branch` report-only.
15. Replace `time.sleep` in `test_raft_*`, `test_daemon_core`, `test_wave_dispatcher` with polling helpers; run the randomized suite blocking.
16. `dispatcher.py` error branches; `registry_server.py` (44 missed lines); `consensus/raft_wave_lock.py` failure branches; `assimilate/integrator.py` and `quarantine.py`.
17. Rename `test_langs.py::test_cmd` to a non-test helper name.

**P3 (post-release)**
18. Performance ratchet: time `darkos --help` startup (lazy-imports test exists: extend it with a wall-clock bound) and a 100-task `planner_dag` build.
19. Stress: 50 concurrent daemon IPC clients; 1000-event telemetry spool; queue backpressure.
20. Cross-OS smoke on macOS and Windows VMs (`running-local-ci`), or an explicit Linux-only statement.
21. Mutation or property tests (Hypothesis) for `budget.py` and `planner_dag.py`.

## 8. Reproduce

```
cd <worktree>
uv sync
uv run pytest test -q -p no:cacheprovider -rs --cov=darkos --cov-report=term-missing
uv run python scripts/ci_ratchet.py
PYTHONPATH=src uv run lint-imports --no-cache
```

Not run: `scripts/local_ci.sh` (needs cargo and the darklang build), the randomized-order run, `--matrix`, and `-m live`.
