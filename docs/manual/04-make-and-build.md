# 4. make and build

[← Manual index](README.md) · Previous: [3. Quickstart](03-quickstart.md) · Next: [5. Intent and the anchor](05-intent-and-anchor.md)

`darkos make` and `darkos build` run the same pipeline. `make` starts from prose and creates
the project; `build` starts from a project that already has `planning/INTENT.md`. This
chapter lists each step, every flag, what lands on disk, and how to recover.

## Contents

- [Which command do I use](#which-command-do-i-use)
- [The seven steps of make](#the-seven-steps-of-make)
- [Project layout](#project-layout)
- [Flags](#flags)
- [Preflight (--check)](#preflight---check)
- [build on an existing project](#build-on-an-existing-project)
- [Resuming and re-running](#resuming-and-re-running)
- [Stopping early: --plan-only and confirmation](#stopping-early---plan-only-and-confirmation)
- [What --mock does and does not do](#what---mock-does-and-does-not-do)
- [Failure classes](#failure-classes)

## Which command do I use

| Situation | Command |
|---|---|
| You have prose and no project yet | `darkos make --from spec.md ...` (or `darkos make "<prose>" ...`) |
| You have a project directory with a reviewed `planning/INTENT.md` | `darkos build [PATH] ...` |
| You edited `INTENT.md` after a run stopped | `darkos build PATH` (it re-seals the changed intent) |
| You want to continue a half-made project | `darkos make --resume --into PATH ...` or `darkos build PATH` |

![The make/build user flow](../diagrams/manual/01_make_build_flow.svg)

*Figure 1 (repeated from [chapter 3](03-quickstart.md)). Source:
[`01_make_build_flow.py`](../diagrams/manual/01_make_build_flow.py).*

## The seven steps of make

`darkos make` performs these steps in order. `darkos build` performs steps 3 to 7 (see
[below](#build-on-an-existing-project)).

1. **Project.** Chooses a directory, runs `git init -b main`, writes a `.gitignore`, saves
   your prose verbatim to `planning/PROMPT.md`, and makes an initial commit.
   - The directory is `--into DIR`, otherwise `~/darkos-projects/<slug>`. The root can be
     moved with `DARKOS_PROJECTS_DIR`.
   - The slug comes from `--name`, or from the first meaningful words of the prose
     (lowercase ASCII, dashes, at most 40 characters). Without `--name`, a taken default
     directory gets `-2`, `-3`, and so on.
   - A non-empty directory that is not a previous `darkos make` project is refused. A
     previous project (it contains `.darkos/project.json`) is refused too, unless you pass
     `--resume`; the message points you at `darkos build`.
2. **Draft.** An agent writes `planning/INTENT.md` from your prose (sections 1 to 7, see
   [chapter 5](05-intent-and-anchor.md)). The draft is checked with the real spec gate;
   findings go back to the agent for up to **two repair rounds**. If it still fails, `make`
   stops and tells you to edit the file and run `darkos build`. It never builds from a
   failing draft. With `--mock`, a deterministic template drafter replaces the agent.
3. **Review.** Prints the ambiguity score, the requirements, assumptions, non-goals, the
   file layout, the planned task count, the budget and the agent/sandbox. Then asks
   `Build this? [y/N]`.
4. **Seal.** Records the reviewed intent as `planning/intent_anchor.json` and commits it
   (commit message `Seal intent anchor`).
5. **Preflight.** Checks git, the agent, the container runtime, the sandbox image, the
   DarkLang verifier and the budget. A failure stops the run before any model call.
6. **Pipeline.** Spec gate, planner, test synthesis and lock, worktree swarm in waves, and
   the release packager. The console prints one line per event.
7. **Report.** Writes `.darkos/runs/<run-id>/REPORT.md` and, when shipped, leaves the branch
   `factory/M1-Phase-1`.

The pipeline phases and their invariants are described in
[the architecture documentation](../architecture/02-pipeline.md); this chapter covers only
what you see and control.

## Project layout

After a successful run, a project looks like this (Python profile):

```text
~/darkos-projects/wordfreq/
├── .git/                       # branches: main, factory/M1-Phase-1
├── .gitignore                  # includes .darkos/
├── .darkos/
│   ├── project.json            # {"slug": ..., "created_by": "darkos make", "language": ...}
│   └── runs/<run-id>/          # one directory per run (see chapter 10)
├── planning/
│   ├── PROMPT.md               # your prose, verbatim
│   ├── INTENT.md               # the reviewed specification
│   ├── intent_anchor.json      # the seal
│   └── red_thread.jsonl        # hash-chained ledger of phase results
├── pytest.ini                  # written only when the project has no pytest config
├── src/                        # the implementation (merged from worker worktrees)
└── test/                       # generated acceptance tests, locked by hash
```

`.darkos/` is git-ignored, so run reports and logs never enter your history. For the Rust
profile the tests live in `tests/` and the project has a `Cargo.toml`
([chapter 6](06-language-profiles.md)).

## Flags

`make` and `build` share every flag below. `make` adds the spec and project flags in the
first table. The generated parser help is in the
[command reference](reference/commands.md#darkos-make).

### Only on make

| Flag | Meaning |
|---|---|
| `prose` (positional) | The spec as an argument. Quote it. |
| `--from FILE\|-` | Read the spec from FILE or from stdin (`-`). |
| `--into DIR` | Project directory (default `~/darkos-projects/<slug>`). |
| `--name SLUG` | Project slug. With `--name` and no `--into`, the directory is `<projects-root>/<slug>`. |
| `--resume` | Continue a previous `darkos make` project. An existing `INTENT.md` is reused, not redrafted. |

If you pass neither prose nor `--from`, `make` exits 2 with `error: empty spec`, even with
`--check`.

### Only on build

| Flag | Meaning |
|---|---|
| `path` (positional) | Project directory (default: the current directory). |

### On both

| Flag | Meaning |
|---|---|
| `--mock` | Offline deterministic rehearsal; see [below](#what---mock-does-and-does-not-do). |
| `--llm-cvm {claude,agy,cursor,codex}` | Run the agent inside a `cvm` sandbox on your subscription login ([chapter 2](02-install-and-bootstrap.md#agent-logins-and---auth)). |
| `--llm-cli {claude,agy}` | Use a logged-in coding CLI on the host as the LLM (propose-only, tools off). |
| `--auth {auto,subscription,api-key}` | Credential mode. `auto` means subscription; API keys only when you choose `api-key`. |
| `--cvm-backend`, `--cvm-network` | cvm backend (`auto`, `docker`, `podman`, ...) and network policy (default `allow-agent-only`). |
| `--model MODEL` | Model name passed to the agent. |
| `--lang LANG` | Language profile: `python`, `rust` ([chapter 6](06-language-profiles.md)). |
| `--budget-time DURATION`, `--budget-tokens AMOUNT` | Wall-clock and token budgets with units ([chapter 7](07-budgets.md)). |
| `--max-seconds`, `--max-tokens`, `--max-llm-calls` | The same budgets as plain numbers, plus the call cap. |
| `--yes-unbounded` | Allow a real run with no budget at all. |
| `--executor {docker,cvm,subprocess,auto}` | Where tests and red baselines run (default `auto`). |
| `--test-cmd CMD`, `--test-timeout SEC` | Override the verification command and its timeout. `--test-cmd` turns REQ-sliced verification off ([chapter 8](08-plans-and-amendment.md)). |
| `--max-tasks N` | Collapse the plan into at most N tasks (default: keep the planned DAG). Env `DARKOS_PLAN_MAX_TASKS`. |
| `--ambiguity-threshold X` | Highest acceptable ambiguity score (default 0.25). |
| `--allow-mock-smt` | Skip real SMT verification when the DarkLang verifier is absent. |
| `--yes`, `-y` | Confirm the review without prompting. |
| `--plan-only` | Stop after the review, exit 0. |
| `--check` | Run preflight only, create nothing. |
| `--run-log` | Mirror console output to `<run>/console.log`. |
| `-t`, `--target-dir` | Accepted on every command; `build` and `make` use `path` and `--into` instead. |

## Preflight (--check)

`--check` runs the preflight and prints one line per check, creating nothing.

```console
$ darkos build ~/darkos-projects/wordfreq --llm-cvm claude --check
Preflight:
  [ok] git: git found
  [ok] intent: planning/INTENT.md present
  [ok] llm: cvm agent selected
  [ok] agent: claude ready (cvm, auto auth)
  [ok] container: runtime docker
  [ok] sandbox-image: darkos/cvm:latest present
  [FAIL] darklang: DarkLang verifier not found (needed for SMT verification). Build it with `darkos bootstrap --apply --build-darklang`, set DARKLANG_BIN, or pass --allow-mock-smt to skip real SMT
  [ok] budget: max_tokens=2000000 (default), max_seconds=3600 (default), max_llm_calls=200 (default)
```

(Real output from a machine without the verifier. It exits 1 because one check failed;
with every check passing it exits 0.)

| Check | Passes when | Skipped when |
|---|---|---|
| `git` | `git` is on `PATH` | never |
| `repo` | the project is a git repository (shown only when it is not) | never |
| `intent` | `planning/INTENT.md` exists (build only) | never |
| `llm` | a coding agent was selected | `--mock` (reports a mock client) |
| `agent` | the chosen `--llm-cvm` agent is logged in and `cvm` resolves | not `--llm-cvm`, or `--mock` |
| `container` | `docker` or `podman` is on `PATH` | not `--llm-cvm` and `--executor` is not `docker`/`cvm`; `--mock` |
| `sandbox-image` | the profile's image exists locally (`darkos/cvm:latest`, or `darkos/cvm-rust:latest` for Rust) | no container runtime; `--mock` |
| `darklang` | the DarkLang verifier is found (`DARKLANG_BIN`, the repository build, or `PATH`) | `--mock` or `--allow-mock-smt` |
| `budget` | at least one budget is set, or `--yes-unbounded` | `--mock` (reports `n/a`) |

Fixes are in [chapter 2](02-install-and-bootstrap.md) and
[chapter 14](14-troubleshooting-and-faq.md#bootstrap-and-preflight). The same preflight
runs automatically before every real build; a failure ends the run with status
`env_error` or `preflight_failed` and exit 1.

## build on an existing project

`darkos build [PATH]` accepts any git repository that has `planning/INTENT.md`; it does not
need to have been created by `darkos make`. Use it when you:

- edited `INTENT.md` after reading a review or a failed run;
- wrote `INTENT.md` yourself (follow the format in [chapter 5](05-intent-and-anchor.md));
- want to continue after a budget stop, a steering halt, or an environment fix.

What `build` does differently from `make`:

- It does not draft. It reads your `INTENT.md` as it is.
- It prints the review and asks for confirmation, like `make`.
- It **re-seals the anchor only when needed**: if there is no anchor, or the anchor no longer
  matches the current `INTENT.md` (you edited it). If the anchor still verifies, `build`
  keeps it.
- The language comes from `--lang`, otherwise from `planning/factory.config.json`'s
  `language` key, otherwise from `.darkos/project.json`, otherwise by detection, otherwise
  Python.
- With no `planning/INTENT.md`, `build` exits 2 with
  `error: no planning/INTENT.md in <path>; use darkos make to draft one.`

```console
$ darkos build ~/darkos-projects/wordfreq --llm-cvm claude --yes
```

Each `build` creates a new run directory; earlier runs and their reports stay.

## Resuming and re-running

There is no hidden state to restore. Everything a run needs is in the repository
(`planning/`, the locked tests, the branch). To continue after any stop, run
`darkos build PATH` again. The pipeline does not resume in the middle: it re-reads the
intent and runs again from the spec gate, so expect the model calls for the early phases
to repeat and budget for them.

`darkos make --resume --into PATH` does the same for a project `make` created, reusing an
existing `INTENT.md` instead of drafting it again.

## Stopping early: --plan-only and confirmation

- `--plan-only` stops after the review and exits **0**. The report says `Status: halted`
  with `plan-only: stopped after review`; that is expected and not a failure.
- Without `--yes`, the review ends with `Build this? [y/N]`. Anything other than `y` or
  `yes` exits 2 and builds nothing.
- Without a terminal (CI, a pipe) and without `--yes`, the command prints
  `Not confirmed: stdin is not a TTY. Re-run with --yes ...` and exits 2.

```console
$ darkos build ~/darkos-projects/wordfreq --mock </dev/null
...
Not confirmed: stdin is not a TTY. Re-run with --yes to build, or review the intent first.
Status: halted
  ! not confirmed (non-interactive without --yes)
$ echo $?
2
```

## What --mock does and does not do

`--mock` replaces the agent with a deterministic offline client and the drafter with a
template. It never calls a network, never writes real code, and costs nothing.

It exercises: project creation, draft (template), review, seal, spec gate, planner, test
synthesis and lock, the run directory, steering and the report. It does **not** implement
the code, so a mock `build` that goes past `--plan-only` halts in the worker or test stage
by design, with exit 1.

Use it to learn the flow, to test a spec's structure (the template turns each sentence of
the prose into a `REQ`, so it is only a rough preview), and in scripts that need the
plumbing without an agent. A mock run also skips the budget defaults, so only budgets you
pass explicitly apply ([chapter 7](07-budgets.md)).

## Failure classes

`REPORT.md` and the final console lines name the class of failure. The status decides
what you fix.

| Status | Cause | You fix |
|---|---|---|
| `spec_ambiguous` | The spec gate scored the intent above the threshold, or the draft never passed. | `INTENT.md`: measurable criteria, backticked paths, non-goals. |
| `env_error` | A tool is missing (typically the DarkLang verifier). Your spec is fine. | The machine: `darkos bootstrap --apply --build-darklang`, or `--allow-mock-smt`. |
| `preflight_failed` | A runtime is missing or unreachable (docker, podman, cvm). | The machine; run `--check` until it is clean. |
| `gate_lock_violation` | A worker changed a locked test or protected gate file. Nothing merged. | Narrow the intent or add non-goals. |
| `halted` | A worker's tests failed or a phase stopped. | Read `REPORT.md`; adjust `INTENT.md`; rebuild. |
| `budget_exceeded` | A token, time or call budget ran out. A partial report was written. | Raise a budget ([chapter 7](07-budgets.md)). |
| `aborted` | You halted the run with `darkos steer --halt`. | `darkos build PATH` to continue. |
| `failed` | The run crashed before finishing. | Read the error in `REPORT.md`; report it if it is a bug. |
| `shipped` | Success. | `darkos approve` ([chapter 11](11-approve-and-ci-receipts.md)). |

Exit codes for each status: [chapter 10](10-reports-and-run-dirs.md#exit-codes).
