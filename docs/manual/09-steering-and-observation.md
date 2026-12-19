# 9. Steering and observation

[← Manual index](README.md) · Previous: [8. Plans and amendment](08-plans-and-amendment.md) · Next: [10. Reports and run directories](10-reports-and-run-dirs.md)

A build can take a long time. You do not have to wait blind or restart it to change
direction. Every run writes an event log and reads a steering log, and three commands work
on them from a second terminal: `darkos runs`, `darkos watch` and `darkos steer`.

## Contents

- [The loop in one picture](#the-loop-in-one-picture)
- [darkos runs](#darkos-runs)
- [darkos watch](#darkos-watch)
- [Watching the plan](#watching-the-plan)
- [darkos steer](#darkos-steer)
- [Constraining one requirement](#constraining-one-requirement)
- [Pause, resume and halt](#pause-resume-and-halt)
- [Safe points](#safe-points)
- [Driving it from a script or another agent](#driving-it-from-a-script-or-another-agent)
- [Exit codes](#exit-codes)

## The loop in one picture

![The run directory and the steering loop](../diagrams/manual/02_run_dir_and_steering.svg)

*Figure 2. Your commands (left) write to or read from the run directory (centre); the
pipeline (right) writes events, and reads your steering at safe points. Source:
[`02_run_dir_and_steering.py`](../diagrams/manual/02_run_dir_and_steering.py).*

All three commands default to the **current directory's project** and its **latest run**.
Override with `--project DIR` and `--run ID`. They need no network and no agent; they only
read and append to files under `<project>/.darkos/runs/<run-id>/`.

## darkos runs

Lists the runs of a project with their state and start time, oldest first:

```console
$ darkos runs
20261219T140307Z-bb05	halted	2026-12-19T14:03:07.041+00:00
20261219T140315Z-0c10	halted	2026-12-19T14:03:15.093+00:00
20261219T140454Z-0642	halted	2026-12-19T14:04:54.565+00:00
```

States are `running`, then one of `shipped`, `halted`, `failed` or `aborted`
([chapter 10](10-reports-and-run-dirs.md)). With no runs it prints `No runs.` and exits 1.

## darkos watch

Prints the event stream of a run. One line per event: sequence number, time, the actor
(`factory` for the pipeline, `operator` for you), the event kind, and a summary.

```console
$ darkos watch
    1 14:04:54 factory   review  score=0 requirements=2 tasks=1
    2 14:04:54 factory   spec_gate  ambiguity_score=0 findings=0
    3 14:04:54 factory   llm_call_start  client=MockLLMClient prompt_chars=964 guidance_items=0
    4 14:04:54 factory   llm_call_end  client=MockLLMClient ok=True duration_s=0.0 ...
    5 14:04:54 factory   planner_dag  spec_hash=a088ab3b... tasks=1 errors=[]
    6 14:04:54 factory   plan_graph  plan_rev=1 parent_rev=None reason= done=[] nodes=[...]
    7 14:04:54 factory   run_finished  state=halted status=budget_exceeded phase=plan_graph reason: ...
```

| Flag | Meaning |
|---|---|
| `--follow`, `-f` | Keep tailing until the run reaches a final state, then exit 0. |
| `--since N` | Only events with `seq` greater than N. |
| `--json` | One JSON object per line: `{"seq", "ts", "kind", "actor", "payload"}`. |
| `--poll SEC` | Poll interval for `--follow` (default 0.5). |
| `--plan` | Show the plan instead of events ([below](#watching-the-plan)). |
| `--run ID`, `--project DIR` | Pick another run or project. |

The final line names the reason the run ended. During a long model call the pipeline emits
`llm_call_progress` every 15 seconds, and the console of the `make`/`build` process prints
`... still working (45s)`. Secrets are scrubbed from event payloads, and prompt text is never
written to the event log.

Events you will meet most: `review`, `spec_gate`, `planner_dag`, `plan_graph` (a plan
revision), `plan_amend`, `dependency_discovered`, `task_invalidated`, `test_synth`,
`worktree_swarm` (a wave), `release_packager`, `steer` (your own messages), `paused`,
`resumed`, `steer_rejected`, and `run_finished`.

## Watching the plan

```console
$ darkos watch --plan --follow
Revisions:
  rev 1: planner
Plan rev 1: 1 task(s), 0 merged
  wave 0
    [ ] task_1  REQ-1,REQ-2  src/wordfreq_main.py
```

One line per revision (with its parent and reason), then the current graph by wave: each
task's requirements, owned files, dependencies, merged mark and constraints, then any
rejected steering. With `--follow` it reprints when the plan or the merge state changes. Before
the planner has run it prints `No plan recorded yet.` How to read it:
[chapter 8](08-plans-and-amendment.md#the-plan-as-you-see-it).

## darkos steer

`darkos steer` sends one instruction to a running run:

```console
$ darkos steer "Prefer the standard library only"
steer s-c25b17cc (guide) recorded for run demo-run
```

| Form | Effect |
|---|---|
| `darkos steer "<message>"` | **Guidance** for every later model call. |
| `darkos steer --req REQ-003 "<message>"` | A **constraint** on one requirement; becomes a plan revision. |
| `darkos steer --pause` | Pause at the next safe point. |
| `darkos steer --resume` | Resume a paused run. |
| `darkos steer --halt` | Stop at the next safe point; the run ends `aborted`, exit 130. |

`--pause`, `--resume`, `--halt` and `--req` exclude each other. Other flags: `--author NAME`
(a label recorded with the message, default `operator`), `--run ID`, `--project DIR`.

**Guidance** is appended to every later model call as an "Operator guidance (binding)"
block. Use it to narrow or clarify work: *use only the standard library*, *keep the CLI to
one module*, *do not add logging*. It cannot widen scope or override safety rules, the sealed
intent anchor or protected paths, and the block tells the model so. A message is cut to 4,000
characters and control characters are removed. Your messages are listed in `REPORT.md` under
"Steering messages received".

A steer to a run that has already finished prints
`Run <id> already finished (halted).` and exits 1: nothing is recorded. Without a message
and without a flag, `darkos steer` prints its usage and exits 2.

## Constraining one requirement

Guidance applies to everything. To change the work for **one** requirement, bind a
constraint to it:

```bash
darkos steer --req REQ-002 "exit code must be 2 on a missing file"
darkos watch --plan          # confirm which tasks now carry it
```

`REQ-NNN` is `REQ-` followed by digits, case-insensitive; anything else exits 2
(`error: --req must look like REQ-001`). Before the next wave, the pipeline folds the
constraints that arrived into plan revision N+1: each unfinished task serving that
requirement gets the text, and its worker prompt lists it under "Operator constraints". The
plan stays unchanged, and `watch --plan` shows a rejection, when the requirement is not in
the spec, no task carries it, all its tasks are merged, or a task already holds 8
constraints ([chapter 8](08-plans-and-amendment.md#your-own-constraints)).

A constraint reaches a task only **before its worker starts**. If a worker is already
running on the wrong thing, `--halt`, edit `INTENT.md`, and `darkos build PATH`.

## Pause, resume and halt

- **Pause** blocks the run just before the next model call. Nothing is lost; the clock keeps
  running, so a paused run still counts against the time budget
  ([chapter 7](07-budgets.md)).
- **Resume** continues from the same point. The events `paused` and `resumed` mark the gap.
- **Halt** ends the run with status `aborted` and exit **130**. Nothing is shipped and the
  project is intact. A halt is final for that run. To continue, run `darkos build PATH`, which
  starts a new run from the spec gate.

## Safe points

Steering is read at **safe points**: just before each model call, and before each wave when
the plan is revised. A model call that is already in progress is not interrupted, so a
`--halt` or `--pause` takes effect when that call returns. That is why `--halt` on a long
call can seem slow, and why the console shows heartbeats.

## Driving it from a script or another agent

The run directory is plain JSON Lines, so a script or a second agent can act as an observer:

1. `darkos watch --json --since N` (start with `N=0`); remember the highest `seq` you saw.
2. Judge the events: gate failures, repeated retries, scope drift.
3. Send direction with `darkos steer "<guidance>"`, or `darkos steer --req REQ-NNN
   "<constraint>"` to change the plan for one requirement (check it with `darkos watch --plan`).
   Use `--pause` while you think, `--resume` to continue, `--halt` to stop.
4. Repeat until the run reaches a final state. `darkos watch --follow` exits 0 then; or poll
   `status.json`.

Both log files are written one line at a time under a file lock, so readers and writers can
run at once. A reader skips a half-written last line.

## Exit codes

For the three observation commands:

| Command | 0 | 1 | 2 |
|---|---|---|---|
| `runs` | runs listed | no runs | usage |
| `watch` | events (or plan) shown; `--follow` ended at a final state | no run found | usage |
| `steer` | recorded | no run found, or the run already finished | usage, bad `--req`, or no message |

The exit codes of `make`/`build` themselves are in
[chapter 10](10-reports-and-run-dirs.md#exit-codes).
