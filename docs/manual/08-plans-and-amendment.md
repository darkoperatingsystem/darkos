# 8. Plans, waves and plan amendment

[← Manual index](README.md) · Previous: [7. Budgets](07-budgets.md) · Next: [9. Steering and observation](09-steering-and-observation.md)

darkos does not hand your whole spec to one agent. It splits the work into **tasks**, runs
independent tasks in parallel, and revises the plan when the work shows the first plan was
wrong. This chapter explains what you see, what the limits are, and what to do when a plan
cannot be repaired.

## Contents

- [The plan as you see it](#the-plan-as-you-see-it)
- [Waves and requirement slices](#waves-and-requirement-slices)
- [When the plan changes](#when-the-plan-changes)
- [Plan amendment](#plan-amendment)
- [ADaPT splits](#adapt-splits)
- [Bounds](#bounds)
- [When an amendment is refused](#when-an-amendment-is-refused)
- [Your own constraints](#your-own-constraints)
- [Limiting the plan](#limiting-the-plan)

## The plan as you see it

A plan is a graph. Each **task** has an id, the `REQ-n` requirements it serves, the files it
**owns** (the only files its worker may write), files it may read, and the tasks it depends
on. Tasks with no unmet dependencies run in the same **wave**. Every version of the plan is
a numbered **revision**; the first, from the planner, is revision 1.

![Plan revision lifecycle from the user's view](../diagrams/manual/03_plan_revision_lifecycle.svg)

*Figure 3. The plan starts as revision 1, runs wave by wave, and becomes revision N+1 when a
worker discovers a missing dependency, a task is split, or you add a constraint. A change
that breaks a bound collapses the offending tasks or halts the run. Source:
[`03_plan_revision_lifecycle.py`](../diagrams/manual/03_plan_revision_lifecycle.py).*

See it from another terminal with `darkos watch --plan` ([chapter 9](09-steering-and-observation.md)).
The output below is the renderer's real format, fed with a made-up two-revision run to show
every part:

```text
Revisions:
  rev 1: planner
  rev 2 (from rev 1): steer s-3f2a9c01: REQ-3 constraint
Plan rev 2: 3 task(s), 2 merged
  wave 0
    [x] task_1  REQ-1  src/parse.py
    [x] task_2  REQ-2  src/count.py
  wave 1
    [ ] task_3  REQ-3  src/cli.py  after task_1, task_2
          constraint: exit code must be 2 on a missing file
Rejected steering:
  s-77aa1b02 REQ-9: REQ-9 is not in the spec
```

`[x]` marks a merged task. A single-file spec such as `wordfreq` usually plans one task:

```text
Revisions:
  rev 1: planner
Plan rev 1: 1 task(s), 0 merged
  wave 0
    [ ] task_1  REQ-1,REQ-2  src/wordfreq_main.py
```

## Waves and requirement slices

Tasks run in worktrees: each worker gets its own git worktree, so parallel workers cannot
overwrite each other. After a wave, darkos merges the tasks that passed.

Each worker is verified against its **slice**: the locked tests whose names carry the
`REQ-n` of the task ([chapter 6](06-language-profiles.md#requirement-named-tests)). This is
why a wave-0 task can go green while later waves' tests are still red. After each wave
merges, the factory branch runs the tests of every task merged so far, and the last wave
runs the whole suite.

Fallbacks: a task whose requirements have no covering test, or a test the language profile
cannot select by name, is verified against the whole suite. `--test-cmd` turns slicing off;
your command then always runs as given.

## When the plan changes

A worker never edits the plan. Only the orchestrator does, in three situations:

| Trigger | Result |
|---|---|
| A worker needs a file its task does not own. | [Plan amendment](#plan-amendment): an edge or a new task. |
| A worker fails for another reason, or writes too much. | An [ADaPT split](#adapt-splits). |
| You send `darkos steer --req REQ-n "..."`. | A new revision with your constraint added ([below](#your-own-constraints)). |

Each accepted change produces revision N+1 with a `parent_rev` and a `reason`, visible in
`darkos watch --plan`. Merged work is never rewritten: a change that would invalidate merged
tasks is refused.

## Plan amendment

When a worker's slice fails because it imports a file its task does not own (or the agent
answers that a dependency was discovered), the worker reports a *dependency discovery*. The
orchestrator then decides:

| The needed file is... | Result |
|---|---|
| owned by another task | Add an edge: that task runs first. |
| owned by nobody, and the need traces to a requirement in the spec | Add a new task that owns the file. |
| not traceable to any requirement | Refuse. The spec did not ask for it. |

The discovering task is requeued and runs after its new dependency; green tasks in the same
wave still merge. A task whose inputs change (its owned or read-only files, its
dependencies, its requirements) is invalidated and runs again.

The run records `dependency_discovered`, `plan_amend` and `task_invalidated` events, visible
with `darkos watch`. Each `plan_amend` event carries the new `plan_rev`, its `parent_rev`,
`kinds`, whether it was `accepted`, and a `complexity` score (tasks, plus edges, plus
estimated lines of code divided by 250).

## ADaPT splits

A task is split only when needed. It is split when its worker fails for any reason other than
a dependency, or when it writes more than 250 lines across several owned files (`loc_cap`).
The task is replaced by a **chain of subtasks, one per owned file** (`t.1`, `t.2`, ...).

- Each requirement goes to the subtask whose file its text names in backticks; otherwise to
  the last subtask. A subtask left with no requirement is folded into the next.
- Later subtasks depend on earlier ones and may read their files.
- Tasks that depended on the original wait for the last subtask.
- A lineage is split at most **twice**.
- A task is never split if it owns a single file, if its requirements do not partition its
  files, or if it failed on the gate lock or the budget. The run halts as before.
- A single-file task over 250 lines only logs a warning.

This is why backticked paths in your requirements ([chapter 5](05-intent-and-anchor.md))
matter: they decide where a requirement lands when a task is split.

## Bounds

Every amendment is checked against fixed limits, so a plan cannot grow without end:

| Bound | Limit |
|---|---|
| Tasks in the plan | 12 |
| Tasks in one wave (width) | 4 |
| Longest dependency chain (depth) | 5 |
| Edges | 3 times the number of tasks |
| Tasks serving one requirement | 4 |
| Replans per run | 5 |
| Replans in a row with no merged work | 2 |
| Attempts per task | 3 |
| Churn (tasks added, removed or re-run in one revision) | 6 |
| Splits per lineage | 2 |

Two more checks apply to every amendment. It may not drop a requirement. And its estimated
duration must fit the time budget you have left: 1.5 times the unfinished tasks on its
longest dependency path, times the mean measured worker time (120 s until a worker has
finished), must not exceed the remaining seconds. Without a time budget the check is skipped.
The limits are fixed in the current release; there is no per-project override.

## When an amendment is refused

A refused change walks a ladder:

1. The patch is rejected.
2. If it would form a cycle or break a bound, the offending subgraph is **collapsed** into a
   single task.
3. If collapsing is impossible, the run **halts** with exit 1 and lists the unmet
   requirements, as in `plan amendment refused; unmet requirements: REQ-2, REQ-4`.

What you do after a halt: read `REPORT.md`, then act on the unmet requirements. Usually the
fix is in `INTENT.md`: list the missing file in the layout, merge two requirements that fight
over one file, or split a requirement that is really two. Then run `darkos build PATH`.

## Your own constraints

`darkos steer --req REQ-003 "<constraint>"` adds your text to every **unfinished** task that
serves `REQ-003`, as a new plan revision created before the next wave. The worker prompt
lists it under "Operator constraints". Tasks added later by an amendment inherit the
constraints of their requirements. Merged tasks are never changed.

A constraint is rejected, and the plan stays as it was, when the requirement is not in the
spec, no task carries it, all of its tasks are already merged, or a task already holds 8
constraints. Constraint text is cut to 500 characters. Rejections appear under "Rejected
steering" in `darkos watch --plan`. A constraint reaches a task only before its worker
starts; to stop a running worker, use `darkos steer --halt`. Full details in
[chapter 9](09-steering-and-observation.md#constraining-one-requirement).

## Limiting the plan

`--max-tasks N` (or `DARKOS_PLAN_MAX_TASKS`) collapses the plan into at most N tasks that run
independently. It is an operator fallback for specs whose tests do not carry requirement
names, where every worker would otherwise run the whole suite. `--max-tasks 1` makes a single
task that owns every file. The default keeps the planned graph.

The pipeline that executes plans is described in
[the architecture documentation](../architecture/03-control-layer.md).
