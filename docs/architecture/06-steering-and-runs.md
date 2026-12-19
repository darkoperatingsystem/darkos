# 6. Steering and run directories

[← Architecture index](README.md)

A run is observable and steerable while it executes. Both rely on one mechanism: a **run directory** of append-only files under the target project (`src/darkos/steer/`). The commands are `darkos watch`, `darkos steer` and `darkos runs`; see the manual for usage. This page is the design.

## Layout

```
<project>/.darkos/
  .gitignore                 contains "*": none of this is ever committed
  runs/<run_id>/
    events.jsonl             what the run did            (written by the run)
    steer.jsonl              what the operator asked     (written by `darkos steer`)
    status.json              state, timestamps, summary  (rewritten atomically)
    REPORT.md                human-readable result
    console.log              console output, if --run-log
    llm/*.json               prompts and replies         (secrets redacted)
    .lock                    advisory lock for appends
```

## Two streams, two writers

The design keeps the writers separate so neither can corrupt the other's file:

| Stream | Writer | Reader | Record |
|---|---|---|---|
| `events.jsonl` | the running pipeline | `darkos watch`, tooling | `{seq, ts, kind, actor, payload}` |
| `steer.jsonl` | `darkos steer` (another process) | the running pipeline | `{seq, ts, action, message, author, id, req?}` with `id` like `s-1a2b` and `action` one of `guide`, `constrain`, `pause`, `resume`, `halt` |

Appends use `O_APPEND`, `fsync` and an `flock` on `.lock`. Readers skip a torn trailing line rather than failing, so reading while the other process writes is safe. Message length is capped at 4,000 characters.

## What each steer does

| Action | Effect | Where applied |
|---|---|---|
| `guide` | Free text injected into later LLM prompts | `SteeredClient` (below) |
| `constrain --req REQ-N` | Attached to the REQ's unfinished tasks in plan revision N+1 | `PlanSteering.poll` (page 3) |
| `pause` / `resume` | Blocks / releases the run at the next checkpoint | `run.check()` |
| `halt` | Stops the run; state becomes `halted` | raises `SteeringHalt` |

`event_sink` emits every event and calls `run.check()`, which is where pause blocks and halt raises. Because this is the same call that records progress, a run cannot make progress without passing a steering checkpoint.

## `SteeredClient`: guidance cannot override safety

`SteeredClient` (`steer/client.py`) wraps any LLM client. Before each call it injects a "binding guidance" block built from the steers so far. The block states that it cannot override safety rules, the sealed intent anchor or protected paths. This is a courtesy to the model, not an enforcement mechanism: enforcement is in the deterministic layers (filtered writes, gate lock, anchor check), so a steer that asks a worker to touch a protected file still fails at the write filter. Steering text is also length-capped and secret-scrubbed.

## Run state

`status.json` starts as `{"state": "running", "run_id", "started_at", ...}` and ends in one of `FINAL_STATES`: `shipped`, `halted`, `failed`, `aborted`, with `finished_at` and a scrubbed `summary`. `darkos runs` lists runs by reading these files; `status.json` is rewritten atomically (temp file then rename). It has no liveness check, so a run whose process was killed without a final write keeps showing `running`.

## Why files, not a socket

- Works with no daemon: `darkos watch` and `darkos steer` need only filesystem access to the project.
- Survives crashes: the record of what happened is the record, with no broker to restart.
- Simple to audit: `cat events.jsonl | jq` is the debugger.

The cost is polling latency (steering applies at the next checkpoint, not instantly) and no cross-machine control. See decision D-06 in [rationale](12-rationale.md).
