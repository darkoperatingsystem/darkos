# 3. Quickstart: from a prose spec to a shipped branch

[← Manual index](README.md) · Previous: [2. Install and bootstrap](02-install-and-bootstrap.md) · Next: [4. make and build](04-make-and-build.md)

You will: check the machine, rehearse offline, draft and review an intent with a real agent,
confirm, watch the build, and merge the result. Allow about 15 minutes of your time plus the
agent's build time.

## Contents

- [The flow in one picture](#the-flow-in-one-picture)
- [1. Check the machine](#1-check-the-machine)
- [2. Write the spec](#2-write-the-spec)
- [3. Rehearse offline with --mock](#3-rehearse-offline-with---mock)
- [4. Preflight with your real agent](#4-preflight-with-your-real-agent)
- [5. Draft and review](#5-draft-and-review)
- [6. Confirm and build](#6-confirm-and-build)
- [7. Watch it from another terminal](#7-watch-it-from-another-terminal)
- [8. Read the report and merge](#8-read-the-report-and-merge)
- [If something stops](#if-something-stops)

## The flow in one picture

![The make/build user flow: prose spec, project, draft, review, confirm, seal, preflight, pipeline, report, branch, approve](../diagrams/manual/01_make_build_flow.svg)

*Figure 1. `darkos make` creates the project and drafts the intent; `darkos build` runs a reviewed
intent. Both end in `REPORT.md`; a shipped run leaves a `factory/*` branch for `darkos approve`.
Source: [`01_make_build_flow.py`](../diagrams/manual/01_make_build_flow.py).*

## 1. Check the machine

```bash
darkos bootstrap
```

You need no `fail` lines. Warnings for `gh` and `ci-receipts` can be ignored. If the sandbox
image or the DarkLang verifier is missing, see [chapter 2](02-install-and-bootstrap.md).

## 2. Write the spec

A spec is prose. The more concrete it is, the better the draft: name the files, the flags,
the exit codes and the numbers you care about. Put it in a file:

```bash
cat > spec.md <<'EOF'
A command-line tool called wordfreq. `wordfreq FILE` reads a UTF-8 text file and prints the
ten most common words, one per line, as "word count", most frequent first. Words are
lowercase letters and digits; everything else separates words. Ties are broken
alphabetically. It exits 0 on success and 2 when FILE does not exist, printing an error to
stderr. The code lives in `src/wordfreq.py`.
EOF
```

Anything the drafter adds that is **not** in your prose must appear as an `ASSUMPTION:` line,
which you will see in the review.

## 3. Rehearse offline with --mock

`--mock` uses a deterministic template drafter instead of an LLM. No network, no agent, no
cost, and no code is written. It shows you what the review looks like.

```console
$ darkos make --from spec.md --mock --plan-only --name wordfreq
Project: ~/darkos-projects/wordfreq
=== INTENT REVIEW ===
Ambiguity score : 0.00
Planned tasks   : 1
Language        : python
Agent / sandbox : mock (offline, deterministic; cannot write real code)
Budget          : n/a (mock)
Requirements (...)
  - REQ-1: `src/wordfreq.py` satisfies "..." and the acceptance tests pass with exit code 0
  ...
Edit the intent at ~/darkos-projects/wordfreq/planning/INTENT.md; `darkos build <project>` re-runs from the edited file.
Status: halted
  ! plan-only: stopped after review
Report: ~/darkos-projects/wordfreq/.darkos/runs/<run-id>/REPORT.md
$ echo $?
0
```

A mock run *without* `--plan-only` goes on to synthesize tests and run the red baseline in the
sandbox image, so build it first (`darkos image build`); with no image the run halts with
`Red baseline invalid (exit_code=125)` and a hint to build it. darkos never pulls the image from a
registry.

(Output shape from a real mock run, abridged. A `--plan-only` run reports `Status: halted`
but exits 0.) Delete the rehearsal project before the real run: `rm -rf ~/darkos-projects/wordfreq`.

## 4. Preflight with your real agent

```bash
darkos make --from spec.md --name wordfreq --llm-cvm claude --check
```

`--check` runs only the preflight and creates nothing: git, the agent, the container runtime,
the sandbox image, the DarkLang verifier and the budget. Fix any `[FAIL]` line. Typical ones:

| Line | Fix |
|---|---|
| `[FAIL] llm: no coding agent selected` | pass `--llm-cvm <agent>`, `--llm-cli claude\|agy`, or `--mock` |
| `[FAIL] darklang: ... not found` | `darkos bootstrap --apply --build-darklang`, or add `--allow-mock-smt` |
| `[FAIL] sandbox-image: ... not built` | `darkos image build` (add `--lang rust` for Rust projects), or `darkos bootstrap --apply --build-image` |
| `[FAIL] budget: no token/time/call budget` | only with all budgets set to 0; pass `--yes-unbounded` or a real limit |

With `--llm-cli claude` (host CLI, tools off) the same preflight skips the `cvm` agent check.
Use `--llm-cvm` if you want the agent isolated in a sandbox.

## 5. Draft and review

Stop at the review first. This is the cheapest point to change your mind.

```bash
darkos make --from spec.md --name wordfreq --llm-cvm claude --plan-only
```

darkos creates `~/darkos-projects/wordfreq` (a git repo with your prose in
`planning/PROMPT.md`), asks the agent to write `planning/INTENT.md`, validates it with the real
spec gate (sending findings back to the agent for up to two repair rounds), and prints the
review: ambiguity score, requirements (`REQ-n`), assumptions, non-goals, file layout, planned
task count, budget and agent.

Read the review as a contract:

- Every sentence of your prose should map to a `REQ` or an `ASSUMPTION:`.
- Every `REQ` has a measurable predicate and a backticked path (`src/wordfreq.py`).
- Warnings of the form "the spec mentions `X` but the drafted INTENT.md does not" mean a token
  from your prose (a backticked word, a `--flag`, an exit code) was dropped. Add it.

To change anything, edit `planning/INTENT.md` in your editor. There is no other step: the next
command reads your edited file.

## 6. Confirm and build

```bash
darkos build ~/darkos-projects/wordfreq --llm-cvm claude --budget-time 45m --budget-tokens 3M
```

`build` prints the review again and asks `Build this? [y/N]`. Answer `y` (or pass `--yes` to
skip the prompt; without a terminal and without `--yes` it exits 2 and does nothing).
Then it seals the intent, runs preflight and the pipeline, printing one line per event:

```text
Intent anchor sealed: anc-7cf0dbd8d96c9620
[00:00] spec_gate        ambiguity_score=0 findings=0
[00:00] planner_dag      spec_hash=a088ab3b... tasks=1 errors=[]
[00:00] plan_graph       plan_rev=1 parent_rev=None reason= done=[] nodes=[...]
[00:00] test_synth       locked_files=1 red_failed=2
...
```

(Lines from a real `--mock` run; a real run continues with `worktree_swarm` and
`release_packager` lines.) Long model calls print `... still working (45s)` every 15 seconds.

Without `--budget-time`/`--budget-tokens` the real-run defaults are 2,000,000 tokens, 3600
seconds and 200 LLM calls ([chapter 7](07-budgets.md)).

## 7. Watch it from another terminal

```bash
cd ~/darkos-projects/wordfreq
darkos runs                        # ids and states of this project's runs
darkos watch --follow              # event stream until the run finishes
darkos watch --plan --follow       # the task graph and its revisions
darkos steer "Prefer the standard library only"
darkos steer --halt                # stop at the next safe point (exit 130)
```

Details in [chapter 9](09-steering-and-observation.md).

## 8. Read the report and merge

```text
Status: shipped | branch factory/M1-Phase-1 @ <sha>
Report: ~/darkos-projects/wordfreq/.darkos/runs/<run-id>/REPORT.md
```

`REPORT.md` lists status, the phase reached, spend, errors with plain-language next steps and
the exact commands to run next. Review the branch like any other:

```bash
cd ~/darkos-projects/wordfreq
git log --oneline main..factory/M1-Phase-1
darkos approve --list --repo .
darkos approve --latest --repo .          # shows the commits, asks to confirm, merges
```

`darkos approve` merges into `main` only after you answer `y` (or pass `--yes`). Merging
darkos's own repository additionally requires a signed CI receipt
([chapter 11](11-approve-and-ci-receipts.md)).

## If something stops

| You saw | It means | Do |
|---|---|---|
| exit 1, `spec_ambiguous` | the intent is too vague for the gate | make criteria measurable, add backticked paths and non-goals; `darkos build` |
| exit 1, `env_error` / `preflight_failed` | a tool is missing; your spec is fine | fix the item in the report, `darkos build` |
| exit 1, `halted` with test failures | a worker could not make its tests pass | read `REPORT.md`, adjust `INTENT.md`, `darkos build` |
| exit 2 | usage error, or you did not confirm | see the message; add `--yes` if non-interactive |
| exit 3, `budget_exceeded` | a budget ran out; a partial report was written | raise a budget, `darkos build` |
| exit 130 | you halted it with `darkos steer --halt` | `darkos build <project>` to continue |

All exit codes: [chapter 10](10-reports-and-run-dirs.md#exit-codes). Fuller recovery advice:
[chapter 14](14-troubleshooting-and-faq.md).
