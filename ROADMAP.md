# Roadmap

This is the public roadmap for DarkOS. It states what has shipped, what comes next, and what DarkOS deliberately does not try to do. It is a plan, not a promise of dates. Claims about capability status live in [`docs/capabilities.json`](docs/capabilities.json) ([`docs/CAPABILITIES.md`](docs/CAPABILITIES.md)); a capability counts as operational only with evidence grade E2 (exercised on real work, with a record). Release history is in the [changelog](docs/CHANGELOG.md).

## Shipped

| Area | What landed | Where to read more |
| :--- | :--- | :--- |
| Spec-to-ship factory | `darkos boot` repair loop, `--spec-to-ship` pipeline (spec gate, planner DAG, SHA-256 test lock, worktree swarm and merger, release packager) and the human `darkos approve` gate | `docs/plans/SPEC_TO_SHIP_IMPLEMENTATION_PLAN.md` |
| Red-thread alignment (M69) | Sealed intent anchor, hash-chained provenance ledger, trajectory drift sentinel, bounded reconciler, `darkos align` | `docs/plans/RED_THREAD_ALIGNMENT_PLAN.md` |
| Self-evolution and assimilation (M68) | Telemetry-driven policy adaptation, immutable gate lock, Borg repository assimilation | `docs/plans/BORG_ASSIMILATION_PLAN.md` |
| Quality program (A+ M70-M74) | Generated doc counts and `darkos docs verify`, real local CI with a ruff/mypy ratchet, import contracts and an 86% coverage floor | [`docs/CHANGELOG.md`](docs/CHANGELOG.md) |
| Uplift Phase 0 | Constitution reconciled, hermetic test tiers, honest capability grades (evidence E0-E3), gate-defeating paths closed, signed CI receipts for `approve` | [`docs/CI_RECEIPTS.md`](docs/CI_RECEIPTS.md) |
| Make engine (Plan B) | `darkos make`, `build`, `bootstrap`; cvm-hosted agents on subscription login; run-wide budgets (B1); `LanguageProfile` seam with Python and Rust (B2); steering (`steer`, `watch`, `runs`) | [`docs/MAKE.md`](docs/MAKE.md), [`docs/LANGUAGES.md`](docs/LANGUAGES.md), [`docs/STEERING.md`](docs/STEERING.md) |
| Dependency-aware plans (B3.0-B3.4) | Multi-task DAG runs with per-task REQ test slices, plan amendment from dependency discoveries, ADaPT splitting with feasibility checks, REQ-traced steering constraints | [`docs/CHANGELOG.md`](docs/CHANGELOG.md) |

## Next

In priority order.

1. **Plan B exit: real-client multi-module dogfood.** Run `darkos make` with a real agent client on a spec that needs several modules and dependent tasks, so that B3 plan amendment, splitting and steering are exercised outside mocks and single-file projects. Exit requires a recorded run (report, event log, shipped branch with passing tests). Until then the B3 features stay at evidence grade E1.
2. **Self-correction machinery (B0).** The bounded self-correction principle is ratified ([`docs/SELF_CORRECTION.md`](docs/SELF_CORRECTION.md)); the failure classifier, repair policy table and ledger event are not implemented.
3. **More language profiles.** TypeScript and Go are registered placeholders ([`docs/LANGUAGES.md`](docs/LANGUAGES.md)). A profile counts as done when it has a sandbox image, deterministic test synthesis, red-baseline parsing and a recorded dogfood run, as Rust did.
4. **Evidence for more capabilities.** Promote `MECHANISM_VERIFIED` capabilities to `OPERATIONAL` only by exercising them on real work. Resolve the `PROTOTYPE` and `SIMULATION` entries (mesh, fleet convergence, Raft consensus, cognitive engine) by finishing or withdrawing them.
5. **Autonomy promotion (Standard 51).** The promotion protocol is written; its machinery is planned. No domain is promoted to lights-out today.
6. **Production readiness.** Open items from `docs/PRODUCTION_READINESS_PLAN.md`: the verification checklists A-E are not yet signed off, and Milestones 49-51 (zero-trust mesh, production daemon and observability, soak verification and SLSA attestation) remain planned. Work from other plans in [`docs/plans/`](docs/plans/) is scheduled only as it supports these.
7. **Deprecation clean-up.** Remove the legacy provider status keys and the `control/` module-alias shims announced as deprecated in the changelog, in the next release (the changelog marks them for removal in release N+1).
8. **Hosted CI.** Hosted CI is off by design today; the gate is `./scripts/local_ci.sh` plus signed receipts. Whether to mirror it in hosted CI is open.

## Non-goals

- Replacing human governance. Humans keep the charter, thresholds, halt right and, by default, merge authority; autonomy is earned per domain on evidence.
- A general-purpose agent framework or workflow engine such as Kubernetes, Temporal or Argo (see the [comparison](docs/COMPARISON_AND_ORCHESTRATION_ANALYSIS.md)).
- Being an LLM or an LLM gateway. DarkOS drives coding agents and clients you already use.
- Silent host execution. Isolation fails closed; running on the host is an explicit opt-in.
- Network access for generated code by default. Sandboxes are offline unless you opt in.
- Claiming capabilities beyond their evidence grade.
