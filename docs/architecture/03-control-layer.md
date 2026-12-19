# 3. Control layer

[← Architecture index](README.md)

![Control-layer components](../diagrams/architecture/04_control_layer.svg)

The control layer is the set of components in `src/darkos/control/` (and the gate lock in `evolve/`) that keep a run within bounds while it executes. Its job is to make a plan *revisable* without letting it drift, grow without limit, or quietly drop a requirement.

## Plan amendment (`control/plan_amend.py`)

When a worker reports `dependency_discovered` (it needs a file another task owns), or a task fails in a way that suggests it is too big, the plan changes. A change is a `PlanPatch` of one of four kinds:

| Kind | Meaning |
|---|---|
| `edge` | Add a dependency so the owner of the file runs first |
| `new_task` | Add a task that owns a file nobody owns, when a REQ needs it |
| `split` | Replace a failing or oversized task by a chain, one subtask per owned file (ADaPT-style decomposition) |
| `collapse` | Merge an offending subgraph into one task |

`PlanAmender.amend` validates a patch against `AmendBounds`:

| Bound | Default |
|---|---|
| `max_tasks` | 12 |
| `max_width` (tasks per wave) | 4 |
| `max_depth` | 5 |
| `edge_factor` | 3 |
| `max_replans` | 5 |
| `max_stall` | 2 |
| `max_churn` | 6 |
| `max_attempts` per task | 3 |
| `max_tasks_per_req` | 4 |
| `max_decomp_depth` | 2 |

It also rejects a patch that would drop a REQ or invalidate an already merged task, and checks `TimeFeasibility`: 1.5 times the longest unfinished path of tasks times the mean measured worker time (120 s per task until a worker has finished) must fit in the remaining time budget.

**Breach ladder.** If a patch is refused: first reject it; then collapse the offending subgraph into a single task; if that still fails, halt with exit code 1 and list the unmet REQs. The operator then edits `INTENT.md` and runs `darkos build` again.

![Plan revision state machine](../diagrams/architecture/05_plan_revision_states.svg)

Every accepted change produces a new `TaskDAG` with `plan_rev` incremented, `parent_rev` set to the revision it amends and a `reason`. Events `dependency_discovered`, `plan_amend`, `task_invalidated`, `plan_graph` and `steer_rejected` are written to `events.jsonl`. The identity of a plan is `dag_sha256` (and an `input_hash` over its inputs), recorded in the ledger. See the operator's view in the manual: [`docs/diagrams/manual/03_plan_revision_lifecycle`](../diagrams/manual/03_plan_revision_lifecycle.svg).

## Plan steering (`control/plan_steer.py`)

`darkos steer --req REQ-N "text"` appends a `constrain` steer to `steer.jsonl` (page 6). Before each wave, `PlanSteering.poll` folds new constraints into revision N+1 by attaching the text to the **unfinished** tasks that serve that REQ. Rules:

- A merged task is never changed.
- At most 8 constraints per task, 500 characters each (`MAX_CONSTRAINTS_PER_TASK`, `MAX_CONSTRAINT_CHARS`).
- `stamp` carries the constraints onto tasks added later by amendment.
- A steer that cannot be applied is answered with a `steer_rejected` event and a reason.

## Plan slices (`control/plan_slices.py`)

`test_slice_for(task)` and `cumulative_slice(merged tasks)` turn the test lock's `req_coverage` into test selectors. A worker is judged on its REQs' tests, not on the whole suite, which would fail for unrelated reasons until later waves land. `commit_trailers` adds `DarkOS-Reqs:` and `DarkOS-Plan-Rev:` to each commit, plus red-thread trailers when an anchor exists, so `git log` shows which requirement and plan revision produced a change.

## Budgets (`control/budget.py`, `control/run_budget.py`)

- `BudgetTracker` counts tokens, wall-clock seconds and LLM calls against caps. Exceeding a cap stops the run with exit code 3 at the next gate.
- `RunBudget` is a tree: a root with `reserve(name, fraction)` and `child(name)`. The pipeline reserves a 0.55 share for workers so planning and test synthesis cannot starve them.
- `darkos make` defaults: 2,000,000 tokens, 3,600 s, 200 LLM calls (`DARKOS_MAKE_MAX_TOKENS`, `_SECONDS`, `_LLM_CALLS`; flags `--max-tokens`, `--max-seconds`, `--max-llm-calls`, `--budget-time`).

## The red thread: alignment with the sealed intent

The "red thread" is a record that ties every artifact back to the requirement it serves. It is **opt-in** and inert unless `planning/intent_anchor.json` exists; `darkos make`/`build` seal one before the run.

| Component | File | Role |
|---|---|---|
| Intent anchor | `control/intent_anchor.py` | Frozen, hashed list of requirements (`REQ-NNN`) and non-goals (`NG-NNN`). `anchor_sha256` is over the canonical JSON; an HMAC is added if `DARKOS_ANCHOR_HMAC_KEY` (or `DARKOS_GATE_LOCK_KEY`) is set |
| `RedThreadLedger` | `control/red_thread.py` | Append-only, hash-chained JSONL at `planning/red_thread.jsonl`. Each entry carries the previous entry's hash (the first uses 64 zeros), is fsynced, and a corrupt ledger makes the next append fail closed |
| `TrajectorySentinel` | `control/trajectory.py` | Scores drift from six weighted signals into a verdict |
| `BoundedPosetReconciler` | `control/poset_reconciler.py` | Attempts a bounded repair when the verdict is *drifting* or *off course* |
| `PipelineAlignment` | `control/alignment_wiring.py` | Loads the anchor, records each stage in the ledger, adds `ALIGNMENT_GATE_PATHS` to the gate lock |

**Stages** recorded: `intent_refine`, `spec_gate`, `planner_dag`, `test_synth`, `worktree_wave`, `worktree_merge`, `poset_reconcile`, `release_commit`, `dependency_discovered`, `plan_amend`, `task_invalidated`. **Statuses**: `aligned`, `drifting`, `off_course`, `reconciled`, `escalated`, `halted`.

**Sentinel signals and weights:** scope creep 0.25, non-goal breach 0.25, coverage gap 0.20, lock divergence 0.15, oscillation 0.10, LOC creep 0.05. The weighted score maps to *aligned* (up to 0.20), *drifting* (up to 0.50) or *off course*. Some conditions are **vetoes** regardless of score: `anchor_tampered`, `lock_divergence` and `symlink_escape` escalate immediately; `non_goal_breach` and `oscillation_limit` may be reconciled.

**Reconciler.** Alignment strata run from 0 to 5: intent anchor, spec document, task DAG, test lock, worktree waves, release artifacts. Reconciliation is *downward* (from the intent toward the artifacts), bounded by `ReconcileBounds` (3 steps, 60 s, 20,000 tokens), and never resets files with uncommitted changes. If it cannot restore alignment the run escalates rather than shipping.

`darkos align status` verifies the anchor and the ledger chain and reports the drift verdict; `align trace [--req REQ-N]` prints the lineage; `align reconcile [--dry-run]` runs the bounded reconciler. The file formats are on page 9.

## How these fit the pipeline

```
load anchor -> [spec gate] -> plan rev 1 -> [test lock] -> wave loop:
    poll steering -> maybe plan rev N+1
    fan out workers -> filtered writes -> merge -> verify locks
    on dependency_discovered -> amend (bounded) -> requeue
    record ledger entry; sentinel verdict; maybe reconcile or halt
-> release
```

Everything above is local, deterministic Python. The only non-deterministic inputs are LLM outputs, and each is validated by one of these components before it changes state.

## Known gaps

- Plan amendment bounds are the `AmendBounds` defaults in code, passed in by the caller; there is no per-project override file.
- The ledger is tamper-evident, not tamper-proof: someone who can rewrite the whole file can recompute the chain. The tip hash can be pinned elsewhere (`verify_chain(expected_tip)`) and the anchor can be HMAC-sealed, which closes this only if the key is held outside the repository.
