# 10. Reports, run directories and exit codes

[← Manual index](README.md) · Previous: [9. Steering and observation](09-steering-and-observation.md) · Next: [11. Approve and CI receipts](11-approve-and-ci-receipts.md)

Every `darkos make` or `darkos build` leaves a record of what it did. This chapter explains
that record: the run directory, `REPORT.md`, the statuses and the exit codes.

## Contents

- [The run directory](#the-run-directory)
- [status.json](#statusjson)
- [events.jsonl and steer.jsonl](#eventsjsonl-and-steerjsonl)
- [REPORT.md](#reportmd)
- [Statuses](#statuses)
- [Exit codes](#exit-codes)
- [What the run leaves in the project](#what-the-run-leaves-in-the-project)
- [Housekeeping and privacy](#housekeeping-and-privacy)

## The run directory

Each invocation creates one directory, `<project>/.darkos/runs/<run-id>/`. The run id is a UTC
timestamp plus a short suffix, for example `20261219T140454Z-0642`. The directory is
git-ignored (`.darkos/` is in the project's `.gitignore`), so nothing in it enters your
history.

```text
.darkos/runs/20261219T140454Z-0642/
├── status.json      # state of the run, final summary
├── events.jsonl     # what the pipeline did, one JSON object per line
├── steer.jsonl      # what you told it (created by your first darkos steer)
├── REPORT.md        # plain-language report, written when the run ends
├── console.log      # a copy of the console, only with --run-log
└── llm/001.json ... # one scrubbed record per model call
```

The figure in [chapter 9](09-steering-and-observation.md#the-loop-in-one-picture) shows who
writes and reads each file.

## status.json

```json
{
  "state": "halted",
  "run_id": "20261219T140454Z-0642",
  "started_at": "2026-12-19T14:04:54.565+00:00",
  "finished_at": "2026-12-19T14:04:54.585+00:00",
  "summary": {
    "status": "budget_exceeded",
    "report": ".../REPORT.md",
    "errors": ["Budget exceeded: max_tokens (limit 10, used 241)"],
    "phase": "plan_graph"
  }
}
```

`state` is `running` while the run is active and then one of four final states:

| `state` | Meaning |
|---|---|
| `shipped` | The pipeline finished and produced a branch. |
| `halted` | The pipeline stopped (a gate, a failing worker, the budget, `--plan-only`, or no confirmation). |
| `failed` | The run crashed. |
| `aborted` | You halted it with `darkos steer --halt`. |

`summary.status` is the finer-grained [status](#statuses) used in the report.

## events.jsonl and steer.jsonl

`events.jsonl` has one object per line: `{"seq", "ts", "kind", "actor", "payload"}`. It is
what `darkos watch` prints. Secrets are scrubbed from payloads, and prompt text is not
written to it.

`steer.jsonl` has one object per line for each of your messages: `{"seq", "ts", "action",
"message", "author", "id"}`, where `action` is `guide`, `constrain`, `pause`, `resume` or
`halt`; a `constrain` row also has `req`. Each steer is mirrored into `events.jsonl` as a
`steer` event.

Both files are append-only and written under a file lock.

## REPORT.md

`REPORT.md` is written when the run ends, whatever the outcome, including budget stops and
`--plan-only`. It is the first thing to open after a run. A real one, from a run stopped by a
token budget:

```markdown
# darkos run report

- Project: ~/darkos-projects/wordfreq
- Status: budget_exceeded
- Phase reached: plan_graph
- Ambiguity: 0.0
- Budget in effect: n/a (mock)
- LLM use: 241 tokens (estimated), 1 calls, 0s

## What happened
The run was stopped because the wall-clock or token budget was exhausted. ...

## Errors
- Budget exceeded: max_tokens (limit 10, used 241)

## Steering messages received
- none

## Next commands
    darkos build ~/darkos-projects/wordfreq
    darkos watch
```

| Part | What it tells you |
|---|---|
| `Status` | One of the [statuses](#statuses). |
| `Phase reached` | The last pipeline phase that produced an event (`spec_gate`, `planner_dag`, `test_synth`, ...). "none" means the run stopped before any phase. |
| `Ambiguity` | The spec gate's score; "not computed" if the run stopped earlier. |
| `Budget in effect` | The ceilings and where each came from ([chapter 7](07-budgets.md)). |
| `LLM use` | Tokens (measured or estimated), calls and seconds. |
| `Branch`, `Commit` | Only when shipped: the `factory/*` branch and its tip. |
| `What happened` | A plain-language explanation of the status. |
| `Errors` | The raw errors; the line to search for or report. |
| `Steering messages received` | Everything you sent, with the author. |
| `Next commands` | Exact commands: for a shipped run `darkos approve --latest --repo <project>`, then always `darkos build <project>` and `darkos watch`. |

The console prints the same status, error lines and report path as its last lines.

## Statuses

| Status | When | Run state | Exit |
|---|---|---|---|
| `shipped` | The release branch was produced. | `shipped` | 0 |
| `spec_ambiguous` | The spec gate scored the intent above the threshold, or the draft never passed it. | `halted` | 1 |
| `env_error` | A tool such as the DarkLang verifier is missing; not a spec problem. | `halted` | 1 |
| `preflight_failed` | A runtime (docker, podman, cvm) is missing or unreachable. | `halted` | 1 |
| `gate_lock_violation` | A worker tried to change a locked test or protected gate file; nothing merged. | `halted` | 1 |
| `halted` | A worker's tests failed, a phase stopped, `--plan-only`, or no confirmation. | `halted` | 1 (0 for `--plan-only`, 2 if not confirmed) |
| `budget_exceeded` | A token, time or call ceiling was reached; partial report written. | `halted` | 3 |
| `aborted` | `darkos steer --halt`. | `aborted` | 130 |
| `failed` | The run crashed before finishing. | `failed` | 1 |

`env_error` and `preflight_failed` are the same underlying halt as `halted`, relabelled so
that a missing tool is not mistaken for a bad spec.

## Exit codes

`darkos make` and `darkos build` use these codes:

| Code | Meaning | Typical next step |
|---|---|---|
| `0` | Shipped; or `--plan-only` or `--check` completed OK. | `darkos approve` for a shipped run. |
| `1` | Halted, failed, or a preflight check failed. | Read `REPORT.md`. |
| `2` | Usage error (bad flag, unknown `--lang`, no spec, no `planning/INTENT.md`), or you did not confirm the review. | Fix the command; add `--yes` in scripts. |
| `3` | A budget was exhausted (`budget_exceeded`). | Raise a budget ([chapter 7](07-budgets.md)). |
| `130` | Halted by steering. | `darkos build PATH` to start again. |

A `--plan-only` run reports `Status: halted` but exits **0**, because stopping at the review
is what you asked for. In scripts, check the exit code, not the word `halted`.

Other commands use their own codes; `darkos steer`, `watch` and `runs` are in
[chapter 9](09-steering-and-observation.md#exit-codes), `darkos align` in
[chapter 5](05-intent-and-anchor.md#darkos-align), `darkos approve` in
[chapter 11](11-approve-and-ci-receipts.md).

## What the run leaves in the project

| Where | What |
|---|---|
| `planning/PROMPT.md`, `planning/INTENT.md` | Your prose and the reviewed intent (committed). |
| `planning/intent_anchor.json` | The seal (committed as `Seal intent anchor`). |
| `planning/red_thread.jsonl` | The hash-chained ledger of phase results. |
| `test/` or `tests/` | Generated acceptance tests, committed and locked as `Lock acceptance tests (Phase 3 red baseline)`. |
| branch `factory/M1-Phase-1` | The merged implementation, when shipped. |
| `.darkos/runs/<run-id>/` | The run directory (not committed). |

Commits made by the pipeline carry trailers that identify the anchor, the spec hash, the
requirements and the plan revision (`DarkOS-Anchor-ID`, `DarkOS-Spec-Hash`, `DarkOS-Reqs`,
`DarkOS-Plan-Rev`, `DarkOS-Alignment`, `DarkOS-Ledger-Tip`), so `git log` on the branch shows
which requirement and which plan revision produced each change.

## Housekeeping and privacy

- Runs accumulate. `.darkos/runs/` is git-ignored and `darkos runs` only lists it, so
  deleting the directories of runs you no longer need is safe for your project's history.
- **`llm/NNN.json` contains the prompts and replies of each model call**, scrubbed of known
  secret patterns but including your spec text and the code the agent saw. Treat run
  directories as private, and exclude them when you share a project or attach logs to a bug
  report. `events.jsonl` does not contain prompt text, only short previews of replies.
- `REPORT.md` and `status.json` contain absolute paths of your machine. Remove or replace
  them before posting a report publicly.
