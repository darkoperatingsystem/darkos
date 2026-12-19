# darkos user's manual

This manual is for an engineer who has installed darkos and wants to turn a prose spec into a shipped project: a reviewed intent, a plan, tests, code on a factory branch, and a report you approve.

New to darkos? Read chapters 1 to 3, then keep chapters 4, 9 and 14 open while you work.

## Reading order

| # | Chapter | Read it to |
|---|---|---|
| 1 | [What darkos is, and what it is not](01-what-is-darkos.md) | decide whether darkos fits your job |
| 2 | [Install and machine bootstrap](02-install-and-bootstrap.md) | get `cvm`, the sandbox images and an agent login working |
| 3 | [Quickstart](03-quickstart.md) | go from a prose spec to a shipped branch, offline first |
| 4 | [make and build](04-make-and-build.md) | run the pipeline on a new spec or an existing project |
| 5 | [INTENT.md and the intent anchor](05-intent-and-anchor.md) | write an intent that passes the spec gate, and understand the seal |
| 6 | [Language profiles](06-language-profiles.md) | choose Python or Rust, and see what each profile does |
| 7 | [Budgets](07-budgets.md) | set token, time and call ceilings; understand exit code 3 |
| 8 | [Plans, waves and plan amendment](08-plans-and-amendment.md) | read a plan, and understand revision and ADaPT |
| 9 | [Steering and observation](09-steering-and-observation.md) | `runs`, `watch`, `watch --plan`, `steer` |
| 10 | [Reports, run directories and exit codes](10-reports-and-run-dirs.md) | read `REPORT.md` and the files a run leaves |
| 11 | [Approving a branch, and CI receipts](11-approve-and-ci-receipts.md) | merge a shipped branch safely |
| 12 | [Command reference](12-command-reference.md) | find the command you need, grouped by purpose |
| 13 | [Configuration](13-configuration.md) | `planning/factory.config.json` and every `DARKOS_*` variable |
| 14 | [Troubleshooting and FAQ](14-troubleshooting-and-faq.md) | go from a symptom to a fix |
| 15 | [Glossary](15-glossary.md) | look up a term |

## Look something up

- **Every flag of every command:** [reference/commands.md](reference/commands.md). It is generated from the real argument parsers, so it matches the code. Do not edit it by hand; regenerate it with `python docs/manual/tools/gen_reference.py` (`--check` tells you whether it is current).
- **An exit code:** [chapter 10](10-reports-and-run-dirs.md#exit-codes), and [chapter 9](09-steering-and-observation.md#exit-codes) for `steer`, `watch` and `runs`.
- **An environment variable:** [chapter 13](13-configuration.md).
- **A message you do not understand:** [chapter 14](14-troubleshooting-and-faq.md).

## Diagrams

Source and rendered SVG are in [`docs/diagrams/manual/`](../diagrams/manual/):

- [make and build flow](../diagrams/manual/01_make_build_flow.svg), used in chapter 4
- [run directory and steering](../diagrams/manual/02_run_dir_and_steering.svg), used in chapter 9
- [plan revision lifecycle](../diagrams/manual/03_plan_revision_lifecycle.svg), used in chapter 8

## Beyond the manual

- [Project README](../../README.md)
- [Architecture documentation](../architecture/README.md): how darkos works inside. The manual links there instead of repeating internals.
- [Support](../../SUPPORT.md) and [security policy](../../SECURITY.md)

## Conventions

- Commands are shown as you type them. Output is quoted as darkos prints it; paths in examples are placeholders.
- The examples that run a whole build use `--mock`, which makes no model calls. A mock build cannot write real code and halts at the worker stage by design; real builds need an agent login ([chapter 2](02-install-and-bootstrap.md#agent-logins-and---auth)).
- "The next release" means the release this manual ships with.
