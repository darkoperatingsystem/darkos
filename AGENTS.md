# Agent Operations in the Dark Software Factory

This document summarizes the operational guidelines, autonomy levels, and verification gates for AI coding agents operating within the Dark Software Factory ecosystem, as derived from the core standards.

## 1. Lights-Out Operation, Earned per Domain
The factory is designed so that self-driving multi-agent engineering workflows are possible; whether they are permitted is decided per domain by evidence (Tenet 50). Agents are expected to operate end-to-end with high determinism, strict type safety, no new warnings (ruff/mypy ratchet), test coverage at or above the enforced floor (`fail_under` in `pyproject.toml`, currently 86%; target 90%), and continuous security hardening. Human governance is never optional (Tenet 1, Tenet 18).

## 2. Variable-Gear Autonomy
Autonomy is non-binary and can be adjusted:
- **Gear 1 (Clocked):** Step-by-step execution requiring human approval at each phase. Always permitted.
- **Gear 2 (Bounded):** Autonomous through a planned phase; human approves merge and release. Permitted in any domain at Level 3.
- **Gear 3 (Lights-Out):** Unattended across waves, with policy merge and canary release. **Permitted only in domains promoted to Level 4 for every mandatory stage**, and automatically downshifted to Gear 2 on demotion, kill-switch engagement or a broken ledger chain. The system halts immediately if $> 3$ consecutive non-convergent retries occur.

## 3. Persistent Context & Assimilation
Every repository maintains a living `.planning/` directory containing `INTENT.md`, `PROJECT.md`, `ROADMAP.md`, `STATE.md`, and `codebase/`. Agents must ingest this context to assimilate repository state in under 30 seconds before beginning work.

## 4. Multi-Tier Verification & Cross-Checking
Agent work is subject to rigorous, multi-layered verification:
1. **Self-Checking:** The executor agent validates its own work against requirements.
2. **Peer Review:** Independent subagent peer reviews are conducted to cross-check logic.
3. **Cross-AI Validation:** Secondary AI systems validate the output.
4. **Human Review:** Required at merge and release unless the domain has been promoted (Tenet 50). Where promoted, humans review escalations and a sampled holistic audit each round. Human decisions always take precedence (Tenet 18).

## 5. Evidence Before Assertions
All claims of status, readiness, or task completion made by agents **must** be accompanied by verifiable terminal execution logs. No blind assertions are permitted.

## 6. Spec-First, Code-Second
Agents must ensure formal implementation plans and threat models (Standard 01) precede any multi-file code changes. All work must be bounded by confirmed intent (`INTENT.md`) and quantitative constraints.

## 7. Dual-Gate Introspection
Agents must evaluate complexity budgets, cognitive debt, and architectural invariants at two mandatory gates:
- **Pre-Planning Introspection:** Analyzing existing structure and forecasting impact before finalizing plans.
- **Pre-Action Introspection:** Re-verifying complexity budgets and blast radius immediately before executing code mutations or tool invocations.

## 8. Continuous Observability & Controllability
While operating in lights-out mode, the factory must remain completely observable and controllable by human operators through real-time cockpits (`darkos status`) and instant emergency stops. Human judgment always takes precedence.

## 9. Sovereign Node Independence & Lateral Write Restrictions
Repositories operate as sovereign boundaries. Agents are strictly prohibited from making lateral writes to other standard application repositories without explicit human approval. Fleet operations rely on stratified layers like `feed-brain-gh` and `seed-brain-gh` for cross-repo synchronization.

## 10. Evidence-Based Claims & Toulmin Validation
Never overstate claims with speculative or hyperbolic assertions. Be factual, concise, and direct. Validate all assertions regarding system state, progress, performance, or architecture against empirical evidence and formal Toulmin argumentation analysis.

## 11. Pre-Commit Changelog & Documentation Synchronization (Standard 44)
Prior to staging or committing ANY code delta:
1. Inspect living documentation (`README.md`, `docs/HOW_TO_USE.md`, `docs/ARCHITECTURE.md`, `docs/PRODUCT_BROCHURE.md`) for drift against code mutations.
2. Maintain and append a structured, reverse-chronological entry to `docs/CHANGELOG.md` detailing added capabilities, changed behavior, and verification test logs.
3. Verify pre-commit readiness with `./scripts/local_ci.sh` (it runs the changelog, capabilities, docs-truth and structure checks with the tests).

## 12. Continuous Capability Manifest Synchronization (Standard 45)
Whenever adding, altering, or verifying functionality:
1. Synchronize `docs/capabilities.json` (machine-readable) and `docs/CAPABILITIES.md` (human-readable catalog).
2. Explicitly verify manifest schema and integrity with `darkos capabilities --verify`.
3. Provide line-level entrypoints, CLI commands, and test verification commands for any new capability.

## 13. Recursive Subordinate Capability Propagation (Standard 48)
Capability inquiries across fleet hierarchies must actively reconcile and self-improve subordinate repositories. When inspecting subordinate or assimilated repositories, agents must ensure their `docs/capabilities.json` and `docs/CAPABILITIES.md` are up to date and conform to the standardized v2 schema.

## 14. Topology-Adaptive Inter-Agent Communication (Standard 47)
Swarm agents operating across processes, containers, virtual machines, and network boundaries must dynamically negotiate transports optimizing for spatial locality (lockless shared memory for intra-process, UDS for intra-host containers, vsock/gRPC for hypervisor VMs, and QUIC/NATS for distributed nodes).

## 15. Universal Fast Python Toolchain & 'uv' Primacy (Standard 49 / Tenet 48)
Infrastructure, scaffolding engines, and agents MUST prioritize and use Astral `uv` (`uv venv`, `uv pip`, `uv run`) wherever possible for fast, hermetic virtual environment creation and package resolution. If `uv` is unavailable in legacy, constrained, or offline environments, gracefully fall back to standard `virtualenv` or `python3 -m venv` without blocking execution.

## 16. Strict GitHub Actions CI Conservation & Local-First Execution (Tenet 9 / Standard 03)
Agents MUST rigorously conserve GitHub Actions CI minutes (free tier quota exhaustion avoidance):
1. **Local-First Execution:** Execute all builds, linters, formatters, type checks, and test suites (`uv run pytest`, `cargo test`, `./scripts/verify_factory_compliance.sh .`) thoroughly in the local environment and verify 100% green status before pushing branches or creating PRs.
2. **Zero Remote Redundancy:** Avoid pushing intermediate commits, WIP worktrees, or speculative spikes that trigger redundant remote CI runs. Batch all changes into verified atomic commits locally.
3. **Green Bar Prerequisite:** Pushing broken code or relying on remote CI runners to discover build or test failures is strictly prohibited. Terminal verification logs must confirm a local green bar prior to any remote push.

## 17. Ontological Role Indirection & Pluggable Substrates (Standard 17 / Inv-Onto-Bind-01)
Control-plane bridges (`src/darkos/control/`) and CLI commands (`src/darkos/commands/`) must bind to `dsfo:SubstrateRole` constructs via `SubstrateRegistry` rather than hardcoding repository names or paths. Substrate providers are pluggable, removable, and replaceable without altering control-plane consumers.


## 18. Bounded Self-Correction (Tenet 1 / Tenet 18 / Tenet 7)
Agents and tooling that find a defect or a missing capability **inside the scope of authorised work** fix it without waiting for approval: failing test first, local branch, recorded in the run ledger, and reported afterwards. Self-correction is bounded (repairs per run, repairs per distinct failure, spend drawn from the replan reserve) and never reaches the human-governance surface: merges, pushes beyond what was authorised, gate-set and receipt-signing changes, credentials, deleting anything the run did not create, and raising its own budget always need the owner. See `docs/SELF_CORRECTION.md`.
