# Project Purpose & Core Invariants: Software Engineering Factory Instructions

## 1. Executive Mission & Problem Statement
This repository serves as the universal operating system, standard library, and constitutional blueprint for high-integrity, deterministic Dark Software Factories. It codifies foundational engineering tenets, architectural standards, multi-agent verification protocols, and persistent context schemas used by autonomous AI agents and human engineers.

---

## 2. Target User Personas & Use Cases
- **Autonomous AI Coding Agents (Antigravity, Claude Code, Cursor, Copilot, Codex, Aider):** Consumes standards, executes TDD loops, assimilates repository state via `.planning/` in $< 30$ seconds, and self-heals defects.
- **Systems & Compiler Engineers:** Adopts architectural standards (AST $\to$ ModelIR $\to$ Emitters) and testing pyramids.
- **Enterprise Engineering Leadership:** Establishes rigorous engineering baselines, CI quota conservation, and measured security controls.

---

## 3. Scope Boundaries

### In Scope
- **Master Factory Operating Instructions ([`FACTORY_INSTRUCTIONS.md`](../FACTORY_INSTRUCTIONS.md)):** Codifying all 50 foundational tenets and constitutional invariants (count checked by `darkos docs verify`).
- **Codified Standards Library ([`standards/`](../standards/)):** 51 formal engineering standards, Standards 01–51, numbered without collisions (count checked by `darkos docs verify`):
  - *Core Disciplines:* Spec-Driven Development (01), Repository Structure (02), Git Hygiene (03), Testing & Verification Bar (04), Security Scanning & Hardening (05), Living Documentation (06), Releases & Packaging (07).
  - *Ecosystem Foundations:* Dark Factory OS (08), Persistent Context & State Memory (09), Central Skills & Poset Lattice (10), Knowledge Graph Ingestion (11), Incidental Tooling (12), Universal Process Journaling (13), Collective Intelligence Seeding (14), Skill Harvesting (15), Multi-Resolution Indexing (16), Domain Ontologies (17).
  - *Orchestration & Governance:* Dynamic Principle Ingestion (18), Workspace Topology & Routing (19), Triadic Symbiosis (20), DarkOS Orchestration (21), Strict Relative Pathing (22), Ontological Monotonicity (23), Swarm Federation (24), Pre-Flight Cognitive Harmony (25), Closed-Loop Hookback (26), Universal Resource Naming (27), Sovereign Node Independence (28), Human Primacy (29), Variable-Gear Autonomy (30), CRMA Boundary Isolation (31), DarkLang & DarkIR (32), Modularity & Composability (33), Polyglot Substrates (34), Adversarial Justification (35), Discovery & Assimilation (36), Proactive Creativity & ADRs (37), Continuous Introspection (38), Determinism & Dual-Gate Introspection (39), Omnipresent Principle Alignment (40), Humility & Toulmin Validation (41).
  - *Appliance & Advanced Mesh:* Prototypical Template Isolation PTIA (42), Hermetic CVM Container & Live ISO Appliance (43), Pre-Commit Changelog Synchronization (44), Continuous Capability Manifests (45), KVM Virtual Machine Disk Appliances (46), DarkAgent Inter-Agent Communication DSL (47), Recursive Capability Propagation (48), uv Primacy (49), Quarantined Ingestion (50).
  - *Autonomy Governance:* Autonomy Promotion Protocol (51).
- **DarkOS Control Kernel (`src/darkos/`):**
  - LangGraph execution state machine and multi-role swarms (LineLead, SafetyOfficer, FloorLead).
  - Multi-tier LLM provider cascade (Cloud $\to$ Local Ollama/vLLM $\to$ Offline heuristic) with 3-state circuit breaker.
  - Active LLM code patch synthesizer (`CodeSynthesizer`) with in-memory pre-mutation snapshotting and automatic rollback on non-convergence.
  - Ephemeral Copy-on-Write (COW) container sandboxing (`CVMExecutor`) and cross-platform user mapping (`--userns=keep-id`).
  - Poset stratum fleet synchronization (`FleetSynchronizer`) with pre-sync git cleanliness gates, advisory file locking (`FleetLock`), and transactional rollback (`FleetTransaction`).
  - 4-Tier Realist Ontologies (BFO/CCO/DSF) and semantic graph spidering (`darkos.ontology`).
  - 9-domain workspace routing and drift reconciliation (`darkos.workspace`).
  - AST complexity and behemoth inspection (`darkos.introspect`).
  - Subcommand registry and live telemetry cockpit (`darkos status`, `darkos logo`, `darkos capabilities`).
- **Packaging & Appliance Tooling:** Hermetic Docker CVM image (`darkos/cvm`), bootable live ISO (`darkos-cvm.iso`), KVM virtual machine disk appliances (`qcow2`, `raw`), and first-boot autonomous birth lifecycle.
- **Templates & Archetypes:** Canonical planning templates and 32 standalone archetype `.template` files (`templates/archetypes/`).
- **Autonomous Skills & Compliance Scripts:** 6 core skills and POSIX compliance verification suites (`scripts/verify_factory_compliance.sh`, `scripts/hookback.sh`).

### Out of Scope
- Implementation of domain-specific business logic (e.g. specialized medical, gaming, or financial algorithms).
- Proprietary or closed binary state formats.

---

## 4. Non-Negotiable Architectural Invariants

1. **Lights-Out Operation, Earned per Domain (Tenets 01, 18, 50):** Repositories are engineered so that autonomous multi-agent execution is possible; it is permitted per domain only on evidence. Human governance is permanent; in-the-loop review is removed per domain and stage only after promotion.
2. **Persistent Context & Rapid Assimilation (Tenet 02 & Standard 09):** Every repository maintains a living `.planning/` directory for $< 30$s onboarding.
3. **Deterministic Quality & Warnings Ratchet (Tenet 03):** Strictly typed and reproducible; lint and type-check violations never increase (ratchet in `ci/ratchet-baseline.json`), target zero with `mypy --strict` (FACTORY_INSTRUCTIONS §3.2).
4. **Comprehensive Test Coverage & Routine Multi-Tier Gates (Tenets 04 & 05, Standard 04):** Coverage at or above the enforced floor (`fail_under` in `pyproject.toml`, currently 86%; target 90% statement and 85% branch); all 4 testing tiers (Unit, Integration, Functional, Security) executed routinely and passing 100% prior to commits.
5. **Security (Tenet 07 & Standard 05):** No shell-string execution on any factory path (enforced by `command_policy` and tests), offline-by-default sandbox, non-root execution; security score computed by `darkos audit` with real probes, not asserted.
6. **Strict Relative Pathing & Ecosystem Portability (Standard 22):** Zero committed absolute filesystem paths; strict relative links across all documentation.
7. **Poset Lattice Stratification & CRMA Isolation (Tenets 13 & 22, Standards 10 & 31):** Monotonic DAG flow across 7 strata (Tiers 10..70); application nodes are strictly prohibited from lateral writes into external repositories.
8. **Operational Idempotency (Tenets 14 & 16, Standards 14 & 26):** All mutative operations ($f(f(x)) = f(x)$) must produce zero diffs when repeated against unchanged state.
9. **Synchronous Pre-Commit Changelog & Documentation Maintenance (Tenet 44 & Standard 44):** Every commit touching code synchronously updates living documentation and `docs/CHANGELOG.md`.
10. **Continuous Capability Manifest Synchronization (Tenet 45 & Standard 45):** Synchronous line-level registration of capabilities in `docs/capabilities.json` and `docs/CAPABILITIES.md`.
