# Software Engineering Factory Instructions & Operating Standards

## Master Operating Directives for Dark Software Factories & Autonomous Systems Engineering

---

## 🏛️ Foundational Factory Tenets

1. **Lights-Out Operation, Earned per Domain:** Systems and software repositories are engineered so that autonomous, deterministic end-to-end execution is *possible*. Whether it is *permitted* is decided per domain by evidence (Tenet 50). Human **in-the-loop review** may be removed from a stage in a domain only after that domain has been promoted for that stage under the promotion protocol. Human **governance** is never optional: a named owner holds the charter, the policy, the thresholds, the halt right and the acceptance of residual risk.
2. **Persistent Context & Rapid Assimilation:** Every repository must maintain a standardized living context directory (`.planning/`) enabling any human or AI coding agent to assimilate purpose, architecture, state, and active tasks in $< 30$ seconds.
3. **Deterministic Quality & Warnings Ratchet:** Every repository must be reproducible, strictly typed and fully verified, with zero new warnings: each language's strictest practical setting (Rust `-D warnings`, Python ruff + mypy ratchet toward `--strict`), enforced by ratchet (§3.2).
4. **Mandatory Routine Testing Across All Tiers:** The factory must continuously execute **Unit, Integration, Functional (to the extent possible), and Security testing** as a routine operational discipline. Full test passes across all four dimensions are strictly required **prior to every git commit** and **before commencing or concluding major phase undertakings or architectural endeavors**. 100% of the *selected tier* must pass. Tests that need native binaries or external state carry the `native` or `drill` marker and skip with a reason when unavailable; `scripts/local_ci.sh` runs those tiers and fails if they were skipped there.
5. **Full Test Suites & Comprehensive Coverage:** Enforce the coverage floor (`fail_under` in `pyproject.toml`, currently 86%; target 90% statement and 85% branch, see §3.2), 100% grammar/axiom coverage, and property-based fuzzing across all domain invariants.
6. **Layered Verification with Declared Independence:** Every change passes (1) machine gates from the locked manifest, (2) a mandatory fresh-context review gate that checks the change against the specification and its acceptance criteria, not against the generator's reasoning, and (3) in promoted domains, a sampled human holistic audit each round. Every review records its independence: *model* (different family from the generator, where available), *context* (fresh, no generator transcript), *method* (spec-check, test-check, static analysis) and *evidence* (checks against requirements established separately from the implementation). Reviewers and gates are judged by their measured joint miss rate on seeded defects, not by their number.
7. **Evidence Before Assertions, Graded:** Every status claim carries an evidence grade: **E0** claimed only; **E1** built and its tests pass; **E2** exercised at least once on real work with a ledger record; **E3** operated repeatedly with rates. Roadmap items use `PLANNED | IMPLEMENTED (E1) | EXERCISED (E2) | OPERATED (E3) | SIMULATION | WITHDRAWN`; the word COMPLETED is not used. A capability may be OPERATIONAL only at E2 or better, and only if its `verification_command` passes in local CI. Simulations and prototypes are labelled as such everywhere they are named.
8. **Specification-First Development:** No multi-file feature or architectural change begins without a written specification, threat model, and milestone plan.
9. **CI Quota Conservation & Local-First Execution:** Conserve GitHub Actions CI minutes (free tier quota exhaustion avoidance). Execute all builds, linters, formatters, type checks, and test suites thoroughly in the local environment to 100% green before pushing branches or opening PRs. Pushing broken code, intermediate WIP commits, or speculative branches that trigger remote CI is strictly prohibited. Local does not mean self-reported: a merge into a protected branch needs a signed receipt for the exact tree, issued by a runner the gated agent cannot write to after full `scripts/local_ci.sh` passed (`docs/CI_RECEIPTS.md`; enforced by `darkos approve` for DarkOS itself, opt-in elsewhere).
10. **Living Synchronous Documentation:** Documentation is never an afterthought; code, architecture diagrams, user guides, replay playbooks, and state trackers evolve synchronously in the same commit.
11. **Bounded Intent & Explicit Scope Constraints:** All work must be strictly bounded by confirmed human intent (`INTENT.md`), unambiguous acceptance criteria, and quantitative constraints before code generation starts. The factory never executes without explicit scope boundaries.
12. **Indefinite Productive Work & Anti-Spinning Invariant:** The dark factory is authorized to operate autonomously and indefinitely *so long as* it is demonstrably producing productive, verified forward progress toward intent fulfillment (new passing tests, clean builds, valid refactoring deltas, verified artifacts). If wheel-spinning, circular error oscillation ($> 3$ retries), or non-convergent refactoring is detected, the factory must immediately halt, log an actionable blocker in `.planning/STATE.md`, and escalate for guidance.
13. **Capability Lattice Stratification & Monotonic DAG Invariant:** All repositories, subsystems, and swarm capabilities must map onto the 7-stratum bounded poset semi-lattice (L, ⊆) (Tier 10 Infrastructure/Utility $\to$ Tier 20 Logic $\to$ Tier 30 Knowledge Graph $\to$ Tier 40 Security/Governance $\to$ Tier 50 Swarm Skills $\to$ Tier 60 CLI Tooling $\to$ Tier 70 UI). Inter-system dependencies flow monotonically upwards, eliminating back-edge deadlocks and circular execution cycles.
14. **Preservation of Incidental Tooling & Process Archaeology:** All incidental tooling, scratch harnesses, telemetry probes, one-off parsers, ad-hoc migrators, diagnostic scripts, and simulation fixtures synthesized during an AI coding or engineering session must be permanently preserved (in `tools/incidental/`, `scripts/incidental/`, or `.planning/tooling/`). Even if not core product deliverables, tooling built in-step with the plans provides invaluable historical insights, reveals past failure modes and evolutionary logic, and powers future process archaeology and retrospection.
15. **Universal Process Journaling & Omnidirectional Knowledge Flow:** Every AI coding or engineering session must journal everything it does — changelog, intent rationale, discovery log, interesting thoughts, hypotheses, and creative ideas into `.planning/journal/` and `.planning/discoveries/`. This living narrative trail prevents loss of intellectual momentum and feeds sensory data into `feed-brain-gh`. Knowledge flows omnidirectionally (top-down, bottom-up, and lateral) across all tiers.
16. **Collective Intelligence Seeding & Ecosystem Convergence (`seed-brain-gh`):** Repositories do not exist in isolation. The factory uses `seed-brain-gh` to non-destructively and additively inject collective indexes, passive directives, cross-repository synergy pointers, and shared knowledge graphs into repositories, driving the entire fleet toward architectural harmony and continuous convergence.
17. **Sovereign Node Independence & Ambient DarkOS Awareness:** Repositories and codebases must continue to work 100% independently as self-contained sovereign software entities, while remaining ambiently wired and aware of DarkOS (or DarkFactory). Zero runtime lock-in or forced cluster daemons required to build, test, or run.
18. **Human Primacy, Made Operational:** Human decisions take precedence over machine decisions at all times. Concretely: (a) a human can halt any run, freeze merges and deployments, and demote any domain, and the factory cannot override or clear that act; (b) every human decision on factory work (approve, reject, escalation resolution, promotion, demotion) is recorded in the run ledger with a reason code; (c) promotion of a domain to a higher autonomy level requires a human signature on the updated assurance case; demotion never does.
19. **Dual-Audience Artifact Ergonomics:** Plans, workstreams, documentation, and artifacts must be crafted with equal excellence for both human engineers and AI agents. Write with whatever depth, structure, and clarity is required to satisfy this dual-audience goal.
20. **Variable-Gear Autonomy (Clocked to Lights-Out):** Autonomy is non-binary. Swarms can run freely in full lights-out mode or be clocked and cranked step-by-step at the choice of the human operator. Which gears are eligible depends on the domain's earned level (Tenet 50, Standard 30): Gear 3 only in domains promoted to Level 4 on every mandatory stage.
21. **Continuous Observability & Controllability:** The factory runs lights-out and automated, BUT must remain completely observable and controllable at all times through real-time telemetry cockpits (`darkos status`), transparent state trackers (`planning/STATE.md`), and instant emergency stop switches.
22. **Cross-Repository Boundary Isolation & Tiered Mutation Authority (CRMA):** In general, we try not to make changes in other repositories without VERY careful consideration and human approval. Repositories operate as sovereign isolated boundaries to prevent lateral regression and merge chaos. However, autonomous fleet operations depend on a strictly stratified layer of components possessing cross-repository capabilities: Read-only sensory ingestion (`feed-brain-gh`), additive anchor injection (`seed-brain-gh`), Skill Vault (`central_skills` - skill harvesting & distribution), and Constitutional Orchestration (`factory_instructions` / `darkos` - standards sync & hookback). All standard application and payload repositories (Tiers 20–70) are strictly prohibited from lateral writes into other repositories without explicit, interactive human review and approval.
23. **DarkOS Domain Language & Multi-Scale Execution IR:** The factory's intent-to-execution pipeline must be modeled and driven by a unified domain language (DarkLang) that is simultaneously declarative (invariants, intents, acceptance gates) and imperative (execution pipelines, repair loops, atomic tasks). Backed by a strongly typed Intermediate Representation (DarkIR), it provides human-observable readability, machine-deterministic compilation to low-level target runtimes, and native state tracking across all operational time-scales — from nano-scale atomic test/commit cycles to macro-scale multi-month autonomous initiatives.
24. **Modularity for Composability & Frictionless Assembly:** Be modular where it makes sense for composability. Tools, features, structures, and schemas must be broadly reusable and composable to the greatest extent possible without compromising intent fulfillment, clarity, or execution quality. Decompose into cohesive, orthogonal components designed for sharp composition.
25. **Pragmatic Polyglot Substrates ("Best Tool for the Job"):** Never dogmatically lock into a single language or runtime. Choose the best tool for the job based on quantitative engineering requirements — use Rust, Zig, or C when high speed, bare-metal memory safety, and standalone CLI binaries are required; use HTML5/Web standards for accessible visual interfaces; use Python for meta-orchestration and graph ingestion. Always evaluate operational implications before tool selection while keeping overall DarkOS principles in alignment.
26. **Adversarial Architectural Justification & Operational Defense:** Justify all decisions along two mandatory axes: (1) rock-solid, stable execution (stress-tested against failure modes, race conditions, and recovery behaviors), and (2) adversarial defense against critics (anticipating objections, documenting rejected alternatives, and defending trade-offs). Every justification must feed directly into materialized invariants, negative tests, and elevated system quality.
27. **System Inventory, Discovery & Pre-Ingestion Assimilation:** The Dark Software Factory must provide zero-dependency, non-destructive discovery and cataloging tools capable of running across any host operating system (macOS, Linux, containers) to scan, map, and classify software entities before assimilation. Discovery operates strictly as a read-only sensory probe. Automated execution on external host filesystems occurs exclusively at the explicit behest and authorization of the human operator.
28. **Pragmatic Tool Selection Freedom (Subject to Human Override):** You are free to choose the tool you see fit as best. Whether choosing Rust for high-performance zero-dependency CLI utilities, Python for meta-orchestration, or HTML/Web for portable accessible UI, tool selection is driven by quantitative fitness for the task, always subject to human operator review and override.
29. **Autonomous Tool Synthesis & Resource Economy:** You are free to write and synthesize new tools, scripts, diagnostic harnesses, and parsers as you see fit to accomplish your goals. Tool synthesis must remain strictly subject to token economy, intent boundaries, safety invariants, and zero runtime bloat.
30. **Proactive Technical Proposals & Cumulative ADR Trajectory:** Propose new ideas, optimizations, and hypotheses when discovered. Every decision that changes a gate, the sealed set, a public interface or contract, merge or release authority, or a domain's autonomy level is recorded in an ADR in `docs/adr/` before it takes effect. Other proposals go to `planning/proposals/`. Backfill ADRs for the decisions already taken: spec-to-ship pipeline (M67), gate lock (M68), red-thread ledger (M69), local-only CI (2026-10-14), approval gate (G8), Python/Rust split for DarkLang, kill-switch design (M73).
31. **Continuous Self-Introspection & Complexity Forecasting:** Systems must continuously measure and inspect their own internal architectural metrics—including logical lines of code (LOC), AST branching depth (> 4), function fan-in/fan-out, and module coupling. Complexity creep must be forecasted proactively before source files cross into monolithic territory ($\ge 250$ LOC or $>5$ disparate responsibilities).
32. **Automated Code Health & Complexity Self-Correction:** The Dark Software Factory operates as a closed-loop automated feedback system. When self-introspection telemetry detects architectural entropy, complexity budget violations, or structural bloat, the system must self-correct by generating autonomous refactoring plans, drafting Architecture Decision Records (ADRs in `docs/adr/`), and executing orthogonal decompositions per Standard 33. Self-correction and self-evolution never modify the **sealed set**: the verification gates listed in `ontology/normative/gate_set.json` and that manifest itself. Changes to it are human changes, made through an ADR and a signed commit. (PLANNED: a mandatory lock key held by a principal other than the factory's run user, and extension of the set to the evaluator, held-out pool, defect corpus, thresholds and ledger writer.)
33. **Primacy of Determinism:** Systems, compilers, code generators, and execution pipelines must favor determinism above all else. Given identical inputs, seeds, schemas, and AST states, system execution must produce bit-for-bit identical outputs, eliminating non-deterministic stochastic drift, race conditions, and transient flakiness.
34. **Absolute Reproducibility:** Every build, test run, verification gate, and synthesized artifact must be 100% reproducible across machines, clean worktrees, sandboxed containers (`cvm`), and temporal epochs. Dependencies, environment states, compiler toolchains, and execution sandboxes must be pinned, hermetic, and verifiable without reliance on ambient host mutations.
35. **Dual-Gate Introspection (Pre-Planning & Pre-Action):** Self-introspection is an active continuous gate, not a post-mortem. Autonomous swarms and compilers must evaluate complexity budgets, cognitive debt, and architectural invariants at two mandatory gates: (1) **Pre-Planning Introspection** (analyzing existing structure and forecasting impact before finalizing plans), and (2) **Pre-Action Introspection** (re-verifying complexity budgets and blast radius immediately before executing code mutations or tool invocations). If entropy or violations are detected at either gate, execution halts for decomposition or human escalation.
36. **Total Omnipresent Alignment, Coherence & Consistency:** Autonomous agents, compilers, swarms, and tools must maintain an uninterrupted, comprehensive understanding of the full body of DarkOS intent, principles, constitutional tenets, and architectural standards. This awareness is not a transient preamble; it must remain active and omnipresent at every stage, step, mutation, and tool invocation. All decisions, plans, generated code, and state transitions MUST remain strictly aligned, logically coherent, and architecturally consistent with the entire body of factory principles without drift or regression.
37. **GSD Decoupling & DarkOS Independence:** GSD (Get Shit Done) workflows and skills are strictly optional. They may be used for meta-level planning within this repository but MUST NEVER be embedded, hard-required, or interwoven into Dark Factory operations, DarkOS CLI scripts, or underlying architectural guts. DarkOS must operate flawlessly on entirely vanilla runtimes and environments. The `planning/` layout (PROJECT, ROADMAP, STATE, phases/) is a DarkOS-owned format specified in Standard 09; it is compatible with, but does not depend on, GSD tooling.
38. **Evidence-Based Verification & Toulmin Claim Validation:** Systems, autonomous swarms, coding agents, and engineers must remain strictly objective, direct, and factual. Never overstate progress, capability, or readiness with speculative, unverified, or hyperbolic claims. Every assertion regarding system state, architectural decisions, performance metrics, and test results MUST be factual, concise, and capable of standing up to formal Toulmin argumentation analysis (substantiated by empirical data/evidence, explicit warrants, backing, modal qualifiers, and conditions of rebuttal).
39. **Prototypical Template Isolation & Archetype Scaffolding (PTIA):** Bootstrapping scripts, CLI commands, and scaffolding engines must never embed operational source code, functional cores, test suites, or configuration files as multi-line heredocs or raw inline strings. Archetype source code must live as first-class, standalone, syntax-highlightable, testable `.template` files in designated archetype directories (`templates/archetypes/`). Scaffolding engines operate strictly as parameter projection and substitution systems (`{{PROJECT_NAME}}`, `{{SLUG}}`, etc.), ensuring full separation of orchestrator shell scripts from the functional code they instantiate.
40. **Universal Agent Agnosticism:** The Dark Factory, its skill ecosystem, scaffolding engines, and operational standards must remain completely agnostic to the underlying AI agent framework. Operational directives, prompt contracts, skills, and context structures must seamlessly interoperate with Google Antigravity (AGY), Claude Code, Pi, OpenCode, OpenAI Codex, Cursor, and any emerging agentic AI coding engine without proprietary lock-in.
41. **Cross-Platform Adaptability & Subsystem Interoperability:** All orchestration engines, bootstrapping scripts, and verification suites must operate seamlessly across Linux, macOS (Darwin), and Windows Subsystem for Linux (WSL) using strict POSIX standards and normalized paths. PowerShell (`.ps1`) shims serve as declarative placeholders for future Windows interoperability, while legacy Windows native execution remains out of scope.
42. **Replicators & Immutable Replay Logs:** Every repository bootstrapping, template projection, and intelligence seeding run must generate an immutable, fully replayable execution trace log and playbook (`REPLAY_PLAYBOOK.md` & `planning/replays/bootstrap_trace.json`). Any sovereign node or system state within the Dark Factory fleet must be capable of being deterministically replicated, replayed, and verified from its replay trace.
43. **Autonomous Appliance Packaging, First-Boot Initialization & Upstream Synchronization:** DarkOS provides deterministic packaging tooling to build hermetic container images (`darkos/cvm:latest`, `darkos/appliance:latest`) and bootable live ISO appliances (`darkos-cvm.iso`) pre-seeded with factory standards, archetypes, and skills. Upon first boot, the appliance autonomously scaffolds and verifies its local workspace, continuously acquires upstream updates without breaking sovereign state, and operates completely self-contained.
44. **Mandatory Pre-Commit Consolidated Changelog & Documentation Synchronization:** Every commit, phase transition, or release within the Dark Software Factory MUST maintain an up-to-date consolidated changelog in `docs/CHANGELOG.md`. Prior to staging and committing any git delta (`git commit`), autonomous agents and human engineers must inspect modified source code, assess documentation drift, update all impacted living documentation (`README.md`, `docs/HOW_TO_USE.md`, `docs/ARCHITECTURE.md`, `docs/PRODUCT_BROCHURE.md`), and record structured, reverse-chronological changelog entries detailing SemVer release tags, new features, behavioral changes, security hardening, and test execution logs.
45. **Continuous Capability Registry & Machine-Processable Manifest Synchronization:** Every Dark Software Factory repository must maintain a comprehensive, indexed, and line-level structured registry of its functional capabilities in both human-readable (`docs/CAPABILITIES.md`) and machine-processable (`docs/capabilities.json`) formats. Whenever capabilities are added, modified, verified, or deprecated, autonomous swarms and engineers must update this manifest synchronously within the same commit. External tools, agents, and orchestrators must be capable of programmatically querying and assimilating project capabilities (e.g. Docker container creation, ISO generation, KVM/CVM execution, language compilation, fleet synchronization) in under 5 seconds via `darkos capabilities` or structured JSON.
46. **Self-Improving Capability Convergence & Recursive Repository Manifestation:** Capability inquiries and audits must never remain passive, transient, or purely read-only inspections. Inquiring into capabilities across the Dark Factory hierarchy must actively trigger autonomous discovery, verification, and structural reconciliation of subordinate and assimilated repositories. Every node in the fleet must autonomously update its local `docs/capabilities.json` and `docs/CAPABILITIES.md` manifests to adhere to the standardized v2 schema, continuously elevating the entire ecosystem's self-discovery, feature mapping, self-documentation, and recursive introspection.
47. **Topology-Optimized Inter-Agent Communication & Ubiquitous Wire DSL:** Swarms of autonomous DarkAgents collaborating across processes, ephemeral containers, virtual machines, hypervisors, and distributed nodes must communicate via a unified, topology-adaptive Domain-Specific Language (DarkAgent-DSL). Transport selection must adapt dynamically to spatial and execution boundaries—favoring lockless shared memory and POSIX semaphores for co-located intra-process threads, Unix domain sockets (UDS) for intra-host container isolation, durable file-based mailboxes with POSIX locks for asynchronous boundary crossing, virtio-vsock/gRPC for hypervisor VM crossing, and QUIC/NATS for distributed networks.
48. **Universal Fast Python Toolchain & 'uv' Primacy:** Infrastructure, scaffolding engines, build pipelines, dependency resolvers, container sandboxes, and virtual environment provisioning throughout the Dark Software Factory MUST prioritize and use Astral `uv` (`uv venv`, `uv pip`, `uv run`) wherever possible. `uv` provides orders-of-magnitude faster environment creation, deterministic locked dependency resolution, and hermetic execution. If `uv` is unavailable in legacy, constrained, or offline bootstrap environments, systems must gracefully fall back to standard `virtualenv` or `python3 -m venv`, while maintaining continuous telemetry to upgrade to `uv` when possible.
49. **Quarantined External Ingestion, Quality Scoring & Intelligent Admission Gating:** External repository ingestion (such as sweeping user GitHub accounts or third-party organizations) MUST NEVER blindly admit uninspected code into the Dark Software Factory ecosystem or skill harvesting corpus. Ingested repositories must first land in an isolated, read-only quarantine staging area. Before admission into the active fleet or canonical skill harvest, each candidate repository must undergo an automated multi-dimensional scoring and grading audit across AST integrity, testing rigor, documentation clarity, buildability, security hygiene, and 9-domain ecosystem relevance. Repositories meeting strict admission thresholds (Grade A/B) are categorized and admitted; low-quality, incomplete, or vulnerable repositories are quarantined for remediation (Grade C) or rejected (Grade D/F).
50. **Autonomy Earned per Domain:** The factory's autonomy level is a claim about operation, stated per domain and per mandatory stage (intent and specification, planning, generation, verification, merge, release and deployment). A domain's level is the minimum over its mandatory stages. A stage rises only with exercised evidence (E2 or better) recorded in the run ledger; a capability that exists but is not on the normal path does not raise it. Promotion follows the round protocol: shadow before authority, thresholds sealed before each round, a human signature on the updated assurance case. Any breached safety performance indicator demotes the domain one stage automatically. Counts and averages of component maturity are reported separately and are never presented as a level.



---

## 📐 1. Spec-Driven Development (SDD) & Milestone Planning

### 1.1 Specification Lifecycle
Every major feature, refactor, or domain extension follows a 5-stage pipeline:
0. **Intent Ingestion, Socratic Alignment & Go-Ahead Order (`.planning/intent/`):** Capture user spark, conduct Socratic ambiguity resolution, and obtain explicit signed human **Go-Ahead Order** (`[ APPROVED_FOR_AUTONOMOUS_EXECUTION ]`). Once signed, the system transitions to 100% hands-off lights-out execution.
1. **Requirements Gathering & Ambiguity Elimination:** Identify stakeholders, invariants, domain boundaries, inputs, and outputs.
2. **Capability Mapping & Module Breakdown:** Decompose requirements into independently testable, decoupled slices.
3. **Formal Implementation Plan (`.planning/plans/YYYY-MM-DD-<name>.md`):**
   - User Intent & Background
   - Core Architecture & Data Structures (ADTs)
   - Step-by-Step Task Breakdown with review checkpoints
   - Invariants, Failure Modes & Threat Model
4. **Adversarial Plan Review:** Cross-examine edge cases, circular dependencies, performance bottlenecks, and breaking changes before writing code.

---

## 🏗️ 2. Repository Structure & Architectural Integrity

### 2.1 Standard Repository Anatomy
```
<repo-root>/
├── .planning/                  # Persistent Context & Operational Memory
│   ├── INTENT.md               # Master Intent Register & Go-Ahead tracker
│   ├── intent/                 # Raw human sparks, socratic Q&A, signed orders
│   ├── PROJECT.md              # Purpose, scope, personas, domain invariants
│   ├── ROADMAP.md              # Milestones, phase tracks, dependencies
│   ├── STATE.md                # Real-time operational state, active tasks, blockers
│   ├── codebase/               # Subsystem maps (ARCHITECTURE, DATA_FLOW, TESTING)
│   └── plans/                  # Historical & active milestone plans
├── src/ / lib/ / pkg/          # Core library and business logic
│   ├── AST / Model / Types     # Formal domain types, ADTs, and registries
│   ├── Parser / Ingest         # Syntax parsing, lexical analysis, validation
│   ├── IR / Compilation       # Intermediate Representation (decoupling layer)
│   ├── Linter / Verification   # Static analysis, graph DAG checks, rule validation
│   └── Emitters / Handlers     # Backend rendering views (pure decoupled sinks)
├── test/ / tests/              # Multi-tier verification suites
│   ├── unit/                   # Fast isolated unit tests
│   ├── property/               # Property-based & fuzzing tests (QuickCheck)
│   ├── integration/            # Multi-component & downstream compiler smoke tests
│   ├── functional/             # End-to-end workflow, CLI journey, and REPL tests
│   └── fixtures/ / examples/   # Real-world domain assets and schemas
├── docs/                       # Living documentation & architectural knowledge base
│   ├── ARCHITECTURE.md         # Architecture blueprint, diagrams, and security models
│   ├── HOW_TO_USE.md           # Comprehensive user, operator, and CLI manual
│   ├── PRODUCT_BROCHURE.md     # Product capabilities and comparative brochure
│   ├── CHANGELOG.md            # Consolidated master changelog
│   ├── CAPABILITIES.md         # Human-readable capabilities catalog
│   ├── capabilities.json       # Machine-processable capability manifest
│   ├── TENETS.md               # Foundational factory tenets index
│   ├── STANDARDS.md            # Core standards & directives catalog
│   └── superpowers/
│       ├── REPLAY_PLAYBOOK.md  # Master autonomous replay playbook
│       └── plans/              # Historical milestone plans & RFCs
├── scripts/                    # Automation scripts (packaging, init, compliance audit)
├── .security-reports/          # Version-controlled security scans & CVSS audits
├── README.md                   # Executive project overview, features, quickstart
└── Makefile / pyproject.toml   # Deterministic local build orchestration
```

### 2.2 Compiler & Domain Engine Decoupling Pattern
- **Frontend AST $\neq$ Backend Emitters:** Always introduce an Intermediate Representation (`ModelIR`). Frontend parsers populate the AST; the compiler transforms and validates the AST into an IR; backend emitters render target code purely from the IR.
- **Topological Sorting:** All hierarchical structures (classes, dependencies, inheritance) must be topologically sorted (`Data.Graph.topSort`) prior to emission to guarantee valid code ordering in target languages.
- **Identifier Sanitization:** Namespaces, colons, hyphens, and reserved keywords must be sanitized into legal identifier names across target languages.

---

## 🧪 3. Mandatory Routine Testing & Verification Architecture

### 3.1 The 4 Mandatory Testing Disciplines
Continuous routine operations must cover four distinct testing dimensions:

1. **Unit Testing:** Fast, isolated validation of individual grammar productions, parser combinators, AST node constructors, and pure helper algorithms ($< 2\text{s}$).
2. **Integration Testing:** Multi-component verification:
   - Pipeline data flow (Loader $\to$ Parser $\to$ Linter $\to$ ModelIR $\to$ Emitters).
   - Downstream compiler/validator syntax execution (Python `ast.parse`/`pydantic`, `javac`, `rustc`, `go vet`, Z3 SMT solver).
   - Property-based & fuzz testing (QuickCheck/Hypothesis) over 100+ randomized inputs per invariant.
3. **Functional Testing (to the extent possible):**
   - End-to-end user journeys and scenario simulations.
   - CLI executable subprocess driver tests (asserting exit codes, target artifacts, clean stdout/stderr).
   - Interactive REPL command evaluations and session replays.
4. **Security Testing & Vulnerability Hardening:**
   - Static analysis across all source files and shell scripts against OWASP Top 10 and CWE vectors.
   - Verification of zero command injection, zero pipe-to-shell, environment-driven secret handling, and deterministic resource closure.
   - CVSS 3.1 scoring maintaining **Grade A ($\ge 95/100$)** compliance.

### 3.2 Pre-Commit & Pre-Phase Verification Invariants
- **Routine Background Execution:** Tests run routinely throughout development cycles.
- **Mandatory Pre-Commit Gate:** No code may be committed to git (`git commit`) without a 100% local pass across Unit, Integration, Functional, and Security test suites.
- **Mandatory Pre-Phase / Major Endeavor Gate:** Transitioning between milestone phases, initiating major refactors, or publishing release packages requires full 4-tier verification and security audit sign-off.
- **Warnings ratchet:** Lint and type-check violations may never increase (`scripts/ci_ratchet.py`, baseline in `ci/ratchet-baseline.json`). The target is zero with `mypy --strict`; the current baseline is published by `darkos docs verify` and must fall each milestone.
- **Coverage floor:** The enforced floor is the `fail_under` value in `pyproject.toml` (currently 86%). The target is 90% statement and 85% branch. No document may state a coverage figure other than the generated one.

---

## 🔒 4. Security Scanning & Hardening Standards

### 4.1 Security Baseline & Target Bar
- **Target Bar:** Maintain **Grade A ($\ge$ 95/100)** security posture at all times.
- **Zero Insecure Patterns:**
  - **No Pipe-to-Shell:** Avoid `curl | sh` or `wget | bash`. Use `mktemp`, download to disk, verify integrity/signature, inspect, and execute.
  - **No Command Injection:** Never use shell string execution (`system()`, `callCommand`, `shell=True`). Use direct process execution with argument arrays (`System.Process.callProcess`, `subprocess.run(["cmd", "arg"])`).
  - **Environment-Driven Secrets:** Hardcoded passwords, tokens, API keys, or database credentials are strictly prohibited. Always read from environment variables with safe defaults (`os.getenv("VAR", default)`).
  - **Safe File & Resource Handling:** Always use context managers (`with open(...)`, `try-with-resources`) to prevent descriptor leaks.
  - **Injection Prevention in Generated Artifacts:** Sanitize and escape string literals, single quotes, backslashes, and identifiers when emitting queries (Cypher, SQL, SPARQL).

### 4.2 Security Scan & Reporting Procedure
1. Run static security evaluation across frontend, middleware, backend, and scripts.
2. Map all findings to OWASP Top 10 categories and compute CVSS 3.1 severity scores.
3. Commit timestamped audit reports to `.security-reports/scan-YYYY-MM-DD.md`.
4. Immediately remediate any Critical or High severity findings before proceeding with new feature work.

---

## 🧠 5. Repository Context & State Memory (`planning/` & `.planning`)

Every repository must maintain a standardized living `planning/` directory (promoted to a first-class visible citizen, with a `.planning -> planning` symlink for backward compatibility):
- **`PROJECT.md`:** Core mission, personas, in-scope/out-of-scope boundaries, and non-negotiable invariants.
- **`ROADMAP.md`:** Milestones, phase breakdown, dependencies, and real-time status tags.
- **`STATE.md`:** Operational cockpit tracking current phase, active workstreams, blockers, and immediate ordered next actions.
- **`codebase/`:** Machine-readable architectural maps (`ARCHITECTURE.md`, `DATA_FLOW.md`, `CONVENTIONS.md`, `TESTING.md`).
- **`journal/`:** Universal process journals (`YYYY-MM-DD-<topic>.md`).
- **First-Class Visibility Rule:** All governance and memory directories (`planning/`, `security-reports/`, `ontology/`) are first-class, unhidden top-level directories in the repository tree.
- **Assimilation SLA:** Any human or AI agent must be able to read `planning/` and resume work with zero context loss in $< 30$ seconds.

---

## 🌿 6. Development Hygiene & Git Workflow

### 6.1 Branching & Atomic Commits
- **Branch Naming:** `feature/<name>`, `fix/<name>`, `refactor/<name>`.
- **Commit Messages:** Conventional Commits (`feat:`, `fix:`, `test:`, `refactor:`, `docs:`, `ci:`).
- **Atomic Commits:** Separate logic changes from mechanical formatting or generated file cleanup.

### 6.2 Pull Request & Merge Lifecycle
1. Ensure `./scripts/local_ci.sh` passes locally (tests, coverage floor, warnings ratchet, import contracts, docs truth).
2. Create dedicated feature branch, commit changes, and push to origin.
3. Open PR via GitHub CLI (`gh pr create`) using the standard PR template.
4. Merge authority depends on the domain's promoted level for the merge stage:
   - Level 3 (default): a human merges via `darkos approve` (factory branches) or a human-merged pull request. The decision and reason code are recorded in the run ledger.
   - Level 4 (promoted domains only): `darkos merge --policy` merges changes the risk policy classifies as auto-mergeable; all others enter the escalation queue. Policy merge refuses if the kill switch is engaged, the ledger chain is broken, or the domain's SPRT state is not *accept*.
   - `gh pr merge` by an agent is not a merge path unless it is invoked by `darkos merge --policy`.
5. Pull latest `main` locally to maintain synchronized state.
6. Clean up temporary working directories, test artifacts, and scratch files.

---

## 📚 7. Living Documentation & Playbooks

### 7.1 Documentation Invariants
- **Master Replay Playbook (`docs/superpowers/REPLAY_PLAYBOOK.md`):** Consolidate all historical milestones, discovered bugs, edge cases, step-by-step reproduction runs, and complete architecture maps.
- **Architecture Blueprints (`docs/ARCHITECTURE.md`):** Include Mermaid/D2 data flow diagrams, subsystem maps, and security threat models.
- **Living Manuals (`docs/HOW_TO_USE.md`):** Provide copy-pasteable CLI commands, configuration tables, REPL walkthroughs, and error troubleshooting guides.
- **Synchronous Updates:** Every commit that modifies code behavior, CLI flags, or emitter targets must update docs and `.planning/` in the same commit.

---

## 📦 8. Release Packaging & Distribution

### 8.1 Standalone Bundling Protocol
- Every release must provide a deterministic packaging script (`scripts/package_release.sh`).
- Bundles must include:
  - Compiled optimized executable (`bin/<name>`)
  - Standard library files (`lib/` or `ontologic-lib/`)
  - Real-world example files (`examples/`)
  - `README.md` and `LICENSE`
- Generate SHA256 checksums alongside every archive (`<package>.tar.gz.sha256`).

---

## ⚡ 9. Master Autonomous Factory Orchestration (`dark-software-factory`)

The factory operates autonomously using the master orchestration skill (`dark-software-factory`):
- **Phase 0 (Intent & Go-Ahead):** Socratic interview $\to$ confirmed `.planning/INTENT.md` $\to$ signed human Go-Ahead Order (`[ APPROVED_FOR_AUTONOMOUS_EXECUTION ]`).
- **Phase 1 (Assimilation):** Sub-30-second context ingestion from `.planning/` (`PROJECT.md`, `ROADMAP.md`, `STATE.md`, `codebase/`).
- **Phase 2 (TDD Execution):** Parallel red-green-refactor loop across decoupled modules.
- **Phase 3 (4-Tier Verification):** Mandatory pass across Unit, Integration, Functional, and Security test suites.
- **Phase 4 (Living Documentation & PR):** Synchronous doc updates, changelog bump, and automated PR lifecycle.

---

## 🌐 10. Tier 10 Central Skills Repository & Capability Lattice Poset

All factory capabilities and repositories map to the 7-stratum bounded poset semi-lattice (L, ⊆) from `feed-brain-gh`:
- **Tier 10 ($\bot$ Infimum):** Foundational Infrastructure & Base Utility (`central_skills`, container harnesses).
- **Tier 20:** Core Compilers, Type Systems & Formal Logic (`OntoLogic`).
- **Tier 30:** Knowledge Graphs & Data Architecture (`feed-brain-gh`).
- **Tier 40:** Governance, Security & FinOps.
- **Tier 50:** Autonomous AI Agent Swarms & Skills (`dark-software-factory`).
- **Tier 60:** Developer Tooling & CLI Drivers (`factory_status.sh`, bootstrappers).
- **Tier 70 ($\top$ Supremum):** User Interfaces & Presentation Layer.
- **Monotonic DAG Invariant:** Dependencies flow monotonically (u ⊆ v), eliminating back-edge deadlocks and infinite loops.
- **Principle Synchronization:** `update_factory_principles.sh` synchronizes directives, standards, and skills across all tiers.

---

## 🧠 11. Multi-Repository Knowledge Graph Brain (`feed-brain-gh`)

The ecosystem sensory layer scans, indexes, and synthesizes cross-repository architectures into queryable OpenCypher, NetworkX, and SQLite knowledge graphs, producing machine-readable dossiers in `docs/repos/*.md` for zero-latency swarm assimilation.

---

## 🛠️ 12. Incidental Tooling Preservation & Process Archaeology

All incidental tooling, scratch harnesses, telemetry probes, one-off parsers, ad-hoc migrators, diagnostic scripts, and simulation fixtures synthesized during an AI coding or engineering session must be permanently preserved:
- **Location:** Preserved in `tools/incidental/`, `scripts/incidental/`, or alongside plans in `.planning/tooling/`.
- **Metadata Header:** Every incidental tool must include an archaeology header stating: (1) creation date/session, (2) triggering plan or bug context, (3) usage instructions, and (4) why it was built.
- **Value Proposition:** Tooling constructed in-step with the plans provides critical forensic context, documents subtle domain edge cases, and accelerates future agent retrospection and system archaeology.

---

## 📓 13. Universal Process Journaling & Omnidirectional Flow

Every engineering or autonomous session must maintain a synchronous narrative journal:
- **Journal Directory:** Recorded in `.planning/journal/YYYY-MM-DD-<topic>.md`.
- **Content Requirements:**
  - Intent rationale & problem framing.
  - Engineering changelog & delta summary.
  - Discoveries, unexpected gotchas & bug forensics.
  - Creative ideas, speculative hypotheses & future concepts.
- **Omnidirectional Convergence:** Journals are indexed by `feed-brain-gh` and seeded across repositories by `seed-brain-gh`, allowing insights discovered at Tier 20 (Logic) or Tier 60 (Tooling) to inform swarms across all other tiers.

---

## 🌱 14. Collective Intelligence Seeding (`seed-brain-gh`) & The `/darkseed` Protocol

The counterpart to ecosystem ingestion (`feed-brain-gh`) is collective intelligence seeding (`seed-brain-gh`):
- **Non-Destructive Ingestion:** Injects structured indexes, passive agent instructions, and cross-repo synergy blocks using demarcated HTML comment anchors (`<!-- SEED_BRAIN_GH_START --> ... <!-- SEED_BRAIN_GH_END -->`).
- **Harmonious Convergence:** Ensures all repositories share aligned lattice posets, up-to-date directives, and collective graph pointers without breaking local custom code.
- **The `/darkseed` Meta-Skill:** Swarms execute `/darkseed` to query the collective brain and inject missing ecosystem links into local context.

---

## 🌐 15. Universal Skill Harvesting & Central Harmonization (`central_skills`)

To prevent capability fragmentation and redundant invention across the ecosystem:
- **Continuous Harvesting:** Scans conducted by `feed-brain-gh`, `harvest_collective_skills.py`, and local auditing tools automatically extract agent skills from all repository trees and configuration paths.
- **Central Intelligence Vault:** Harvested skills are consolidated into the Central Skills Repository (`central_skills`, Tier 10), deduplicated, versioned, and cataloged in `skills/INDEX.md`.
- **Ecosystem-Wide Propagation:** Harmonized skills in `central_skills` are linked into the global agent discovery layer (`~/.gemini/config/skills/`), ensuring every skill or tool invented in any repository becomes immediately usable by all swarms across the entire Dark Factory.

---

## 📐 16. Deterministic Multi-Resolution Indexing & Context Conservation

To conserve agent attention while ensuring whole-ecosystem awareness, tracking, and logical flow:
- **Hierarchical Multi-Resolution (HMR) Indexing:**
  - *Tier 0 (Macro Poset DAG, ~150 tokens):* Global ecosystem topology, repo tiers, and capability flags.
  - *Tier 1 (Architectural Contract, ~400 tokens):* AST type signatures, public interfaces, CLI options, and schemas without implementation code.
  - *Tier 2 (Bounded Deep Slice, ~800 tokens):* Targeted module plus direct graph dependencies executed in isolated subagents with mandatory context flushing.
- **Predictability & Formal Grounding:** Stochastic LLM reasoning must be anchored to deterministic symbolic engines: static type checkers, bounded poset lattice traversals, and reproducible 4-tier verification gates.

---

## 🏛️ 17. Basic Formal Ontology (BFO 2020) & Semantic Harmony

All cross-repository data models, AST abstractions, and agent communication schemas must anchor their types in the **BFO 2020** framework:
- **Continuants & Occurrents:** Clearly delineate persistent code structures (continuants) from execution traces and sessions (occurrents).
- **Middle-Tier Alignment:** Bind code and documentation to IAO (Information Artifact Ontology) and agents/tools to CCO (Common Core Ontologies).
- **Semantic Resolution:** Swarms resolve capabilities through typed semantic ontologies rather than fragile natural language keywords.
- **Ontological Role Indirection (`Inv-Onto-Bind-01`):** DarkOS control-plane bridges and CLI commands MUST bind to Tier 3 DSF-O `dsfo:SubstrateRole` constructs via `SubstrateRegistry` rather than hardcoding repository names or paths, ensuring all ecosystem substrates remain pluggable, removable, and replaceable.

---

## 📜 18. Universal Principle Ingestion & Asynchronous Ecosystem Inheritance

Whenever a human operator introduces a directive prefixed with `Principle:`:
- **Immediate Master Corpus Codification:** Dynamically save the principle into `FACTORY_INSTRUCTIONS.md`, author the corresponding Standard document in `standards/`, and record a journal entry in `.planning/journal/`.
- **Master Registry Synchronization:** Synchronize the updated principles into `central_skills` (Tier 10).
- **Genesis Inheritance:** All newly bootstrapped repositories initialized via `bootstrap_repo.sh` automatically inherit the complete, updated master corpus of principles, templates, and compliance validators.
- **Asynchronous Community Flow (NOT a Hard Push):** Connected community repositories receive principles additively and non-destructively via `/darkseed` or planned synchronization. No breaking force pushes or destructive overwrites of local developer code are permitted.

---

## 🌐 19. Triadic Ecosystem Symbiosis (`feed-brain-gh` ⟷ `factory_instructions` ⟷ `seed-brain-gh`)

The Dark Software Factory operates as an inseparable cybernetic triad:
- **`factory_instructions` (Constitutional Kernel):** Single source of truth for all principles, standards, DarkOS architectures, and compliance contracts.
- **`feed-brain-gh` (Sensory Cortex):** Continuous AST harvester, cross-repo commit tracker, and multi-resolution graph intelligence engine.
- **`seed-brain-gh` (Motor Nervous System):** Non-destructive block injector and living index distributor driven by `/darkseed`.
- **Closed-Loop Unity:** All three repositories must maintain synchrony and mutual compatibility across all releases.

---

## 📍 20. Strict Relative Pathing & Zero Absolute Filesystem Paths

To guarantee total portability across developer machines, CI/CD runners, and containerized swarms:
- **Zero Absolute Paths in Commits:** Hardcoded filesystem paths (e.g. `/home/username/...`, `/Users/...`, `C:\...`) are strictly prohibited in committed files, documentation, markdown links, and scripts.
- **Intra-Repo Relative Linking:** All markdown links within a repository must use relative paths (`./standards/...`, `../docs/...`).
- **Cross-Repo Parameterization:** External references must use relative sibling traversals (`../feed-brain-gh`) or environment variables with fallback defaults (`${FEED_BRAIN_DIR:-...}`).

---

## 🛡️ 21. Ontological Monotonicity & Backward-Compatibility ("Do Not Break Downstream")

Shared ontologies, AST type schemas, and knowledge graph contracts must evolve monotonically:
- **Additive Evolution Only:** Never rename, mutate, or delete existing types, relations, or fields in a breaking manner that destabilizes downstream dependents.
- **Expand-and-Contract Protocol:** Any schema evolution must proceed through three phases: (1) Expand (add new types alongside old), (2) Migrate (downstream clients adopt new types), (3) Contract (deprecate old types only across formal SemVer major releases).
- **Blast-Radius Verification:** Always query downstream dependents before merging schema updates.

---

## ⚖️ 22. Collaborative Swarm Federation & Hierarchical Arbitration

To prevent merge chaos, architecture thrashing, and stochastic entropy in multi-agent runs:
- **Decentralized Collaboration:** Subagents execute in parallel within ephemeral, isolated git worktrees on non-overlapping SPIDR task slices.
- **Sovereign Lead Arbiter:** A designated primary session agent serves as the sole Arbiter holding working memory (`.planning/`), evaluating competing proposals, resolving merge conflicts, and signing off on commits.
- **Direct Pushes Prohibited:** Peer subagents may never commit directly to shared branches without Arbiter staging and passing 4-tier verification.

---

## 🛫 23. Pre-Flight Cognitive Architecture & Harmony Verification Gate

Before writing code or executing implementation waves:
- **Mandatory Pre-Flight Audit:** Every plan must be formally audited against the 7-layer DarkOS Mind Stack (`docs/COGNITIVE_ARCHITECTURE.md`).
- **Checklist Invariant:** Verify worktree isolation (Layer 0), sensory prior art search in `feed-brain-gh` (Layer 1), confirmed intent in `.planning/INTENT.md` (Layer 2), poset lattice monotonicity (Layer 3), strict TDD Red-Green-Refactor specification (Layer 4), non-destructive relative motor changes (Layer 5), and 4-tier verification with Doubt-Driven review (Layer 6).
- **Zero Execution on Failure:** Any architectural dissonance halts execution until the plan is aligned.

---

## 🔁 24. Collaborative Swarm Federation & Ephemeral Worktree Isolation

- **Isolated Worktrees:** Subagents execute in parallel within hermetic git worktrees, preventing cross-agent race conditions on the working tree.
- **Arbiter Coordination:** A designated Arbiter holds session state, evaluates candidate patches, resolves merge conflicts, and commits verified deltas.

---

## 🧠 25. Pre-Flight Cognitive Mind Stack Audit

- **7-Layer Mind Stack:** Every major phase must pass the 7-layer verification gate before committing changes.
- **Doubt-Driven Adversarial Review:** Subject every non-trivial design decision to adversarial cross-examination before writing code.

---

## 🔌 26. Operational Bootstrap & Closed-Loop System Hookback

- **Genesis Deliverable:** Newly bootstrapped repositories must be immediately functional on first clone with passing unit tests (`pytest test/ -v`).
- **Closed-Loop Hookback:** Repositories wire into `.git/hooks/` and `scripts/hookback.sh` to enforce pre-commit standards verification and state synchronization.

---

## 🏷️ 27. Universal Resource Naming (URN) & Global Skill Installation

- **Canonical URI Resolution:** Ecosystem entities use `darkos://<domain>/<repo>` addressing for universal portability.
- **Global Skill Registries:** Agent skills installed and registered across `~/.gemini/config/skills/` and `~/.claude/skills/`.

---

## 🏰 28. Sovereign Node Independence & Ambient DarkOS Awareness

- **Zero Runtime Lock-In:** Every repository operates completely self-contained in vanilla environments without requiring DarkOS daemons.
- **Ambient Awareness:** Repositories maintain awareness of ecosystem posets, domains, and standards without hard architectural dependencies.

---

## 👤 29. Human Primacy & Dual-Audience Artifact Ergonomics

- **Human Primacy:** Human decisions take precedence over autonomous swarm actions and are made operational per Tenet 18 (halt, freeze and demote rights the factory cannot clear; recorded decisions; signed promotion).
- **Dual-Audience Artifacts:** Plans, state trackers, and documentation must be structured for optimal comprehension by both human engineers and AI agents.

---

## ⚙️ 30. Variable-Gear Autonomy & Continuous Observability

- **Variable-Gear Control:** Autonomy is non-binary; downshift freely to Gear 1 (Clocked Step-by-Step). Upshifting is bounded by the domain's earned level (Tenet 50): Gear 3 (Full Lights-Out) only in domains promoted to Level 4 on every mandatory stage.
- **Live Cockpit Observability:** Systems must remain 100% observable via real-time telemetry (`darkos status`) and instant emergency preemption.

---

## 🧱 31. Cross-Repository Boundary Isolation & Tiered Mutation Authority (CRMA)

- **Sovereign Boundaries:** Standard application repositories are strictly prohibited from lateral writes into external repositories.
- **Stratified Authority:** Only designated infrastructure components (`feed-brain-gh`, `seed-brain-gh`, `central_skills`, `darkos`) possess authorized cross-repo capabilities.

---

## 💻 32. DarkOS Domain Language (DarkLang) & Multi-Scale Intermediate Representation (DarkIR)

- **Declarative & Imperative DSL:** Express factory intent and pipelines in strongly typed DarkLang specifications.
- **Multi-Scale Temporal Horizons:** Compile execution graphs spanning Nano (atomic commit loops) to Macro (strategic multi-phase epochs).

---

## 🧩 33. Modularity, Composability & Orthogonal Assembly

- **High Cohesion, Loose Coupling:** Design sharp, decoupled components with single responsibilities and minimal inter-module friction.
- **Unix Philosophy:** Tools and commands compose seamlessly across standard POSIX pipelines and structured JSON streams.

---

## 🛠️ 34. Pragmatic Polyglot Substrates & Tool Selection

- **Best Tool for the Job:** Select programming languages and runtimes based on quantitative fitness (Rust/C for high-speed CLI, Python for orchestration, Web standards for UI).
- **Zero Dogma:** Pragmatic tool selection guided by performance, memory safety, and portability.

---

## 🛡️ 35. Adversarial Architectural Justification & Decision Defense

- **Dual-Axis Justification:** Every major decision must be defended against execution failure modes and adversarial architectural criticism.
- **Formal Invariants:** Materialize defenses into concrete invariants, negative test cases, and rollback procedures.

---

## 🔍 36. Universal System Discovery, Inventory & Pre-Ingestion Assimilation

- **Sensory Discovery:** Zero-dependency, non-destructive discovery tools scanning and classifying software entities across host platforms.
- **Read-Only Probe:** Discovery operates strictly as a read-only sensory probe, executing modifications solely at operator behest.

---

## 💡 37. Proactive Creativity, Tool Synthesis & Architecture Decision Records (ADRs)

- **Proactive Ideation:** Swarms are empowered to propose optimizations, new architectural patterns, and diagnostic harnesses.
- **Cumulative ADR Record:** Codify non-trivial decisions into immutable ADRs (`docs/adr/`) to maintain a permanent creative trajectory.

---

## 📊 38. Continuous Self-Introspection, Complexity Forecasting & Entropy Mitigation

- **Continuous Metrics:** Introspect codebase complexity, lines of code, AST depth, and function fan-in/fan-out.
- **Complexity Budgets:** Proactively decompose monolithic files before they exceed $\ge 250$ LOC or accumulated cognitive debt limits.

---

## 🎯 39. Primacy of Determinism, Absolute Reproducibility & Dual-Gate Introspection

- **Primacy of Determinism:** Systems favor bit-for-bit identical outputs from identical inputs, eliminating stochastic drift.
- **Dual-Gate Verification:** Mandatory introspection at Pre-Planning (forecasting impact) and Pre-Action (blast-radius re-verification) gates.

---

## 🌐 40. Total Ecosystem Alignment, Omnipresent Principle Awareness & Coherence Verification

- **Omnipresent Awareness:** AI coding agents must maintain continuous awareness of all 50 tenets and 51 standards across every mutation.
- **Holistic Coherence:** Ensure code, tests, documentation, and state trackers remain strictly aligned without regression.

---

## 41. Evidence-Based Verification & Toulmin Claim Validation

- **No Overstatement:** Never make hyperbolic or unverified claims of readiness or performance.
- **Toulmin Verification:** All assertions must be substantiated by direct terminal execution logs and formal empirical evidence (data, warrants, backing, modal qualifiers, and conditions of rebuttal).

---

## 42. Prototypical Template Isolation & Archetype Scaffolding (PTIA)

- **Zero Embedded Heredocs:** Prohibit embedding multi-line operational source code inside shell scripts.
- **Archetype Vault:** Scaffold new repositories from first-class, lintable `.template` files in `templates/archetypes/` with deterministic macro projection (`{{PROJECT_NAME}}`, `{{SLUG}}`).

---

## 43. Hermetic CVM Container Image, Bootable ISO Appliance & First-Boot Initialization Lifecycle

- **Hermetic Packaging:** Package DarkOS into reproducible OCI container images (`darkos/cvm:latest`, `darkos/appliance:latest`) and bootable hybrid live ISOs (`darkos-cvm.iso`).
- **First-Boot Initialization:** Autonomous workspace initialization on first boot, with continuous non-destructive upstream update acquisition.

---

## 📝 44. Continuous Pre-Commit Consolidated Changelog & Synchronous Documentation Maintenance

- **Mandatory Documentation Sync:** Inspect living documentation for drift and append reverse-chronological entries to `docs/CHANGELOG.md` prior to every git commit.
- **Automated Changelog Verification:** Enforce pre-commit readiness with `darkos changelog verify` and compliance checks.

---

## 📋 45. Continuous Capability Manifest & Machine-Processable Registry

- **Synchronous Manifests:** Maintain comprehensive, line-level functional capability registries in `docs/CAPABILITIES.md` and `docs/capabilities.json`.
- **Sub-5-Second Assimilation:** Provide instant programmatic capability queries for external swarms, orchestrators, and tools via `darkos capabilities`.

---

## 🖥️ 46. KVM Hardware Virtual Machine Appliance & Virtual Disk Image Generation

- **Virtual Disk Appliances:** Synthesize bootable `.qcow2` and `.raw` disk images via rootfs projection and user-space ext4 population.
- **Automated Provisioning:** Cloud-Init NoCloud automated user/network provisioning for direct QEMU/KVM hypervisor execution.

---

## ⚡ 47. DarkAgent Inter-Agent Communication Protocol, Wire DSL & Speculative Swarm Mesh

- **Topology-Adaptive Transports:** Dynamically negotiate transports optimizing for spatial locality (shared memory, UDS, POSIX mailboxes, vsock, gRPC, QUIC).
- **Speculative Synthesis:** Deploy parallel worker swarms with first-past-the-post verification and instantaneous event-driven cancellation.

---

## 🔄 48. Recursive Capability Propagation & Subordinate Repository Manifestation

- **Active Reconciliation:** Transform capability inquiries into active self-improving structural reconciliation of subordinate repositories.
- **Fleet-Wide Manifest Convergence:** Ensure all fleet repositories maintain standardized, verified Capability Manifest Schema v2 files.

---

## 🚀 49. Universal Fast Python Toolchain & Astral 'uv' Primacy

- **Fast Toolchain Priority:** Mandate Astral `uv` (`uv venv`, `uv pip`, `uv run`) across all orchestration scripts, testing suites, and environments for order-of-magnitude speedups.
- **Graceful Fallback:** Maintain seamless, non-blocking fallback to standard `virtualenv` and `python3 -m venv` in legacy or offline environments.






