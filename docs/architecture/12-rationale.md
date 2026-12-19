# 12. Rationale: decision records

[← Architecture index](README.md)

Two decisions already have full records and are not repeated here: [ADR-0001](../adr/0001-modular-command-registry-for-darkos-cli.md) (modular command registry) and [ADR-0002](../adr/0002-human-authority-and-autonomy-by-domain.md) (human authority, merge by `darkos approve`, coverage floor and ratchet). The records below cover the rest of the architecture in the same shape: **Context, Decision, Consequences, Defense** (stability and critic), **Enforced by**, and the **alternatives rejected**.

> **Provenance.** These records were written at release time by reading the code, the tenets and the existing ADRs. Where an earlier document states the reason (for example `docs/CONTROL_MACHINERY.md`, Tenet 27), it is cited. Otherwise the rationale is the one the code's structure supports, stated as such. Numbering `D-nn` is local to this page.

| ID | Decision | Status |
|---|---|---|
| D-01 | Acceptance tests are written first and locked | Accepted, running |
| D-02 | Parallel work uses git worktrees and disjoint file ownership | Accepted, running |
| D-03 | The model proposes; deterministic code validates | Accepted, running |
| D-04 | Plans are revisable, but only within bounds | Accepted, running |
| D-05 | The pipeline is in-process with file state, not a workflow engine | Accepted, running |
| D-06 | Steering is two append-only files, not a socket | Accepted, running |
| D-07 | The container is the sandbox; policies narrow, they do not contain | Accepted, running |
| D-08 | Language support is a small declarative profile | Accepted, running (2 languages) |
| D-09 | Alignment is a hash-chained JSONL ledger | Accepted, running, opt-in |
| D-10 | The gate lock is HMAC-sealed with a per-run key | Accepted, with a stated limit |
| D-11 | Final authority is a signed CI receipt over the exact tree | Accepted, needs OS separation |
| D-12 | Layering is enforced by import contracts | Accepted, running |
| D-13 | Quality is a ratchet, not a promise | Accepted (see ADR-0002) |
| D-14 | Docs and diagrams are generated or checked from code | Accepted, release-time |
| D-15 | Two orchestration paths coexist | Accepted, debt acknowledged |

---

## D-01 Acceptance tests are written first and locked

**Context.** If the same model writes the code and the tests that judge it, it can pass by weakening the tests. A suite written after the code also tends to describe what the code does, not what was asked.

**Decision.** Phase 3 writes tests from the spec, runs them to a genuine red baseline, commits them, and hashes them (`TestLockManifest`). The hashes are verified around every wave; a mismatch resets the wave.

**Consequences.** A run cannot start without at least one real failing test; a spec that cannot be tested stops early (usually a good outcome). Tests that were wrong cannot be fixed mid-run; the cost is a re-run from the intent. Compile or collection errors do not count as red, so a broken test file cannot masquerade as progress.

**Defense.** *Stability:* the lock is a file hash comparison, with no model in the loop. *Critic:* "the model wrote the tests, so they may be weak." True; the lock does not make tests good, it makes them **stable**. The spec gate and the REQ-to-test coverage map (`req_coverage`) are the controls on quality, and the human reviews the branch.

**Enforced by:** `control/test_synth.py`, `control/worktree_merge.py`, `evolve/gate_lock.py`.

**Rejected.** *Tests after code* (judge follows the thing it judges). *Model-written tests that stay editable* (the shortcut is always available). *Hand-written tests only* (removes the point of a spec-to-ship factory; still allowed by supplying tests, but not required).

## D-02 Worktrees and disjoint file ownership

**Context.** Parallel workers editing one tree collide. Merge conflicts resolved by a model are an untrusted rewrite.

**Decision.** Each task gets a git worktree on its own branch and may write only its `owned_files`. The planner must produce waves where owned files are disjoint (`validate_disjoint_waves`). Merges are `--no-ff`, so every task is one reviewable merge commit.

**Consequences.** Merges in a wave cannot conflict by construction. A task that needs another's file must say so (`dependency_discovered`), which turns hidden coupling into a plan edge. Cost: the planner must know file boundaries in advance, and a 250-line module cap forces small units.

**Defense.** *Stability:* conflict-freedom is a property of the plan, checked before work starts. *Critic:* "file ownership is too rigid for refactors." Yes; it trades flexibility for safety, and amendment (D-04) is the escape hatch for the cases that need it.

**Enforced by:** `control/planner_dag.py`, `control/worktree_swarm.py` (filtered writes), `control/worktree_merge.py`.

**Rejected.** *One shared working tree with locks* (a crash leaves a half-written tree). *Branch per task with model-resolved conflicts* (unbounded rewrite risk). *Containers per task with copied trees* (heavier, and loses git history of who wrote what).

## D-03 The model proposes; deterministic code validates

**Context.** Language models are good at proposals and poor at guarantees.

**Decision.** Every LLM output that changes state passes a deterministic check first: ambiguity score and SMT for the spec; graph and disjointness checks for the plan; red-baseline rules for tests; write filters, line caps and lock checks for code; bounds for plan amendments. Steering text is data, not authority (page 6).

**Consequences.** Most failures are caught as plain, explainable rejections rather than a mysterious bad branch. Cost: more code that can be wrong, and no check is better than its rule.

**Defense.** *Stability:* the checks are small and unit-tested. *Critic:* "heuristics (ambiguity score, drift score) are arbitrary." Yes: they decide whether to *proceed*, and the thresholds are clamped and adaptable (page 7) rather than claimed as truth.

**Enforced by:** all of `control/`; `test_architecture_fitness.py` keeps `control` free of upward imports.

**Rejected.** *Model-as-judge for acceptance* (same failure mode as the thing judged). *Prompt-only guardrails* (they are requests, not controls).

## D-04 Plans are revisable, but only within bounds

**Context.** Plans are wrong in practice: a task needs a file it does not own, or is too big. A static plan halts; a freely rewritten plan drifts and can drop requirements.

**Decision.** Amendments are typed patches (edge, new task, split, collapse) validated against `AmendBounds`, REQ coverage, merged-task immutability and time feasibility. A refused patch walks a ladder: reject, collapse, halt with the unmet REQs. Every revision is numbered and recorded.

**Consequences.** Runs recover from common failures without human help, and when they cannot, they stop with a precise statement of which REQs are unmet. Cost: bounds are fixed in code, so an unusual project can hit them.

**Defense.** *Stability:* bounds guarantee termination (`max_replans`, `max_attempts`). *Critic:* "bounded replanning will halt runs that more freedom would finish." Possibly; a halted run is cheap and honest, an unbounded one can spend the budget and ship the wrong thing.

**Enforced by:** `control/plan_amend.py`, `control/plan_steer.py`.

**Rejected.** *No replanning* (halts on first surprise). *LLM re-plans the whole DAG on any failure* (no bound, no invariant). *Human-only replanning* (kills unattended runs; humans can still steer).

## D-05 In-process pipeline with file state

**Context.** Tenet 27 and Standard 32 keep third-party runtime dependencies out of the foundational orchestrator. `docs/CONTROL_MACHINERY.md` lists Temporal (durable execution) as considered, not adopted.

**Decision.** `ShipPipeline` runs in the user's process; state is files in the project (run directory, ledger, git). The repair loop uses a small built-in `StateGraph`, with LangGraph used only if installed.

**Consequences.** Zero services to operate; easy to debug and to test. Cost: no replay of in-flight work after a crash (`--resume` restarts the build from the intent), and no cross-machine scheduling.

**Defense.** *Stability:* nothing to deploy, nothing to fall over. *Critic:* "a real workflow engine gives durability." It does, and it is not adopted (`docs/CONTROL_MACHINERY.md`); the git commits and the ledger already preserve the *results* of completed waves, though not in-flight work.

**Enforced by:** `pyproject.toml` (no engine in dependencies); `control/graph.py`.

**Rejected.** *Temporal* (service to run; heavy for a CLI tool). *LangGraph as a hard dependency* (framework churn in the core; not needed). *A job queue and workers* (operational weight without need on one machine).

## D-06 Steering is two append-only files

**Context.** Operators need to watch and redirect a run from another terminal, with no daemon assumed.

**Decision.** The run writes `events.jsonl`; the operator writes `steer.jsonl`; both are append-only with `fsync` and `flock`. The run polls the steer file at checkpoints.

**Consequences.** Works offline, survives crashes, is greppable. Latency is one checkpoint; no remote control.

**Defense.** *Stability:* separate writers cannot corrupt each other's file. *Critic:* "polling is crude." It is, and sufficient: nothing here needs sub-second response.

**Enforced by:** `steer/run.py`.

**Rejected.** *A socket to the daemon* (requires it to be running; extra attack surface). *Signals* (one bit, no payload). *A database* (a dependency with no benefit at this scale).

## D-07 The container is the sandbox

**Context.** Allowlists and regex filters are easy to bypass; process-level isolation is the mature option.

**Decision.** Run every command in a CVM (docker or podman) with no network, a read-only root, no new privileges and resource limits. Keep `command_policy` as an allowlist that narrows mistakes, and say clearly that `safety.py` is a tripwire. `auto` fails closed without a runtime.

**Consequences.** Real containment for generated code, at the price of needing a container runtime and building images. The pure-`subprocess` path exists for tests and trusted hosts and is labelled unsafe.

**Defense.** *Stability:* one place enforces isolation. *Critic:* "containers are not a security boundary against a determined attacker." Correct (page 10); the threat model is a mistaken model, not a hostile one with a kernel exploit.

**Enforced by:** `isolation/cvm.py`, `isolation/executor.py`.

**Rejected.** *Regex denylist as the primary defense* (bypassable). *Language-level sandboxes* (not general across profiles). *Full VMs by default* (slow start; kept as `kvm` for appliance work).

## D-08 Language support is a small declarative profile

**Decision.** Per-language behavior lives in `LanguageProfile` (page 4), selected by explicit flag, config, detection, then Python. Extension by entry points.

**Consequences.** A language is mostly data plus one result parser. Risky actions still go through the executor. Cost: the interface is fitted to two languages so far, and third-party profiles are in-process trust.

**Rejected.** *Hard-coding Python and branching in the pipeline* (the pipeline would grow `if lang ==` everywhere). *Sandboxed plugin processes* (heavy for a first release; revisit if third-party profiles appear).

**Enforced by:** `langs/registry.py`, `langs/base.py`.

## D-09 Alignment is a hash-chained JSONL ledger

**Context.** Over a long autonomous run, the work can drift from the intent. We need a durable, checkable record tying artifacts to requirements.

**Decision.** An append-only JSONL ledger where each entry includes the previous entry's hash, tied to a sealed intent anchor. A sentinel scores drift; a bounded reconciler repairs downward; some conditions escalate immediately.

**Consequences.** Cheap, portable, diffable, verifiable with `darkos align status`. Tamper-evident only against partial edits (page 10). Opt-in, so older projects keep working.

**Defense.** *Critic:* "why not a database or a signed log service?" Either adds a dependency or a trusted third party for a first release; the chain tip and an HMAC key can be pinned outside the repository when stronger guarantees are needed.

**Enforced by:** `control/red_thread.py`, `control/intent_anchor.py`, `control/trajectory.py`.

**Rejected.** *Embedding provenance only in commit messages* (not verifiable as a chain). *A blockchain-style distributed ledger* (the repository already has one source of truth). *No ledger* (drift is undetectable).

## D-10 The gate lock uses a per-run HMAC key

**Decision.** The pipeline seals the lock with a key that exists only in memory, so a worker cannot recompute a valid seal after tampering. Persisting the lock and key is an explicit, separate step.

**Consequences.** Strong against the actual adversary (a worker in the run); not a durable audit artifact. Stated as a limit on pages 7 and 10.

**Rejected.** *Hashes without a seal* (a worker could rewrite both file and hash). *A persisted key in the repository* (readable by the agent).

**Enforced by:** `evolve/gate_lock.py`, `control/ship_pipeline.py`.

## D-11 Final authority is a signed CI receipt over the exact tree

**Context.** In-process checks run where the agent can reach. Hosted CI is off for this repository by choice.

**Decision.** A dedicated CI user runs the target branch's own `local_ci.sh` on the exported tree and signs a receipt with `ssh-keygen -Y`. `darkos approve` verifies that receipt against a signers file the agent cannot edit. It is mandatory for DarkOS itself and opt-in elsewhere.

**Consequences.** No new dependency; the signature binds the tree and the CI script digest, so neither can be swapped. Requires real OS separation to mean anything.

**Rejected.** *Trusting the agent's own test run* (circular). *GPG* (heavier key management than needed). *Hosted CI as the sole gate* (unavailable offline and not under the owner's control here). *cosign keyless signing* (needs an identity provider and network).

**Enforced by:** `evolve/ci_receipt.py`, `commands/approve.py`.

## D-12 Layering is enforced by import contracts

**Decision.** `.importlinter` forbids the core from importing the CLI, commands or daemon, and `cli > commands > daemon` for layers; a test repeats the check.

**Consequences.** The boundaries in this section are checked on every CI run, so the diagrams here cannot silently rot. Known debt: 44 shims in `control/`, and some duplicate-looking pairs (`lang`/`langs`).

**Rejected.** *Convention only* (it erodes). *Splitting into separately installed packages now* (premature; one version, one lockfile is simpler to release).

**Enforced by:** `.importlinter`, `test/test_architecture_fitness.py`.

## D-13 Quality is a ratchet

Covered by [ADR-0002](../adr/0002-human-authority-and-autonomy-by-domain.md): an enforced coverage floor (86%) that rises, and per-code ruff and mypy counts that may never increase. Rejected there: claiming 90% before it is true, and a zero-warning gate that would be permanently red.

**Enforced by:** `scripts/ci_ratchet.py`, `pyproject.toml`.

## D-14 Docs and diagrams are generated or checked from code

**Decision.** Diagrams are Python scripts rendered to SVG (`docs/diagrams/render.sh`, with `--check` to detect stale output); `TENETS.md` is generated and `darkos docs verify` fails on divergence; the command reference is generated from the argparse parsers; `model.json` lists the architecture elements with a `running` or `specified` status.

**Consequences.** Docs drift is detectable. Cost: contributors must re-render and commit the SVG with the script.

**Rejected.** *Hand-drawn images* (cannot be diffed or checked). *Mermaid only* (no lint for layout defects; kept in older docs).

## D-15 Two orchestration paths coexist

**Context.** The legacy boot repair loop predates the spec-to-ship pipeline and has the higher evidence grade.

**Decision.** Keep both. The repair loop fixes an existing repository; the pipeline builds a new one from a spec.

**Consequences.** Two vocabularies (`FactoryMachinery` roles; `ShipPipeline` phases) in one package, and some duplicated concerns (budgets, executors). Merging them is possible work, not yet done.

**Rejected.** *Deleting the repair loop* (it is the most proven path). *Forcing the pipeline to wrap it* (different problem shape).
