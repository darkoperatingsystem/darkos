# 15. Glossary

[← Manual index](README.md) · Previous: [14. Troubleshooting and FAQ](14-troubleshooting-and-faq.md)

Terms as this manual uses them, in alphabetical order. The chapter in brackets is where the term is explained in full.

**ADaPT.** The rule for plan revision: when a task fails, darkos may split it into smaller tasks (as-needed decomposition) instead of retrying it unchanged. The split is bounded by the amendment limits. [8](08-plans-and-amendment.md)

**Agent.** The external coding tool that darkos drives to write code and tests: `claude`, `agy`, `cursor` (`cursor-agent`) or `codex`. You log in to it with your own subscription. [2](02-install-and-bootstrap.md)

**Amendment.** A revision of the task plan during a run, made when a task fails or the plan proves wrong. Each amendment is checked against bounds; an amendment that breaches them is rejected, collapsed or halts the run. [8](08-plans-and-amendment.md)

**Ambiguity score.** The number the spec gate computes for your intent. Blockers add 0.35 and warnings add 0.15. The gate fails when the score is above the threshold (0.25), so two warnings alone fail it. [5](05-intent-and-anchor.md)

**Anchor.** The sealed record of your confirmed intent, stored in `planning/intent_anchor.json`. It holds the hash of the intent and an HMAC. The pipeline measures every later step against it. See also *Seal*. [5](05-intent-and-anchor.md)

**ASSUMPTION.** A line in INTENT.md that records something darkos took as given. Assumptions are visible so you can correct them before sealing. [5](05-intent-and-anchor.md)

**Approve.** The command (`darkos approve`) that merges a shipped factory branch into your target branch after confirmation and the safety checks. darkos never merges on its own. [11](11-approve-and-ci-receipts.md)

**Budget.** The ceilings on tokens, wall-clock time and LLM calls for one run. Exceeding one ends the run with exit code 3. [7](07-budgets.md)

**CI receipt.** A signed record that CI passed for the exact tree of a branch. `approve` requires one when merging darkos itself or when `DARKOS_REQUIRE_RECEIPT=1`. [11](11-approve-and-ci-receipts.md)

**Collapse.** The second step of the refusal ladder for a plan amendment: a subgraph that would form a cycle or break a bound is folded into a single task. If collapsing is impossible, the run halts. [8](08-plans-and-amendment.md)

**Constraint.** A short rule attached to one requirement or task with `darkos steer --req`, for example "keep the public API unchanged". Limits: 8 per task, 500 characters each. [9](09-steering-and-observation.md)

**cvm.** The sandbox tool (`--llm-cvm`) that runs the coding agent and the tests inside a container image instead of directly on your host. [2](02-install-and-bootstrap.md)

**DarkLang / SMT.** The logical-invariant check applied to your intent in Phase 1. It needs an SMT solver. In mock mode the check is not real. [2](02-install-and-bootstrap.md), [5](05-intent-and-anchor.md)

**Estimated tokens / measured tokens.** Measured tokens are usage numbers the provider returned; estimated tokens are counted by darkos from prompt and reply length. The token ceiling is enforced on estimated counts as well. [7](07-budgets.md)

**Executor.** The mechanism that runs commands for a task, chosen with `--executor`. Together with the language profile's image, it decides where tests run. [6](06-language-profiles.md), [13](13-configuration.md)

**Factory branch.** The git branch the release packager creates for a run (named like `factory/M1-Phase-1`). It is what `approve` merges. [4](04-make-and-build.md), [11](11-approve-and-ci-receipts.md)

**Gate lock.** The lock taken over the synthesised tests after the red baseline: workers may not edit locked tests. See *Test lock*. [4](04-make-and-build.md)

**Guidance.** Free-text direction you give a running build with `darkos steer`. It is read at the next safe point. [9](09-steering-and-observation.md)

**Halt.** A run state in which the pipeline stopped before shipping. A steering halt is sticky and exits 130. [9](09-steering-and-observation.md), [10](10-reports-and-run-dirs.md)

**Intent.** What you want built, written in INTENT.md: problem, numbered requirements, non-goals. [5](05-intent-and-anchor.md)

**Ledger.** See *Red thread*.

**Mock.** The offline, deterministic mode (`--mock`). It makes no LLM calls and cannot write real code, so a mock build halts at the worker stage by design. It is for trying the commands, not for shipping. [3](03-quickstart.md), [4](04-make-and-build.md)

**Non-goal.** A line in INTENT.md stating what the project will not do. A missing non-goals section is a spec-gate warning. [5](05-intent-and-anchor.md)

**Plan.** The set of tasks and their dependencies (a directed acyclic graph) that the planner derives from your requirements. [8](08-plans-and-amendment.md)

**Preflight.** The checks that run before a build starts (`darkos make --check` runs only these): agent selection and login, `cvm`, sandbox image and so on. A blocked preflight exits 1. [4](04-make-and-build.md#preflight---check)

**Profile (language profile).** The per-language settings: test command, file layout, image. Python and Rust are available; TypeScript and Go are placeholders. [6](06-language-profiles.md)

**Red baseline.** The state where the newly synthesised tests fail against the empty implementation. It proves the tests can fail before the code is written. [4](04-make-and-build.md)

**Red thread.** The hash-chained log at `planning/red_thread.jsonl` that records whether each step stays aligned with the anchor. Statuses: aligned, reconciled, drifting, escalated, off_course, halted. Inspect it with `darkos align`. [5](05-intent-and-anchor.md)

**REPORT.md.** The summary written at the end of every run, in the run directory. [10](10-reports-and-run-dirs.md)

**REQ.** A numbered requirement in INTENT.md, written `REQ-1`, `REQ-2` and so on. Tests and tasks are traced back to REQs. [5](05-intent-and-anchor.md)

**Revision.** One version of the plan. Each accepted amendment produces a new revision. [8](08-plans-and-amendment.md)

**Run / run directory.** One execution of `make` or `build`, and the directory holding its `events.jsonl`, `status.json`, `REPORT.md` and related files. [10](10-reports-and-run-dirs.md)

**Safe point.** A moment at which a running build reads steering: just before each LLM call and before each wave. A call already in flight is not interrupted. [9](09-steering-and-observation.md#safe-points)

**Sandbox image.** The container image tests run in, such as `darkos/cvm:latest` (Python) or `darkos/cvm-rust:latest` (Rust). [2](02-install-and-bootstrap.md), [6](06-language-profiles.md)

**Seal.** The act of writing the anchor after you confirm the intent. After sealing, editing INTENT.md makes the anchor stale. [5](05-intent-and-anchor.md)

**Spec gate.** Phase 1 of the pipeline: the check that your intent is specific enough to build from. [5](05-intent-and-anchor.md)

**Steering.** Changing a running build from outside: `steer` to give guidance, constraints, pause, resume or halt; `watch` and `runs` to observe. [9](09-steering-and-observation.md)

**Subscription login / `--auth`.** You log in to the agent with its own tool, outside darkos. `--auth {auto,subscription,api-key}` is the credential mode for `--llm-cvm`; `auto` means the subscription login. [2](02-install-and-bootstrap.md#agent-logins-and---auth)

**Task.** One node of the plan: a unit of work given to one agent in its own worktree. [8](08-plans-and-amendment.md)

**Test lock.** See *Gate lock*.

**Wave.** A set of tasks with no dependencies on each other, run together. The next wave starts when the previous one has merged. [8](08-plans-and-amendment.md)

**Worktree.** A separate git checkout in which one task works, so parallel tasks do not collide. Results are merged back at the end of each wave. [8](08-plans-and-amendment.md)
