# Steering and run events

Every pipeline run writes to `<project>/.darkos/runs/<run_id>/` (git-ignored via `<project>/.darkos/.gitignore`):

- `events.jsonl`: `{seq, ts, kind, actor, payload}`, appended by the factory (`RunDir.emit`). Secrets in payloads are scrubbed; prompt text is never logged.
- `steer.jsonl`: `{seq, ts, action, message, author, id}` with action `guide|constrain|pause|resume|halt`; a `constrain` row also has `req` (`REQ-NNN`). Each steer is also mirrored as a `steer` event.
- `status.json`: `state` is `running` until `finish()` sets `shipped|halted|failed|aborted`.

Both logs are single-write O_APPEND lines under a flock; readers skip a torn last line.

## API

`RunDir.create/open`, `emit`, `steer`, `pending_guidance`, `pending_constraints`, `check`, `finish`, `events`, `status`; `event_sink(run)` for `ShipPipeline(on_event=...)`; `SteeredClient(inner, run)` wraps any client with `.complete(...)`; `latest_run(project)`. `check()` raises `SteeringHalt` on halt, blocks while paused.

`SteeredClient` appends all guidance as an `## Operator guidance (binding, ...)` block to every later call (messages are capped at 4000 chars, control characters stripped). Guidance may narrow or clarify work; it can never override safety rules, the intent anchor, or protected paths, and the block says so to the model.

## Constraints on one requirement

`darkos steer --req REQ-002 "<text>"` binds the text to one requirement instead of every call.
Before each wave the pipeline folds the constraints that arrived since the last wave into plan
rev N+1 (`control/plan_steer.py`): every unfinished task carrying that REQ gets the text, its
worker prompt lists it under `Operator constraints`, and the ledger records a `plan_amend` event
with `kinds: ["constrain"]`, the steer ids and the REQ. Tasks added later by an amendment (a split
subtask, a collapsed task, a new dependency task) inherit the constraints of their REQs. Merged
tasks are never changed; the event lists them as `skipped_merged`. A constraint is rejected with a
`steer_rejected` event, and the plan stays as it was, when the REQ is not in the spec, no task
carries it, every task for it is merged, or a task already holds 8 constraints. A constraint
reaches a task only before its worker starts; to stop a running worker, use `--halt`.

## CLI

```
darkos runs  [--project DIR]
darkos watch [--run ID] [--project DIR] [--follow] [--since N] [--json] [--plan]
darkos steer "<message>" [--req REQ-NNN] [--run ID] [--project DIR] [--pause|--resume|--halt]
```

`darkos watch --plan` shows the plan instead of the event stream: one line per revision (its
parent and reason), then the current graph by wave with each task's REQs, owned files,
dependencies, merged mark and constraints, then any rejected steering. With `--follow` it reprints
when the plan or merge state changes. It reads the `plan_graph` event the pipeline emits for each
adopted revision and the `merged_tasks` of `worktree_swarm` events.

Exit codes: 0 ok, 1 no run (or run already finished), 2 usage.

## Observer agent loop

1. `darkos watch --json --since N` (start N=0); remember the highest `seq` seen.
2. Judge the events (gate failures, repeated retries, scope drift).
3. Send direction with `darkos steer "<guidance>"`, or `darkos steer --req REQ-NNN "<constraint>"` to change the plan for one requirement (check `darkos watch --plan`); use `--pause` to stop while thinking, `--resume` to continue, `--halt` to abort.
4. Repeat until `status.json` shows a final state (`darkos watch --follow` exits 0 then).
