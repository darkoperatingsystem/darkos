# 13. Reconciliation with older documents

[← Architecture index](README.md)

This section replaces three earlier documents as the architecture description: `docs/ARCHITECTURE.md`, `docs/CONTROL_MACHINERY.md` and `docs/COGNITIVE_ARCHITECTURE.md`. While writing it, every claim was checked against the code. This page lists what was found stale or contradictory so that the owners of those documents can fix or archive them. Nothing here changes a decision: it records where documents disagree with the code or with each other.

Method: read the document, find the code that would implement each claim, run or read it. "Verified" means the claim matches code on this branch.

## `docs/ARCHITECTURE.md`

| # | Claim | Finding | Action |
|---|---|---|---|
| 1 | Title "Architecture Blueprint: Software Engineering Factory Instructions" | Describes the earlier `factory_instructions` repository and its sibling-repo ecosystem; the product is now `darkos`, and most of the diagrams are about the sibling fleet, not the package | Archive, or replace its first section with a pointer here |
| 2 | Control box labelled "LangGraph / Temporal" (first mermaid diagram) | `docs/CONTROL_MACHINERY.md` and the code agree that neither is a dependency: the engine is `control/graph.py` with an optional LangGraph import. Temporal is not adopted | Fix the label to "control/machinery.py (built-in StateGraph)" |
| 3 | Banner: spec to plan decomposition and the worktree worker swarm "describe the design target" | The five-phase `ShipPipeline` (spec gate, planner, test synthesizer, worktree swarm and merger, release packager) is implemented and tested, and `CAP-SPEC-TO-SHIP-FACTORY` is `MECHANISM_VERIFIED`. Real-provider, large-project evidence is what is missing, not the mechanism | Reword the banner: implemented and mechanism-verified; not yet proven at scale |
| 4 | Banner describes `darkos boot` as the repair-loop MVP | True for plain `darkos boot` (now the "legacy" loop). `boot --spec-to-ship`, `make` and `build` are the spec-to-ship entry points | Add them |
| 5 | Section 9: Prometheus `/metrics` is listed under OpenTelemetry (not the daemon); the daemon bullet describes systemd, the UDS socket and the CRDs | Verified. `/metrics` is served by `telemetry/otel_prometheus.py` via `darkos telemetry metrics --serve`; the daemon's health server has only `/healthz`, `/readyz`, `/statusz`. Section 9 calls the daemon socket a "streaming" socket; the implemented IPC is request and reply frames (`ping`, `status`, `shutdown`, `reload`) | Reword "streaming" |
| 6 | Gate 11 says "50 standards"; failure text "Count != 50" | `standards/` has 51 numbered files. The script (correctly) checks that the count equals the highest number and that there are no duplicates | Update the prose to "monotonic numbering, no collisions" |
| 7 | Gate 06 needs 48 tenets | Consistent: the script threshold is 48, and `FACTORY_INSTRUCTIONS.md` and `TENETS.md` list 50 | None. Say "at least 48 (50 today)" |
| 8 | "6 / 70 OPERATIONAL" | Matches `docs/capabilities.json` | None |
| 9 | 7-tier poset, tiers 10 to 70 | Matches `PosetStratum` in `control/fleet.py`, which also has an eighth value `UNCLASSIFIED = 80` for assets that fit no tier. The enum docstring says "Tiers 10 to 80" | Mention the eighth value |
| 10 | Many sections describe sibling repositories (`central_skills`, `feed-brain-gh`, `reading-list`, ...) | Not part of this repository; they are inputs to fleet commands (`darkos fleet`, `inventory`, `refresh`) | Say so, link to `REPOSITORY_TOPOLOGY.md` |

## `docs/COGNITIVE_ARCHITECTURE.md`

Marked `v1.0.0-PROPOSAL`, "proposed for human review". It describes a seven-layer cognitive stack that is a design proposal rather than the implemented structure. The implemented parts correspond to: the CLI and registry (page 1), the control layer (page 3), ontology and DarkLang libraries, the mesh and consensus libraries. `CAP-RAFT-CONSENSUS` is graded `SIMULATION`. **Action:** archive with its status line intact, and link from here if the proposal is still of interest.

## `docs/CONTROL_MACHINERY.md`

Accurate on the points checked: hand-rolled `StateGraph`, LangGraph optional and not a dependency, Temporal not adopted, optional checkpointer. It covers only the repair loop; it says nothing about plan amendment, steering, budgets as a tree, the red thread or the gate lock, which are on page 3 here. **Action:** keep as a short reference, add a pointer to page 3.

## Other documents

| Document | Finding |
|---|---|
| `docs/LANGUAGES.md` | Accurate: placeholders raise `NotImplementedError`; `rust` is std-only and offline |
| `docs/CI_RECEIPTS.md` | Accurate; and page 7 adds the point that receipts are mandatory only for DarkOS itself unless `DARKOS_REQUIRE_RECEIPT=1` |
| `docs/STEERING.md` | Matches `steer/` and `control/plan_steer.py` |
| `docs/AGENTS_IN_CVM.md` | Matches `agents/cvm_client.py` and the default network policy `allow-agent-only` |
| ADR-0002 | Consistent with the code for the approve gate and the coverage floor. It names `darkos merge --policy` (Level 4), a run ledger, an assurance case and an escalation queue as not yet existing; that is correct, and this section does not treat them as implemented |
| `docs/capabilities.json` | `CAP-SPEC-TO-SHIP-FACTORY` is `MECHANISM_VERIFIED`; the evidence grade matches what page 2 describes |

## Code-versus-docs findings worth fixing in the code or its comments

| Finding | Where | Why it matters |
|---|---|---|
| `release.sig` embeds a fresh per-run public key | `control/release_packager.py` | Integrity, not authenticity. Any doc that calls it a "signature of the release" should say so |
| `TestLockManifest` is in memory; the gate-lock HMAC key is per run | `control/test_synth.py`, `control/ship_pipeline.py` | Locks protect a run; they are not durable audit artifacts unless exported |
| `ShipPipeline` defaults to the `subprocess` executor; `darkos make` defaults to `auto` | `control/ship_pipeline.py`, `make/` | Library callers get no isolation unless they ask for it |
| 44 four-line shims in `control/` | `control/executor.py` and others | Imports should target the real package; shims could be deprecated |
| `local_ci.sh` and `verify_factory_compliance.sh` read `planning/` and `FACTORY_INSTRUCTIONS.md` | `scripts/` | If the release tidies those working files, the gates must change in the same commit |
| No hosted CI workflow exists in the repository history at the time of writing (`.github/workflows/` was empty) | `.github/` | Docs that say "CI" mean `scripts/local_ci.sh` unless a workflow has since been added |

## Terminology to keep consistent

| Use | Not |
|---|---|
| `ShipPipeline` / "spec-to-ship pipeline" | "the swarm" for the whole pipeline (the swarm is phase 4) |
| "repair loop" / "legacy boot loop" | "the factory" for `darkos boot` |
| "red thread" for the anchor and ledger together | "provenance" (reserved for SLSA attestations) |
| "gate lock" for `ImmutableGateLock`; "test lock" for `TestLockManifest` | "the lock" |
| `running` / `specified` in `model.json` | "done" / "planned" |
