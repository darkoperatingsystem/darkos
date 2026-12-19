# The First Self-Build: How DarkOS Repaired Its Own Runtime

In [Forge vs Factory](./FORGE_VS_FACTORY.md), we drew a blunt line between rhetoric and engineering reality:

> Calling DarkOS a factory is only fully honest once a forge has been built or changed through DarkOS itself, under the guards.

Until November 2026, every line of DarkOS had been written by humans or external coding agents. The `darkos boot` repair loop worked on synthetic fixtures, and its containment guards existed in code and unit tests, yet the factory had never closed the loop on its own repository.

This is the empirical record of the first time it did — starting from an actual defect, hitting a clean failure on Attempt 1, fixing the three conveyor-belt bottlenecks that Attempt 1 uncovered, and landing a verified, guard-compliant self-repair on Attempt 2. More importantly, it shows why the same bounded architecture serves both **software improvement** (defect repair, hardening, telemetry-driven evolution) and **feature innovation** (parallel spec-driven synthesis via `--spec-to-ship`).

---

## Act I — The Quiet Failure

Commit `ee73ea8` added G6 run budgets (`BudgetTracker`: token, wall-clock seconds, and LLM call ceilings) so unattended sessions could never spin indefinitely. When a run exceeded its budget, `BudgetExceededError` fired and halted execution cleanly.

There was one quiet defect in the failure path. In [`_finalize_session`](../src/darkos/isolation/runtime.py), the non-passing branch rolled back active edits via `CodeSynthesizer.rollback_active(target_dir)` and exited — without writing a Standard 13 journal entry under `journal/`. An operator inspecting a completed overnight run saw a clean working tree and a non-zero exit code, but no durable forensic record naming which budget had tripped.

We chose this defect as the bounded target for the first real self-build in the CLI-agent provider and self-build plan for four reasons:

1. **Real, open defect in DarkOS itself:** Not a toy `calc.py` fixture, and not a cosmetic edit.
2. **Sharp behavioral contract:** A halted-by-budget run must emit a journal entry naming the tripped budget and record `current_state["journal_path"]`, while non-budget halts must never falsely claim `"Budget exceeded"`.
3. **Immutable verification boundary:** Because the D1 test-tamper guard forbids `darkos boot` from modifying tests, a human/operator commits the failing red baseline first, locking the oracle before synthesis begins.
4. **Strict guard parity:** The new `--llm-cli` provider ([`llm_cli.py`](../src/darkos/control/llm_cli.py), merged in `07e3b1e`) runs an already-authenticated coding CLI (`claude -p` or `agy -p`) strictly in **Mode A (propose-only)** — returning a JSON patch completion over stdout so every downstream guard (D1, G5 AST/secret scanner, atomic rollback transaction, G8 branch gate) applies identically to HTTP LLM providers.

---

## Act II — Honest Failure as Diagnostic Signal (Attempt 1)

On 2026-11-19, we ran the first live experiment (Experiment 1 Journal) in an isolated git worktree branched from `07e3b1e`. A human-authored red baseline (`189b20d`) added [`test_budget_halt_journal.py`](../test/test_budget_halt_journal.py) and extended [`test_llm_providers_budget.py`](../test/test_llm_providers_budget.py), confirmed red at `3 failed, 14 passed in 4.40s`.

Then we invoked `darkos boot --llm-cli claude --executor subprocess --max-iterations 4 --max-llm-calls 6 --max-seconds 600`.

**Attempt 1 failed.** After four iterations and `360.00s`, anti-spinning triggered and `darkos boot` exited with `status='halted'` (exit code `1`). Zero patches were applied; the worktree remained completely clean.

Per plan discipline and factual reporting rules, we did not hand-patch `runtime.py` and call it self-built. We recorded the failure verbatim — because a clean, zero-collateral halt is one of the most informative signals a factory can produce. Forensics exposed three exact bottlenecks in the repair conveyor belt:

1. **Hardcoded `30s` test timeout (`SubprocessExecutor`):** Iteration 1 ran the entire 1,580+ DarkOS test suite (~89s wall clock) under a fixed 30.00s ceiling. Pytest was killed (`Exit Code: -1, Duration: 30.00s`) before emitting a failure summary or traceback.
2. **Alphabetical source-context blindness (`CodeSynthesizer.collect_source_context`):** Without a `File "...", line N` traceback match from pytest, context collection fell back to loading the first 15 alphabetical files under `src/` (`src/darkos/__init__.py`, `src/darkos/assimilate/...`). It never included [`src/darkos/isolation/runtime.py`](../src/darkos/isolation/runtime.py), even though `--instruction` named that exact path. Starved of the real target file, Iteration 2 returned `No file patches in LLM response`, and Iterations 3–4 timed out at 120s before anti-spinning halted the loop.
3. **Missing `--spec-to-ship --llm-cli` Mode A context wiring:** Even on the newer multi-file [`ShipPipeline`](../src/darkos/control/ship_pipeline.py) (`--spec-to-ship`), which decomposes work into explicit `owned_files` DAGs rather than guessing context alphabetically, the CLI-agent provider lacked Mode A prompt context injection, locked-test syncing into worker worktrees, and scoped test-command/timeout propagation.

Attempt 1 proved two things at once: the containment guards worked as designed (zero stray writes, bounded retries, honest exit), and the inner loop could not yet see its own codebase accurately under real-world test-suite scale.

---

## Act III — Fixing the Conveyor Belt, Then Self-Repairing (Attempt 2)

Commit `7709896` fixed all three bottlenecks without weakening any guard:

- **Scoped verification & explicit timeouts:** Added `--test-cmd` and finite positive `--test-timeout` to `darkos boot`, propagating them through `FactoryRuntime` (`safety_officer_node`) and `ShipPipeline` (`SpecTestSynthesizer`, `WorktreeSwarmRunner`, `WorktreeMerger`).
- **Targeted, bounded context collection:** Extracted [`src/darkos/control/context_collector.py`](../src/darkos/control/context_collector.py) to prioritize explicit `.py` paths referenced in `--instruction`, Python `File "...", line N` tracebacks, pytest `path.py:line:` frames, and `FAILED|ERROR path.py::` lines — while filtering `.venv`, `.git`, symlinks, and secret paths.
- **End-to-end `--spec-to-ship --llm-cli` Mode A wiring:** Injected source snippets in Phase 3, owned/read-only/locked-test file contents in Phase 4, symlink-checked locked-test synchronization into isolated worker worktrees, unified sandbox execution, and thread-safe finite `BudgetTracker` ceilings across concurrent waves.

On 2026-11-20, we ran Attempt 2 ([Experiment 2 Journal](../journal/2026-11-20-second-real-self-build-experiment.md)) inside a fresh standalone clone of DarkOS at `7709896` with its own isolated `.venv`, checked out on branch `selfbuild-exp2`.

1. **Pre-flight live CLI smoke:** `uv run pytest -m live test/test_llm_cli_live.py -k claude -v` -> `1 passed in 4.78s`.
2. **Committed red baseline (`e9eabe9` in the clone; adopted on `main` as `954576f`):** Added [`test_budget_halt_journal.py`](../test/test_budget_halt_journal.py) and updated [`test_llm_providers_budget.py`](../test/test_llm_providers_budget.py). Confirmed RED: `3 failed, 14 passed in 4.02s`.
3. **Autonomous execution (`darkos boot --llm-cli claude`):**
   - **Iteration 1 (Red check):** Scoped pytest confirmed failure (`Exit Code: 1, Duration: 4.41s, Sandbox: SUBPROCESS`).
   - **Iteration 2 (Synthesis + Green check):** `context_collector.py` delivered [`src/darkos/isolation/runtime.py`](../src/darkos/isolation/runtime.py) directly into the Mode A prompt. `claude -p` ran with `--permission-mode plan` and `--disable-slash-commands`, inside a throwaway empty temp directory, with a scrubbed environment (`DARKOS_*` and API keys stripped, `DARKOS_CLI_DEPTH=1` recursion guard set), and returned a single JSON patch adding `_find_budget_error` and `_write_budget_halt_journal` invoked from `_finalize_session`'s rollback branch (+40 lines, zero test files touched).
   - **Verification & guards:** The patch passed D1 (no test edits), G5 AST/secret scanning (`darkos-ast 1.0`), and scoped pytest in `4.28s` (`Exit Code: 0`, `17 passed, 0 failed`).
4. **Autonomous ship off `main`:** `GitCommitter.commit_on_pass` committed `0fd5957` onto `factory/M68-P-selfbuild-exp2` (later cherry-picked verbatim onto `main` as `3dffeb8`) along with the machine-generated Standard 13 journal `journal/2026-11-20-p-selfbuild-exp2.md` recording `Red->green evidence: 3 failing test(s) before synthesis -> 17 passing after.` The working branch `selfbuild-exp2` remained untouched until explicit approval.
5. **Human merge gate & `SelfModificationGuard` in action:** Running `darkos approve factory/M68-P-selfbuild-exp2 --yes` against default `--target main` was *blocked* by [`SelfModificationGuard`](../src/darkos/evolve/self_mod_guard.py) because `main...factory/M68-P-selfbuild-exp2` included the human red-baseline test commit `e9eabe9` that was not yet on `main`. Passing `--target selfbuild-exp2` scoped the diff strictly to `0fd5957` (`runtime.py` + journal), passed the guard, and merged cleanly. Post-merge checks inside the clone passed scoped + fitness suites (`22 passed in 4.78s`), e2e + branch-gate suites (`40 passed in 26.63s`), `./scripts/verify_factory_compliance.sh .` (`11/11 Grade A`), and `darkos capabilities --verify` (`PASS`).

```text
Red baseline (e9eabe9 / 954576f)   ->  3 failed, 14 passed (4.41s)
Iteration 2 Mode A synthesis       ->  runtime.py +40 lines (_find_budget_error, _write_budget_halt_journal)
Guards (D1, G5, transaction, G8)   ->  PASS, committed 0fd5957 (3dffeb8 on main) on factory/M68-P-selfbuild-exp2
Verification after synthesis       ->  17 passed, 0 failed (4.28s)
Human gate (darkos approve)        ->  SelfModificationGuard verified, merged cleanly
```

---

## Why This Matters for Software Improvement

Most engineering time in mature codebases is not greenfield coding — it is defect repair, regression hardening, dependency upgrades, security remediation, and operational polish. The reason teams hesitate to delegate that maintenance to autonomous agents is blast radius: an unconstrained agent can "fix" a failing test by weakening the assertion, leak secrets into prompts, leave half-edited files across a dirty working tree, or silently overwrite `main`.

The self-build loop turns software improvement into a bounded, auditable engineering primitive through five concrete mechanisms demonstrated in this run:

- **Red-test-first contracts:** Work starts from a failing executable specification (`3 failed -> 17 passed`), not a vague prompt. If the test suite does not go green, nothing ships.
- **Transactional rollback on failure:** As Attempt 1 proved, a non-convergent run rolls back every edit cleanly via `CodeSynthesizer.rollback_active` and halts under explicit call, token, time, and anti-spinning ceilings. Failure is cheap and leaves zero debris.
- **Immutable verification boundaries:** D1 prevents a forge from editing tests; [`ImmutableGateLock`](../src/darkos/evolve/gate_lock.py) (HMAC-SHA256) and [`SelfModificationGuard`](../src/darkos/evolve/self_mod_guard.py) prevent self-targeting runs from altering the guards that judge them.
- **Honest, durable journals:** Both successful ships (`journal/2026-11-20-p-selfbuild-exp2.md`) and budget-halted runs (now repaired by DarkOS itself) leave Standard 13 forensic logs, which `TelemetryMiner` and `PolicyAdapter` can later mine into bounded adaptive policy overrides (`planning/adaptive_policy.json`).
- **Explicit human merge gates:** Autonomous commits always land on isolated `factory/<milestone>-<phase>` branches (G8). Nothing reaches `main` without a human diff review and `darkos approve`.

---

## Why This Matters for Feature Innovation

Single-file repair proves the safety substrate; `darkos boot --spec-to-ship --llm-cli claude` scales that exact substrate to multi-file **feature innovation**.

Implementing a new capability across several modules fails under naive agent loops for the same reason Attempt 1 failed: context windows drown in irrelevant files, parallel edits collide on shared state, and generated code drifts from architectural intent. [`ShipPipeline`](../src/darkos/control/ship_pipeline.py) solves those failure modes across five deterministic phases while preserving every guard proven in the self-build:

1. **Phase 1 — [`SpecGate`](../src/darkos/control/spec_gate.py):** Ingests `planning/INTENT.md` or `--instruction`, scores ambiguity against measurable predicates and unresolved markers, and checks formal invariants (DarkIR/SMT). Underspecified ideas halt immediately (`spec_ambiguous`) instead of burning tokens guessing. When gate locking is active, `ImmutableGateLock.capture` snapshots verification gates with an ephemeral HMAC-SHA256 key before planning begins.
2. **Phase 2 — [`PlannerNode`](../src/darkos/control/planner_dag.py):** Compiles the verified spec into a deterministic `spec_hash` and a file-disjoint `TaskDAG` grouped into topological waves. `validate_disjoint_waves()` guarantees no two parallel workers in the same wave own the same file, and `SelfModificationGuard.validate_dag_for_self_mod(dag)` blocks any plan targeting protected guard paths.
3. **Phase 3 — [`SpecTestSynthesizer`](../src/darkos/control/test_synth.py):** Synthesizes acceptance tests from the spec (with targeted source snippets injected for Mode A CLI providers), verifies a genuine red baseline under the configured sandbox executor and `--test-timeout`, and seals all synthesized test files into a SHA-256 `TestLockManifest`.
4. **Phase 4 — [`WorktreeSwarmRunner`](../src/darkos/control/worktree_swarm.py) + [`WorktreeMerger`](../src/darkos/control/worktree_merge.py):** Executes each topological wave concurrently across isolated `git worktree` sandboxes. Each worker receives only its owned files, explicit read-only context, and symlink-checked locked tests under a per-worker `BudgetTracker` and Mode A containment. After every worker turns its tests green, `WorktreeMerger` performs deterministic `--no-ff` wave merges, re-verifying both the SHA-256 test lock and the HMAC gate lock before advancing to the next wave.
5. **Phase 5 — [`ReleasePackager`](../src/darkos/control/release_packager.py):** Runs post-build ontology hooks, compliance and capability manifest checks, CycloneDX 1.5 SBOM generation and signing, and commits the verified feature atomically to `factory/<milestone>-<phase>` for human review.

For engineers, this shifts effort upward. Humans spend their judgment on **problem framing, domain invariants, system architecture, and creative product exploration** — writing sharp specs and reviewing concrete, test-verified branches — while DarkOS executes bounded parallel synthesis safely off `main`.

---

## Boundary of Truth: What Humans Did vs. What DarkOS Did

To keep claims strictly grounded in empirical evidence (Tenet 7 / Toulmin discipline), here is the exact division of labor in the first self-build:

| Step | Performed By | Concrete Artifact / Evidence |
|---|---|---|
| Identified the silent budget-halt defect & scoped the experiment | Human / operator | Self-build plan (defect originated in `ee73ea8`) |
| Built the Mode A CLI-agent provider (`--llm-cli claude\|agy`) | Human / external subagents | [`src/darkos/control/llm_cli.py`](../src/darkos/control/llm_cli.py) (`07e3b1e`) |
| Authored the red-baseline tests defining the acceptance oracle | Human / operator | [`test_budget_halt_journal.py`](../test/test_budget_halt_journal.py), [`test_llm_providers_budget.py`](../test/test_llm_providers_budget.py) (`e9eabe9` / `954576f`) |
| Diagnosed Attempt 1's 3 bottlenecks & shipped conveyor-belt fixes | Human / coordinator | Commit `7709896` ([`context_collector.py`](../src/darkos/control/context_collector.py), `--test-cmd`/`--test-timeout`, `--spec-to-ship --llm-cli`) |
| Ran scoped red check, targeted `runtime.py`, synthesized the +40-line fix in Mode A (`claude -p`, tools off, empty cwd, scrubbed env) | **DarkOS (`darkos boot`)** | [`src/darkos/isolation/runtime.py`](../src/darkos/isolation/runtime.py) (`_find_budget_error`, `_write_budget_halt_journal`) |
| Enforced D1 test-tamper guard, G5 AST/secret scan, green re-verification (`17 passed in 4.28s`), Standard 13 journaling, and G8 off-`main` branch commit | **DarkOS (`darkos boot`)** | Commit `0fd5957` (`3dffeb8` on `main`) on `factory/M68-P-selfbuild-exp2`, `journal/2026-11-20-p-selfbuild-exp2.md` |
| Enforced self-modification guard on merge target, approved merge, and cherry-picked verified commits to `main` | **DarkOS guard** + Human (`darkos approve`) | [`SelfModificationGuard`](../src/darkos/evolve/self_mod_guard.py) + `darkos approve` -> `954576f`, `3dffeb8` |

DarkOS did **not** invent its own test suite in this experiment, did **not** modify any of its own guards, and did **not** merge to `main` unassisted. That is not a limitation to apologize for — it is the safety rule stated in [Forge vs Factory](./FORGE_VS_FACTORY.md): a forge may improve code inside explicit contracts, never relax the guards that verify it.

---

## Evidence Trail

- **Terminology & guard rule:** [Forge vs Factory](./FORGE_VS_FACTORY.md)
- **Experiment design:** CLI-Agent Provider & First Self-Build Plan
- **Attempt 1 (honest failure forensics):** First Real Self-Build Experiment Journal
- **Attempt 2 (verified convergence):** [Second Real Self-Build Experiment Journal](../journal/2026-11-20-second-real-self-build-experiment.md)
- **Autonomous verification journal:** P-selfbuild-exp2 Journal
- **Self-repaired code & tests:** [`src/darkos/isolation/runtime.py`](../src/darkos/isolation/runtime.py), [`test/test_budget_halt_journal.py`](../test/test_budget_halt_journal.py), [`test/test_llm_providers_budget.py`](../test/test_llm_providers_budget.py)
- **Multi-file feature pipeline:** [`src/darkos/control/ship_pipeline.py`](../src/darkos/control/ship_pipeline.py)
