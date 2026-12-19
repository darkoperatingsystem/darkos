# 14. Troubleshooting and FAQ

[← Manual index](README.md) · Previous: [13. Configuration](13-configuration.md) · Next: [15. Glossary](15-glossary.md)

Find your symptom, read the cause, apply the fix. Messages are quoted as darkos prints them.
Always start with `REPORT.md` of the failed run ([chapter 10](10-reports-and-run-dirs.md)):
it names the status and gives the next command.

## Contents

- [Bootstrap and preflight](#bootstrap-and-preflight)
- [Starting a project](#starting-a-project)
- [The spec gate and drafting](#the-spec-gate-and-drafting)
- [During the build](#during-the-build)
- [Budgets](#budgets)
- [Steering](#steering)
- [Approving](#approving)
- [Alignment and the anchor](#alignment-and-the-anchor)
- [FAQ](#faq)
- [Reporting a problem](#reporting-a-problem)

## Bootstrap and preflight

Run `darkos bootstrap` for the machine, and `darkos make ... --check` or
`darkos build PATH ... --check` for a specific run. A `[FAIL]` line stops a real build; a
`[warn]` does not.

| You see | Cause | Fix |
|---|---|---|
| `[FAIL] llm: no coding agent selected: pass --llm-cvm, --llm-cli claude\|agy, or --mock` | No agent was chosen. | Add `--llm-cvm claude` (or another agent), `--llm-cli claude`, or `--mock` to rehearse. |
| `[FAIL] agent: ...` | The chosen `--llm-cvm` agent is not logged in, or `cvm` is missing. | Log in with the agent's own CLI ([chapter 2](02-install-and-bootstrap.md#agent-logins-and---auth)); `darkos bootstrap` shows which agents are usable. |
| `[FAIL] container: no docker/podman on PATH` | `--llm-cvm` or a container executor needs a runtime. | Install Docker or Podman, or use `--llm-cli` with `--executor subprocess` and `DARKOS_ALLOW_HOST_EXEC=1` if you accept host execution. |
| `[FAIL] sandbox-image: sandbox image darkos/cvm:latest not built` | The image tests run in is missing. | `darkos bootstrap --apply --build-image` (add `--lang rust` for `darkos/cvm-rust:latest`). |
| `[FAIL] darklang: DarkLang verifier not found` | The SMT verifier is not built. | `darkos bootstrap --apply --build-darklang` (needs a source checkout and Rust), set `DARKLANG_BIN`, or pass `--allow-mock-smt` to skip the real check. |
| `[FAIL] budget: no token/time/call budget` | All three ceilings were set to 0. | Set a real limit, or pass `--yes-unbounded`. |
| `[FAIL] repo: ... is not a git repository` | `build` was pointed at a directory that is not a git repository. | `git init` and commit, or use `darkos make` to create the project. |
| `[FAIL] intent: no planning/INTENT.md in ...` | `build` needs a reviewed intent. | Create it with `darkos make`, or write it ([chapter 5](05-intent-and-anchor.md)). |
| `No container sandbox (docker/podman) is available and host execution is not allowed.` | `--executor auto` found no runtime and fails closed. | Install a runtime, or opt in with `DARKOS_ALLOW_HOST_EXEC=1`. |

### Preflight says "no coding agent selected" but I set the environment

`--help` for `--llm-cvm` mentions `DARKOS_LLM_PROVIDER=cvm DARKOS_CVM_AGENT=<agent>`, but the
`make`/`build` preflight accepts only `DARKOS_LLM_PROVIDER=cli` (with `DARKOS_CLI_AGENT`) from
the environment. Pass `--llm-cvm <agent>` on the command line instead, in a shell alias or a
wrapper script.

## Starting a project

| You see | Cause | Fix |
|---|---|---|
| `error: empty spec: pass the prose as an argument or with --from FILE\|-` | `make` got no prose. This applies to `--check` too. | Give a spec: `darkos make --from spec.md --check`. |
| `<dir> is an existing darkos make project; pass --resume to continue it, or darkos build <dir>.` | The directory already holds a project. | `darkos build <dir>`, `darkos make --resume --into <dir>`, or choose another `--name`. |
| `<dir> is not empty and is not a darkos make project; choose another --into/--name.` | `make` refuses to write into an unrelated directory. | Pick an empty path. |
| `error: no planning/INTENT.md in <dir>; use darkos make to draft one.` (exit 2) | `build` has nothing to build. | As above. |
| `error: --lang 'go' profile not implemented yet` (exit 2) | A placeholder language ([chapter 6](06-language-profiles.md)). | Use `python` or `rust`. |
| `Not confirmed: stdin is not a TTY. Re-run with --yes ...` (exit 2) | A non-interactive run without `--yes`. | Review the intent, then add `--yes`. |

## The spec gate and drafting

| You see | Cause | Fix |
|---|---|---|
| `INTENT.md draft failed the spec gate (ambiguity 0.35) after 2 repair round(s):` followed by findings | The agent could not write a passing intent in two rounds; `make` never builds from a failing draft. | Edit `planning/INTENT.md` as the findings say, then `darkos build PATH`. |
| Status `spec_ambiguous` | The score is above the threshold ([chapter 5](05-intent-and-anchor.md#the-spec-gate)). | Make every `REQ` measurable, name files in backticks, add non-goals, remove `TBD`/`TODO`. |
| `warning: the spec mentions X but the drafted INTENT.md does not; check it was not dropped` | A backticked token, `--flag` or exit code in your prose is missing from the draft. | Add it to a `REQ` or constraint. |
| The review has more `REQ`s than you expected, with sentence fragments (mock only) | `--mock` turns every sentence of the prose into a requirement. | Expected; use a real agent for a real draft. |
| `Findings: Criterion lacks a measurable predicate.` | A requirement has fewer than three words, or no number, comparison or listed verb. | Rewrite it as an observable outcome ([chapter 5](05-intent-and-anchor.md#writing-good-requirements)). |

## During the build

| You see | Cause | Fix |
|---|---|---|
| A mock `build` ends `Verification failed (exit_code=1)` or halts in `test_synth` (exit 1) | `--mock` cannot write code; this is by design. | Use `--plan-only` for a mock run, or a real agent. |
| `Red baseline failed: tests passed with exit_code=0 (expected >=1 failure)` | The generated tests pass against an empty project, so they test nothing. | Make requirements concrete (inputs, outputs, exit codes), then rebuild. |
| `Red baseline invalid ...` | The generated tests cannot run (a collection error in Python, a compile error in Rust, a missing offline crate). | Check the output in the message. Name the files and entry points in the layout; for Rust, avoid external crates ([chapter 6](06-language-profiles.md#rust-notes)). |
| Status `gate_lock_violation` | A worker changed a locked test or a protected file. Nothing merged. | Narrow the intent and add non-goals, then rebuild. |
| `plan amendment refused; unmet requirements: REQ-2, ...` | Workers kept needing files the plan could not accommodate within its bounds ([chapter 8](08-plans-and-amendment.md#when-an-amendment-is-refused)). | Fix the file layout or split a requirement in `INTENT.md`; rebuild. |
| Status `halted` with failing tests | A worker could not make its tests pass. | Read `REPORT.md` and `events.jsonl`; adjust `INTENT.md`; rebuild. |
| Status `env_error` / `preflight_failed` | A tool or runtime is missing; the spec is fine. | Follow the first [bootstrap](#bootstrap-and-preflight) row that matches; rerun with `--check`. |
| The console shows `... still working (45s)` for minutes | A model call is in progress. | Normal; use `darkos watch` in another terminal. |
| The run seems stuck | It may be paused, or waiting for a model call. | `darkos watch` (look for `paused`), then `darkos steer --resume` if paused. |

## Budgets

| You see | Fix |
|---|---|
| Exit 3, status `budget_exceeded` | Raise the named ceiling ([chapter 7](07-budgets.md)) and `darkos build PATH`. The run starts from the spec gate again. |
| `darkos build: error: argument --budget-time: invalid time budget` | Use `90s`, `5m` or `1.5h`. Tokens take `500k` or `3M`. |
| Spend looks higher than expected | Open the `llm/` records of the run directory. Each draft repair round, each worker retry and each plan revision adds model calls. A smaller `--max-tasks` reduces parallel spend. |

## Steering

| You see | Cause | Fix |
|---|---|---|
| `Run <id> already finished (halted).` (exit 1) | The run ended; steering is not recorded. | Start a new run, then steer. |
| `No run found: no runs under <dir>/.darkos/runs` | Wrong directory. | `cd` into the project, or pass `--project DIR`. |
| `--halt` does not stop immediately | It takes effect at the next safe point, before the next model call ([chapter 9](09-steering-and-observation.md#safe-points)). | Wait for the current call to return. |
| A `--req` constraint appears under "Rejected steering" | The requirement is not in the spec, no unfinished task carries it, or a task holds 8 constraints. | `darkos watch --plan` shows why; use `darkos steer "<text>"` for general guidance. |
| `error: --req must look like REQ-001` | The id format is wrong. | Use `REQ-` and digits. |

## Approving

| You see | Cause | Fix |
|---|---|---|
| `❌ Specify a branch, --latest, or --list.` | Nothing selected. | `darkos approve --latest --repo .`. |
| `❌ Refusing to merge non-factory branch 'x'.` | `approve` only merges `factory/*`. | Merge other branches with git. |
| `❌ Working tree has uncommitted changes; refusing to merge.` | Tracked files are modified. | Commit or stash. |
| `⚠️ main has diverged from <branch>; attempting a clean --no-ff merge.` then `❌ Merge refused` | The target moved and the merge conflicts. | Rebase the factory branch on `main` and approve again. |
| `❌ CI receipts are required but not configured` | The repository is darkos itself, or `DARKOS_REQUIRE_RECEIPT=1` is set ([chapter 11](11-approve-and-ci-receipts.md)). | Set up receipts. |
| `❌ Self-modification gate violation ...` | The branch changes paths agents may not change in darkos's own repository. | Review the listed paths by hand. |

## Alignment and the anchor

| You see | Cause | Fix |
|---|---|---|
| `align status`: `Error: source_intent_sha_mismatch` | `INTENT.md` was edited after sealing. | `darkos build PATH` re-seals it. |
| `align status`: `DRIFTING ... uncovered=[REQ-n ...]` (exit 2) | The ledger does not yet cover those requirements, which is normal after a halted run. | Finish the build, then check again. |
| `Error: missing_anchor` | No `planning/intent_anchor.json`. | `darkos build PATH`, or `darkos intent refine --seal`. |
| `hmac_key_required` / `hmac_sha256_mismatch` | The anchor was sealed with a key and you did not set the same one ([chapter 5](05-intent-and-anchor.md#signing-the-anchor-with-a-key)). | Export `DARKOS_ANCHOR_HMAC_KEY` with the sealing key. |

## FAQ

**Do I need an API key?** No. darkos uses your logged-in subscription for Claude Code,
Antigravity, Cursor or Codex. API keys are used only with `--auth api-key`.

**Can I try it without any agent or network?** Yes: `--mock` ([chapter 4](04-make-and-build.md#what---mock-does-and-does-not-do)).
It shows the review and exercises the plumbing, but writes no code.

**Where is my code after a successful run?** On the branch `factory/M1-Phase-1`, not on
`main`. Read it with `git log main..factory/M1-Phase-1`, and merge it with `darkos approve`.

**Does darkos touch my existing repository?** `darkos build` works in a git repository that
has `planning/INTENT.md`. It adds `planning/` files, generated tests and (for Python) a
`pytest.ini` when none exists, and puts the implementation on a `factory/*` branch. Nothing
reaches your main branch without `darkos approve`. Try it on a copy first.

**Which language should I pick?** `python` for most things; `rust` if the spec says so. Other
languages stop with exit 2 ([chapter 6](06-language-profiles.md)).

**How long does a run take, and what does it cost?** It depends on the spec and the agent.
The defaults cap a run at 200 calls, 2,000,000 tokens and one hour
([chapter 7](07-budgets.md)). Use `--budget-time` and `--budget-tokens` on unattended runs.

**Can I change the plan during a run?** Yes, with `darkos steer` ([chapter 9](09-steering-and-observation.md));
the cleanest change is `--halt`, an edit to `INTENT.md`, and `darkos build`.

**Can I run it in CI?** Use `--yes` and a budget, check the exit code
([chapter 10](10-reports-and-run-dirs.md#exit-codes)), and keep `.darkos/runs/` out of
artifacts you publish.

**Is it safe to run on a spec I did not write?** The agent runs with a real credential in a
sandbox, so keep `--cvm-network allow-agent-only` (the default) and use a scoped, revocable
credential ([chapter 2](02-install-and-bootstrap.md#agent-logins-and---auth)).

**How do I start over?** Delete the project directory, or remove the `factory/*` branch
(`git branch -D factory/M1-Phase-1`) and run `darkos build PATH` again.

**Why does `darkos approve --help` say "shipped by darkos boot"?** The help text predates
`make`/`build`. `approve` merges any `factory/*` branch.

## Reporting a problem

Open an issue (see [`SUPPORT.md`](../../SUPPORT.md)) with:

- `darkos --version`, your OS, and the output of `darkos bootstrap` and `darkos doctor`;
- the exact command you ran;
- `REPORT.md` of the run, with absolute paths and any private text removed;
- the last lines of `darkos watch --json` around the failure.

Do not attach `llm/*.json` unless you have read it: it contains your prompts and the code
the agent saw ([chapter 10](10-reports-and-run-dirs.md#housekeeping-and-privacy)). For
security problems, follow [`SECURITY.md`](../../SECURITY.md) instead of opening an issue.
