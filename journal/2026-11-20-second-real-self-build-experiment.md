# Universal Process Journal: Second Real `darkos boot --llm-cli claude` Self-Build Experiment

**Date:** 2026-11-20 22:01:40 UTC  
**Author / Swarm Agent:** Antigravity Coordinator (`darkos` self-build experiment #2)  
**Milestone:** M68  
**Active Phase:** Second Real Self-Build (`P-selfbuild-exp2`)  
**Verification Verdict:** PASSED (Exit Code: 0, Iteration 2, Duration: 4.28s scoped pytest, Engine: SUBPROCESS)

---

## 1. 🎯 Intent & Motivation Log

Re-ran the bounded real `darkos boot --llm-cli claude` self-build experiment from `docs/superpowers/plans/2026-11-18-cli-agent-provider-and-first-self-build.md` after fixing all three bottlenecks uncovered in Experiment 1 (`journal/2026-11-19-first-real-self-build-experiment.md`) in commit `7709896`:

1. Added `--test-cmd` and finite positive `--test-timeout` flags to `darkos boot` -> `FactoryRuntime` (`safety_officer_node`) and `ShipPipeline` (`SpecTestSynthesizer`, `WorktreeSwarmRunner`, `WorktreeMerger`).
2. Extracted `src/darkos/control/context_collector.py` prioritizing instruction-referenced `.py` paths, Python `File "...", line N` frames, pytest `path.py:line:` frames, and `FAILED|ERROR path.py::` lines (filtering `.venv`, `.git`, symlinks, and secret paths).
3. Wired Mode A `--llm-cli` prompt context injection, locked-test syncing, unified sandbox executor, and thread-safe finite `BudgetTracker` into `--spec-to-ship`.

### Experimental Setup (Fresh-New Target Directory)
- **Pre-flight live CLI smoke (`claude -p`):** `uv run pytest -m live test/test_llm_cli_live.py -k claude -v` -> `1 passed, 1 deselected in 4.78s`.
- **Fresh standalone target clone:** `/tmp/darkos-selfbuild-exp2-20261120` cloned directly from `~/darkos` @ `7709896`, checked out onto new branch `selfbuild-exp2`, with an isolated `.venv` (`uv sync --offline`, importing `darkos` from `/tmp/darkos-selfbuild-exp2-20261120/src/darkos/__init__.py`).
- **Committed red baseline (`e9eabe9`):** Added `test/test_budget_halt_journal.py` and updated `test/test_llm_providers_budget.py::test_budget_halts_boot_clean` requiring a Standard 13 journal entry naming the tripped budget on `BudgetExceededError` halts (and forbidding `"Budget exceeded"` on non-budget halts). Confirmed RED: `3 failed, 14 passed in 4.02s` (all 3 failures strictly on missing budget-halt journal entries).
- **Exact `boot` command:**
  ```bash
  DARKOS_ALLOW_HOST_EXEC=1 uv run darkos boot /tmp/darkos-selfbuild-exp2-20261120 \
    --llm-cli claude \
    --executor subprocess \
    --milestone M68 \
    --phase P-selfbuild-exp2 \
    --test-cmd "/tmp/darkos-selfbuild-exp2-20261120/.venv/bin/pytest -q --tb=short test/test_budget_halt_journal.py test/test_llm_providers_budget.py" \
    --test-timeout 120 \
    --instruction "Fix budget halts so _finalize_session in src/darkos/isolation/runtime.py writes a journal entry via GitCommitter.generate_journal_entry(target_dir, milestone, active_phase, test_results, summary=...) naming the tripped budget when a run halts due to BudgetExceededError (errors containing 'Budget exceeded'), sets current_state['journal_path'], and does NOT claim 'Budget exceeded' on non-budget halts." \
    --max-iterations 4 \
    --max-llm-calls 6 \
    --max-seconds 600
  ```

---

## 2. ⚡ Execution Delta & Changelog

- **Outcome:** `Milestone SHIPPED` on Iteration 2 (first synthesis pass!), exit code `0`.
  - **Iteration 1 (Red check):** `FAILED (Exit Code: 1, Duration: 4.41s, Sandbox: SUBPROCESS)`.
  - **Iteration 2 (Synthesis + Green check):** `claude -p` (Mode A, tools off, throwaway empty cwd) synthesized a clean patch to `src/darkos/isolation/runtime.py` adding `_find_budget_error` and `_write_budget_halt_journal` invoked from `_finalize_session`'s rollback branch. Verification: `PASSED (Exit Code: 0, Duration: 4.28s, Sandbox: SUBPROCESS)`.
- **Autonomous commit (`0fd5957` on `factory/M68-P-selfbuild-exp2`):**
  - Modified `src/darkos/isolation/runtime.py` (+40 lines, zero test files touched, D1 intact).
  - Generated `journal/2026-11-20-p-selfbuild-exp2.md` recording `Red->green evidence: 3 failing test(s) before synthesis -> 17 passing after.`
  - Left `selfbuild-exp2` untouched until explicit approval.
- **Human merge gate (`darkos approve`):**
  - `darkos approve factory/M68-P-selfbuild-exp2 --target selfbuild-exp2 --yes` -> `✅ Merged factory/M68-P-selfbuild-exp2 into selfbuild-exp2 (0fd5957).`
- **Post-merge verification inside `/tmp/darkos-selfbuild-exp2-20261120`:**
  - `.venv/bin/pytest test/test_budget_halt_journal.py test/test_llm_providers_budget.py test/test_architecture_fitness.py -q` -> `22 passed in 4.78s`.
  - `uv run pytest test/test_e2e_unattended.py test/test_g8_branch_gate.py test/test_budget_halt_journal.py test/test_llm_providers_budget.py -q` -> `40 passed in 26.63s`.
  - `./scripts/verify_factory_compliance.sh .` -> `11/11 Grade A`.
  - `.venv/bin/darkos capabilities --verify` -> `PASS`.

---

## 3. 🔍 Discovery & Forensics Log

Two useful operational observations surfaced while verifying the fresh `/tmp` clone:

1. **`SelfModificationGuard` on `darkos approve` default `--target main`:** Running `darkos approve factory/M68-P-selfbuild-exp2 --yes` without `--target selfbuild-exp2` correctly refused to merge into `main` because `main...factory/M68-P-selfbuild-exp2` included the human red-baseline test commit `e9eabe9` (`test/test_budget_halt_journal.py`, `test/test_llm_providers_budget.py`) which only existed on `selfbuild-exp2`. Passing `--target selfbuild-exp2` scoped the diff strictly to `0fd5957` (`runtime.py` + `journal/*.md`) and merged cleanly.
2. **Environment-specific failures when running the entire test suite directly out of `/tmp` without Rust build artifacts:** Running `.venv/bin/pytest -q -m "not live"` in `/tmp/darkos-selfbuild-exp2-20261120` yielded `1609 passed, 31 failed, 6 skipped` — all 31 failures traced to three `/tmp`-clone environmental conditions (not `0fd5957`):
   - 20 Rust bridge/fire-drill tests expected gitignored compiled `rust/darklang/target/release/darklang`.
   - 4 recursive-capabilities tests scanned `root.parent` (`/tmp`) and hit `PermissionError` on root-owned `/tmp/systemd-private-*`.
   - 7 `test_e2e_unattended` / `test_g8_branch_gate` tests invoked `uv run pytest` without an active `VIRTUAL_ENV` when run via `.venv/bin/pytest`; re-running them under `uv run pytest` passed `40 passed in 26.63s`.

---

## 4. 💡 Creative Thoughts & Speculative Ideas

- Guard `RecursiveCapabilityReconciler.discover_subordinates` (`src/darkos/control/reconcile.py:115`) with `try/except PermissionError` when probing sibling directories so DarkOS clones under `/tmp` never crash on root-owned systemd private directories.
- Optionally default `darkos approve --target` to the currently checked-out branch when on a non-`factory/*` feature branch (while keeping `main` as fallback).
- The fresh self-built clone remains preserved at `/tmp/darkos-selfbuild-exp2-20261120` (`selfbuild-exp2` @ `0fd5957`) for human inspection or optional cherry-pick into `main`.
