# 2. The five-phase pipeline

[← Architecture index](README.md)

![Five-phase pipeline](../diagrams/architecture/03_pipeline_phases.svg)

`ShipPipeline.run` (`control/ship_pipeline.py`) turns a sealed intent into a release branch. The design principle is that **the model proposes and deterministic code disposes**: each phase ends in a check that the model cannot talk its way past.

Before phase 1 the pipeline loads the alignment state (`PipelineAlignment.load`, page 3), reads the adaptive policy (`planning/adaptive_policy.json`, page 7), reserves budget shares and captures the gate lock. Between phases a budget gate stops the run with exit code 3 if tokens, seconds or LLM calls are exhausted.

## Phase 1: SpecGate (`control/spec_gate.py`)

Input: `INTENT.md` (problem, criteria, target paths, non-goals).

1. **Ambiguity score.** 0.35 each for an empty problem, missing or unmeasurable acceptance criteria, and `TBD`/`TODO`/`???` markers; 0.15 each for no target paths and no non-goals. The run is rejected above the threshold (default 0.25; `darkos boot --ambiguity-threshold`).
2. **SMT verification.** The spec's formal assertions are lowered to DarkIR and checked by the DarkLang verifier. If no verifier is available the gate fails, unless `allow_mock_smt` is set (used by the mock provider and tests; only when the verifier is unavailable, in which case the spec is marked verified without a real proof, so treat mock runs as plumbing tests).

Output: a pass/fail verdict and the spec's canonical hash.

## Phase 2: PlannerNode (`control/planner_dag.py`)

An LLM, or a deterministic fallback, produces a `TaskDAG` of `TaskNode`s. Each node owns a set of files (`owned_files`), may read others (`read_only_files`), lists the REQs it serves, and has an LOC estimate. Deterministic checks then run:

- `compute_spec_hash`: sha256 of the canonical spec payload, stored on the DAG.
- Graph validity: no unknown or self dependencies, no cycles (Kahn's algorithm builds the waves).
- `validate_disjoint_waves`: no two tasks in the same wave own the same file. This is what makes parallel worktrees safe to merge.
- `SelfModificationGuard.validate_dag_for_self_mod`: a plan that targets DarkOS's own gate files is rejected (page 7).

## Phase 3: SpecTestSynthesizer (`control/test_synth.py`)

Tests are written **before** any implementation, from the spec, into `test/`.

1. Write acceptance tests; map each REQ to the tests that cover it (`req_coverage`).
2. **Red baseline.** Run the suite with the language profile's test command. At least one genuine test failure is required. Compile errors and collection errors count as *invalid*, not red. A simulated red is allowed only for the mock provider when the toolchain is absent (exit 127).
3. **Lock.** sha256 every test file into a `TestLockManifest(hashes, red_failed_count, red_command, req_coverage)`; commit the tests with the message "Lock acceptance tests (Phase 3 red baseline)"; recapture the gate lock so it includes them.

From here the tests are immutable for the rest of the run.

## Phase 4: WorktreeSwarm (`control/worktree_swarm.py`, `worktree_merge.py`)

For each wave, in topological order:

1. **Fan out.** One git worktree per task on branch `darkos/task-<id>`. A worker (an LLM through the executor) writes the task's files.
2. **Filtered writes.** Only the task's `owned_files` are written. Writes to locked tests, protected test paths or immutable gate paths are rejected, as are paths that escape the worktree (symlinks included).
3. **250-line cap.** A module over `MAX_MODULE_LOC` (250) fails the task, which is split (page 3).
4. **Per-REQ slice.** A worker's own tests are the slice for its REQs (`control/plan_slices.py`), so it is judged only on what it was asked to do.
5. **Merge.** `WorktreeMerger` merges green tasks with `--no-ff` into `factory/<milestone>-<phase>`. It refuses a dirty tree, verifies the gate lock and test lock, and on any mismatch runs `git reset --hard` to the pre-wave commit. Then it runs the suite (or the cumulative slice) on the merged tree.

A worker that needs a file it does not own raises `dependency_discovered`; the plan is amended and the task requeued (page 3).

## Phase 5: ReleasePackager (`control/release_packager.py`)

- Runs the ontology hook, the capabilities and changelog checks, and `scripts/verify_factory_compliance.sh` (11 gates).
- Writes a CycloneDX 1.5 SBOM (`artifacts/sbom.json`) and `artifacts/release.sig`.
- Commits the artifacts on the `factory/*` branch.

> **Limit:** `release.sig` is signed with an Ed25519 key generated fresh for each run, and the public key is embedded in the file. It proves the artifacts were not altered after packaging; it does **not** prove who produced them. Where a CI receipt is required, the approve-time receipt check (page 7) is the authenticity control, not this signature.

## After the pipeline

The pipeline stops at a branch. `darkos approve` (`commands/approve.py`) is the only path to `main`: it refuses a dirty working tree; when the repository is DarkOS itself it audits the branch diff with the self-modification guard; it checks the signed CI receipt (always required for DarkOS itself, opt-in for other repositories with `DARKOS_REQUIRE_RECEIPT=1`); and it asks the human to confirm (`--yes` for non-interactive use). See [ADR-0002](../adr/0002-human-authority-and-autonomy-by-domain.md) and page 7.

## Exit codes

`0` shipped, `1` failed, `2` usage error, `3` budget exceeded, `130` aborted. Run state is in `.darkos/runs/<run_id>/status.json` (`running`, then one of `shipped`, `halted`, `failed`, `aborted`).

## Failure semantics

| Where | What fails | Result |
|---|---|---|
| Phase 1 | Ambiguity above threshold, or SMT unsat/unavailable | Stop before any LLM planning; no worktrees created |
| Phase 2 | Cycle, overlapping owned files, self-mod target | Stop; plan not used |
| Phase 3 | No genuine red, or tests do not compile | Stop; nothing is locked |
| Phase 4 | Worker fails, lock mismatch, tests red after merge | Task retried or split; lock mismatch resets the wave; persistent failure halts with unmet REQs |
| Phase 5 | Compliance gate fails | No release commit |

## Where the pipeline is not a pipeline

State is passed through an in-memory `state` dict and files, not a durable workflow engine. `darkos make --resume` reuses an existing project and its `planning/INTENT.md` (skipping the drafting step) and runs the build again; there is no replay of in-flight LLM calls or of a half-finished wave (see decision D-05 in [rationale](12-rationale.md)). The gate lock's HMAC key and the in-memory `TestLockManifest` are not persisted by the pipeline; only the lock commit and `state["test_lock_hashes"]` survive.
