# DarkOS architecture

This directory is the system and architecture documentation for DarkOS. It consolidates the older `docs/ARCHITECTURE.md`, `docs/CONTROL_MACHINERY.md` and `docs/COGNITIVE_ARCHITECTURE.md`, and checks every claim against the code. For how to *use* DarkOS, read the [user manual](../manual/README.md); this section explains how it is built and why.

DarkOS turns a prose spec into a reviewed `factory/*` git branch. A human merges it with `darkos approve`. Nothing else may reach `main`.

## Reading order

| # | Page | Answers |
|---|---|---|
| 1 | [Context and containers](01-context-and-containers.md) | C4 levels 1 to 3: what DarkOS talks to, what it is made of, how the package is layered |
| 2 | [The five-phase pipeline](02-pipeline.md) | SpecGate, PlannerNode, SpecTestSynthesizer, WorktreeSwarm, ReleasePackager, step by step |
| 3 | [Control layer](03-control-layer.md) | Plan amendment, plan steering, slices, budgets, red thread, alignment |
| 4 | [Language profiles](04-language-profiles.md) | How Python and Rust (and placeholders) plug in |
| 5 | [Isolation and executors](05-isolation.md) | `subprocess`, `docker`, `cvm`; the command policy |
| 6 | [Steering and run directories](06-steering-and-runs.md) | `.darkos/runs/<id>/`, `events.jsonl`, `steer.jsonl` |
| 7 | [Evolve, gate lock, CI receipts](07-evolve-and-integrity.md) | The self-modification guard and the approve gate |
| 8 | [Daemon and deployment](08-daemon-and-deployment.md) | `darkosd`, the Kubernetes operator, images |
| 9 | [Data model and file formats](09-data-formats.md) | TaskDAG, ledgers, anchors, locks |
| 10 | [Security and trust boundaries](10-security.md) | What is enforced, what is a tripwire, known limits |
| 11 | [Quality gates](11-quality-gates.md) | `local_ci.sh`, ratchet, import-linter, coverage |
| 12 | [Rationale (decision records)](12-rationale.md) | Why it is this way, and the alternatives rejected |
| 13 | [Reconciliation with older docs](13-reconciliation.md) | Stale or contradictory claims found elsewhere |

Machine-readable model: [`model.json`](model.json) lists the C4 elements and relationships with a `status` of `running` or `specified`; [`model.schema.json`](model.schema.json) is its schema and `python3 check_model.py` verifies that every element path exists and every relationship endpoint is defined. The diagrams mirror this model; they are drawn by hand in code, so `check_model.py` does not compare them. The diagrams in [`../diagrams/architecture/`](../diagrams/architecture/) are Python scripts rendered to SVG by [`../diagrams/render.sh`](../diagrams/README.md); never edit an SVG by hand.

## Diagrams

| Diagram | Page |
|---|---|
| [System context](../diagrams/architecture/01_context.svg) | 1 |
| [Containers](../diagrams/architecture/02_containers.svg) | 1 |
| [Five-phase pipeline](../diagrams/architecture/03_pipeline_phases.svg) | 2 |
| [Control-layer components](../diagrams/architecture/04_control_layer.svg) | 3 |
| [Plan revision state machine](../diagrams/architecture/05_plan_revision_states.svg) | 3 |
| [Trust boundaries](../diagrams/architecture/06_trust_boundaries.svg) | 10 |
| [Deployment](../diagrams/architecture/07_deployment.svg) | 8 |

## Which document wins

When two documents disagree, trust them in this order:

1. The code under `src/darkos/` and the scripts under `scripts/`.
2. This directory.
3. `docs/adr/` (decisions), `docs/TENETS.md` and `docs/STANDARDS.md` (rules the factory must obey).
4. Everything else in `docs/`, which may predate the current design. Known stale items are listed in [reconciliation](13-reconciliation.md).

## Maturity, stated honestly

`docs/capabilities.json` grades each capability by evidence. Of 70, six are `OPERATIONAL` (for example the boot repair loop, the cockpit and the quarantine scoring gate), 59 are `MECHANISM_VERIFIED`, two are `PROTOTYPE`, two are `SIMULATION` (including Raft consensus) and one is `WITHDRAWN`. The spec-to-ship factory (`CAP-SPEC-TO-SHIP-FACTORY`) is `MECHANISM_VERIFIED`: the mechanism is implemented and tested, and has been exercised on small projects, but it has not been proven on large real-world codebases. Pages in this section say `running` for code that exists and is exercised by tests, and `specified` for design that is documented but not implemented.

## Conventions

- Paths are relative to the repository root. `DARKOS_HOME` defaults to `~/.darkos`.
- A "REQ" is a requirement id (`REQ-001`) from `INTENT.md`; an "NG" is a non-goal (`NG-001`).
- Statements of the form "(code: `path`)" point at the file that implements the claim.
