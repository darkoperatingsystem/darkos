# 1. What darkos is, and what it is not

[← Manual index](README.md) · Next: [2. Install and bootstrap](02-install-and-bootstrap.md)

## Contents

- [The one-paragraph answer](#the-one-paragraph-answer)
- [What you get at the end](#what-you-get-at-the-end)
- [What darkos is not](#what-darkos-is-not)
- [The pieces you will meet](#the-pieces-you-will-meet)
- [How the manual is organised](#how-the-manual-is-organised)

## The one-paragraph answer

darkos is a command-line tool that turns a prose description of a program into a git
repository containing that program, its tests and a branch you can review and merge.
You write what you want in plain language; `darkos make` drafts a structured
`planning/INTENT.md` from it, shows you a review, and waits for your confirmation.
After you confirm, darkos seals the intent, plans the work as a graph of tasks, writes
acceptance tests from the requirements and locks them, lets a coding agent implement each
task in its own git worktree, merges only the work whose tests pass, and ships the result
on a `factory/*` branch. You decide whether that branch reaches `main` (`darkos approve`).

The coding agent is one you already pay for and are logged into (Claude Code, Antigravity
`agy`, Cursor, or Codex). darkos does not ship a model, and by default never uses API keys
(see [chapter 2](02-install-and-bootstrap.md#agent-logins-and---auth)).

## What you get at the end

For a successful run of `darkos make` or `darkos build` on a project `~/darkos-projects/wordfreq`:

| You get | Where |
|---|---|
| A git repository, initial commit, `.gitignore` | `~/darkos-projects/wordfreq/` |
| Your original prose, verbatim | `planning/PROMPT.md` |
| The reviewed, structured specification | `planning/INTENT.md` |
| A sealed fingerprint of that specification | `planning/intent_anchor.json` |
| A hash-chained ledger of what each phase did | `planning/red_thread.jsonl` |
| Acceptance tests, generated from the requirements and locked by hash | `test/` (Python) or `tests/` (Rust) |
| The implementation, merged wave by wave | branch `factory/M1-Phase-1` |
| A plain-language report with exact next commands | `.darkos/runs/<run-id>/REPORT.md` (git-ignored) |

Nothing reaches `main` until you run `darkos approve` ([chapter 11](11-approve-and-ci-receipts.md)).

## What darkos is not

Read this list before you rely on the tool. Each line is a boundary of the current
behaviour, taken from the code.

- **Not a chat assistant or an editor plugin.** It is a batch pipeline with a review gate
  and a live console; you steer it from a second terminal ([chapter 9](09-steering-and-observation.md)).
- **Not an autonomous merger.** The pipeline ends on a `factory/*` branch. Merging is a
  separate command that asks you to confirm (`darkos approve`). Autonomy is a gear you opt
  into, not the default.
- **Not a guarantee of correct software.** The tests are generated from *your* spec. If a
  requirement is missing or wrong in `INTENT.md`, the tests lock in the gap. The review step
  exists so you catch that before the build, and `ASSUMPTION:` lines show what the drafter
  added beyond your prose.
- **Not language-agnostic yet.** Two language profiles work today: `python` (the default)
  and `rust`. `typescript` and `go` are registered placeholders that stop with an error
  ([chapter 6](06-language-profiles.md)).
- **Not an API-key client.** Subscription logins are used unless you pass `--auth api-key`.
- **Not able to write code in `--mock` mode.** `--mock` is an offline, deterministic
  rehearsal of the plumbing (draft, review, seal, spec gate, plan, test synthesis, report).
  The worker stage cannot produce real code, so a mock build halts there by design.
- **Not a full CI service.** darkos verifies its own work with the tests it generates. It
  does not replace your project's CI, and "tests pass" means those locked tests.
- **Not a small CLI.** `darkos --help` lists many more commands than this manual's main
  path needs (fleet management, ontologies, a daemon, supply-chain tooling and more). They
  are listed in the [command reference](12-command-reference.md); the chapters here cover the
  spec-to-ship path in depth.

## The pieces you will meet

| Term | Meaning (full definitions in the [glossary](15-glossary.md)) |
|---|---|
| **Intent** | `planning/INTENT.md`: problem, assumptions, constraints, file layout, `REQ-n` acceptance criteria, non-goals, open questions. The one document you review and edit. |
| **Anchor / seal** | `planning/intent_anchor.json`: a hash of the intent that the rest of the pipeline is checked against. |
| **Spec gate** | An ambiguity score on the intent; a build stops if the score is above the threshold (default 0.25). |
| **Plan / task DAG** | The work split into tasks with owned files and dependencies, run in waves. Plans can be revised during a run. |
| **Run** | One invocation of `make` or `build`; it has a run directory under `.darkos/runs/`. |
| **Steering** | Guidance, constraints, pause and halt that you send to a run from another terminal. |
| **Report** | `REPORT.md` for each run, with status, spend and the next commands. |
| **Profile** | A language profile: how tests, scaffolds and sandboxes work for one language. |

## How the manual is organised

Chapters 2 and 3 get you from nothing to a first run. Chapters 4 to 8 explain each stage
and the knobs on it. Chapters 9 and 10 cover watching and steering a run and reading what it
leaves behind. Chapter 11 covers merging. Chapters 12 to 15 are reference: every command's
flags (generated from the real parsers), configuration, troubleshooting and a glossary.

For how the system works inside (modules, data flow, invariants) see the
[architecture documentation](../architecture/README.md); this manual deliberately does not
repeat it.
