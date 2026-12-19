# darkos make and darkos build

`darkos make "<prose spec>"` turns a detailed prose description into a working project:
it drafts a structured `planning/INTENT.md`, lets you review it, seals it as an intent
anchor, then runs the spec-to-ship pipeline (spec gate, planner, test synthesis, worktree
swarm, release packager). `darkos build [PATH]` runs the same pipeline on a project that
already has `planning/INTENT.md`.

## Quickstart

```
darkos make --check --llm-cli claude                 # preflight only, creates nothing
darkos make "A CLI that counts words ..." --llm-cli claude --plan-only   # draft + review, stop
darkos make --from spec.md --llm-cli claude --yes     # full run, no prompt
darkos build ~/darkos-projects/my-tool --yes          # re-run after editing INTENT.md
darkos make "..." --mock --plan-only                  # offline, deterministic template drafter
```

The agent uses your subscription login; API keys are never used unless explicitly opted in.

## The flow

1. **Project.** `--into DIR`, or `~/darkos-projects/<slug>` (`DARKOS_PROJECTS_DIR` overrides the root).
   The slug comes from `--name` or the prose (lowercase ascii, dashes, at most 40 chars; a taken
   default dir gets `-2`, `-3`). The dir is `git init -b main`, gets a `.gitignore`, the prose saved
   verbatim to `planning/PROMPT.md`, and an initial commit. A non-empty dir is refused unless it is
   a previous make project (`.darkos/project.json`) and `--resume` is given.
2. **Draft.** The LLM writes `planning/INTENT.md` (sections 1-7: problem, assumptions, constraints,
   file layout, `- [ ] REQ-n` criteria with measurable predicates and backticked paths, non-goals,
   open questions). Anything not in the prose must be an `ASSUMPTION:` line. The draft is validated
   with the real spec gate; findings go back to the LLM for up to 2 repair rounds, then make stops
   (never builds from a failing draft). `--mock` uses a deterministic offline template instead.
3. **Review.** Prints ambiguity score, requirements, assumptions, non-goals, file layout, planned
   task count, budget and agent/sandbox. `--plan-only` stops here (exit 0). Otherwise confirm with
   `--yes` or an interactive y/N; non-TTY without `--yes` exits 2. To change the plan, edit
   `planning/INTENT.md` and run `darkos build <project>`.
4. **Seal.** The intent anchor (`planning/intent_anchor.json`) is sealed and committed with INTENT.md.
5. **Preflight** (`--check` runs only this): git, agent availability (`--llm-cvm`), container runtime,
   and a budget. Real runs default to 2,000,000 tokens, 3600 s, 200 LLM calls (override with the
   flags, `DARKOS_MAKE_MAX_TOKENS/SECONDS/LLM_CALLS`, or `DARKOS_MAX_*`; a value of 0 means
   unlimited). A real run with no limit at all is refused unless `--yes-unbounded`.
6. **Build.** The pipeline runs with a live one-line-per-event console (`--run-log` mirrors it to
   `<run>/console.log`) and every event and LLM call recorded in the steering run dir.
7. **Report.** `<project>/.darkos/runs/<id>/REPORT.md` (git-ignored): status, phase reached,
   errors with plain-language next steps, branch and commit when shipped, token/time use, steering
   messages received, and the exact next commands.

## Flags

`make`: `PROSE`, `--from FILE|-`, `--into DIR`, `--name SLUG`, `--resume`.
Both: `--plan-only`, `--yes/-y`, `--check`, `--mock`, `--yes-unbounded`, `--run-log`,
`--llm-cli {claude,agy}` and the agent/sandbox flags from `darkos.agents` when present,
`--max-tokens`, `--max-seconds`, `--max-llm-calls`,
`--budget-time DURATION` (e.g. `90s`, `5m`, `1.5h`; alias for `--max-seconds`),
`--budget-tokens AMOUNT` (e.g. `3M`, `500k`; alias for `--max-tokens`),
`--executor`, `--test-cmd`, `--test-timeout`, `--max-tasks N`,
`--ambiguity-threshold`, `--allow-mock-smt`, `--allow-estimated-tokens`.

## Multi-task plans

The planner's task DAG runs as planned: one worktree per task, wave by wave. Each worker verifies
against its task's REQ slice, the locked tests that cover the task's `req_ids`
(`TestLockManifest.req_coverage`), so a wave-0 task can go green while later waves' tests are
still red. After each wave merges, the factory branch runs the tests of every task merged so far;
the last wave runs the whole suite. A task whose REQs have no covering test, or a test the profile
cannot select by name, verifies against the whole suite. `--test-cmd` turns slicing off: the
operator's command always runs as given.

Worker and merge commits carry `DarkOS-Reqs:` and `DarkOS-Plan-Rev:` trailers, plus the
red-thread trailers (`DarkOS-Anchor-ID`, `DarkOS-Spec-Hash`, `DarkOS-Alignment`,
`DarkOS-Ledger-Tip`) when an intent anchor is sealed.

`--max-tasks N` (or `DARKOS_PLAN_MAX_TASKS`) collapses the plan into at most N tasks. It is an
operator fallback for specs whose tests do not carry REQ names; the default keeps the planned DAG.

### Plan amendment

A worker never edits the plan. When its slice fails because it imports a file its task does not
own (or its LLM answers `dependency_discovered`), it reports a `DependencyDiscovered` and the
orchestrator amends the plan (`control/plan_amend.py`):

- the needed file is owned by another task: add an edge from that task;
- the file is unowned and the need traces to a spec REQ: add a task that owns it;
- the need traces to no REQ: refuse.

The amended plan is rev N+1 (`parent_rev`, `reason`). The discovering task is requeued and runs
after its new dependency; green tasks in the same wave still merge. A task whose input hash
changes (owned or read-only files, dependencies, REQs) is invalidated and rerun; an amendment that
would invalidate merged work is refused. Bounds, checked on every amendment: at most 12 tasks,
width 4, depth 5, edges 3x tasks, 4 tasks per REQ, 5 replans, 2 replans in a row without merged
work, 3 attempts per task, churn 6. A refused patch walks the ladder: an edge that would make a
cycle, or a bound breach, collapses the offending subgraph into one task; if that is impossible
the run halts and lists the unmet REQs. The ledger records `dependency_discovered`, `plan_amend`
and `task_invalidated` events.

A task is split only as needed (ADaPT): when its worker fails for any other reason, or writes more
than 250 lines across several owned files (`loc_cap`), the task is replaced by a chain of one
subtask per owned file (`t.1`, `t.2`, ...). Each REQ goes to the subtask whose file its spec text
names (in backticks), else to the last one; a subtask left with no REQ is folded into the next.
Later subtasks depend on earlier ones and may read their files; the original task's dependents
wait for the last subtask. A lineage is split at most twice (`decomp_depth`), and a task that owns
one file, whose REQs do not partition its files, or that failed on the gate lock or the budget is
never split: the run halts as before. A single-file task over 250 lines only logs a warning.

Every amended plan must also fit the wall-clock budget left: 1.5 x the unfinished tasks on its
longest dependency path x the mean measured worker time (120 s until a worker has finished) must
not exceed the remaining seconds, or the amendment is refused. Without a time budget the check is
skipped. `plan_amend` events carry a `complexity` score: tasks + edges + estimated LOC / 250.

## Exit codes

0 shipped (or `--plan-only`/`--check` ok), 1 halted or failed, 2 usage error or not confirmed,
3 budget exhausted (`budget_exceeded` — a partial REPORT.md is written), 130 aborted by steering.

## Steering a run

Every run has a run dir (`<project>/.darkos/runs/<id>/`). From another terminal:
`darkos watch` follows events, `darkos steer ... ` sends guidance, pause, resume or halt, and
`darkos runs` lists runs. Guidance is injected into the next LLM call and may narrow the work, never
override safety rules or the sealed anchor. A halt ends the run with exit 130; continue with
`darkos build <project>`. `darkos steer --req REQ-NNN "<text>"` instead binds a constraint to one
requirement: before the next wave it becomes a new plan revision that adds the text to that REQ's
unfinished tasks, and `darkos watch --plan` shows the graph and its revisions (`docs/STEERING.md`).

## Limits

`--mock` never writes code, so with it the real pipeline halts at the worker stage by design:
it exercises the plumbing (draft, review, seal, spec gate, planner, test synthesis, report) only.

## Failure classification, pre-flight and progress

- `env_error`: the environment is missing a tool (for example the DarkLang verifier), not a bad spec. Fix with `darkos bootstrap --apply --build-darklang` or pass `--allow-mock-smt`. `preflight_failed` covers other missing runtimes.
- `make`/`build` check the DarkLang binary (`DARKLANG_BIN`, the repo `src/darklang/target` build, or PATH) before any LLM call unless `--mock` or `--allow-mock-smt` is set.
- Budgets default to 2,000,000 tokens / 3600 s / 200 calls; `--check`, the review and REPORT.md print the effective values with their source (flag, env, default) plus tokens and calls used. REPORT.md also tags the token count as `(measured)` when real API usage data was available, or `(estimated)` when not. The token ceiling is enforced on estimated counts too (safety limit); the tag only tells you how much to trust the number.
- One `RunBudget` is shared across the whole run. Phase children reserve a share of the remaining tokens (spec 10 %, plan 10 %, tests 15 %, workers 55 %, release 10 %); swarm workers draw from it instead of holding full-ceiling copies. Subprocess timeouts are automatically capped to `min(configured timeout, remaining wall-clock seconds)`. The budget is enforced between every pipeline phase; hitting the ceiling stops the run with `budget_exceeded` (exit 3) and a partial REPORT.md. An 80 % soft warning is emitted to the console when the wall-clock budget is 80 % consumed.
- `run_finished` events carry `status`, `phase` and `errors`; `darkos watch` prints the reason on the final line. During a model call a `llm_call_progress` event is emitted every 15 s and the console prints `... still working (45s)`.
- The drafter must cover every requirement sentence of the prose; a post-check warns when backticked tokens, `--flags` or exit codes in the prose are missing from INTENT.md.
