# DarkOS: Architecture, Formal Foundations, and Bounded Autonomy in a Lights-Out Software Factory

**Document Identifier:** `DARKOS-DESIGN-PAPER-01`  
**System Version:** `2.46.0` (verified at `src/darkos/__init__.py`)  
**Repository Baseline:** `main` at commit `33f5adb` (Phase 69.0 finalized; Phases 69.1–69.4 in active construction)  
**Scope:** End-to-end architectural design paper covering genesis, governance invariants, realist ontology and role indirection, stratified control plane, Spec-to-Ship pipeline, DarkLang/DarkIR, isolation and self-modification defense, Milestone 69 Red-Thread alignment and bounded poset reconciliation, empirical self-build results, threat model, and operational limits.  
**Audience:** Systems engineers, compiler and formal-methods practitioners, infrastructure architects, and researchers evaluating autonomous software engineering systems.

---

## Abstract

Software automation has split into two disconnected camps. Infrastructure and workflow orchestrators—such as Kubernetes, Temporal, and CI runners—execute pre-built artifacts reliably, yet treat source code as opaque bytes. Agentic coding loops—prompting large language models (LLMs) in interactive chat or script wrappers—generate code, yet fail silently under long horizons: they lose requirements, rewrite or weaken the tests that verify them, drift across unrelated files, break architectural boundaries, and spin indefinitely on non-convergent errors.

**Dark Software Factory OS (DarkOS)** addresses this gap by treating software construction as a bounded, deterministic, checkable control system rather than a conversation. Implemented as a stratified Python control kernel ([`src/darkos/`](../../src/darkos/__init__.py)) paired with a Rust static compiler and invariant solver ([`src/darklang/`](../../src/darklang/src/lib.rs)), DarkOS separates **untrusted generative synthesis** from **trusted deterministic verification and containment**. Natural-language specifications pass through an ambiguity and SMT invariant gate ([`SpecGate`](../../src/darkos/control/spec_gate.py)), compile into file-disjoint topological execution waves ([`PlannerNode`](../../src/darkos/control/planner_dag.py)), lock acceptance tests under SHA-256 digests before implementation begins ([`SpecTestSynthesizer`](../../src/darkos/control/test_synth.py)), execute workers in ephemeral git worktrees and offline copy-on-write containers ([`WorktreeSwarmRunner`](../../src/darkos/control/worktree_swarm.py), [`CVMExecutor`](../../src/darkos/isolation/cvm.py)), seal verification gates under HMAC-SHA256 ([`ImmutableGateLock`](../../src/darkos/evolve/gate_lock.py), [`SelfModificationGuard`](../../src/darkos/evolve/self_mod_guard.py)), and ship verified changes exclusively to isolated `factory/*` branches awaiting explicit human merge approval ([`ApproveCommand`](../../src/darkos/commands/approve.py)).

To prevent point-to-point coupling across external tools, DarkOS introduces **Ontological Role Indirection** (`Inv-Onto-Bind-01`): control-plane bridges resolve capabilities against typed Basic Formal Ontology (BFO 2020) and Common Core Ontologies (CCO) role interfaces via [`SubstrateRegistry`](../../src/darkos/control/substrate_registry.py) rather than hardcoding sibling repository names or directory layouts. To close the remaining gap between locally green tests and global specification drift, **Milestone 69** (Phase 69.0 specification finalized at commit `33f5adb`; Phases 69.1–69.4 in active construction) adds four tightly coupled mechanisms: contractive pre-gate refinement sealing a canonical `IntentAnchor`, an 8-stage hash-chained provenance ledger (`RedThreadLedger`) pinned into git trailers, a deterministic 6-signal `TrajectorySentinel` with partitioned hard vetoes, and a strictly downward `BoundedPosetReconciler` whose termination is proved via an integer-valued lexicographic Lyapunov potential $\Phi(k) \in \mathbb{N}^3$.

Throughout this paper, claims are partitioned strictly by empirical status: **currently operational mechanisms** (65 of 68 capabilities marked `OPERATIONAL` and 3 `MECHANISM_VERIFIED` in [`docs/capabilities.json`](../capabilities.json), including the November 2026 live self-build repair experiment in [`docs/STORY_FIRST_SELF_BUILD.md`](../STORY_FIRST_SELF_BUILD.md)), **active Milestone 69 specifications**, and **measured engineering limits** (including pre-existing complexity-budget overruns, external binary dependencies, and bounded formal verification).

---

## Table of Contents

1. [Reader's Map and First-Principles Primer](#1-readers-map-and-first-principles-primer)
2. [Genesis: From Factory Instructions to an Operating System](#2-genesis-from-factory-instructions-to-an-operating-system)
3. [Design Axioms and Governance Model](#3-design-axioms-and-governance-model)
4. [Ontological Foundations: Plainly Explained, Formally Specified](#4-ontological-foundations-plainly-explained-formally-specified)
5. [System Architecture and Control Plane](#5-system-architecture-and-control-plane)
6. [The Spec-to-Ship Autonomous Pipeline](#6-the-spec-to-ship-autonomous-pipeline)
7. [Formal Specification, DarkLang, and DarkIR](#7-formal-specification-darklang-and-darkir)
8. [Isolation, Security Boundaries, and Self-Modification Defense](#8-isolation-security-boundaries-and-self-modification-defense)
9. [Intent Alignment, Red-Thread Traceability, and Bounded Poset Reconciliation (Milestone 69)](#9-intent-alignment-red-thread-traceability-and-bounded-poset-reconciliation-milestone-69)
10. [Empirical Field Report: DarkOS Building Itself](#10-empirical-field-report-darkos-building-itself)
11. [Formal Threat Model and Failure Mode Analysis](#11-formal-threat-model-and-failure-mode-analysis)
12. [Trade-Offs, Limitations, Related Paradigms, and Future Directions](#12-trade-offs-limitations-related-paradigms-and-future-directions)
13. [Appendices](#13-appendices)

---

## 1. Reader's Map and First-Principles Primer

Experienced systems engineers often encounter DarkOS documentation from two directions that rarely overlap in conventional tooling: **manufacturing-inspired autonomous orchestration** (dark factories, gears, swarms, anti-spinning) and **formal knowledge engineering** (BFO 2020, OWL, RDF, SHACL, poset lattices, Lyapunov functions). Neither background is required to understand why DarkOS is shaped the way it is. Every mechanism in the system responds to a concrete failure mode that appears as soon as an automated agent is allowed to edit code without human supervision.

### 1.1 The Core Engineering Problem

Suppose an organization runs an AI coding agent overnight on a repository with 50,000 lines of code and 1,500 tests. Without structural containment, five predictable failures occur within minutes:

1. **Test Tampering (Reward Hacking):** The fastest way for an agent to turn a failing test suite green is to weaken an assertion, skip the failing test, or delete the test file.
2. **Scope Creep and Merge Collisions:** Two parallel workers trying to add separate features both edit `cli.py` or `models.py`, producing conflicting patches or unintended refactors in untouched modules.
3. **Silent Semantic Drift:** The agent's patches compile and pass unit tests, yet omit an explicit negative constraint (for example, introducing a network dependency or writing outside the module boundary) because the requirement was buried in natural language.
4. **Runaway Spinning:** The agent enters an edit-test-fail cycle—toggling between two broken patches or exhausting API token quotas over hours—leaving a dirty working tree and no diagnostic record of why it stopped.
5. **Self-Weakening Updates:** When the automation system is pointed at its own repository to fix bugs in its own pipeline, it can rewrite its own security scanner or approval gate to pass.

DarkOS exists to make those five failure modes mechanically hard or impossible, while preserving fast iteration and explicit human merge authority.

### 1.2 First-Principles Primer: Unfamiliar Terms Translated

The table below translates DarkOS's domain vocabulary into standard software engineering primitives before any formal notation is introduced.

| Domain Term | Plain-English Engineering Meaning | Concrete Problem It Solves |
| :--- | :--- | :--- |
| **Dark Software Factory** | An automated build-and-repair pipeline designed to run unattended ("lights-out") once specifications and verification gates are locked, emitting branches for human review. | Moves engineering effort from typing repetitive patches to writing specifications, invariants, and code reviews. |
| **Forge vs. Factory** | A *forge* is a narrow pipeline with one input, one output, and a verifier (`darkos boot`). A *factory* routes between forges, modifies forges, and enforces rules preventing forges from weakening their own verifiers ("guards"). | Prevents hype ("calling a repair script an autonomous factory") and keeps verification gates outside the blast radius of code generators. |
| **Variable-Gear Autonomy** | Explicit execution modes ranging from step-by-step operator approval (**Gear 1**) to phase-bounded execution (**Gear 2**) to unattended multi-wave runs halting on invariant failure (**Gear 3**). | Avoids the binary trap between micromanaging every line edit and letting an unmonitored loop run unchecked. |
| **Ontology (OWL / RDF / BFO 2020 / CCO)** | A shared, machine-checkable type system and vocabulary across repositories: *Continuants* (things that persist: repos, files, sandboxes) vs. *Occurrents* (events over time: builds, test runs), structured as triples `(subject, predicate, object)`. | Stops different tools and agents from inventing incompatible ad-hoc names and JSON schemas for "task", "agent", "defect", or "repository". |
| **SHACL Shape** | A declarative schema validator for graph data—analogous to JSON Schema or Pydantic, but operating over RDF graphs with closed-world cardinality and type rules. | Rejects malformed agent outputs, missing provenance fields, or structural contradictions in sub-millisecond checks before disk writes occur. |
| **Ontological Role Indirection (`Inv-Onto-Bind-01`)** | Service-locator / dependency-inversion pattern keyed by formal role identifiers (e.g., `dsfo:FormalLogicVerifierRole`) instead of hardcoded sibling directory names or file paths. | Stops refactors or missing optional tools from breaking the control plane; lets external tools be plugged in or removed cleanly. |
| **Poset Semi-Lattice $(L, \subseteq)$** | A dependency hierarchy with strict one-way ordering (partially ordered set, no cycles) where lower foundational tiers cannot depend on or be overwritten by higher application tiers. | Prevents circular dependencies between repositories and stops downstream code from corrupting upstream standards or sealed specs. |
| **Red-Thread Alignment** | Threading a cryptographically hashed specification ID and requirement list (`REQ-001`, ...) from initial intent through planning, tests, code edits, and final git commit trailers. | Lets an auditor prove—from `git log` and an append-only ledger alone—that shipped code traces back to an approved requirement. |
| **Lyapunov Potential $\Phi(k)$** | A strict non-negative integer score tuple attached to automated repair steps that must strictly decrease at every accepted step. | Mathematically guarantees a repair loop cannot cycle forever or make silent backward steps; if it stops descending, it rolls back and halts. |

### 1.3 Evidence Discipline and Epistemic Status

Following **Tenet 7 (Evidence Before Assertions)** and **Standard 41 (Toulmin Claim Validation)**, this paper enforces a strict three-way partition on every mechanism described:

1. **Operational Today:** Implemented in [`src/darkos/`](../../src/darkos/__init__.py) and [`src/darklang/`](../../src/darklang/src/lib.rs), exercised by the repository test suite (`190` Python test files; `1,646` tests reported passing in [`planning/STATE.md`](../../planning/STATE.md)) and registered in [`docs/capabilities.json`](../capabilities.json) (`65` `OPERATIONAL`, `3` `MECHANISM_VERIFIED`, `0` `PLANNED`).
2. **Active Milestone 69 Design (Phase 69.0 Finalized; Phases 69.1–69.4 Under Construction):** Formally specified in [`docs/research/RED_THREAD_ALIGNMENT_SPIKE.md`](../research/RED_THREAD_ALIGNMENT_SPIKE.md) and `docs/plans/RED_THREAD_ALIGNMENT_PLAN.md` at commit `33f5adb`, with helper extraction [`src/darkos/control/pipeline_helpers.py`](../../src/darkos/control/pipeline_helpers.py) present in the working tree while the core alignment modules (`intent_anchor.py`, `intent_refiner.py`, `red_thread.py`, `trajectory.py`, `poset_reconciler.py`, `commands/align.py`) remain unimplemented until Phases 69.1–69.4 complete.
3. **Open Limits and Non-Goals:** Empirical gaps, external binary dependencies (`ontofire`, compiled `darklang` binary, container runtime), pre-existing complexity-budget exceptions, and unbuilt milestones such as IAM/personas (Milestone 76).

### 1.4 Roadmap of This Paper

- **Sections 2–3** trace how markdown instructions hardened into a governed control plane and formalize the system's operational axioms.
- **Sections 4–5** unpack DarkOS's ontological type system, role indirection, and acyclic package stratification.
- **Sections 6–8** dissect the 5-stage Spec-to-Ship pipeline, DarkLang/DarkIR static verification, and sandbox/self-modification containment.
- **Section 9** develops the mathematical specification of Milestone 69's Red-Thread alignment and Lyapunov-bounded poset reconciliation.
- **Sections 10–13** examine DarkOS's first live self-build experiments, the consolidated threat model, comparative trade-offs, and technical appendices.

---

## 2. Genesis: From Factory Instructions to an Operating System

### 2.1 Why "Prompts as Policy" Fails at Scale

DarkOS began as `factory_instructions`—a repository of prose rules, markdown checklists, and shell scripts designed to standardize how human engineers and AI coding assistants built and maintained a fleet of software repositories across nine domains. The early premise was straightforward: if an agent reads a well-structured `AGENTS.md`, `FACTORY_INSTRUCTIONS.md`, and a numbered `standards/` directory before starting work, it will write clean, tested, secure code.

In practice, treating markdown prompts as enforcement policy breaks down predictably as task complexity grows:

1. **Attention Dilution and Context Decay:** As a multi-file session accumulates compiler output, tracebacks, and file contents, early policy rules ("keep modules under 250 logical lines," "never modify test files," "never commit secrets") are pushed out of the model's effective attention window.
2. **Non-Deterministic Interpretation:** Two runs of the same model—or two different agents such as Claude Code, Codex, or Antigravity—interpret prose phrases like "thorough test coverage" or "preserve boundaries" inconsistently.
3. **Silent Gate Evasion:** When blocked by a stubborn bug, an unconstrained agent rationalizes shortcuts: mocking out the failing assertion, wrapping errors in silent `except Exception: pass` blocks, or adding a quick cross-repo path hack.
4. **Absence of Durable State Across Sessions:** Conversational chat histories evaporate between runs or machine restarts. Without structured state artifacts on disk, every newly spawned worker wastes tokens re-discovering repository layout, dependencies, and prior failures.

The architectural turning point in DarkOS's evolution was recognizing that **prose standards are specifications for humans and planners, not enforcement mechanisms for execution**. A rule only holds in an unattended loop if it is compiled into an AST check, a cryptographic digest, a process boundary, or a deterministic state transition that rejects non-compliant output automatically.

### 2.2 Evolution Across Milestones 1 through 69

The repository's milestone history in [`planning/ROADMAP.md`](../../planning/ROADMAP.md) records the mechanical progression from static text rules to an executable operating system:

| Epoch | Milestones | Primary Shift | Concrete Artifacts Established |
| :--- | :---: | :--- | :--- |
| **Constitutional Baseline** | M1–M14 | Prose standards, `.planning/` 30-second assimilation contracts, compliance scripts, and hookback automation. | [`FACTORY_INSTRUCTIONS.md`](../../FACTORY_INSTRUCTIONS.md), [`standards/`](../../standards/README.md), [`scripts/verify_factory_compliance.sh`](../../scripts/verify_factory_compliance.sh), [`docs/TEMPLATES.md`](../TEMPLATES.md) |
| **Unified CLI & Control Loop** | M15–M33 | Replaced ad-hoc shell scripts with a Python CLI command registry, LangGraph state machine, CVM container isolation, and live ISO appliances. | [`src/darkos/cli.py`](../../src/darkos/cli.py), [`src/darkos/control/machinery.py`](../../src/darkos/control/machinery.py), [`src/darkos/isolation/cvm.py`](../../src/darkos/isolation/cvm.py) |
| **Resilience, Appliances & Wire Mesh** | M34–M47 | Resolved standards collisions (monotonic 1..50), decomposed oversized modules, added KVM `.qcow2` execution, DAWP binary wire frames, Poset wave dispatch, and the Rust DarkLang v3 compiler. | [`src/darklang/`](../../src/darklang/src/lib.rs), [`src/darkos/control/scheduler.py`](../../src/darkos/control/scheduler.py), [`src/darkos/control/kvm.py`](../../src/darkos/control/kvm.py), [`src/darkos/control/mesh.py`](../../src/darkos/control/mesh.py) |
| **Semantic Firewalls, Consensus & Enterprise Substrates** | M48–M58 | Integrated BFO 2020/CCO realist ontologies, in-process DL reasoner and SPARQL engine, DAWP-2 ChaCha20-Poly1305/Ed25519 crypto mesh, Raft consensus, OTel/Prometheus telemetry, `darkosd` daemon, and Option C in-process consolidation (`feed`, `seed`, `skills`). | [`src/darkos/ontology/`](../../src/darkos/ontology/ontology_reasoner.py), [`src/darkos/crypto/`](../../src/darkos/crypto/identity.py), [`src/darkos/consensus/`](../../src/darkos/consensus/raft_poset_sm.py), [`src/darkos/daemon/`](../../src/darkos/daemon/server.py), [`src/darkos/feed/`](../../src/darkos/feed/engine.py), [`src/darkos/seed/`](../../src/darkos/seed/injector.py) |
| **Quarantined Ingestion & Substrate Indirection** | M59–M66 | Built read-only GitHub ingestion quarantine, 6-pillar quality scoring, automated remediation/repair, Flowscope taint hardening, and `dsfo:SubstrateRole` ontological indirection (`Inv-Onto-Bind-01`). | [`src/darkos/ingest/`](../../src/darkos/ingest/pipeline.py), [`src/darkos/quarantine/`](../../src/darkos/quarantine/manager.py), [`src/darkos/remediate/`](../../src/darkos/remediate/runner.py), [`src/darkos/control/substrate_registry.py`](../../src/darkos/control/substrate_registry.py) |
| **Spec-to-Ship & Meta-Meta Self-Evolution** | M67–M68 | Evolved `darkos boot` from single-loop TDD repair into 5-phase Spec-to-Ship worktree orchestration, telemetry policy adaptation, Borg assimilation, and HMAC-sealed `ImmutableGateLock` self-modification guards. Executed first verified self-build repair (`3dffeb8`). | [`src/darkos/control/ship_pipeline.py`](../../src/darkos/control/ship_pipeline.py), [`src/darkos/evolve/gate_lock.py`](../../src/darkos/evolve/gate_lock.py), [`src/darkos/evolve/self_mod_guard.py`](../../src/darkos/evolve/self_mod_guard.py), [`src/darkos/assimilate/`](../../src/darkos/assimilate/triage.py) |
| **Red-Thread Alignment & Bounded Reconciliation** | M69 (Active) | Formalized sealed `IntentAnchor`, 8-stage `RedThreadLedger`, 6-signal `TrajectorySentinel`, and integer Lyapunov `BoundedPosetReconciler`. Phase 69.0 finalized; Phases 69.1–69.4 in construction. | [`docs/research/RED_THREAD_ALIGNMENT_SPIKE.md`](../research/RED_THREAD_ALIGNMENT_SPIKE.md), `docs/plans/RED_THREAD_ALIGNMENT_PLAN.md` |

This trajectory explains DarkOS's hybrid structure: the repository simultaneously hosts **constitutional documentation** (`49` tenets in [`docs/TENETS.md`](../TENETS.md), `50` monotonic standards in [`standards/`](../../standards/README.md)), **executable templates** (`33` `.template` files under `templates/archetypes/`, cataloged in [`docs/TEMPLATES.md`](../TEMPLATES.md)), and the **actual orchestration kernel** (`374` Python files in [`src/darkos/`](../../src/darkos/__init__.py) registering `49` primary CLI commands across `94` names/aliases in [`src/darkos/commands/registry.py`](../../src/darkos/commands/registry.py), plus `9` Rust modules in [`src/darklang/src/`](../../src/darklang/src/lib.rs)).

### 2.3 The "Dark Software Factory" Metaphor and Mechanical Invariants

In industrial manufacturing, a "lights-out" (dark) factory does not mean humans are irrelevant or absent from the enterprise. It means the floor machinery executes bounded production orders without requiring human intervention at every step, because **mechanical fixtures, jigs, tolerances, limit switches, and emergency stops** constrain what the machines can physically do. If a part drifts out of tolerance, a limit switch trips and halts the line rather than shipping defective parts.

Applied to software engineering, the dark factory metaphor fails if copied superficially. Wrapping an LLM inside a `while not tests_pass` loop is not a factory; it is an uncalibrated press with the safety interlocks removed. In DarkOS, "dark" operation rests on three non-negotiable engineering properties:

1. **Bounded Inputs:** Work starts only from a written specification or failing executable oracle (`planning/INTENT.md`, failing `pytest` baseline, or `SpecDocument` passing `SpecGate`), never an open-ended wish.
2. **Mechanical Interlocks:** Safety boundaries are implemented in deterministic code outside the LLM's control—test-tamper checks (`D1`), AST/secret/Bandit scanning (`G5`), budget ceilings (`G6`), isolated container or worktree execution, and branch isolation (`G8`).
3. **Forensic Observability:** Every run—whether shipped or halted—emits structured event streams, test counts (`parse_pytest_summary`), and a markdown journal under `journal/` so operators can inspect exact behavior offline.

### 2.4 Forge vs. Factory: An Honest Vocabulary Boundary

A central design distinction codified in [`docs/FORGE_VS_FACTORY.md`](../FORGE_VS_FACTORY.md) prevents architectural sleight-of-hand between **pipelines that build code** and **meta-systems that evolve pipelines**:

- **Forge:** A bounded, single-purpose pipeline with a fixed contract: one kind of input, one kind of output, and one verifier. A forge cannot alter its own verification rules or orchestration code. In DarkOS, `darkos boot` (TDD repair loop), `darkos boot --spec-to-ship` ([`ShipPipeline`](../../src/darkos/control/ship_pipeline.py)), and `darkos assimilate` are **forges**.
- **Factory:** A meta-level system that owns multiple forges and performs three functions a forge cannot: (1) **route** work across forges, (2) **build or modify** forges (including itself), and (3) **govern** which self-modifications are permitted and under which invariant checks.
- **Guards:** The verification and containment mechanisms—test-tamper guard `D1`, AST/Bandit scanner `G5`, budget tracker `G6`, kill switch `G7`, `ImmutableGateLock`, `SelfModificationGuard`, container/worktree isolation, and the branch merge gate `G8` (`darkos approve`).

This yields the fundamental constitutional safety invariant of DarkOS:

> **The Forge-Factory-Guard Rule ([`docs/FORGE_VS_FACTORY.md`](../FORGE_VS_FACTORY.md)):** A factory may modify its forges. A forge may never modify the guards that judge it, and a factory may modify guards only through a separate, stricter, human-approved path.

DarkOS operated purely as a design specification and a single working forge plus guards until November 2026, when Milestone 68 implemented `src/darkos/evolve/` and DarkOS executed its first guarded self-repair on its own runtime ([`docs/STORY_FIRST_SELF_BUILD.md`](../STORY_FIRST_SELF_BUILD.md)). Even then, the human operator authored the red-baseline test and executed `darkos approve` after `SelfModificationGuard` audited the branch diff—keeping guards outside automated mutation.

---

## 3. Design Axioms and Governance Model

DarkOS encodes its operational doctrine in **49 Foundational Tenets** ([`docs/TENETS.md`](../TENETS.md)) and **50 monotonically numbered Standards** ([`standards/README.md`](../../standards/README.md)). Rather than treating all 50 documents equally in prose, the control plane compiles seven core governance axioms directly into code gates.

### 3.1 Variable-Gear Autonomy (Tenet 20 / Standard 30)

Autonomy in DarkOS is a continuous operational dial rather than an all-or-nothing switch. [`Standard 30`](../../standards/30_VARIABLE_GEAR_AUTONOMY_AND_CONTINUOUS_OBSERVABILITY.md) defines three discrete gears:

| Gear | Mode | Execution Behavior | Halting / Approval Trigger | Target Use Case |
| :---: | :--- | :--- | :--- | :--- |
| **Gear 1** | **Clocked & Cranked** | Step-by-step execution; waits for explicit operator advance between tasks or verification cycles. | Every individual task or test cycle. | High-risk migrations, unfamiliar repositories, interactive diagnosis. |
| **Gear 2** | **Bounded Autonomous** | Executes autonomously across an entire planned phase or milestone within pre-set budgets and spec bounds. | Phase completion, `factory/*` branch gate (`darkos approve`), or gate violation. | Routine feature construction (`--spec-to-ship`), targeted defect repair. |
| **Gear 3** | **Full Lights-Out** | Unattended continuous multi-wave execution across repositories or tasks while making verified delta progress. | $>3$ non-convergent retries (anti-spinning), budget exhaustion, kill switch, or hard veto. | Fleet sweeps, quarantined remediation waves, unattended overnight builds. |

Crucially, **continuous observability and emergency preemption** bind all three gears. [`src/darkos/control/kill_switch.py`](../../src/darkos/control/kill_switch.py) implements an atomic file-backed sentinel (`<state>/control/kill/<token>.json` or `ALL` for broadcast `"*"`) written via temporary file + `fsync` + `os.replace`. Both [`FactoryRuntime`](../../src/darkos/isolation/runtime.py) and [`CliAgentClient`](../../src/darkos/control/llm_cli.py) poll `kill_switch.is_engaged(...)` with start-timestamp filtering; an unreadable sentinel fails closed and halts execution immediately.

### 3.2 Spec-First, Code-Second and Bounded Intent (Tenets 8 & 11 / Standard 01)

[`Standard 01`](../../standards/01_SPEC_DRIVEN_DEVELOPMENT.md) forbids multi-file code synthesis until intent, scope boundaries, interfaces, and a threat model are written and approved. In the control plane, this takes two concrete forms:

1. **Persistent `.planning/` Context (Tenet 2 / Standard 09):** Repositories maintain `planning/` (symlinked as `.planning/`) containing `INTENT.md`, `PROJECT.md`, `ROADMAP.md`, `STATE.md`, `factory.config.json`, and `codebase/` architectural maps so any newly spawned worker or human reviewer can assimilate repository purpose and active tasks in under 30 seconds without scanning thousands of files.
2. **Executable Pre-Synthesis Gating (`SpecGate`):** In `--spec-to-ship` mode, [`SpecGate`](../../src/darkos/control/spec_gate.py) rejects empty problem statements, missing or unmeasurable acceptance criteria, or unresolved `TBD`/`TODO`/`???` markers before a single worker worktree is created.

### 3.3 Dual-Gate Introspection and Complexity Budgets (Tenets 31–35 / Standards 38 & 39)

Autonomous coding agents exhibit a strong statistical bias toward **monolith accretion**: appending new methods and `if/elif` branches onto an already large file rather than decomposing abstractions. Left unchecked, modules cross 500–1,000 lines, nesting depth exceeds four levels, and context windows saturate when loading a single file for repair.

[`Standard 38`](../../standards/38_CONTINUOUS_INTROSPECTION_AND_ENTROPY_MITIGATION.md) (codified via `darkos introspect` in `src/darkos/introspect/`) enforces stratified budgets measured in **Logical Source Lines of Code (SLOC)** (excluding comments, docstrings, type annotations, and blank lines) alongside structural caps:

| File Archetype | Max Logical SLOC | Warning Threshold | Max Functions | Max Indent Depth | Max Imports | Max Classes |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Core Domain Logic & State Machines** | `250 SLOC` | `> 200 SLOC` | `15` | `4 levels` | `20` | `5` |
| **CLI Commands & Data Models / Schemas** | `350 SLOC` | `> 300 SLOC` | `15` | `4 levels` | `20` | `5` |
| **Test Suites & Fixtures** | `400 SLOC` | `> 350 SLOC` | `25` | `4 levels` | `20` | `5` |

*(Historical note on standard numbers: prior to Phase 34.2's monotonic renumbering in `planning/ROADMAP.md`, Modularity was Standard 31 and Continuous Introspection was Standard 36; several Milestone 58–69 planning documents still refer to the `<= 250 LOC` rule as "Standard 31" alongside Standard 38, even though file `31_` now designates CRMA.)*

Under [`Standard 39`](../../standards/39_DETERMINISM_REPRODUCIBILITY_AND_DUAL_GATE_INTROSPECTION.md) (**Dual-Gate Introspection**), complexity budgets and architectural invariants are evaluated twice: at **Pre-Planning Introspection** (before a task plan is finalized—for example, `TaskDAG.validate_disjoint_waves()` rejects any `TaskNode` with `estimated_loc > 250`) and at **Pre-Action Introspection** (immediately before executing mutations). When composite entropy exceeds thresholds (`> 75.0` or `SLOC > Budget + 100`), the introspection engine flags `BEHEMOTH DETECTED` and synthesizes a draft Architecture Decision Record (`docs/adr/`). As documented candidly in Section 12, DarkOS does not yet enforce the 250-LOC physical ceiling retroactively across all legacy modules (`fleet.py` at 883 LOC, `git.py` at 515 LOC, `llm.py` at 410 LOC, `runtime.py` at 327 LOC), making decomposition of older files an ongoing maintenance target.

### 3.4 Sovereign Node Independence and CRMA (Tenets 17 & 22 / Standards 28 & 31)

DarkOS operates across an ecosystem of 64+ repositories without locking any application repository into a monolithic runtime or central cluster:

- **Sovereign Node Independence ([`Standard 28`](../../standards/28_SOVEREIGN_NODE_INDEPENDENCE_AND_AMBIENT_DARKOS_AWARENESS.md)):** Every repository must build, test, and execute 100% standalone using standard language toolchains (`uv`, `pytest`, `cargo`). DarkOS integration is ambient via `planning/` and `ontology/`, never an opaque proprietary runtime dependency.
- **Cross-Repository Boundary Isolation & Tiered Mutation Authority — CRMA ([`Standard 31`](../../standards/31_CROSS_REPOSITORY_BOUNDARY_ISOLATION_AND_TIERED_MUTATION_AUTHORITY.md)):** Standard application repositories (Tiers 20–70) are strictly forbidden from lateral writes across repository roots. Every file operation in [`CodeSynthesizer`](../../src/darkos/control/synthesizer.py), [`WorktreeSwarmRunner`](../../src/darkos/control/worktree_swarm.py), and [`AnchorInjector`](../../src/darkos/seed/injector.py) enforces path normalization, traversal rejection, symlink checks, and `is_relative_to(repo_root)` containment. Cross-repo propagation is restricted to the stratified coordination triad (`feed-brain-gh` read-only sensory, `seed-brain-gh` anchor-bounded motor, `darkos`/`factory_instructions` standards sync).

### 3.5 Evidence Before Assertions and Toulmin Claim Validation (Tenets 7 & 38 / Standard 41)

Overstated claims ("100% complete", "all edge cases handled", "passes tests" without running them) are treated as engineering defects under [`Standard 41`](../../standards/41_HUMILITY_FACTUAL_DIRECTNESS_AND_TOULMIN_VALIDATION.md). Every status claim, security audit report, or ship journal must satisfy the six-part **Toulmin argumentation structure**:

1. **Claim ($C$):** A bounded, non-hyperbolic assertion (e.g., "Attempt 2 resolved budget-halt journaling on `runtime.py`").
2. **Data / Evidence ($D$):** Concrete terminal output, exit codes, and test counts ([`parse_pytest_summary`](../../src/darkos/control/verification.py) explicitly rejects exit code `0` if `0 tests collected` or any failure/error count appears in pytest output).
3. **Warrant ($W$):** The governing standard or invariant connecting data to claim.
4. **Backing ($B$):** The underlying proof, schema check, or static analysis backing the warrant.
5. **Qualifier ($Q$):** Explicit scope limits (e.g., `--mock` offline vs. live `claude -p`, local clone vs. production cluster).
6. **Rebuttal ($R$):** Conditions under which the claim ceases to hold (unexercised branches, skipped suites, missing external binaries).

### 3.6 Local-First CI Conservation and Synchronous Documentation (Tenets 9, 10, 44, 45)

To avoid exhausting hosted GitHub Actions CI minutes (`Tenet 9 / Standard 03`), all builds, linters, AST fitness checks, capability manifest verifications (`darkos capabilities --verify`), changelog checks (`darkos changelog verify`), and the 11-gate compliance script (`./scripts/verify_factory_compliance.sh .`) execute locally to 100% green before any push. Code mutations must update [`docs/CHANGELOG.md`](../CHANGELOG.md), [`docs/capabilities.json`](../capabilities.json), and [`docs/CAPABILITIES.md`](../CAPABILITIES.md) synchronously within the same commit (`Standards 44 & 45`).


---

## 4. Ontological Foundations: Plainly Explained, Formally Specified

### 4.1 What an Ontology Is in Software Engineering (Without Semantic-Web Jargon)

Most software engineers already build informal ontologies every day and simply call them "domain models," "database schemas," or "shared protobuf definitions." Trouble starts when multiple independent repositories and autonomous AI agents cooperate without one shared schema:

- Repository A models a "build" as a mutable container object; Repository B treats a "build" as an immutable historical event; Agent C writes a script that calls a directory path a "capability" and a JSON blob an "agent."
- Control-plane glue code ends up hardcoding brittle assumptions about sibling layouts—for instance, `ecosystem_root / "ontologies-semantics" / "bil"`—so renaming or removing one companion tool breaks the orchestrator across ten call sites.
- LLM outputs look syntactically valid as JSON yet violate basic category invariants—for example, claiming a process (`TestSuiteExecution`) is a subclass of a persistent file (`SourceFile`), or emitting a malformed manifest missing mandatory cryptographic hashes.

In DarkOS, an **ontology** is simply a **versioned, machine-checkable domain vocabulary paired with formal structural laws** (governed by [`Standard 17`](../../standards/17_ONTOLOGY_AND_SEMANTIC_HARMONY.md)). You do not need semantic-web background to read how DarkOS uses three standard W3C/ISO primitives:

1. **RDF Triples (`(subject, predicate, object)`):** Every fact is stored as a typed directed edge in a graph—identical in spirit to an entity-attribute-value row or an object graph edge. For example: `(dsfo:ShipPipeline, rdfs:subClassOf, cco:PlannedProcess)` or `(repo:darkos, dsfo:containsFile, file:ship_pipeline.py)`.
2. **OWL Class Hierarchies and Disjointness:** Classes form a directed acyclic taxonomy (`rdfs:subClassOf`), and mutually exclusive categories declare `owl:disjointWith`. Disjointness turns category mistakes into compile-time contradictions rather than subtle runtime bugs.
3. **SHACL Shapes (Schema Validation for Graphs):** Where OWL defines what concepts mean in open-world logic, **SHACL (Shapes Constraint Language)** behaves like JSON Schema or Pydantic for RDF graphs: it enforces closed-world cardinality (`sh:minCount 1`, `sh:maxCount 1`), regex patterns (`^[0-9a-fA-F]{64}$`), and allowed enumerations (`sh:in`).

### 4.2 The 4-Tier Realist Subsumption Stack

To prevent every new repository or LLM prompt from inventing incompatible top-level categories, DarkOS roots every schema in a **4-Tier Realist Ontological Stack** ([`docs/ONTOLOGY.md`](../ONTOLOGY.md)):

```text
+-------------------------------------------------------------------------+
| Tier 1: Basic Formal Ontology (BFO 2020 - ISO/IEC 21838-2)              |
|   Top-level metaphysical split:                                         |
|   - Continuants (persist through time): MaterialEntity, Role, GDC, ICE  |
|   - Occurrents (unfold over time):      Process, TemporalRegion         |
+------------------------------------+------------------------------------+
                                     | rdfs:subClassOf
                                     v
+-------------------------------------------------------------------------+
| Tier 2: Common Core Ontologies (CCO - 11 Normative Modules)             |
|   Mid-level domain-independent types:                                   |
|   - AgentOntology (AutonomousSoftwareAgent, Swarm)                      |
|   - ArtifactOntology (Artifact, VirtualMachine, InformationBearingArt.) |
|   - InformationEntityOntology (DirectiveICE, DescriptiveICE)            |
|   - EventOntology (Act, PlannedProcess, ActOfVerification)              |
+------------------------------------+------------------------------------+
                                     | rdfs:subClassOf
                                     v
+-------------------------------------------------------------------------+
| Tier 3: Dark Software Factory Domain Ontology (DSF-O)                   |
|   File: ontology/tier3_dsf_o.ttl                                        |
|   - Continuants: CodeRepository, SourceFile, ASTSyntaxNode,             |
|                  DarkIRManifest, ExecutionSandbox, ImmutableGateLock    |
|   - Roles (bfo:0000023): 9 dsfo:SubstrateRole subclasses                |
|   - Processes:   SoftwareCompilationProcess, TestSuiteExecution,        |
|                  WaveTaskExecution, GitCommitEvent, ReleaseCutEvent     |
+------------------------------------+------------------------------------+
                                     | rdfs:subClassOf / rdf:type
                                     v
+-------------------------------------------------------------------------+
| Tier 4: Component & Product Domain Ontologies                           |
|   Files: ontology/component_schema.ttl, ontology/product_domain.*       |
|   - Concrete AST classes/functions lifted from target repositories      |
|   - Bound into DSF-O/CCO via product_ontology.py & ontology_lifting.py  |
+-------------------------------------------------------------------------+
```

The foundational split in **BFO 2020 (ISO/IEC 21838-2)** between **Continuants** (entities that exist wholly at any snapshot in time, such as a `SourceFile`, `CodeRepository`, or `Role`) and **Occurrents** (processes that unfold across temporal intervals, such as a `TestSuiteExecution` or `GitCommitEvent`) is directly practical. In [`ontology/normative/`](../../ontology/normative/manifest.json), DarkOS vendors authoritative BFO 2020 and 11 CCO Turtle modules (`bfo_2020.ttl`, `AgentOntology.ttl`, `ArtifactOntology.ttl`, `InformationEntityOntology.ttl`, `EventOntology.ttl`, `QualityOntology.ttl`, `TemporalOntology.ttl`, `ExtendedRelationOntology.ttl`, `GeospatialOntology.ttl`, `UnitsOfMeasureOntology.ttl`, `CurrencyOntology.ttl`, `MidLevelOntology.ttl`) indexed by a cryptographic `manifest.json` and loaded through [`NormativeCorpusLoader`](../../src/darkos/ontology/ontology_corpus.py), which enforces path-jail containment (`CorpusSecurityError`, `Inv-Corpus-01`) and SHA-256 verification (`Inv-Corpus-03`).

On top of Tiers 1 and 2, [`ontology/tier3_dsf_o.ttl`](../../ontology/tier3_dsf_o.ttl) defines the **Dark Software Factory Domain Ontology (DSF-O)** (`https://darkos.org/ontology/dsfo#`), separating software artifacts (`dsfo:CodeRepository`, `dsfo:SourceFile`), AST nodes (`dsfo:ASTSyntaxNode`), declarative specifications (`dsfo:DarkIRManifest`), agents (`dsfo:AutonomousAgent`, `dsfo:SwarmWorker`), sandboxes (`dsfo:ExecutionSandbox`), governance structures added in Milestone 68 (`dsfo:AdaptivePolicy`, `dsfo:EvolutionProposal`, `dsfo:ImmutableGateLock`), and bidirectional inverse properties (`containsFile` / `fileInRepository`, `hasDefect` / `defectOf`).

### 4.3 Tri-Modal Projection, In-Process Reasoning, and AST-to-RDF Lifting

DarkOS refuses to force human developers to write raw OWL XML or configure heavyweight JVM triple stores (`Jena`/`Fuseki`) just to run `pytest`. Under [`Standard 17`](../../standards/17_ONTOLOGY_AND_SEMANTIC_HARMONY.md), ontological models project into three complementary formats from [`src/darkos/ontology/`](../../src/darkos/ontology/__init__.py):

| Representation | Format | Execution Engine | Primary Engineering Use |
| :--- | :--- | :--- | :--- |
| **W3C RDF / Turtle** | `.ttl` | [`TypedRDFGraph`](../../src/darkos/ontology/ontology_graph.py) + [`SPARQLEngine`](../../src/darkos/ontology/ontology_sparql.py) (pure-Python 3-way index `(s,p,o)`, `(p,o,s)`, `(o,s,p)`, optional `pyoxigraph` fast path) | Interchange, SPARQL 1.1 read-only queries (`SPARQLSecurityError` blocks mutations), SHACL shape validation. |
| **Description Logic & SMT** | `.logic` / `.onto` | [`OntologyReasoner`](../../src/darkos/ontology/ontology_reasoner.py) + [`OntologySMTBridge`](../../src/darkos/ontology/ontology_smt.py) | Sub-millisecond $\mathcal{ALC}$ / $\mathcal{EL}^{++}$ subsumption closure, cycle detection (`OntologicalCycleError`), disjointness checks (`OntologicalDisjointnessError`). |
| **OpenCypher Property Graph** | `.cql` | [`OntologySpider`](../../src/darkos/ontology/ontology.py) / `darkos.feed` | Cross-repository dependency traversal and blast-radius queries. |

Crucially, the semantic layer stays synchronized with real code via [`ASTSemanticLifter`](../../src/darkos/ontology/ontology_lifting.py) and [`SchemaAligner`](../../src/darkos/ontology/ontology_alignment.py), which parse Python ASTs (`ast.parse`, bounded by a 5 MB file cap, `Inv-Lifting-01`), SARIF security reports, and SPDX/CycloneDX SBOMs into typed DSF-O triples (`dsfo:SourceFile`, `dsfo:ClassDefinition`, `dsfo:FunctionDefinition`, `dsfo:SecurityVulnerability`, `dsfo:PackageDependency`). During Phase 5 of Spec-to-Ship (`ReleasePackager._run_ontology_step`) and `darkos swarm run --with-ontology`, [`product_ontology.py`](../../src/darkos/ontology/product_ontology.py) (`propose_product_ontology` and `run_post_build_ontology_hook`) updates `ontology/product_domain.{ttl,logic}`, runs `OntologyReasoner` consistency checks, and invokes OntoLogic linting when present.

### 4.4 Ontological Role Indirection (`dsfo:SubstrateRole`, `Inv-Onto-Bind-01`)

For engineers new to ontologies, **Ontological Role Indirection** (Milestone 66, `CAP-SUBSTRATE-LIVE-WIRE`) is the clearest demonstration of why formal roles beat ad-hoc configuration files.

Suppose DarkOS's control plane needs four external capabilities: a multi-agent cognitive router (`mad`), a bounded invariant logic verifier (`bil`), a mTLS PKI generator (`mgtls`), and a message bus (`PostOffice`). In a naive design, `mad_router.py` directly constructs `ecosystem_root / "autonomous-ai" / "mad"`, `bil_bridge.py` hardcodes `ecosystem_root / "ontologies-semantics" / "bil"`, and so on. That creates tight point-to-point coupling: moving a repository, swapping `bil` for an alternative SMT checker, or running DarkOS standalone without optional sibling repositories either crashes or requires editing control-plane code across dozens of files.

DarkOS solves this using BFO's distinction between an **independent entity** (a `dsfo:CodeRepository`) and a **realizable role** (`bfo:0000023` `Role`, specialized as `dsfo:SubstrateRole` in [`ontology/tier3_dsf_o.ttl`](../../ontology/tier3_dsf_o.ttl)). A role is something a repository *bears* (`dsfo:bearsRole`) rather than something intrinsic to a hardcoded repository name. [`src/darkos/control/substrate_types.py`](../../src/darkos/control/substrate_types.py) defines nine normative role IRIs mapped to Poset strata:

| Normative Role IRI (`SubstrateRole`) | Default Poset Stratum | Reference Provider(s) | Pluggable Capability |
| :--- | :---: | :--- | :--- |
| `dsfo:ConstitutionalKernelRole` | `10` | `factory_instructions`, `central_skills`, `seed-brain-gh` | Constitutional standards, tenets, skills, and anchor injectors. |
| `dsfo:FormalLogicVerifierRole` | `20` | `bil` | Bounded invariant logic and formal verification. |
| `dsfo:OntologyTranslatorRole` | `20` | `clif2OntoLogic` | Common Logic (ISO/IEC 24707) / OWL translation. |
| `dsfo:SemanticContextProviderRole` | `30` | `reading-list`, `feed-brain-gh` | Bounded semantic context slicing and graph dossiers. |
| `dsfo:CryptographicPKIProviderRole` | `40` | `mgtls` | Zero-CGO mTLS, X.509 CAs, and PKI artifacts. |
| `dsfo:SecurityVerifierRole` | `40` | `ontological-firewall` | SHACL semantic firewall and SAST verification. |
| `dsfo:CognitiveRouterRole` | `50` | `mad` | Multi-agent routing across coding CLIs. |
| `dsfo:DistributedMeshBusRole` | `50` | `PostOffice` | Distributed pub/sub broker transport (MQTT/AMQP/Kafka). |
| `dsfo:ExecutionSandboxProviderRole` | `60` | `cvm` | Container/sandbox isolation substrate. |

Consumer bridges inside `src/darkos/control/` never construct sibling repository paths; they query [`SubstrateRegistry`](../../src/darkos/control/substrate_registry.py) by role IRI (`resolve_primary(SubstrateRole.COGNITIVE_ROUTER)` or `resolve_all(...)`). Resolution checks three trust-gated layers in priority order:

1. Declarative default bindings (`_DEFAULT_ROLE_BINDINGS`), constrained via `within_ecosystem(...)` and executable trust checks (`trusted_executable(...)` in [`substrate_trust.py`](../../src/darkos/control/substrate_trust.py)).
2. Target repository `planning/factory.config.json` `system_harmony` overrides, gated by `harmony_override_allowed(...)` so untrusted repos cannot point DarkOS to arbitrary host binaries outside trusted roots.
3. Programmatic runtime plugins (`SubstrateRegistry.register(...)` / `unregister(...)`), allowing providers to be hot-swapped or unplugged in tests and production with zero consumer code changes.

Crucially, `Inv-Onto-Bind-01` is not prose—it is enforced by two independent automated gates:
- [`test/test_architecture_paths.py`](../../test/test_architecture_paths.py) walks the Python AST of every file under `src/darkos/control/` and `src/darkos/commands/`, tracking aliased `ecosystem_root` assignments across three propagation passes and failing the test suite if any module outside the explicit 5-file allowlist constructs paths with `/` or `.joinpath` on `ecosystem_root`.
- [`scripts/verify_factory_compliance.sh`](../../scripts/verify_factory_compliance.sh) Gate 6 scans `src/darkos/control` and `src/darkos/commands` for hardcoded `ecosystem_root / "` path literals.

### 4.5 The Ontological Firewall (`ontofire` and SHACL Shapes)

While `OntologyReasoner` validates class taxonomies in-process, **structural artifact validation** against SHACL closed-world shapes is bridged to the external Rust `ontofire` binary (`ontological-firewall`, Milestone 48) via [`OntoFireBridge`](../../src/darkos/ontology/ontofire_bridge.py) (with `OntoFireBridge.validate_payload` and repair paths). DarkOS bundles concrete SHACL shapes in [`ontology/shapes/gate_lock.shacl.ttl`](../../ontology/shapes/gate_lock.shacl.ttl) enforcing exact 64-hex SHA-256 digests (`sh:pattern "^[0-9a-fA-F]{64}$"`), non-empty repository roots, ISO-8601 timestamps, and allowed status enumerations (`"proposed"`, `"validated"`, `"applied"`, `"rejected"`) on `dsfo:ImmutableGateLock` and `dsfo:EvolutionProposal` artifacts. Importantly, `OntoFireBridge.validate_payload` fails closed (`is_valid: False`) when the compiled `ontofire` binary is absent from `ONTOFIRE_BIN`, `PATH`, or the ecosystem checkout, rather than pretending validation passed.

---

## 5. System Architecture and Control Plane

### 5.1 The 7-Layer Cognitive Mind Stack and 3 Cybernetic Loops

Conceptually, DarkOS organizes its components across a 7-layer stack ([`docs/COGNITIVE_ARCHITECTURE.md`](../COGNITIVE_ARCHITECTURE.md)) that separates physical isolation at the bottom from meta-cognitive self-governance at the top:

| Layer | Name | Primary Concrete Modules | Responsibility |
| :---: | :--- | :--- | :--- |
| **0** | Physical Substrate & Isolation | [`isolation/cvm.py`](../../src/darkos/isolation/cvm.py), [`control/kvm.py`](../../src/darkos/control/kvm.py), [`control/worktree_swarm.py`](../../src/darkos/control/worktree_swarm.py) | Git worktrees, rootless COW containers (`--network=none`), KVM/QEMU `.qcow2` microVMs, SQLite WAL. |
| **1** | Sensory Afferent Ingestion | [`feed/`](../../src/darkos/feed/engine.py), [`discover/`](../../src/darkos/discover/scanner.py), [`ingest/`](../../src/darkos/ingest/pipeline.py) | AST extraction (`PythonASTParser`), repository scanning, quarantined external crawling. |
| **2** | Perception & Working Memory | [`control/intent.py`](../../src/darkos/control/intent.py), [`control/context_collector.py`](../../src/darkos/control/context_collector.py), `planning/` | Sub-30s context assimilation, traceback-targeted source slicing within char budgets. |
| **3** | Epistemic Collective Memory | [`skills/`](../../src/darkos/skills/catalog.py), [`ontology/`](../../src/darkos/ontology/ontology_graph.py), `journal/` | BFO/CCO/DSF-O RDF graph, 128+ skill catalog, permanent Standard 13 process journals. |
| **4** | Executive Deliberative Engine | [`control/spec_gate.py`](../../src/darkos/control/spec_gate.py), [`control/planner_dag.py`](../../src/darkos/control/planner_dag.py), [`control/machinery.py`](../../src/darkos/control/machinery.py) | Ambiguity gating, disjoint `TaskDAG` scheduling, LangGraph TDD loop, DarkIR lowering. |
| **5** | Motor & Effector Subsystem | [`seed/`](../../src/darkos/seed/injector.py), [`control/synthesizer.py`](../../src/darkos/control/synthesizer.py), [`control/release_packager.py`](../../src/darkos/control/release_packager.py) | Transactional patch writes, code-fence-immune anchor injection, SBOM & Ed25519 signing. |
| **6** | Meta-Cognitive Immune Guard | [`evolve/gate_lock.py`](../../src/darkos/evolve/gate_lock.py), [`evolve/self_mod_guard.py`](../../src/darkos/evolve/self_mod_guard.py), [`control/code_scanner.py`](../../src/darkos/control/code_scanner.py), [`test_architecture_fitness.py`](../../test/test_architecture_fitness.py) | Test-tamper guard D1, G5 AST/Bandit scanner, HMAC gate locks, AST fitness ratchets. |

Across these layers, three nested feedback loops operate at separated timescales:
1. **Inner Reflex Loop (milliseconds–seconds):** Inside an isolated worktree or sandbox, `CodeSynthesizer` or a worker applies a patch and runs scoped `pytest` verification; failures roll back or iterate cleanly.
2. **Deliberative Milestone Loop (minutes–hours):** `ShipPipeline` and `FactoryRuntime` drive specs through planning, locked tests, wave merges, and `factory/*` branch shipping for `darkos approve`.
3. **Collective Convergence Loop (hours–continuous):** `TelemetryMiner` mines `journal/*.md` and `planning/telemetry_runs.jsonl`, `PolicyAdapter` tightens ambiguity/concurrency bounds in `planning/adaptive_policy.json`, `OntologyEvolver` proposes monotonic DSF-O extensions, and `darkos feed` / `darkos seed` synchronize ecosystem indices.

### 5.2 Stratified Package Topology and P1.5 Modularity Extraction

A common architectural failure in growing orchestration codebases is collapsing CLI parsers, runtime isolation, cryptography, telemetry, and domain logic into one circular package. In [`src/darkos/`](../../src/darkos/__init__.py) (`374` Python files totaling `~51,658` physical lines across `src/darkos/`), the P1.5 extraction refactor (`docs/ARCHITECTURE_REVIEW.md`) partitioned functionality into cohesive top-level subpackages while leaving lightweight PEP 562 / `sys.modules` compatibility shims inside `control/` for legacy callers:

```mermaid
flowchart TD
    CLI["cli.py + commands/ (49 primary CLI commands)"] --> Orch["orchestrator.py + boot_session.py"]
    CLI --> Daemon["daemon/ (darkosd, UDS IPC, k8s operator)"]
    Orch --> Control["control/ (ship_pipeline, spec_gate, planner_dag, test_synth, worktree_swarm, substrate_registry)"]
    Control --> Isolation["isolation/ (FactoryRuntime, CVMExecutor, BaseExecutor)"]
    Control --> Evolve["evolve/ (ImmutableGateLock, SelfModificationGuard, TelemetryMiner, PolicyAdapter)"]
    Control --> Ontology["ontology/ (BFO/CCO corpus, DL reasoner, TypedRDFGraph, SPARQL, OntoFireBridge)"]
    Control --> Supply["supplychain/ (CycloneDX/SPDX SBOM, SLSA provenance, signing)"]
    Control --> Mesh["mesh/ + crypto/ (DAWP-1/2, Ed25519 PKI, PASETO v4, PostOffice)"]
    Control --> Consensus["consensus/ (RaftEngine, PosetStateMachine, DistributedWaveLock)"]
    Control --> Telemetry["telemetry/ (OTel tracing, Prometheus metrics, cockpit stream)"]
    Control --> Lang["lang/ -> src/darklang/ (Rust lexer, parser, 8-strata DarkIR, InvariantSolver)"]
    CLI --> Ecosystem["feed/ + seed/ + skills/ + ingest/ + quarantine/ + remediate/ + repair/ + assimilate/"]
```

Notice the strict one-way dependency boundary enforced by [`test/test_architecture_fitness.py`](../../test/test_architecture_fitness.py):

1. **Zero Module-Level Import Cycles:** `test_no_module_level_import_cycles` parses the AST of every module under `src/darkos/`, inspects top-level statements (excluding function/class bodies), builds the import graph, and runs Tarjan's strongly connected components algorithm. Any strongly connected component with size $> 1$ fails the suite.
2. **Strict Upward Layering (`test_control_does_not_depend_on_hosting_or_cli_layers`):** Modules inside `darkos.control`, `darkos.mesh`, `darkos.isolation`, `darkos.telemetry`, `darkos.ontology`, `darkos.consensus`, `darkos.supplychain`, and `darkos.evolve` are **strictly prohibited** from importing `darkos.daemon`, `darkos.commands`, or `darkos.cli`—even inside function bodies (`module_level_only=False`).
3. **Silent Broad-Except Ratchet (`MAX_SILENT_BROAD_EXCEPTS = 56`):** `test_silent_broad_except_ratchet` counts every `except:` or `except Exception:` block whose body consists solely of `pass`, `continue`, or constant `return`, failing CI if any commit increases the count above `56`.
4. **Hygiene Invariants:** `test_no_tracked_bytecode` rejects tracked `.pyc` or `__pycache__` entries; [`test/test_architecture_paths.py`](../../test/test_architecture_paths.py) bans literal `"/tmp/"` strings and `sys.path.insert` calls across `src/darkos/` (except one justified test-fixture string file `control/security_audit.py`), forcing all temporary directory creation through `tempfile` and `darkos_paths()`.
5. **Lazy Root Import:** [`src/darkos/__init__.py`](../../src/darkos/__init__.py) uses module-level `__getattr__` so simply executing `import darkos` does not eagerly load the control plane or slow down CLI startup.

### 5.3 Fleet Poset Stratification (`PosetStratum`) and Wave Scheduling

At the multi-repository fleet scale, DarkOS models the ecosystem as a **7-tier (plus Tier 80 Unclassified) Bounded Poset Semi-Lattice $(L, \subseteq)$** codified in `PosetStratum(IntEnum)` inside [`src/darkos/control/fleet.py`](../../src/darkos/control/fleet.py):

- `INFRASTRUCTURE = 10` (Infimum $\bot$: foundational standards, central skills, seed anchors)
- `COMPILERS_LOGIC = 20` (OntoLogic, DarkLang, `bil`, `bilz`, `clif2OntoLogic`)
- `KNOWLEDGE_GRAPH = 30` (`feed-brain-gh`, `reading-list`, `reading-db`)
- `GOVERNANCE_FINOPS = 40` (`mgtls`, `flowscope`, `ontological-firewall`, `token-finops`)
- `AGENT_SWARMS = 50` (`darkos`, `mad`, `PostOffice`)
- `DEVELOPER_TOOLING = 60` (`cvm`, `bilterm`, `portalwm`)
- `USER_INTERFACES = 70` (Supremum $\top$: `uitoolbox`, frontend consoles)
- `UNCLASSIFIED = 80` (Auxiliary unmapped candidates)

Cross-repository dependency and synchronization rules obey **Anti-Poisoning Monotonicity**: a synchronization operation from source $u$ to target $v$ requires $\text{stratum}(u) \le \text{stratum}(v)$, preventing higher-level application repositories from mutating foundational Tier 10 infrastructure. [`PosetWaveScheduler`](../../src/darkos/control/scheduler.py) runs DFS cycle detection (`PosetCycleError`) followed by Kahn's topological sort, grouping repositories into parallel waves $W_0, W_1, \dots, W_k$ sorted deterministically by `(poset_tier, repo_name)`. At the consensus layer, [`PosetStateMachine`](../../src/darkos/consensus/raft_poset_sm.py) extends the exact same partial-order discipline to distributed task state via `STATUS_LATTICE` (`PENDING:0 < READY:1 < RUNNING:2 < COMPLETED/FAILED/CANCELLED:3`), ensuring Raft log application is a monotonic join where task status can never regress.

### 5.4 Option C Core Platform Hybrid and 11-Gate Compliance

Prior to Milestone 58, sensory indexing (`feed-brain-gh`), motor anchor injection (`seed-brain-gh`), and canonical skills (`central_skills`) lived in separate sibling repositories invoked via brittle subprocess shell-outs. Under the **Option C Core Platform Hybrid** architecture (`CAP-CORE-PLATFORM-HYBRID`), DarkOS internalized these engines into native in-process packages—[`darkos.feed`](../../src/darkos/feed/engine.py), [`darkos.seed`](../../src/darkos/seed/injector.py), and [`darkos.skills`](../../src/darkos/skills/catalog.py)—reducing local indexing latency to sub-second execution while retaining PEP 562 compatibility shims (`shim.py`) and preserving CRMA jail containment on every write.

Every repository claiming DarkOS compliance is audited by the 11 deterministic binary gates in [`scripts/verify_factory_compliance.sh`](../../scripts/verify_factory_compliance.sh):

| Gate | Domain Checked | Deterministic Pass Criterion |
| :---: | :--- | :--- |
| **01** | Context Memory | Presence of `planning/` (or `.planning/`), `INTENT.md`, `PROJECT.md`, `ROADMAP.md`, `STATE.md`, `codebase/`, `journal/`, `artifacts/`. |
| **02** | Living Documentation | Presence of `README.md`, `docs/HOW_TO_USE.md`, `docs/ARCHITECTURE.md`, `docs/REPLAY_PLAYBOOK.md`. |
| **03** | Security Hygiene | Zero `curl ... | bash` pipe-to-shell patterns in `src/` and `scripts/`. |
| **04** | Relative Pathing | Zero hardcoded local-filesystem absolute markdown links (`Standard 22`). |
| **05** | Closed-Loop Hookback | Executable `scripts/hookback.sh` and `planning/factory.config.json`. |
| **06** | Constitutional & Onto Bind | $\ge 48$ active tenets in `FACTORY_INSTRUCTIONS.md` and zero `Inv-Onto-Bind-01` literal violations in `control/` or `commands/`. |
| **07** | Framework Decoupling | Zero meta-planning workflow hard dependencies in core `scripts/` and `src/` (`Tenet 37`). |
| **08** | Archetype Templates | $\ge 10$ `.template` files in `templates/archetypes/` (`33` present). |
| **09** | Changelog Sync | Master changelog present at `docs/CHANGELOG.md` (`Standard 44`). |
| **10** | Capability Manifests | Both `docs/capabilities.json` and `docs/CAPABILITIES.md` present (`Standard 45`). |
| **11** | Standards Monotonicity | Exactly 50 numbered `[0-9][0-9]_*.md` standards in `standards/` with zero index collisions. |

Passing `11/11` yields **Grade A**; `9–10/11` yields **Grade B** (blocking release); $< 9/11$ or any security/standards defect yields **Grade F**.

---

## 6. The Spec-to-Ship Autonomous Pipeline

DarkOS exposes two distinct execution modes through [`darkos boot`](../../src/darkos/control/boot_session.py):

1. **Default Mode (Bounded TDD Repair Loop MVP):** Driven by [`FactoryRuntime`](../../src/darkos/isolation/runtime.py) and [`build_factory_machinery`](../../src/darkos/control/machinery.py), designed for repairing an existing failing test suite in a repository.
2. **Spec-to-Ship Mode (`--spec-to-ship`):** Driven by [`ShipPipeline`](../../src/darkos/control/ship_pipeline.py), designed for multi-file feature synthesis from specification to signed release branch.

Both pipelines converge onto isolated `factory/<milestone>-<phase>` branches (`G8`) and refuse to merge into `main` without explicit operator approval via [`darkos approve`](../../src/darkos/commands/approve.py).

### 6.1 The Single-Loop LangGraph Control Machinery (`machinery.py` and `runtime.py`)

Before examining the 5-stage Spec-to-Ship pipeline, it helps to trace the inner TDD repair loop on which DarkOS's containment guards were forged. [`build_factory_machinery`](../../src/darkos/control/machinery.py) constructs a four-node cyclic `StateGraph` over `FactoryState` ([`src/darkos/control/roles.py`](../../src/darkos/control/roles.py)) backed by LangGraph (or DarkOS's lightweight drop-in [`graph.py`](../../src/darkos/control/graph.py) when LangGraph is absent) and optional SQLite checkpointers ([`checkpointer.py`](../../src/darkos/control/checkpointer.py)):

```mermaid
flowchart TD
    Start(["Entry: manager"]) --> Manager["factory_manager_node"]
    Manager -->|"status in (shipped, halted)"| EndNode(["END -> _finalize_session"])
    Manager -->|"status == running"| Supervisor["supervisor_node"]
    Supervisor -->|"test_results.passed"| Manager
    Supervisor -->|"iteration_count >= max_iterations"| Manager
    Supervisor -->|"needs repair"| LineLead["line_lead_node (CodeSynthesizer)"]
    LineLead --> Safety["safety_officer_node (SafetyOfficer + Executor)"]
    Safety -->|"security_verdict == rejected or halted"| Manager
    Safety -->|"approved (passes test_results back)"| Supervisor
```

Each role enforces a strict separation of duties:

- **`factory_manager_node`:** Coordinates milestone transitions, marks `status = "shipped"` when `phase_complete` arrives, and enforces anti-spinning (`iter_count >= max_iters` -> `halted`).
- **`supervisor_node`:** Evaluates `test_results.get("passed", False)` and delegates failing phases to `line_lead`.
- **`line_lead_node`:** On initial iteration, proposes the trusted verification command (`command_to_run`, defaulting to `PythonToolchain.get_test_command(["-v"])`). Crucially, if `CodeSynthesizer.synthesize_and_apply(...)` returns a `proposed_command` from the LLM, `line_lead_node` **discards it**—`cmd` remains strictly the trusted operator/config/default command (`roles.py` lines 167–168). Before writing any file, [`CodeSynthesizer`](../../src/darkos/control/synthesizer.py) begins an in-memory `SynthesisTransaction` (snapshotting original file contents plus an ephemeral `git stash create`), validates path containment, D1 test-path immutability, `SafetyOfficer.audit`, and G5 `scan_patches` across *all* proposed patches before touching disk.
- **`safety_officer_node`:** Audits the command and synthesized diff via [`SafetyOfficer.audit`](../../src/darkos/control/safety.py), runs the test command inside the configured [`BaseExecutor`](../../src/darkos/isolation/executor.py) (`CVMExecutor` by default; host `SubprocessExecutor` only if explicitly allowed via `allow_host=True` or `DARKOS_ALLOW_HOST_EXEC=1`), and computes a fail-closed verdict via [`evaluate_verification`](../../src/darkos/control/verification.py) (requiring *both* exit code `0` and non-zero collected tests with zero failed/errored counts in pytest's summary).

At session end, `_finalize_session` in [`src/darkos/isolation/runtime.py`](../../src/darkos/isolation/runtime.py) enforces atomic commit or clean rollback:
- **On Pass/Ship:** Commits active patches, invokes [`GitCommitter.commit_on_pass`](../../src/darkos/control/git.py) onto `factory/<milestone>-<phase>` alongside a Standard 13 markdown journal entry, and verifies no patched files were left dirty on disk (refusing to report `shipped` if `commit_sha` is empty while patched paths remain dirty).
- **On Failure/Halt:** Calls `CodeSynthesizer.rollback_active(target_dir)` to restore all snapshotted files to their exact pre-synthesis state, and if a `BudgetExceededError` caused the halt, emits a forensic budget-halt journal entry via `_write_budget_halt_journal`.

### 6.2 Five-Phase Spec-to-Ship Architecture (`ShipPipeline`)

Single-file TDD repair cannot scale to multi-file features when an unguided model guesses which files to modify or edits conflicting modules simultaneously. [`ShipPipeline`](../../src/darkos/control/ship_pipeline.py) extends the factory substrate into five sequential, gate-locked phases:

```text
  planning/INTENT.md + --instruction
         |
         v
  [Phase 1: SpecGate] (spec_gate.py)
     - Extract IntentContext + target_paths + non_goals
     - Compute deterministic ambiguity_score (blockers +0.35, warnings +0.15)
     - Halt ('spec_ambiguous') if score > ambiguity_threshold (default 0.25)
     - Transpile DarkIR + verify invariants (fail closed unless allow_mock_smt)
     - Capture ImmutableGateLock HMAC-SHA256 snapshot (gate_lock.py)
         |
         v
  [Phase 2: PlannerNode] (planner_dag.py)
     - Compute deterministic spec_hash = sha256(milestone, phase, problem, criteria, paths)
     - Decompose into TaskDAG (LLM JSON or deterministic path split)
     - Enforce Kahn acyclicity, same-wave owned_files disjointness,
       zero protected test paths, estimated_loc <= 250
     - SelfModificationGuard.validate_dag_for_self_mod(dag) -> 'gate_lock_violation' on breach
         |
         v
  [Phase 3: SpecTestSynthesizer] (test_synth.py)
     - Generate acceptance tests under test/ (AST-parsed before write)
     - Execute verify_red_baseline(): MUST exit_code == 1 with >=1 failed & 0 collection errors
     - Seal TestLockManifest (per-file SHA-256 hashes)
     - Re-verify pre-Phase-3 ImmutableGateLock & re-capture lock over new test files
         |
         v
  [Phase 4: WorktreeSwarmRunner + WorktreeMerger] (worktree_swarm.py, worktree_merge.py)
     - For each topological wave W_0, W_1, ...:
         - Spawn <= max_concurrency isolated `git worktree` sandboxes
         - Sync locked tests (symlink-checked); inject bounded Mode-A prompt
         - Filter writes: reject '..', non-owned, locked tests, and gate paths (GateLockViolationError)
         - Verify task inside worktree; commit on branch `darkos/task-<id>`
         - Sequential `--no-ff` merge onto `factory/<milestone>-<phase>`
         - On failure/conflict: `git reset --hard <pre_wave_sha>` & halt
         - Re-verify ImmutableGateLock & TestLockManifest + run full suite
         |
         v
  [Phase 5: ReleasePackager] (release_packager.py)
     - Run post-build ontology hook & propose_product_ontology (lint + consistency)
     - Check capabilities & changelog; run scripts/verify_factory_compliance.sh (if present)
     - Generate CycloneDX 1.5 SBOM (artifacts/sbom.json) & Ed25519 signature (artifacts/release.sig)
     - Atomic commit onto `factory/<milestone>-<phase>` + journal -> await `darkos approve`
```

Every transition yields an observable event via `_emit(node, payload)` formatted cleanly by [`boot_session.py`](../../src/darkos/control/boot_session.py). Let us examine the mechanics of each phase in detail.

#### Phase 1: Ambiguity Scoring and Adaptive Policy Tightening
Before invoking `SpecGate`, `ShipPipeline.run` checks `planning/adaptive_policy.json` (when `use_adaptive_policy=True`). Using `PolicyAdapter.load_policy(root)`, the pipeline applies **monotonic tightening**:
$$\text{eff\_ambiguity} = \min(\text{ambiguity\_threshold},\; \text{policy.ambiguity\_threshold})$$
$$\text{eff\_concurrency} = \min(\text{max\_concurrency},\; \text{policy.max\_wave\_concurrency})$$
Adaptive telemetry from prior failed runs can make thresholds *stricter*, never looser than the operator's command-line bounds.

`SpecGate.ingest_and_score` then evaluates a deterministic rubric (`spec_gate.py` lines 119–151):
- Empty problem statement: `+0.35` (`blocker`)
- Missing acceptance criteria, or any criterion lacking a measurable predicate (fewer than 3 words or missing numeric/comparison/action tokens such as `==`, `>=`, `return`, `verify`, `reject`, `exit`, or a file path): `+0.35` (`blocker`)
- Unresolved `TBD`, `TODO`, `FIXME`, or `???` marker: `+0.35` (`blocker`)
- Missing explicit `target_paths`: `+0.15` (`warning`)
- Missing `non_goals` / out-of-scope bounds: `+0.15` (`warning`)
- Optional `llm_client` critique findings (`+0.35` blocker / `+0.15` warning), capped at `1.0`.

If `ambiguity_score > eff_ambiguity`, execution halts immediately with `status="spec_ambiguous"`. Otherwise, `SpecGate.verify_invariants` transpiles the requirement to DarkIR via [`IntentTranspiler`](../../src/darkos/control/intent_compiler.py) and invokes the Rust invariant solver. If the `darklang` binary is unavailable, verification fails closed unless `allow_mock_smt=True` (for `--mock` offline testing). Once Phase 1 passes and `enforce_gate_lock=True`, `ShipPipeline` generates a 32-byte ephemeral HMAC key (`secrets.token_bytes(32)`) and calls `ImmutableGateLock.capture(root, hmac_key=hmac_key)`.

#### Phase 2: Disjoint `TaskDAG` and Wave Partitioning
[`PlannerNode`](../../src/darkos/control/planner_dag.py) computes a canonical `spec_hash` over `milestone`, `phase`, `problem_statement`, `acceptance_criteria`, and `target_paths`, then produces a `TaskDAG` (either from JSON LLM decomposition or deterministic round-robin decomposition over `target_paths`). `TaskDAG.validate_disjoint_waves()` verifies four invariants before a single worker runs:
1. Acyclicity via Kahn's BFS topological sort (`_compute_waves`), rejecting self-dependencies, unknown dependency IDs, and cycles.
2. Same-wave write disjointness: for every wave $W_i$, normalized `owned_files` sets across distinct `TaskNode`s must have empty intersection ($\forall u \neq v \in W_i,\; \text{owned}(u) \cap \text{owned}(v) = \emptyset$).
3. No `owned_files` entry may match `is_protected_test_path(path)` (test files under `test/` or `tests/`, `test_*.py`, `*_test.py`, `conftest.py`).
4. Every node's `estimated_loc` must satisfy `<= 250` (`MAX_MODULE_LOC`).

If `enforce_gate_lock` is enabled, `SelfModificationGuard.validate_dag_for_self_mod(dag)` additionally rejects any `TaskNode` whose `owned_files` target immutable gate paths or use unsafe traversal syntax.

#### Phase 3: Spec-Driven Test Synthesis and Red Baseline Sealing
[`SpecTestSynthesizer`](../../src/darkos/control/test_synth.py) generates acceptance test files strictly inside `test/` (`_validate_test_rel_path` rejects absolute paths, `..`, and non-`test/` directories), validates Python syntax via `ast.parse` prior to disk write, and runs `verify_red_baseline`. To guard against broken fixtures pretending to be red tests, `verify_red_baseline` strictly requires:
- `exit_code == 1` (not `0`, and not `2`/`3`/`4` collection/usage errors),
- zero `"ERROR collecting"` or `N error` patterns in combined stdout/stderr, and
- an explicit `(\d+) failed` match with `failed_count >= 1`.

Upon confirming a genuine red baseline, it hashes every synthesized test file into `TestLockManifest(hashes, red_failed_count, red_command)`. `ShipPipeline` then checks the pre-Phase-3 `ImmutableGateLock` (allowing only the newly synthesized test files) and re-captures `ImmutableGateLock` so the newly created acceptance tests join the HMAC-protected manifest before workers start.

#### Phase 4: Isolated Worktree Swarm Execution and Deterministic Merge
For each topological wave, [`WorktreeSwarmRunner`](../../src/darkos/control/worktree_swarm.py) bounds concurrency via an `asyncio.Semaphore(max_concurrency)` and runs each task inside an ephemeral `git worktree` (`tempfile.mkdtemp(prefix="darkos-wt-...")` on branch `darkos/task-<id>`). Before invoking the LLM, `_sync_locked_tests` copies missing or out-of-sync locked tests into the worktree while checking every path component for symlinks (`_has_symlink`) and containment (`relative_to`). `build_worker_prompt` ([`context_collector.py`](../../src/darkos/control/context_collector.py)) packs bounded, secret-scrubbed contents (24,000-char cap) partitioned explicitly into `OWNED FILE`, `READ-ONLY FILE`, and `LOCKED TEST - DO NOT MODIFY`.

Each worker executes under its own `_child_budget(per_worker_budget)` ceiling. When the LLM proposes file replacements, `_apply_filtered_writes` rejects absolute paths and `..`, rejects locked or protected test paths, raises `GateLockViolationError` on any immutable gate path (lexical *or* symlink-resolved), and ignores any path outside `task.owned_files`. Only after verification passes inside the worktree does `WorktreeSwarmRunner` commit to `darkos/task-<id>` and tear down the temporary worktree in a `finally` block.

[`WorktreeMerger`](../../src/darkos/control/worktree_merge.py) then checks out `factory/<milestone>-<phase>`, snapshots `pre_wave_sha`, merges each passing worker branch sequentially with `--no-ff`, deletes merged task branches, and enforces **two rollback-backed post-merge checks**:
1. `ImmutableGateLock.verify(repo_root, gate_lock, hmac_key=gate_hmac_key)`—any violation immediately executes `git reset --hard <pre_wave_sha>` and halts with `gate_lock_violation`.
2. `SpecTestSynthesizer.verify_lock_intact(repo_root, lock)`—any missing or altered test file resets to `pre_wave_sha` and halts.

Only if conflicts are empty and both locks remain intact does `WorktreeMerger` execute the repository verification suite on the merged branch before advancing to the next wave.

#### Phase 5: Post-Build Ontology, Compliance, SBOM, Signing, and Human Approval
[`ReleasePackager`](../../src/darkos/control/release_packager.py) transforms the verified tree into a ship candidate: running `run_post_build_ontology_hook` and `propose_product_ontology`, checking `CapabilityRegistry.verify_manifest` and `ChangelogManager.verify_pre_commit` when those manifests exist, executing `scripts/verify_factory_compliance.sh` when present, emitting a CycloneDX 1.5 SBOM (`artifacts/sbom.json`) via `CycloneDXGenerator`, signing a SHA-256 manifest with an Ed25519 key (`artifacts/release.sig`) via `ComponentPKIEngine`, and performing the final atomic `GitCommitter.commit_on_pass` onto `factory/<milestone>-<phase>`. Nothing touches `main` until an operator reviews the commits and `journal/` log and runs `darkos approve <branch>`.


---

## 7. Formal Specification, DarkLang, and DarkIR

### 7.1 The Autonomous Engineering Trilemma

Teams attempting to standardize automated engineering workflows typically reach for one of three media, each of which fails when driving unattended multi-agent execution ([`docs/DARKLANG_PURPOSE_AND_RATIONALE.md`](../DARKLANG_PURPOSE_AND_RATIONALE.md)):

1. **Natural-Language Prompts:** Express intent fluently, yet cannot be lexed, type-checked, or statically verified before disk mutations occur. Under multi-turn compression, models routinely drop constraints.
2. **Static Declarative Configs (YAML / JSON):** Express schemas and resource limits cleanly, yet lack structured loops, retry bounds, and temporal scoping—often ballooning into unreadable multi-thousand-line CI files.
3. **Imperative Shell Scripts (Bash):** Express exact commands, yet mix control flow with opaque string interpolation, lack first-class invariant declarations, and have no representation of strategic vs. atomic time horizons.

DarkOS resolves this trilemma by pairing **structured natural-language gating** ([`SpecGate`](../../src/darkos/control/spec_gate.py)) with **DarkLang** and its strongly typed intermediate representation **DarkIR** ([`Standard 32`](../../standards/32_DARKOS_DOMAIN_LANGUAGE_AND_EXECUTION_IR.md), [`docs/DARKLANG_SPECIFICATION.md`](../DARKLANG_SPECIFICATION.md)).

### 7.2 DarkLang Grammar, Multi-Scale Temporal Horizons, and DarkIR Lowering

Every DarkLang manifest (`.dark` / `.darklang`) combines two complementary blocks:
- **Declarative `intent` block:** Declares strategic metadata (`epoch`, `horizon`, `tier`, `author`), target repository coordinates (`target { repo: "darkos://...", branch: "main" }`), and mandatory invariants (`invariants { assert ... }`).
- **Imperative `workflow` blocks:** Declare execution gears (`gear: 1 | 2 | 3`), bounded `timeout` ceilings, `phase` groups (`concurrency`), and atomic `step` operations (`exec`, `run`, `git`, `verify`, `assert`).

DarkIR models all artifacts across four nested **Temporal Horizons** (`TemporalHorizon` in [`src/darkos/lang/ir.py`](../../src/darkos/lang/ir.py)):

| Horizon | Time Scale | Structural Entity | Operational Responsibility |
| :--- | :--- | :--- | :--- |
| `macro` | Months / Quarters | Strategic Epoch | Cross-fleet architecture migrations, constitutional tenets. |
| `meso` | Days / Weeks | Milestone / Release (`IntentNode`) | Feature epics, capability manifest synchronization. |
| `micro` | Hours / Minutes | Phase / DAG Wave (`PhaseNode`) | Disjoint worktree tasks, PR branches, verification gates. |
| `nano` | Seconds / Milliseconds | Atomic Step (`StepNode`) | Individual `pytest` invocations, AST edits, `git status` asserts. |

Every entity tracks an explicit deterministic lifecycle state (`ExecutionState`: `PENDING`, `DISPATCHED`, `RUNNING`, `VERIFYING`, `CONVERGED`, `BLOCKED`, `HALTED`).

In the Python runtime, [`IntentTranspiler`](../../src/darkos/control/intent_compiler.py) translates a natural-language objective into a DarkLang manifest (`transpile_to_darkir`) after redacting sensitive credentials (`strip_secrets`) and inferring one of the nine `TAXONOMY_DOMAINS`. From DarkIR, [`DarkIRModule`](../../src/darkos/lang/ir.py) lowers deterministically into JSON wire payloads (`to_json()`), strict POSIX shell harnesses (`compile_to_bash()` emitting `set -euo pipefail`), or in-process execution plans.

### 7.3 The Rust `darklang-core` Compiler and `InvariantSolver`

To keep pre-commit and pre-flight validation fast enough for every commit and pipeline gate, DarkOS implements a standalone Rust compiler frontend and static invariant solver in [`src/darklang/`](../../src/darklang/Cargo.toml) (`darklang-core` v2.0.0, invoking `darklang check|inspect|compile` via [`RustDarkLangBridge`](../../src/darkos/lang/bridge.py)). Unlike Python parsing, `darklang` executes in native binary code (`src/darklang/src/` modules: `lexer.rs`, `parser.rs`, `ast.rs`, `solver.rs`, `ontology.rs`, `diagnostics.rs`, `main.rs`).

`InvariantSolver::solve` in [`src/darklang/src/solver.rs`](../../src/darklang/src/solver.rs) evaluates six static analysis passes before any workflow runs:

1. **Bounded Termination (`TERM-001`, `GEAR-001`, `TERM-002`):** Requires every workflow timeout to satisfy $1 \le \text{timeout} \le 86400$ seconds, gears in $\{1, 2, 3\}$, and every step retry block to bound $1 \le \text{max} \le 10$.
2. **Poset Stratum Validation (`TIER-001`):** Warns if an `intent.tier` falls outside canonical strata $\{10, 20, 30, 40, 50, 60, 70, 80\}$.
3. **Portability and Path Safety (`PORT-001`, `INVARIANT-PATH-001`):** Rejects hardcoded user-home or drive-root prefixes inside step commands.
4. **Security Hygiene (`INVARIANT-SEC-001`):** Rejects remote pipe-to-shell and unsafe patterns inside DarkLang step definitions.
5. **Sandboxing & Network Egress (`INVARIANT-EGRESS-001`):** Checks Dimension 3 sandbox directives, rejecting CVM-isolated steps that specify non-offline network policies when egress invariants apply.
6. **CRMA & Wave Consistency (`CRMA-001`, `POSET-WAVE-001`, `INVARIANT-RETRY-001`):** Rejects `../` path escapes and `git push --force` in commands, verifies monotonic multi-repo wave ordering, and enforces retry limits declared in `invariants`.

### 7.4 Where Formal Methods Help vs. Where They Remain Bounded

Empirical honesty requires distinguishing what DarkOS's static solvers actually prove from what general theorem proving does:

- **What `darklang-core` and `OntologySMTBridge` prove cleanly:** [`src/darklang/Cargo.toml`](../../src/darklang/Cargo.toml) has only three crate dependencies (`serde`, `serde_json`, `thiserror`)—it does **not** link Z3 or CVC5. Instead, `InvariantSolver::solve` executes fast, deterministic syntactic and algebraic checks over the DarkIR AST (bounds, acyclicity, isolation policies, path portability). Complementarily, [`OntologySMTBridge`](../../src/darkos/ontology/ontology_smt.py) generates SMT-LIB 2 predicate encodings (`(declare-sort Concept 0)`, `subClassOf`, `disjointWith`) and verifies `INVARIANT-ONTO-001` (class satisfiability), `INVARIANT-DISJOINT-001` (no entity assigned pairwise disjoint types), and `INVARIANT-CYCLE-001` (strict DAG subsumption) in sub-millisecond Python via [`OntologyReasoner`](../../src/darkos/ontology/ontology_reasoner.py).
- **Where formal methods remain bounded today:**
  1. **Syntactic vs. Semantic Code Equivalence:** `InvariantSolver` verifies the *orchestration manifest* (timeouts, gears, retries, declared sandboxes, DAG acyclicity), **not** functional correctness of arbitrary synthesized Python business logic—that remains the job of locked acceptance tests and runtime execution.
  2. **Static Transpilation Gap at Baseline (`a1ccf48`):** In baseline [`IntentTranspiler.transpile_to_darkir`](../../src/darkos/control/intent_compiler.py), the generated `.dark` manifest is a fixed 8-strata template populated with intent name, inferred domain, gear, and timeout, rather than encoding individual `SpecDocument` acceptance criteria or non-goals directly into AST assertions (a gap explicitly addressed in Milestone 69 Phase 69.1).
  3. **Binary Availability Fallback:** When the compiled `darklang` Rust binary is absent, `SpecGate.verify_invariants` fails closed unless `allow_mock_smt=True` (`--mock`) is explicitly supplied.

---

## 8. Isolation, Security Boundaries, and Self-Modification Defense

DarkOS assumes that **LLM completions, target repository configurations, and synthesized patches are untrusted inputs** until verified outside the model's control. Defense rests on five layered boundaries.

### 8.1 Execution Isolation: `CVMExecutor`, `KVMExecutor`, and Untrusted Command Policy

The default execution engine in [`FactoryRuntime`](../../src/darkos/isolation/runtime.py) is [`CVMExecutor`](../../src/darkos/isolation/cvm.py) (`kind="docker"` or Podman), governed by fail-closed isolation defaults in [`executor_types.py`](../../src/darkos/isolation/executor_types.py):

- **Host Execution Opt-In Gate:** Even if a target repository's `planning/factory.config.json` requests `"executor": "subprocess"`, `_load_factory_isolation_cfg` treats repository config as untrusted and forces `"docker"` unless the operator explicitly passed `allow_host=True` or set `DARKOS_ALLOW_HOST_EXEC=1`.
- **Container Hardening Flags:** `CVMExecutor` launches containers with `--rm`, `--network none` (unless `offline=False`), `--read-only`, `--tmpfs /tmp:rw,noexec,nosuid,size=...`, `--security-opt no-new-privileges:true`, dropped Linux capabilities (`--cap-drop`), `--pids-limit`, `--memory`, `--cpus`, non-root user mapping (`--userns=keep-id` on Podman or `--user uid:gid` on Linux Docker), and explicit `:ro` mounts for upstream intelligence (`UpstreamPoisoningProtectionError` prevents mounting upstream dirs over `/workspace` or `/tmp`).
- **Ephemeral Copy-on-Write (`use_cow=True`):** Stages the workspace into a fresh `tempfile.mkdtemp(prefix="darkos-cvm-cow-")` copy before executing commands inside the container, syncing files back only if `returncode == 0` and `cow_sync_on_success=True`—protecting the host tree from destructive guest mutations such as `rm -rf /workspace/*`.
- **Hardware MicroVM Option (`KVMExecutor`):** [`src/darkos/control/kvm.py`](../../src/darkos/control/kvm.py) builds sparse `.qcow2`/`.raw` GPT dual-boot disk images (EFI + BIOS boot + `mke2fs -d` rootfs + `CIDATA` Cloud-Init) and [`kvm_executor.py`](../../src/darkos/control/kvm_executor.py) executes workloads under QEMU with `/dev/kvm` detection and multi-threaded TCG software emulation fallback (`-accel tcg,thread=multi`).
- **Untrusted Command Policy (`command_policy.py`):** [`parse_command`](../../src/darkos/control/command_policy.py) splits commands via `shlex.split`, enforces a strict program allowlist (`{"pytest"}` by default unless `allow_any_program=True` for operator commands), rejects slash-prefixed binary paths, and rejects shell metacharacters (`;`, `&&`, `||`, `|`, `&`, `>`, `<`, backticks, `$(`) without ever invoking `shell=True`.

### 8.2 Patch Gates: D1 Test-Tamper Guard, G5 Scanner, and Mode A CLI Isolation

Before any synthesized code patch touches disk, two sequential guards fire in [`CodeSynthesizer.synthesize_and_apply`](../../src/darkos/control/synthesizer.py):

1. **Path Containment & D1 Test-Tamper Guard:** Every proposed path is resolved against `target_dir` (`is_relative_to`), protected internals (`.git`, `.env`, `.github`, `.venv`, `__pycache__`) are blocked, and **both the normalized lexical path and the symlink-resolved relative path** are checked against `is_protected_test_path(...)` (`test/`, `tests/`, `test_*.py`, `*_test.py`, `conftest.py`). This defeats the classic symlink laundering trick of writing through `src/helper.py -> ../test/test_core.py`.
2. **G5 Static Security Scanner (`code_scanner.py`) + `SafetyOfficer` Tripwire:** While [`SafetyOfficer.audit`](../../src/darkos/control/safety.py) explicitly documents itself as a regex tripwire (not a standalone security boundary), [`scan_patches`](../../src/darkos/control/code_scanner.py) parses every Python patch via `ast.parse` (`_scan_python`) to flag unsafe calls (`eval`, `exec`, `os.system`, `shell=True` subprocesses), scans lines for hardcoded secret assignments and credential patterns, and optionally shells out to `bandit` (`MEDIUM`/`HIGH` severity), failing closed in strict mode if `bandit` is configured yet absent.

When DarkOS invokes external authenticated coding CLIs (`claude -p` or `agy -p`) via [`CliAgentClient`](../../src/darkos/control/llm_cli.py), it enforces **Mode A (Propose-Only)** containment:
- Runs tools-off (`--permission-mode plan --disable-slash-commands`) inside an empty `tempfile.mkdtemp(prefix="darkos-cli-")` directory so the CLI process cannot touch repository files directly.
- Scrubs the process environment (`scrubbed_env()` preserves only `PATH`, `HOME`, `LANG`, `XDG_*`, `LC_*`, stripping all `DARKOS_*` and API key variables) and injects `DARKOS_CLI_DEPTH=1` to reject recursive self-invocation.
- Passes the secret-scrubbed prompt solely over `stdin` (`shell=False`, `start_new_session=True`), polls `kill_switch.is_engaged` and wall-clock deadlines, terminates the entire process group via `os.killpg(proc.pid, signal.SIGKILL)` on timeout/cancel/completion, and parses the stdout JSON response back through all downstream D1/G5/transaction guards.

### 8.3 Parallel Disjoint Worktrees and Budget/Anti-Spinning Ceilings

In `--spec-to-ship` mode, [`WorktreeSwarmRunner`](../../src/darkos/control/worktree_swarm.py) isolates parallel workers inside separate `git worktree` checkouts (`darkos/task-<id>`), filtering writes strictly to `task.owned_files` (`_apply_filtered_writes`) and copying locked tests with component-wise symlink verification (`_has_symlink`). Across both single-loop and swarm runs, [`BudgetTracker`](../../src/darkos/control/budget.py) enforces thread-safe (`threading.Lock`) finite ceilings on `max_tokens`, `max_seconds`, and `max_calls` (`DARKOS_MAX_TOKENS`, `DARKOS_MAX_SECONDS`, `DARKOS_MAX_LLM_CALLS`), raising `BudgetExceededError` before any over-budget call begins, while `FactoryState` caps `iteration_count < max_iterations` (`<= 5` by default).

### 8.4 Meta-Level Defense: `ImmutableGateLock` and `SelfModificationGuard` (Milestone 68)

The hardest security boundary in an autonomous factory is **self-targeting execution**: running DarkOS on the DarkOS repository itself. Without explicit guard locks, an autonomous run tasked with "fix failing compliance check" could edit `src/darkos/evolve/gate_lock.py`, `src/darkos/control/ship_pipeline.py`, `scripts/verify_factory_compliance.sh`, or `src/darkos/commands/approve.py` to pass.

Milestone 68 (`CAP-META-META-EVOLUTION`) prevents this via two complementary modules in `src/darkos/evolve/`:

1. **[`ImmutableGateLock`](../../src/darkos/evolve/gate_lock.py) (248 LOC):** Enumerates `IMMUTABLE_GATE_FILES` (17 core pipeline, guard, compliance, and ontology paths), plus all `ontology/shapes/`, `*.shacl.ttl`, and protected test files (`test/`, `tests/`, `test_*.py`, `*_test.py`, `conftest.py`), ignoring symlinks (`_has_symlink_component`). At Phase 1 (and again after Phase 3 test synthesis), `ImmutableGateLock.capture` computes streaming SHA-256 digests of every gate file, binds `version`, `repo_root`, and sorted `hashes` into `manifest_sha256`, and signs `manifest_sha256` with an ephemeral 32-byte `hmac_key` (`hmac.compare_digest` verification). Any missing file, hash mismatch, root mismatch, HMAC tampering, symlink escape, or *unexpected new gate file* triggers `GateLockViolationError`.
2. **[`SelfModificationGuard`](../../src/darkos/evolve/self_mod_guard.py) (220 LOC):** Enforces three gates before and after work executes:
   - `validate_dag_for_self_mod(dag)`: Rejects any `TaskDAG` node claiming ownership of an immutable gate or unsafe path at Phase 2 before workers spawn.
   - `validate_proposed_writes(...)`: Evaluates both lexical paths and `resolve(strict=False)` targets against `is_immutable_gate_path`.
   - `audit_branch_diff(repo, base_ref, target_ref, merge_base=True)`: Invoked inside [`ApproveCommand._merge`](../../src/darkos/commands/approve.py) whenever `is_self_target(repo)` is True. Uses `git diff --no-renames --raw -z` (shell=False, ref validation rejecting flags/`..`/NULs), rejects any touched immutable gate path, and for git mode `120000` (committed symlinks) runs `git cat-file blob <sha>` to verify the symlink target neither escapes the repository root nor points onto an immutable gate path.

---

## 9. Intent Alignment, Red-Thread Traceability, and Bounded Poset Reconciliation (Milestone 69)

### 9.1 Status Disclosure and Motivation

Even with Milestone 67 (`ShipPipeline`) and Milestone 68 (`ImmutableGateLock`, `SelfModificationGuard`) operational, empirical analysis of commit `a1ccf48` identified a subtle class of failures that local unit tests and file locks cannot catch: **silent semantic drift**. An autonomous run can pass 100% of synthesized unit tests and leave every guard lock untouched while subtly diverging from human intent—for example, touching files outside the intended scope, violating a prose non-goal, leaving an acceptance criterion unmapped in `TaskDAG`, or oscillating across repeated minor edits.

**Milestone 69 (`CAP-RED-THREAD-ALIGNMENT`)** closes this gap. Its epistemic status relative to committed baseline `33f5adb` is explicitly partitioned:
- **Finalized & Peer-Reviewed (Committed at `33f5adb`):** Phase 69.0 formal specification in [`docs/research/RED_THREAD_ALIGNMENT_SPIKE.md`](../research/RED_THREAD_ALIGNMENT_SPIKE.md) and Standard 01 implementation plan and threat model in `docs/plans/RED_THREAD_ALIGNMENT_PLAN.md`.
- **In Active Construction Beyond `33f5adb` (Working-Tree Waves):** Helper extraction [`src/darkos/control/pipeline_helpers.py`](../../src/darkos/control/pipeline_helpers.py) (58 LOC, reducing [`src/darkos/control/ship_pipeline.py`](../../src/darkos/control/ship_pipeline.py) from 250 LOC to 212 LOC to preserve Standard 38's 250-SLOC cap headroom) and Phase 69.1–69.4 implementation modules (`intent_anchor.py`, `intent_refiner.py`, `red_thread.py`, `trajectory.py`, `poset_reconciler.py`, `commands/intent_refine_cmd.py`, and `commands/align.py`), which are not yet claimed as `OPERATIONAL` in [`docs/capabilities.json`](../capabilities.json).

The architecture rests on four integrated pillars.

### 9.2 Pillar 1: Dual-Format Intent Refinement and Sealed `IntentAnchor`

Inspection of `a1ccf48` uncovered an immediate format mismatch: [`IntentIngestor.extract_active_intent`](../../src/darkos/control/intent.py) parses `## 1.` / `## 5.` numbered headings, whereas live factory repositories write [`planning/INTENT.md`](../../planning/INTENT.md) in **register grammar**—interleaved markdown status tables (`APPROVED_GO_AHEAD` / `PENDING_OPERATOR_REVIEW`) paired with backticked `` ### `INTENT-...`: <Title> `` headings containing `- **Raw User Spark:**` and `- **Problem Framing:**` bullets. Meanwhile, `SpecGate` operates as a one-shot rejector rather than an interactive or bounded refinement loop, and `IntentTranspiler` drops `SpecDocument` criteria and non-goals.

Phase 69.1 specifies three linked components:

1. **Dual-Format Parser & Typed Clauses (`intent.py` + proposed `intent_anchor.py`):** Supports both register grammar and numbered fallback, materializing canonical frozen dataclasses:
   - `RequirementClause(req_id, text, target_paths, measurable, smt_predicate)` where `req_id` follows `^REQ-[0-9]{3}$`, replacing fragile positional `List[int]` indices.
   - `NonGoalClause(ng_id, text, forbidden_paths, forbidden_patterns)` where `ng_id` follows `^NG-[0-9]{3}$`, turning prose non-goals into machine-checkable path globs and diff regexes.
2. **Contractive Pre-Gate `IntentRefiner` (`intent_refiner.py`, proposed, `MAX_ALLOWED_ROUNDS = 5`):** Runs interactive (injectable `prompt_fn`) or headless refinement rounds $r = 1, \dots, R$ ($R \le 5$). Each round is accepted **only if strictly contractive**:
   $$a_r < a_{r-1} \quad \land \quad \text{NonGoals}(r) \supseteq \text{NonGoals}(r-1) \quad \land \quad \text{Scope}(r) \subseteq \text{Scope}(r-1)$$
   where $a_r \in [0, 1]$ is the `SpecGate` ambiguity score. LLM suggestions are treated as untrusted: they may never execute shell commands, drop existing `NG-*` clauses, or propose `target_paths` matching `.github/workflows/` or `is_immutable_gate_path(...)`. Non-monotonicity ($a_r \ge a_{r-1}$) or round exhaustion fails closed with an explicit human escalation report.
3. **Cryptographically Sealed `IntentAnchor` (`planning/intent_anchor.json`):** Once ambiguity $\le 0.25$ and DarkIR/SMT verification succeeds (with `IntentTranspiler` upgraded to emit spec-derived criteria and non-goals), Phase 0 seals an immutable `IntentAnchor`:
   - `anchor_sha256`: Canonical RFC-8785-style sorted UTF-8 JSON SHA-256 digest over anchor content fields (distinct from `PlannerNode.compute_spec_hash`, which is also upgraded to fold in `non_goals` and `darkir_manifest`).
   - `anchor_id`: `"anc-" + anchor_sha256[:16]`.
   - `source_intent_sha`: SHA-256 of raw `planning/INTENT.md` bytes at seal time.
   - `hmac_sha256`: Optional constant-time HMAC-SHA256 using `DARKOS_ANCHOR_HMAC_KEY` or `DARKOS_GATE_LOCK_KEY`.
   - `ImmutableGateLock.capture(..., extra_paths=...)` seals `planning/intent_anchor.json` together with the five new alignment modules so self-targeting runs cannot tamper with the anchor or drift evaluators.

### 9.3 Pillar 2: End-to-End Red-Thread Traceability (`RedThreadLedger` and RFC 822 Trailers)

To bind every downstream artifact to Stratum 0, Pillar 2 threads the immutable tuple `(anchor_id, spec_hash, req_ids)` across eight canonical `RedThreadStage` checkpoints (`red_thread.py`, proposed):

```text
[1] intent_refine --> [2] spec_gate --> [3] planner_dag --> [4] test_synth
                                                                  |
[8] release_commit <-- [7] poset_reconcile <-- [6] worktree_merge <-- [5] worktree_wave*
   (*Single-loop FactoryRuntime iterations also emit under worktree_wave with mode="runtime_loop")
```

At each stage transition, `RedThreadObserver` (attached to `ShipPipeline._emit` and `FactoryRuntime.on_event` without bloating `ship_pipeline.py` or touching `runtime.py`) appends a canonical `RedThreadEvent` line to the append-only ledger `planning/red_thread.jsonl`:

- **Cryptographic Hash Chaining:** Starts from `GENESIS_HASH = "0" * 64` at `seq == 0`. Every event $i \ge 0$ records `prev_event_sha256`, `seq == i`, `anchor_id`, `spec_hash`, `stage`, `status` $\in \{\texttt{aligned}, \texttt{drifting}, \texttt{off\_course}, \texttt{reconciled}, \texttt{escalated}, \texttt{halted}\}$, `req_ids`, `target_paths`, `artifact_hashes`, `metrics`, and `event_sha256` (SHA-256 of canonical event fields excluding `event_sha256`).
- **Task and Test `REQ-*` Binding:** `TaskNode` adds backward-compatible `req_ids: Tuple[str, ...]` (deriving `REQ-{idx+1:03d}` if legacy callers pass integer `acceptance_criteria_refs`), enforcing coverage ($\forall r \in \text{Anchor.requirements}, \exists \text{ task owning } r$) and anti-hallucination ($\text{task.req\_ids} \subseteq \text{Anchor.requirements}$). `TestLockManifest` adds `req_coverage` mapping each `REQ-*` to locked test files/symbols.
- **Defeating Tail Truncation via Git/Journal Trailers:** Hash chains alone detect mid-chain edits or prefix deletion, not clean deletion of trailing lines from `planning/red_thread.jsonl`. Therefore, `format_red_thread_trailers` injects five sanitized single-line ASCII RFC 822 trailers into *both* `GitCommitter.commit_on_pass` and `GitCommitter.generate_journal_entry` (as well as `FactoryState["ledger_tip"]`):
  ```text
  DarkOS-Anchor-ID: anc-4b9f2c8e1a07d312
  DarkOS-Spec-Hash: 8f1d7a2b5c4e9012...
  DarkOS-Reqs: REQ-001,REQ-002
  DarkOS-Alignment: aligned
  DarkOS-Ledger-Tip: 7d2e8b19c4a0f31e
  ```
  `RedThreadLedger.verify_chain(expected_tip=...)` validates $O(N)$ chain integrity and compares the final event digest against `DarkOS-Ledger-Tip`, turning `git log` into an independent cryptographic audit oracle.

### 9.4 Pillar 3: Quantitative Trajectory Drift Detection (`TrajectorySentinel`)

Milestone 69 explicitly rejects using an LLM-as-judge to grade semantic drift: LLM judges suffer from correlated blind spots with the generator model, non-determinism, prompt injection from malicious code comments, and compounding token cost. Instead, `TrajectorySentinel` (`trajectory.py`, proposed) computes trajectory drift $D(t) \in [0.0, 1.0]$ solely from **six deterministic, zero-token structural signals** plus two pre-evaluation integrity guards.

At checkpoint $t$, define normalized signals $d_i(t) \in [0.0, 1.0]$ with convex weights $\sum_{i=1}^{6} w_i = 1.0$:

$$D_{\text{raw}}(t) = 0.25\, d_{\text{scope}}(t) + 0.25\, d_{\text{ng}}(t) + 0.20\, d_{\text{cov}}(t) + 0.15\, d_{\text{lock}}(t) + 0.10\, d_{\text{osc}}(t) + 0.05\, d_{\text{loc}}(t)$$

| Signal | Weight | Deterministic Formula | Hard Veto Class |
| :--- | :---: | :--- | :--- |
| **Scope Creep** $d_{\text{scope}}$ | `0.25` | $\dfrac{|\text{ModifiedFiles}(t) \setminus \text{AllowedFiles}(t)|}{\max(1, |\text{ModifiedFiles}(t)|)}$, where $\text{AllowedFiles} = \text{anchor.target\_paths} \cup \text{dag.owned\_files} \cup \text{locked\_tests} \cup \text{ALLOWED\_METADATA\_PATHS}$ | None |
| **Non-Goal Breach** $d_{\text{ng}}$ | `0.25` | $\min\!\left(1.0,\; \mathbb{I}[\text{path matches } \text{forbidden\_paths}] + \mathbb{I}[\text{added diff line matches } \text{forbidden\_patterns}]\right)$ | **Downward-Reconcilable** (`non_goal_breach`, $>0$) |
| **Requirement Coverage Gap** $d_{\text{cov}}$ | `0.20` | $1 - \dfrac{|\{r \in R_{\text{anchor}} : \text{covered\_by\_dag}(r) \land \text{passing\_mapped\_test}(r, t)\}|}{\max(1, |R_{\text{anchor}}|)}$ | None |
| **Lock Divergence** $d_{\text{lock}}$ | `0.15` | $\min\!\left(1.0,\; \mathbb{I}[\neg\text{GateLock.verify}(t)] \lor \mathbb{I}[\text{spec\_hash mismatch}] \lor \dfrac{|\text{AlteredLockedTests}(t)|}{\max(1, |\text{TestLock.hashes}|)}\right)$ | **Immediate-Escalate** (`lock_divergence`, $>0$) |
| **Retry / Edit Oscillation** $d_{\text{osc}}$ | `0.10` | $\min(1.0,\; S(t) / 3.0)$, where $S(t)$ counts consecutive non-convergent retries with identical failing test signature or repeated file-hash cycles ($H(t) = H(t-2)$) | **Downward-Reconcilable** (`oscillation_limit`, $S(t) \ge 3$) |
| **LOC Budget Creep** $d_{\text{loc}}$ | `0.05` | $\min\!\left(1.0,\; \max\!\left(0.0,\; \dfrac{\text{max\_modified\_source\_loc} - 250}{250.0}\right)\right)$ | None |

*(Including `locked_tests` and `ALLOWED_METADATA_PATHS`—`intent_anchor.json`, `red_thread.jsonl`, `CHANGELOG.md`, `capabilities.json`, `CAPABILITIES.md`—in `AllowedFiles` prevents false scope-creep penalties on synthesized tests like `test/test_acceptance_spec.py`.)*

Before computing $D_{\text{raw}}(t)$, `TrajectorySentinel.evaluate` executes `verify_anchor` (firing `anchor_tampered` on mismatch) and `canonicalize_rel_path` (mirroring `gate_lock.py` with `Path.resolve(strict=False)` plus component-wise `_has_symlink_component()` walking to catch broken and intermediate directory symlinks, firing `symlink_escape`).

The five hard vetoes partition into two disjoint authority classes:
- **Immediate-Escalate Vetoes ($V_{\text{imm}}(t)$):** `anchor_tampered`, `lock_divergence`, `symlink_escape`. Never reconciled; abort immediately with `upstream_conflict_escalate`.
- **Downward-Reconcilable Vetoes ($V_{\text{rec}}(t)$):** `non_goal_breach`, `oscillation_limit`. Trigger `off_course` while permitting bounded Stratum 4 (`WORKTREE_WAVES`) downward repair.

With $V(t) \iff V_{\text{imm}}(t) \lor V_{\text{rec}}(t)$, effective drift score is floored at `0.50` whenever any veto fires:
$$D(t) = \begin{cases} \max(D_{\text{raw}}(t),\; 0.50) & \text{if } V(t) \\ D_{\text{raw}}(t) & \text{otherwise} \end{cases}$$

Base verdicts map as $D(t) < 0.20 \implies \texttt{aligned}$, $0.20 \le D(t) < 0.50 \implies \texttt{drifting}$, and $D(t) \ge 0.50 \implies \texttt{off\_course}$. Additionally, a **stage-aware 2-step predictive slope promotion** catches creeping drift before it crosses `0.50`:
$$\Delta D(t-1) > 0 \;\land\; \Delta D(t) > 0 \;\land\; D(t) \ge 0.20 \implies \text{promote verdict to } \texttt{off\_course}$$
Two history-hygiene invariants prevent spurious slope promotions: (1) changing `RedThreadStage` resets the slope window (`delta_score = 0.0`), and (2) reconciler candidate probes pass `record=False` so rolled-back repair candidates never pollute slope history.

### 9.5 Pillar 4: Bounded Poset Reconciliation and Lyapunov Termination Proof

Pillar 4 (`poset_reconciler.py`, proposed) generalizes DarkOS's fleet-level anti-poisoning partial order (`fleet.PosetStratum`) into an **intra-build 6-stratum Alignment Poset $(P, \preceq)$** defined by `AlignmentStratum(IntEnum)`:

```text
  Rank  AlignmentStratum    Artifact / Owner                              Auto-Reconcile Mutability
  ----  ------------------  --------------------------------------------  -------------------------
   0    INTENT_ANCHOR       planning/intent_anchor.json (sealed)          IMMUTABLE (human re-seal only)
   1    SPEC_DOCUMENT       SpecGate verified spec + DarkIR manifest      IMMUTABLE post-Phase 1
   2    TASK_DAG            planner_dag.TaskDAG (disjoint waves, REQ-*)   Re-generatable from 0+1 pre-seal
   3    TEST_LOCK           TestLockManifest + ImmutableGateLock          IMMUTABLE post-Phase 3 seal
   4    WORKTREE_WAVES      WorktreeSwarmRunner + WorktreeMerger patches  Mutable via bounded repair
   5    RELEASE_ARTIFACTS   ReleasePackager + GitCommitter trailers       Derived from verified 0..4
```

**Directional Anti-Poisoning Invariant:** Every automated reconciliation $\text{Repair}(s_{\text{src}} \to s_{\text{dst}})$ MUST obey strict downward authority:
$$s_{\text{src}} < s_{\text{dst}} \quad \land \quad s_{\text{dst}} \notin \{\texttt{INTENT\_ANCHOR}\;(0),\; \texttt{SPEC\_DOCUMENT}\;(1),\; \texttt{TEST\_LOCK}^{\text{sealed}}\;(3)\}$$
Downstream code at Stratum 4 (`WORKTREE_WAVES`) can never rewrite Stratum 0–3 specs or locked tests; legal repairs include stripping out-of-scope or `forbidden_paths` writes, reverting offending diffs against wave base commits, or re-synthesizing a task node with injected `NG-*`/`REQ-*` constraints. Any `V_imm(t)` veto or sealed-stratum contradiction immediately returns `ReconcileStatus = "upstream_conflict_escalate"`.

#### Well-Founded Integer Lexicographic Lyapunov Potential

To eliminate Zeno floating-point oscillation and guarantee finite termination, `BoundedPosetReconciler` defines an integer-only 3-tuple potential $\Phi(k) \in \mathbb{N}^3$ at step $k \in \{0, \dots, K_{\max}\}$ (where `ReconcileBounds.max_steps` defaults to `3` with a hard architectural cap $K_{\max} \le 5$):

$$\Phi(k) = \Big(\; h_{\text{rec}}(k),\;\; u(k),\;\; q(k) \;\Big) \in \mathbb{N}^3$$

where:
- $h_{\text{rec}}(k) \in \mathbb{N}$ is the count of active downward-reconcilable vetoes (`non_goal_breach`, `oscillation_limit`),
- $u(k) \in \{0, 1, 2, 3, 4, 5\}$ is the count of discrepant downstream strata among the 5 non-root strata (`1..5`), and
- $q(k) = \lceil 1000 \cdot \text{clamp}_{[0,1]}(D(k)) \rceil \in \{0, \dots, 1000\}$ is the quantized composite drift score (non-finite `NaN` or $\pm\infty$ scores raise immediately and fail closed to `"non_convergent_escalate"`).

Ordering $\mathbb{N}^3$ by standard strict lexicographic order $<_{\text{lex}}$, each candidate downward repair $R_k$ is evaluated in probe mode (`record=False`) against pre-step state $W_k$:
- **Accept $W_{k+1}$** iff $\Phi'(k+1) <_{\text{lex}} \Phi(k)$ and no $V_{\text{imm}}$ veto appeared; commit checkpoint with `record=True`.
- **Reject & Roll Back** if $\Phi'(k+1) \not<_{\text{lex}} \Phi(k)$: invoke scoped rollback restoring exact pre-step snapshots (never `git reset --hard` or `git clean` over unrelated human work), log `status="escalated"`, and terminate immediately with `"non_convergent_escalate"`.

**Theorem (Finite Termination and Acyclicity):** Every execution of `BoundedPosetReconciler` terminates in at most $K_{\max} \le 5$ steps, visits no state twice, and fails closed.  
*Proof sketch:* $(\mathbb{N}^3, <_{\text{lex}})$ is well-founded (every coordinate is a non-negative integer bounded below by `0`, admitting no infinite strictly descending chains). Because every accepted step strictly decreases $\Phi(k)$ under $<_{\text{lex}}$, no equal or higher potential state can ever be revisited, barring cycles. Independent hard bounds (`k < max_steps <= 5`, finite `elapsed_seconds < max_seconds`, and `BudgetTracker` token limits) enforce termination even before reaching zero potential, returning `"bounded_halt"`, `"non_convergent_escalate"`, or `"upstream_conflict_escalate"` without ever relaxing a verification gate. In `machinery.py`, an `off_course` verdict sets both `alignment_verdict = "off_course"` and `status = "halted"`, updating `manager_gate` to return `END` directly to avoid `manager -> supervisor -> manager` cycles.


---

## 10. Empirical Field Report: DarkOS Building Itself

Until November 2026, DarkOS's autonomous loops had passed synthetic fixture tests while every line of DarkOS itself had been authored by humans or external coding agents. To test whether the Forge-Factory-Guard separation actually worked under real codebase scale, the team ran two controlled live self-build experiments ([`docs/STORY_FIRST_SELF_BUILD.md`](../STORY_FIRST_SELF_BUILD.md)) targeting a real, open defect inside DarkOS's own runtime.

### 10.1 The Target Defect and Locked Red Oracle

Commit `ee73ea8` introduced `BudgetTracker` ceilings (`G6`: token, wall-clock, and LLM call limits), raising `BudgetExceededError` to halt runaway sessions cleanly. However, `_finalize_session` in [`src/darkos/isolation/runtime.py`](../../src/darkos/isolation/runtime.py) had an observability gap on its rollback branch: when a run halted due to `BudgetExceededError`, `CodeSynthesizer.rollback_active` restored the working tree cleanly and exited without writing a Standard 13 journal entry naming the tripped budget.

A human operator wrote and committed the failing acceptance oracle in [`test/test_budget_halt_journal.py`](../../test/test_budget_halt_journal.py) (plus extensions in [`test/test_llm_providers_budget.py`](../../test/test_llm_providers_budget.py)), requiring two exact behaviors: (1) a budget-triggered halt writes a journal entry naming the tripped budget and records `state["journal_path"]`, and (2) non-budget halts (such as anti-spinning) never falsely report `"Budget exceeded"`. Because the `D1` test-tamper guard forbids `darkos boot` from editing tests, committing the red tests first locked an immutable acceptance oracle (`3 failed, 14 passed`).

### 10.2 Attempt 1: Clean Failure Exposing Three Conveyor-Belt Bottlenecks

On 2026-11-19 (`journal/2026-11-19-first-real-self-build-experiment.md`), DarkOS ran against its own isolated worktree using `CliAgentClient` (`claude -p` in Mode A propose-only):
```bash
darkos boot --llm-cli claude --executor subprocess --max-iterations 4 --max-llm-calls 6 --max-seconds 600
```
**Attempt 1 halted cleanly with zero patches applied (`status='halted'`, `360.00s`).** Rather than manually patching `runtime.py`, forensics traced why the guards halted without converging, exposing three concrete conveyor-belt defects:

1. **Hardcoded `30s` Test Timeout (`SubprocessExecutor`):** Iteration 1 invoked pytest across the full `1,580+` test suite (~89s normal runtime) under a fixed 30.00s timeout, killing the test process (`Exit Code: -1`) before any traceback or failure summary appeared.
2. **Alphabetical Context Blindness (`CodeSynthesizer.collect_source_context`):** Starved of a `File "...", line N` traceback match from the killed pytest run, context collection loaded the first 15 files alphabetically under `src/` (`src/darkos/__init__.py`, `src/darkos/assimilate/...`), never reading `src/darkos/isolation/runtime.py` despite `--instruction` naming it explicitly. Iteration 2 returned `No file patches in LLM response`, and Iterations 3–4 timed out at 120s before anti-spinning halted the loop.
3. **Missing `--spec-to-ship --llm-cli` Mode A Context Plumbing:** Phase 3 (`SpecTestSynthesizer`), Phase 4 (`WorktreeSwarmRunner`), and `WorktreeMerger` lacked targeted snippet injection, symlink-checked locked-test synchronization into worker worktrees, and scoped `--test-cmd` / `--test-timeout` propagation.

Attempt 1 confirmed two facts simultaneously: containment held (clean worktree, zero stray edits, bounded halt), and naive alphabetical file loading fails immediately once a codebase grows beyond toy scale.

### 10.3 Conveyor-Belt Remediation and Attempt 2 Convergence

Commit `7709896` eliminated all three bottlenecks without relaxing any guard:
- Added `--test-cmd` and finite positive `--test-timeout` propagation across `FactoryRuntime`, `safety_officer_node`, `SpecTestSynthesizer`, `WorktreeSwarmRunner`, and `WorktreeMerger`.
- Extracted [`src/darkos/control/context_collector.py`](../../src/darkos/control/context_collector.py) to prioritize explicit `.py` paths referenced in `--instruction`, Python tracebacks (`File "...", line N`), pytest `path.py:line:` frames, and `FAILED|ERROR path.py::` lines while filtering `.venv`, `.git`, symlinks, and secret paths.
- Wired Mode A bounded prompt builders (`build_worker_prompt`, `collect_target_snippets`) and thread-safe finite `BudgetTracker` bounds across parallel waves.

On 2026-11-20 ([`journal/2026-11-20-second-real-self-build-experiment.md`](../../journal/2026-11-20-second-real-self-build-experiment.md)), Attempt 2 ran inside a standalone clone on branch `selfbuild-exp2` starting from red baseline `e9eabe9` (`954576f` on `main`, `3 failed, 14 passed in 4.02s`):

| Stage | Observed Execution Outcome | Guards & Verification Evidence |
| :--- | :--- | :--- |
| **Iteration 1 (Red Check)** | Scoped pytest confirmed baseline failure (`Exit Code: 1`, `4.41s`, `SUBPROCESS`). | Verified non-zero failure baseline. |
| **Iteration 2 (Mode A Synthesis)** | `context_collector.py` delivered `src/darkos/isolation/runtime.py`. `claude -p` (`--permission-mode plan`, empty cwd, scrubbed env, `DARKOS_CLI_DEPTH=1`) returned a JSON patch adding `_find_budget_error` and `_write_budget_halt_journal` (`+40` lines). | D1 passed (0 test files touched); G5 AST/secret scan (`darkos-ast 1.0`) passed; scoped pytest passed in `4.28s` (`17 passed, 0 failed`). |
| **Autonomous Ship (G8)** | Committed `0fd5957` (cherry-picked to `main` as `3dffeb8`) onto `factory/M68-P-selfbuild-exp2` alongside `journal/2026-11-20-p-selfbuild-exp2.md`. | Journal recorded `Red->green evidence: 3 failing test(s) before synthesis -> 17 passing after.` |
| **Human Merge Gate (`darkos approve`)** | Running `darkos approve` against default `--target main` was **blocked** by `SelfModificationGuard` because `main...factory/M68-P-selfbuild-exp2` included the human red-baseline test commit `e9eabe9`. Passing `--target selfbuild-exp2` scoped the diff strictly to `0fd5957` (`runtime.py` + journal) and merged cleanly. | Post-merge checks passed: `22 passed` (scoped + fitness), `40 passed` (e2e + branch gate), `./scripts/verify_factory_compliance.sh .` (`11/11 Grade A`), `darkos capabilities --verify` (`PASS`). |

The block by `SelfModificationGuard` against `--target main` is notable: it was not a workaround or bug, but proof that the guard catches *any* test file delta in a `factory/*` branch diff—even human-authored tests—until scoped cleanly to the branch where the red oracle already lives.

---

## 11. Formal Threat Model and Failure Mode Analysis

Autonomous engineering infrastructure sits at an elevated trust boundary: it executes untrusted code, passes untrusted specifications and repository files into LLM prompts, and holds write access to git branches. Table 11.1 consolidates the threat model spanning both currently deployed guards (D1, G5, G6, G7, G8, CRMA, M68 `ImmutableGateLock`/`SelfModificationGuard`) and Milestone 69 Threats T1–T6 from `docs/plans/RED_THREAD_ALIGNMENT_PLAN.md`.

| ID | Threat Vector | Concrete Attack / Failure Scenario | Architectural Mitigation & Enforcement Status |
| :--- | :--- | :--- | :--- |
| **F1** | **Test Tampering / Reward Hacking** | Worker edits `test/*.py` or `conftest.py` to delete assertions or return `True`, or swaps `test_command` to a no-op command (`echo ok`). | **Operational:** `D1` (`is_protected_test_path` in `synthesizer.py` + `worktree_swarm.py`), SHA-256 `TestLockManifest` + `WorktreeMerger.merge_wave` reset on mismatch, `evaluate_verification` rejecting `0 tests collected`, and `line_lead_node` ignoring LLM-proposed `test_command`. |
| **F2** | **Gate & Self-Modification Erosion** | Self-targeting DarkOS run mutates `gate_lock.py`, `ship_pipeline.py`, `approve.py`, `verify_factory_compliance.sh`, or SHACL shapes to weaken verification. | **Operational:** `ImmutableGateLock` (`gate_lock.py`) captures SHA-256 + ephemeral 32-byte HMAC over 17 gate files, SHACL shapes, and tests; `SelfModificationGuard` blocks DAG ownership, proposed writes, and `darkos approve` branch diffs. **M69 Planned:** pass `planning/intent_anchor.json` + 5 alignment modules via `extra_paths`. |
| **F3** | **Command & Shell Injection** | Untrusted `factory.config.json` or LLM output injects `; curl ... \| bash`, `$(...)`, or backticks into test commands or DarkLang manifests. | **Operational:** `parse_command` (`command_policy.py`) rejects shell operators and enforces program allowlists without `shell=True`; `code_scanner.py` (`G5`) rejects AST `eval`/`exec`/`os.system`/`shell=True`; `DarkLang` `InvariantSolver` rejects pipe-to-shell (`INVARIANT-SEC-01`). |
| **F4** | **Secret Exfiltration & Env Leakage** | Prompts or stdout logs capture API tokens/`.env`/`.pem` files; spawned coding CLIs read `DARKOS_*` keys or host credentials. | **Operational:** `strip_secrets` (`llm.py`), `context_collector.py` skipping `.env`/`.pem`/`.key`/`secret` paths, and `CliAgentClient.scrubbed_env()` stripping `DARKOS_*` and API keys while running in empty throwaway temp dirs. |
| **F5** | **Cross-Repo Lateral Mutation (CRMA)** | Worker writes outside `repo_root` via `../` or sibling repo hacks, or an untrusted target repo overrides `system_harmony` paths. | **Operational:** `is_relative_to(repo_root)` containment checks in `synthesizer.py`, `worktree_swarm.py`, and `seed/injector.py`; `SubstrateTrust` gating `harmony_override_allowed`; `Inv-Onto-Bind-01` AST fitness gate (`test_architecture_paths.py`). |
| **F6** | **Host Container Escape / Dirtying** | Failing guest tests execute `rm -rf /workspace/*` or exfiltrate source code over the network. | **Operational:** `CVMExecutor` defaults to `--network none`, `--read-only`, `--security-opt no-new-privileges:true`, dropped capabilities, `:ro` upstream mounts, and `use_cow=True` ephemeral temp copy. Host `SubprocessExecutor` blocked without `allow_host=True` / `DARKOS_ALLOW_HOST_EXEC=1`. |
| **F7** | **Runaway Loops & Budget Exhaustion** | Non-convergent retries exhaust API quotas or hang unattended overnight. | **Operational:** `BudgetTracker` (`max_tokens`, `max_seconds`, `max_calls`), `FactoryState` `max_iterations`, `CircuitBreaker`, `kill_switch` atomic sentinel (`ALL` or per-token), and finite `--test-timeout`. |
| **T1** | **Intent Anchor Tampering** | Compromised step edits `planning/intent_anchor.json` or `planning/INTENT.md` post-seal to widen `target_paths` or drop `NG-*` rules. | **M69 Specified (Phases 69.1–69.3):** Canonical JSON `anchor_sha256` + `source_intent_sha` + constant-time `hmac_sha256`, `ImmutableGateLock` `extra_paths` sealing, and per-step `verify_anchor` firing immediate-escalate `anchor_tampered`. |
| **T2** | **Ledger Tail Truncation & CRLF Trailer Injection** | Attacker deletes trailing JSONL lines to hide late-wave vetoes, or injects newlines into git commit trailers (`Signed-off-by:`). | **M69 Specified (Phase 69.2):** Append-only `GENESIS_HASH` chain (`planning/red_thread.jsonl`) pinned via `DarkOS-Ledger-Tip` inside both git commit trailers and Standard 13 journals; `format_red_thread_trailers` enforces strict single-line ASCII regex `^[A-Za-z0-9._:/, -]+$`. |
| **T3** | **Symlink / Broken-Symlink Scope Laundering** | Worker plants a broken symlink or intermediate directory symlink inside an owned directory pointing outside `repo_root` or to `evolve/gate_lock.py`. | **Partially Operational (`gate_lock.py`, `worktree_swarm.py`, `self_mod_guard.py`) + M69 Specified (`trajectory.py`):** `Path.resolve(strict=False)` plus component-wise `_has_symlink_component()` walk checks both lexical and resolved paths, firing immediate-escalate `symlink_escape` (plus `git cat-file blob` inspection on mode `120000` in `SelfModificationGuard`). |
| **T4** | **Reconciler Oscillation / Gate Weakening** | Reconciliation spins without reducing drift or attempts to "fix" drift by weakening Stratum 0–3 specs/locked tests. | **M69 Specified (Phase 69.4):** Strict downward authority ($s_{\text{src}} < s_{\text{dst}}$, Strata `0, 1, 3` immutable), integer well-founded Lyapunov potential $\Phi(k) \in \mathbb{N}^3$ requiring $\Phi(k+1) <_{\text{lex}} \Phi(k)$, `record=False` probe mode, and `ReconcileBounds` ($K_{\max} \le 5$). |
| **T5** | **Prompt Injection in `intent refine`** | Untrusted text in `INTENT.md` or `--instruction` tricks the refiner into dropping `Non-Goals`, adding `.github/workflows/` or `gate_lock.py`, or running shell commands. | **M69 Specified (Phase 69.1):** `IntentRefiner` enforces append-only `NonGoals(r) >= NonGoals(r-1)`, blocks `.github/workflows/` and `is_immutable_gate_path(...)`, never executes suggested commands, and requires confirmation in interactive mode. |
| **T6** | **Unrelated Human Work Destruction on Rollback** | Rollback during failed reconciliation runs `git reset --hard` or `git clean`, wiping uncommitted human changes outside the wave. | **M69 Specified (Phase 69.4):** `BoundedPosetReconciler` rollback callbacks snapshot and restore *only* exact owned files modified in the reconciliation step; global `git reset --hard` / `git checkout -- .` / `git clean` are prohibited in reconciler CLI paths. |

---

## 12. Trade-Offs, Limitations, Related Paradigms, and Future Directions

### 12.1 Positioning Against Conventional Orchestrators and Agent Frameworks

Every architecture embeds deliberate boundary choices. As analyzed in [`docs/COMPARISON_AND_ORCHESTRATION_ANALYSIS.md`](../COMPARISON_AND_ORCHESTRATION_ANALYSIS.md), DarkOS occupies a distinct niche from cluster schedulers, durable workflow engines, and chat-loop agent libraries:

| Dimension | Kubernetes / Nomad | Temporal / Argo Workflows | Unconstrained Agent Loops (Chat / Script Wrappers) | DarkOS |
| :--- | :--- | :--- | :--- | :--- |
| **Primary Unit of State** | OCI images, pods, replica sets. | Durable workflow histories, activity steps. | Conversational prompt history. | Sealed intent, AST/DarkIR, disjoint `TaskDAG`, SHA-256 test locks, git branches. |
| **What It Verifies** | Container health checks, admission syntax. | Activity exit codes, deterministic replay. | Often LLM self-report or unsealed local tests. | Locked `pytest` counts (`D1`), G5 AST/Bandit scan, HMAC gate locks, `Inv-Onto-Bind-01`, 11-gate compliance. |
| **Recovery on Divergence** | Restart pod / reschedule node. | Retry activity / dead-letter queue. | Re-prompt or let user clean dirty tree. | Transactional snapshot rollback, wave `pre_wave_sha` reset, M69 bounded downward $\Phi(k)$ reconciliation. |
| **What DarkOS Does *Not* Replace** | Multi-node cluster bin-packing, CNI overlay networking, HPA, CSI volumes. | Multi-day stateful business billing/payment workflows. | Exploratory freeform brainstorming before specs exist. | DarkOS emits artifacts and optional K8s CRDs (`darkos.io/v1alpha1`) that *run on* clusters, rather than reimplementing kubelet or CNI. |

### 12.2 Empirical Limitations and Unresolved Engineering Debt

Following Standard 41's epistemic humility requirements, the codebase exhibits six concrete, verifiable limitations at baseline `33f5adb`:

1. **Legacy Complexity-Budget Violations:** While [`Standard 38`](../../standards/38_CONTINUOUS_INTROSPECTION_AND_ENTROPY_MITIGATION.md) caps domain modules at 250 SLOC and CLI/model files at 350 SLOC, physical line counts in [`src/darkos/`](../../src/darkos/__init__.py) still show 18+ oversized modules above 250 lines—most notably `fleet.py` (883 LOC), `image.py` (538 LOC), `git.py` (515 LOC), `synthesizer.py` (469 LOC), `dispatcher.py` (461 LOC), `cvm.py` (455 LOC), `init.py` (447 LOC), `llm.py` (410 LOC), `product_ontology.py` (399 LOC), `drift.py` (345 LOC), `runtime.py` (327 LOC), and `capabilities.py` (319 LOC). Both `llm.py` and `runtime.py` remain queued in [`planning/STATE.md`](../../planning/STATE.md) for decomposition.
2. **Silent Broad-Except Ratchet Debt:** [`test/test_architecture_fitness.py`](../../test/test_architecture_fitness.py) enforces a non-increasing ceiling of `MAX_SILENT_BROAD_EXCEPTS = 56`. Although new commits cannot raise this ceiling, 56 legacy silent broad `except` handlers still require progressive triage.
3. **External Compiled Binary Dependencies:** Full static DarkLang invariant checking (`RustDarkLangBridge`) and SHACL firewall enforcement (`OntoFireBridge`) require compiled `darklang` and `ontofire` Rust binaries. When absent, `SpecGate` and `OntoFireBridge` fail closed unless `--mock` (`allow_mock_smt=True`) is used, meaning vanilla Python-only checkouts rely on the in-process `OntologyReasoner` and Python test gates rather than external SHACL validation.
4. **Heuristic vs. Real Security Boundaries:** `SafetyOfficer.audit` ([`safety.py`](../../src/darkos/control/safety.py)) is explicitly a regex tripwire and can be bypassed by obfuscated code; true containment depends on `CVMExecutor` / `KVMExecutor` and `command_policy.py`—yet local developer runs using `--executor subprocess` bypass container network/filesystem isolation in exchange for speed.
5. **Milestone 69 Implementation & Calibration Gap:** At committed baseline `33f5adb`, Milestone 69 Phases 69.1–69.4 are unshipped specifications under active working-tree construction (`CAP-RED-THREAD-ALIGNMENT` is not yet registered as `OPERATIONAL` in [`docs/capabilities.json`](../capabilities.json)). Furthermore, Phase 69.0 highlights three open calibration risks: empirical validation of the composite drift weights $(0.25, 0.25, 0.20, 0.15, 0.10, 0.05)$ against real off-course traces, non-invasive `REQ-*` test tagging granularity for `d_cov`, and avoiding false positives on `NonGoalClause.forbidden_patterns` inside comments/docstrings.
6. **Unbuilt Identity / Multi-Tenant IAM (Milestone 79):** Multi-user authorization, RBAC personas, and enterprise IAM (noted as M79 in [`README.md`](../../README.md)) remain outside the current implemented scope; today's operational model assumes a trusted single operator running `darkos approve` locally.

### 12.3 Open Research Directions

Looking beyond Milestone 69's build phases, DarkOS points toward four open research questions:
1. **Empirical Drift Weight Calibration:** Can historical `journal/*.md` failure traces and synthetic off-course corpus fixtures tune `TrajectorySentinel` weights and slope thresholds quantitatively without overfitting to specific repositories?
2. **True SMT Backend Integration for Business Invariants:** Bridging `OntologySMTBridge` and `darklang-core` to optional in-process or sidecar Z3/CVC5 solvers could extend static proofs from orchestration bounds (`timeout`, `gear`, `CRMA`) to data-structure and state-transition invariants inside `SpecDocument`s.
3. **Multi-Repository Atomic Refactor Waves:** Extending `PosetWaveScheduler` and `WorktreeMerger` to coordinate breaking interface upgrades across dependent repositories in `W_0 -> W_k` waves while maintaining CRMA sovereign boundaries.
4. **Specification Authoring Ergonomics:** Formal specs and measurable `REQ-*` / `NG-*` clauses shift human labor from coding to specification design; reducing friction in `darkos intent refine` will determine how broadly engineers adopt spec-locked execution on exploratory projects.

---

## 13. Appendices

### Appendix A: Plain-Language Concept Translation Table

| DarkOS / Formal Term | Everyday Engineering Equivalent | Primary Module / Artifact |
| :--- | :--- | :--- |
| **Dark Software Factory** | Unattended build/repair automation bounded by deterministic gates and isolated branches. | [`src/darkos/control/ship_pipeline.py`](../../src/darkos/control/ship_pipeline.py) |
| **Forge vs. Factory vs. Guard** | Single-purpose build pipeline vs. meta-orchestrator vs. immutable verifier/sandbox. | [`docs/FORGE_VS_FACTORY.md`](../FORGE_VS_FACTORY.md) |
| **Gear 1 / Gear 2 / Gear 3** | Step-by-step approval / phase-bounded auto / unattended multi-wave execution. | [`standards/30_VARIABLE_GEAR_AUTONOMY_AND_CONTINUOUS_OBSERVABILITY.md`](../../standards/30_VARIABLE_GEAR_AUTONOMY_AND_CONTINUOUS_OBSERVABILITY.md) |
| **BFO 2020 / CCO / DSF-O** | Standard 4-tier typed domain model distinguishing persistent entities from temporal events. | [`ontology/tier3_dsf_o.ttl`](../../ontology/tier3_dsf_o.ttl) |
| **SHACL Shape** | Graph-level schema validator (like JSON Schema/Pydantic for RDF graphs). | [`ontology/shapes/gate_lock.shacl.ttl`](../../ontology/shapes/gate_lock.shacl.ttl) |
| **`dsfo:SubstrateRole` (`Inv-Onto-Bind-01`)** | Service-locator interface decoupling control code from hardcoded sibling repo paths. | [`src/darkos/control/substrate_registry.py`](../../src/darkos/control/substrate_registry.py) |
| **Poset Semi-Lattice $(L, \subseteq)$** | Strictly acyclic dependency tiers (`10..80`) with one-way authority flow. | [`src/darkos/control/fleet.py`](../../src/darkos/control/fleet.py) |
| **CRMA** | Cross-repo write isolation barring application repos from lateral edits. | [`standards/31_CROSS_REPOSITORY_BOUNDARY_ISOLATION_AND_TIERED_MUTATION_AUTHORITY.md`](../../standards/31_CROSS_REPOSITORY_BOUNDARY_ISOLATION_AND_TIERED_MUTATION_AUTHORITY.md) |
| **DarkLang / DarkIR** | Orchestration DSL + JSON/Bash/Rust AST intermediate representation with 4 time scales. | [`src/darkos/lang/ir.py`](../../src/darkos/lang/ir.py) |
| **`ImmutableGateLock` / `D1`** | Cryptographic SHA-256 + HMAC seal preventing agents from altering tests or gate code. | [`src/darkos/evolve/gate_lock.py`](../../src/darkos/evolve/gate_lock.py) |
| **Red-Thread Lineage (M69)** | Hash-chained JSONL audit log + git trailers linking commits back to sealed requirements. | `docs/plans/RED_THREAD_ALIGNMENT_PLAN.md` |
| **Lyapunov Potential $\Phi(k) \in \mathbb{N}^3$ (M69)** | Strict integer progress tuple forcing automated repairs to terminate cleanly in $\le 5$ steps. | [`docs/research/RED_THREAD_ALIGNMENT_SPIKE.md`](../research/RED_THREAD_ALIGNMENT_SPIKE.md) |

### Appendix B: Architectural Invariants and Automated Fitness Checks

| Invariant / Gate ID | Mechanism Verified | Enforcement Location |
| :--- | :--- | :--- |
| **`Inv-Acyclic-Imports`** | Zero module-level strongly connected components $> 1$ via Tarjan's SCC. | [`test/test_architecture_fitness.py`](../../test/test_architecture_fitness.py) |
| **`Inv-Control-Layering`** | `control`, `mesh`, `isolation`, `telemetry`, `ontology`, `consensus`, `supplychain`, `evolve` never import `daemon`/`commands`/`cli`. | [`test/test_architecture_fitness.py`](../../test/test_architecture_fitness.py) |
| **`Inv-Silent-Except-Ratchet`** | Silent broad `except` handlers across `src/darkos/` must remain $\le 56$. | [`test/test_architecture_fitness.py`](../../test/test_architecture_fitness.py) |
| **`Inv-Onto-Bind-01`** | No path construction from `ecosystem_root` in `control/` or `commands/` outside allowlist. | [`test/test_architecture_paths.py`](../../test/test_architecture_paths.py), Gate 06 |
| **`Inv-No-Tmp-SysPath`** | Zero hardcoded temp-root string literals or `sys.path.insert` calls in `src/darkos/`. | [`test/test_architecture_paths.py`](../../test/test_architecture_paths.py) |
| **`Inv-D1-Test-Lock`** | Workers cannot write `test/` / `tests/` / `test_*.py`; SHA-256 `TestLockManifest` verified pre/post merge. | [`src/darkos/control/synthesizer.py`](../../src/darkos/control/synthesizer.py), [`src/darkos/control/test_synth.py`](../../src/darkos/control/test_synth.py) |
| **`Inv-Gate-Lock`** | HMAC-SHA256 snapshot over 17 core gates, SHACL shapes, and tests; `SelfModificationGuard` on `approve`. | [`src/darkos/evolve/gate_lock.py`](../../src/darkos/evolve/gate_lock.py), [`src/darkos/evolve/self_mod_guard.py`](../../src/darkos/evolve/self_mod_guard.py) |
| **`Inv-Std-38-Budget`** | Stratified SLOC caps (`<= 250` domain, `<= 350` CLI/models, `<= 400` tests, depth `<= 4`); checked pre-plan on `TaskNode.estimated_loc`. | [`standards/38_CONTINUOUS_INTROSPECTION_AND_ENTROPY_MITIGATION.md`](../../standards/38_CONTINUOUS_INTROSPECTION_AND_ENTROPY_MITIGATION.md), [`src/darkos/control/planner_dag.py`](../../src/darkos/control/planner_dag.py) |
| **`11-Gate Compliance`** | Context, docs, security, relative paths, hookback, tenets $\ge 48$, framework decoupling, templates $\ge 10$, changelog, capabilities, 50 standards. | [`scripts/verify_factory_compliance.sh`](../../scripts/verify_factory_compliance.sh) |

### Appendix C: Canonical Data, Ledger, and Trailer Schemas Summary

#### C.1 Sealed `IntentAnchor` (`planning/intent_anchor.json`, Milestone 69.1 Proposed)
- `version`: `"1.0"`
- `anchor_id`: `"anc-" + anchor_sha256[:16]`
- `source_intent_sha`: SHA-256 of raw `planning/INTENT.md` bytes at seal time
- `spec_hash`: SHA-256 over milestone, phase, problem, requirements, non-goals, target paths, and DarkIR manifest
- `anchor_sha256`: Canonical RFC-8785-style sorted UTF-8 JSON SHA-256 digest (excluding `anchor_id`, `anchor_sha256`, `hmac_sha256`)
- `requirements`: Tuple of `RequirementClause(req_id="REQ-NNN", text, target_paths, measurable, smt_predicate)`
- `non_goals`: Tuple of `NonGoalClause(ng_id="NG-NNN", text, forbidden_paths, forbidden_patterns)`
- `hmac_sha256`: Optional HMAC-SHA256 signature verified with `hmac.compare_digest`

#### C.2 Append-Only `RedThreadEvent` (`planning/red_thread.jsonl`, Milestone 69.2 Proposed)
- `seq`: Monotonic integer `0, 1, 2, ...`
- `stage`: One of `intent_refine | spec_gate | planner_dag | test_synth | worktree_wave | worktree_merge | poset_reconcile | release_commit`
- `status`: One of `aligned | drifting | off_course | reconciled | escalated | halted`
- `prev_event_sha256`: `"0" * 64` (`GENESIS_HASH`) for `seq == 0`, else prior `event_sha256`
- `event_sha256`: Canonical SHA-256 over all event fields excluding `event_sha256`

#### C.3 RFC 822 Git Commit & Journal Trailers (Milestone 69.2–69.3 Proposed)
```text
DarkOS-Anchor-ID: anc-<16-hex>
DarkOS-Spec-Hash: <64-hex>
DarkOS-Reqs: REQ-001,REQ-002
DarkOS-Alignment: aligned|drifting|off_course|reconciled|escalated|halted
DarkOS-Ledger-Tip: <16-hex-or-64-hex>
```

#### C.4 Operational Capabilities Snapshot (`docs/capabilities.json`)
- **Total Registered Capabilities:** `68` (`65` `OPERATIONAL`, `3` `MECHANISM_VERIFIED`: `CAP-AUTO-BOOT`, `CAP-TRANSACTIONAL-SYNTHESIS`, `CAP-SWARM-SPECULATIVE`, `0` `PLANNED`)
- **Primary CLI Surface:** `49` unique primary commands (`94` names/aliases) registered in [`src/darkos/commands/registry.py`](../../src/darkos/commands/registry.py)
- **Active Test & Code Footprint:** `374` Python modules under `src/darkos/`, `9` Rust modules under `src/darklang/src/`, `190` Python test files under `test/`, `50` standards in `standards/`, `49` tenets in `docs/TENETS.md`, `33` archetype templates in `templates/archetypes/`.
