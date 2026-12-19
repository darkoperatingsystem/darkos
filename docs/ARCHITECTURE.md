# Architecture Blueprint: Software Engineering Factory Instructions

> **Operational Today vs. Target Architecture / Roadmap:**
> - **Operational Today (`6 / 70` capabilities `OPERATIONAL` in [`capabilities.json`](./capabilities.json); OPERATIONAL requires evidence grade E2, the rest are E1 or labelled SIMULATION/PROTOTYPE/WITHDRAWN):** `darkos boot` is a **test-driven repair loop MVP** — for a git repo with a failing test command it requests whole-file LLM patches, gates them (AST/secret scanner), verifies with unmodified tests in an offline-by-default container (`--allow-network` is opt-in, pytest pass-count checked), honours token/time/call budgets and a cross-process sentinel kill switch, and commits only on green to a `factory/<milestone>-<phase>` branch for explicit human merge via `darkos approve`. Also built and tested (E1, MECHANISM_VERIFIED): `darkos doctor`, `darkos ontology propose` (and `lint`/`reasoner verify`), `darkos intent firedrill --mock`, `./scripts/local_ci.sh`, and `./scripts/verify_factory_compliance.sh .`.
> - **Target Architecture:** parts of spec -> plan decomposition, the real-LLM worktree worker swarm, supply-chain signing and IAM/personas (M79) describe the design target. Swarm and "autonomous factory" sections below describe the design target unless backed by an `OPERATIONAL` entry in [`CAPABILITIES.md`](./CAPABILITIES.md).
>
> **Navigation:** [Worked Examples (`examples/README.md`)](../examples/README.md) • Spec-to-Ship Plan • Borg Assimilation Plan • [Capabilities (`CAPABILITIES.md`)](./CAPABILITIES.md) • [How to Use](./HOW_TO_USE.md)

## 🏛️ 1. System Topology & Component Map

```mermaid
flowchart TD
    subgraph Directives["Core Directives & Tenets"]
        FI["FACTORY_INSTRUCTIONS.md"]
        README["README.md"]
    end

    subgraph Standards["Domain Standards (standards/)"]
        S1["01: Spec-Driven Development"]
        S2["02: Repo Structure & Architecture"]
        S3["03: Git Hygiene & CI Conservation"]
        S4["04: Testing & Verification Bar"]
        S5["05: Security Scanning & Hardening"]
        S6["06: Living Documentation & Playbooks"]
        S7["07: Releases & Packaging"]
        S8["08: Dark Factory Operating System"]
        S9["09: Repo Context & Agent Memory"]
        S10["10: Central Skills & Capability Lattice"]
        S11["11: Ecosystem KG & feed-brain-gh"]
        S12["12: Incidental Tooling & Archaeology"]
        S13["13: Universal Process Journaling"]
        S14["14: Collective Seeding & seed-brain-gh"]
        S15["15: Universal Skill Harvesting"]
        S16["16: Multi-Resolution Indexing & Predictability"]
        S17["17: Ontology & Semantic Harmony"]
        S18["18: Principle Ingestion & Ecosystem Inheritance"]
        S19["19: Triadic Ecosystem Symbiosis"]
        S20["20: Strict Relative Pathing & Portability"]
        S21["21: Ontological Monotonicity & Non-Regression"]
        S22["22: Collaborative Swarms & Arbitration"]
        S23["23: Pre-Flight Cognitive Harmony Gate"]
    end

    subgraph Templates["Engineering Templates (templates/)"]
        T0["INTENT_TEMPLATE.md"]
        T1["PROJECT_PURPOSE_TEMPLATE.md"]
        T2["ROADMAP_TEMPLATE.md"]
        T3["STATE_TEMPLATE.md"]
        T4["CODEBASE_MAP_TEMPLATE.md"]
        T5["PLAN_TEMPLATE.md"]
        T6["REPLAY_PLAYBOOK_TEMPLATE.md"]
        T7["SECURITY_REPORT_TEMPLATE.md"]
        T8["PULL_REQUEST_TEMPLATE.md"]
        T9["JOURNAL_TEMPLATE.md"]
    end

    subgraph Skills["Agent Skills (skills/)"]
        SK1["dark-software-factory"]
        SK2["repo-assimilation"]
        SK3["update-factory-principles"]
        SK4["darkseed"]
    end


    subgraph Control["Control Machinery (LangGraph / Temporal)"]
        C1["src/darkos/control/roles.py"]
        C2["src/darkos/control/machinery.py"]
    end

    subgraph Automation["Scripts & CLI Tooling (scripts/)"]
        SC1["bootstrap_repo.sh"]
        SC2["init_factory_repo.sh"]
        SC3["update_factory_principles.sh"]
        SC4["verify_factory_compliance.sh"]
        SC5["factory_status.sh"]
        SC6["harvest_collective_skills.py"]
    end

    Directives --> Standards
    Standards --> Templates
    Standards --> Skills
    Standards --> Control
    Control --> Automation
    Standards --> Automation
```

---

## 2. Mathematical Capability Lattice Poset (L, ⊆)

The ecosystem is stratified across a 7-tier bounded partially ordered set semi-lattice to ensure monotonic dependencies and prevent circular deadlocks:

```mermaid
flowchart TD
    subgraph T10["Tier 10: Infrastructure & Utility (central_skills) [⊥ Infimum]"]
        T10_C["INFRASTRUCTURE_K8S, UTILITY_BACKUP, UTILITY_LAYER"]
    end
    subgraph T20["Tier 20: Compilers & Logic (OntoLogic, bil, bilz, clif2OntoLogic)"]
        T20_C["ONTOLOGY_LOGIC, COMPILER_IR, BOUNDED_INVARIANT_LOGIC"]
    end
    subgraph T30["Tier 30: Knowledge Graphs & Data (feed-brain-gh, reading-list, reading-db)"]
        T30_C["KNOWLEDGE_GRAPH, DATA_ARCHITECT, SEMANTIC_CONTEXT"]
    end
    subgraph T40["Tier 40: Governance & FinOps (mgtls, flowscope, ontological-firewall)"]
        T40_C["SECURITY_SCANNING, FINOPS_TOKEN_TRACKING, MTLS_PKI"]
    end
    subgraph T50["Tier 50: Autonomous Swarms & Routing (dark-software-factory, mad, PostOffice)"]
        T50_C["AI_AGENT_ORCHESTRATION, MULTI_AGENT_ROUTING, MESH_BUS"]
    end
    subgraph T60["Tier 60: Developer Tooling (cvm, bilterm, portalwm)"]
        T60_C["DEVELOPER_TOOLING, CONTAINER_SANDBOX, CLI Drivers"]
    end
    subgraph T70["Tier 70: User Interfaces (uitoolbox) [⊤ Supremum]"]
        T70_C["UI_FRONTEND, Web Consoles, Design Systems"]
    end

    T10 --> T20
    T20 --> T30
    T30 --> T40
    T40 --> T50
    T50 --> T60
    T60 --> T70
```

### Poset Invariants
- **Monotonicity:** $\text{stratum}(u) \le \text{stratum}(v)$ for all dependency edges $(u, v)$.
- **Dynamic Cycle Elimination:** Any edge creating a cycle is inhibited (`INHIBITED_BACK_EDGE`).
- **Self-Loop Elimination:** Self-loops are rejected (`SELF_LOOP_REJECTED`).

---

## 3. Core Operational Invariants
- **Persistent Context Contract:** Sub-30s assimilation via `.planning/` (`INTENT.md`, `PROJECT.md`, `ROADMAP.md`, `STATE.md`, `codebase/`).
- **Bounded Intent & Anti-Aimless Work:** Intent confirmed and Go-Ahead signed before execution.
- **Indefinite Productive Work:** Swarm runs indefinitely while making delta progress; halts if $> 3$ consecutive non-convergent retries occur.
- **4-Tier Mandatory Testing:** Unit + Integration + Functional + Security before every commit and phase completion.
- **Security Baseline:** Grade A ($\ge 95/100$) zero-vulnerability posture.
- **Incidental Tooling Preservation:** Never delete scratch harnesses, generators, or diagnostic probes; preserve with Standard 12 archaeology metadata headers.
- **Universal Journaling & Omnidirectional Flow:** Continuous narrative capture in `.planning/journal/` ingested by `feed-brain-gh` and seeded by `seed-brain-gh`.

---

## 4. Unified Ecosystem Inventory & Refresh Architecture

The DarkOS Unified Orchestrator abstracts all ecosystem state across five decoupled operational planes:

```mermaid
flowchart LR
    subgraph Planes ["5 Operational Planes"]
        P1["Plane 1: Fleet & Poset Topology"]
        P2["Plane 2: Capabilities Manifests & AST"]
        P3["Plane 3: Distributed Agent Skills"]
        P4["Plane 4: Ecosystem Closed-Loop Nodes"]
        P5["Plane 5: 4-Tier Realist Ontologies"]
    end

    subgraph Operations ["Decoupled Execution Pipelines"]
        INV["darkos inventory / darkos scan<br/>(Check-Only / Zero Writes)"]
        REF["darkos refresh<br/>(Two-Phase Transactional Refresh)"]
    end

    Planes --> INV
    INV -.->|Findings & Drift Telemetry| REF
    REF --> Planes
```

### Architectural Guarantees & Invariants
- **Inv-INV-01 (Check-Only Read Invariant):** `darkos inventory` (and its aliases `scan`, `inv`, `check`) is mathematically guaranteed to execute strictly read-only operations. No files, metadata, or directories are written or modified during inventory sweeps.
- **Inv-INV-02 (Two-Phase Preflight Refresh Gate):** `darkos refresh` executes a mandatory dry-run pre-flight check across all target nodes. If dirty repositories or file locks are detected, the system safely aborts or skips per `--skip-dirty` or `--require-clean` policies.
- **Inv-INV-03 (Anti-Poisoning Directional Barrier):** Downstream nodes (higher Poset tier numbers) are forbidden from synchronizing upstream into lower-tier root infrastructure (Tier 10), preventing accidental principle corruption.
- **Inv-INV-04 (File Locking with Stale Reclamation):** Refresh operations acquire mutually exclusive `.darkos.lock` files with PID and timestamp telemetry, auto-reclaiming stale locks ($> 300\text{s}$) to avoid deadlock.

---

## 5. Autonomous Speculative Swarm Mesh & Parallel Candidate Synthesis (Standard 47)

> **Capability status:** `MECHANISM_VERIFIED` (`CAP-SWARM-SPECULATIVE`: coordinator, race, and preemption verified deterministically; real-LLM worker swarm is `PLANNED`). Passing `--with-ontology` to `darkos swarm run` runs the operational post-build ontology hook (`run_post_build_ontology_hook`) on a winning candidate to update and lint `ontology/product_domain.{ttl,logic}`.

DarkOS orchestrates speculative multi-model worker races across heterogeneous isolation tiers to overcome single-LLM latency bottlenecks:

```mermaid
flowchart TD
    Task["Task Description / Prompt"] --> Coord["SpeculativeSwarmCoordinator"]
    
    subgraph Workers ["Heterogeneous Worker Mesh"]
        W1["InProcessWorker<br/>(AsyncIO Event Loop)"]
        W2["SubprocessWorker<br/>(Host Process Group Isolation)"]
        W3["ContainerWorker<br/>(CVM Ephemeral Sandbox)"]
    end

    Coord -->|Dispatch with CausalityToken| W1
    Coord -->|Dispatch with CausalityToken| W2
    Coord -->|Dispatch with CausalityToken| W3

    W1 -.->|CandidatePatch| Queue["Patch Queue"]
    W2 -.->|CandidatePatch| Queue
    W3 -.->|CandidatePatch| Queue

    Queue --> Verifier{"Async Verifier<br/>(AST / Test Suite)"}
    
    Verifier -->|Pass| Winner["Winner Accepted<br/>(First-Past-The-Post)"]
    Verifier -->|Fail| Discard["Discard Candidate<br/>(Evaluate Next)"]

    Winner --> Cancel["Cooperative Cancellation<br/>(Token Check / SIGKILL pgid)"]
    Cancel -.->|darkos.tasks.cancel| W1
    Cancel -.->|darkos.tasks.cancel| W2
    Cancel -.->|darkos.tasks.cancel| W3

    Preempt["Emergency Preemption Signal<br/>(darkos.control.emergency)"] -->|Instant Abort| Coord
```

### Architectural Guarantees & Invariants
- **Inv-SWARM-01 (First-Past-The-Post Race Resolution):** The coordinator accepts the earliest verified candidate patch and immediately broadcasts cancellation to all slower competitors.
- **Inv-SWARM-02 (Cooperative & Process Group Cancellation):** In-process workers yield via periodic `cancel_token.check_cancelled()` checks. Host subprocess workers run in dedicated process sessions (`start_new_session=True`) and are terminated via `os.killpg(pgid, SIGKILL)` without leaving orphaned zombie processes.
- **Inv-SWARM-03 (Out-of-Band Emergency Preemption):** The coordinator subscribes to `darkos.control.emergency`. When an operator emits an emergency stop, the coordinator instantly aborts all in-flight workers, cleans up resources, and records preemption telemetry.

---

## 6. Fleet Self-Replication & Autonomous Bootstrap Engine (Standard 14, 46, 48)

The DarkOS Fleet Replicator (`FleetReplicator`) provides self-contained autonomous node generation and live repository cloning:

```mermaid
flowchart TD
    Config["ReplicationConfig<br/>(target, source, archetype, tier, force, dry_run)"] --> Replicator["FleetReplicator.replicate()"]

    subgraph Safety ["Destination & Boundary Safety Gates"]
        G1{"Target Collision Guard<br/>(Non-empty check unless force=True)"}
        G2{"Anti-Recursion Guard<br/>(is_relative_to parent/child check)"}
    end

    Replicator --> G1
    G1 -->|Pass| G2
    G2 -->|Pass| ModeDecision{"Replication Mode"}

    subgraph Synthesis ["Replication Pipeline"]
        ModeDecision -->|source=None| Archetype["Archetype Projector<br/>(Render templates/archetypes/node)"]
        ModeDecision -->|source=Path| Clone["Live Node Cloner<br/>(Filter .git, .venv, __pycache__)"]
        Archetype --> Poset["Poset Lattice Wiring<br/>(Generate planning/factory.config.json)"]
        Clone --> Poset
        Poset --> Genesis["Genesis Journaling<br/>(Record journal/YYYY-MM-DD-genesis.md)"]
    end

    Genesis --> Verification{"Compliance Verification<br/>(scripts/verify_factory_compliance.sh)"}
    Verification -->|Success / Telemetry| Result["ReplicationResult"]
```

### Architectural Guarantees & Invariants
- **Inv-REP-01 (Non-Destructive Destination Safety):** Replicators will refuse to overwrite or mutate non-empty destination directories unless explicitly commanded via `force=True`.
- **Inv-REP-02 (Anti-Recursion Containment):** Target paths cannot be nested within source directories, and source directories cannot be nested within target paths (`is_relative_to` containment check), preventing infinite cloning loops.
- **Inv-REP-03 (Poset Lattice Dependency Alignment):** Replicated nodes automatically derive and wire relative dependency paths into upstream ecosystem infrastructure based on their assigned `PosetStratum` tier (Tiers 10–80).
- **Inv-REP-04 (Genesis Lineage Provenance):** Every replicated node generates an immutable genesis journal entry documenting its origin repository, archetype, stratum tier, and bootstrap timestamp.
- **Inv-REP-05 (Dry-Run Non-Mutation Guarantee):** Dry-run mode (`dry_run=True`) executes the entire planning and parameter validation phase with a mathematical guarantee of zero filesystem modifications.

---

## 7. 4-Tier Realist Ontological Framework (Standard 17, BFO 2020, CCO)

The DarkOS Ontological Framework provides formal mathematical grounding and runtime semantic validation across the ecosystem. See [**Ontological Architecture (`docs/ONTOLOGY.md`)**](./ONTOLOGY.md) for full details.

- **Tier 1 (BFO 2020 / ISO/IEC 21838-2):** Top-level domain-neutral ontologies differentiating independent continuants (repositories, sandboxes) from occurrents (processes, test runs).
- **Tier 2 (Common Core Ontologies - CCO):** Mid-level entities covering information artifacts, agent capabilities, and event semantics.
- **Tier 3 (Dark Software Factory Domain - DSF):** Formal models of software factories, speculative swarms, capability registries, and Poset strata.
- **Tier 4 (Component Fleet Models):** Live AST-extracted classes, functions, and interfaces spidered from the 64+ ecosystem repositories.
- **Tri-Modal Projection:** Single source schema projected into W3C Turtle (`.ttl`), OntoLogic DSL (`.onto` for SMT Z3/CVC5 invariant proving), and OpenCypher (`.cql` for Neo4j dependency traversals).

---

## 8. DarkLang Domain Language & Multi-Scale Execution IR (Standard 32)

DarkOS incorporates **DarkLang** as its formal orchestration and governance DSL, bridging declarative mathematical invariants with imperative execution DAGs.

```mermaid
flowchart TD
    Source["DarkLang Manifest (.dark / .darklang)"] --> Parser["DarkLangParser (src/darkos/lang/parser.py)"]
    Parser --> DarkIR["DarkIR AST Module (src/darkos/lang/ir.py)"]

    subgraph Horizons ["Multi-Scale Temporal Horizons"]
        Macro["MACRO (Months/Quarters: Epochs)"]
        Meso["MESO (Days/Weeks: Milestones)"]
        Micro["MICRO (Hours/Minutes: Tasks)"]
        Nano["NANO (Seconds/Ms: Steps)"]
        Macro --> Meso --> Micro --> Nano
    end

    DarkIR --> Horizons

    subgraph Emitters ["Pluggable Compilation Emitters"]
        E1["compile_to_bash() -> POSIX Shell Script"]
        E2["to_json() -> Machine-Processable Wire Format"]
        E3["DarkOS In-Process Execution Runtime"]
    end

    DarkIR --> Emitters
```

### 8.1 Key Architectural Guarantees
- **Inv-LANG-01 (Dual-Paradigm Invariant Enforcement):** Declarative `intent` blocks are type-checked and validated before any imperative `workflow` step executes.
- **Inv-LANG-02 (Multi-Scale Temporal Isomorphism):** Every node in DarkIR explicitly maps to one of four temporal horizons (`macro`, `meso`, `micro`, `nano`), enabling simultaneous tracking of strategic epochs and microsecond test assertions.
- **Inv-LANG-03 (Compilation Runtime Decoupling):** High-level intent is fully decoupled from the underlying execution runtime, allowing compilation to POSIX shell, JSON wire format, or container jobs without syntax drift.

### 8.2 Detailed Language References
- [**DarkLang Language Specification (`docs/DARKLANG_SPECIFICATION.md`)**](./DARKLANG_SPECIFICATION.md)
- [**Why and What Do We Use DarkLang For? (`docs/DARKLANG_PURPOSE_AND_RATIONALE.md`)**](./DARKLANG_PURPOSE_AND_RATIONALE.md)
- [**When and in What Circumstances Do We Use This DSL? (`docs/DARKLANG_WHEN_TO_USE.md`)**](./DARKLANG_WHEN_TO_USE.md)
- [**Practical DarkLang Manifest Examples (`docs/DARKLANG_EXAMPLES.md`)**](./DARKLANG_EXAMPLES.md)

---

## 9. Enterprise GA Substrates: Raft Consensus, OpenTelemetry, Production Daemon, and Security Hardening

DarkOS v2.0.0 incorporates mission-critical enterprise infrastructure across 5 core pillars:
- **Embedded Raft Consensus (Standard 47 / CAP-RAFT-CONSENSUS):** Zero-dependency pure-Python Raft state machine (`RaftEngine`) providing single-server dynamic membership reconfiguration ($C_{old} \to C_{new}$), log compaction snapshots on wave barriers, monotonic Poset state replication ($A \sqcup B$), and distributed wave execution locks (`DistributedWaveLock`).
- **Distributed OpenTelemetry Tracing (Standard 49 / CAP-OTEL-TRACING):** W3C `traceparent` context propagation across swarm workers, thread-safe metrics (Counter, Gauge, Histogram) with DoS cardinality clamps, native Prometheus text `/metrics` exposition, and structured JSON/OTLP v1.0 export with offline FIFO spooling fallback.
- **Production Daemon & Cloud-Native Operator (CAP-PRODUCTION-DAEMON):** Resilient `darkosd` system daemon managed by systemd with `sd_notify` watchdogs, high-performance UDS IPC streaming socket (`0600` umask), and Kubernetes Custom Resource Definitions (`DarkOSWorkspace`, `DarkOSWaveTask`) under `darkos.io/v1alpha1`.
- **Authoritative Realist Ontologies (Standard 17 / CAP-REALIST-ONTOLOGY-ELEVATION):** Normative ISO/IEC 21838-2 BFO 2020 & 11 CCO modules, in-process Description Logic reasoner (`OntologyReasoner`), pure-Python typed RDF graph triplestore (`TypedRDFGraph`), and native SPARQL 1.1 engine (`SPARQLEngine`).
- **Automated Security & OWASP Top 10 Penetration Probes (Standard 05 / CAP-ENTERPRISE-GA):** Automated 10-axis probes (`EnterpriseSecurityAuditor`) covering A01–A10, CRMA lateral boundary enforcement, Ed25519 cryptographic signing, and formal Toulmin audit report generation.

---

## 10. In-Process Core Platform Engines (`darkos.feed`, `darkos.seed`, `darkos.skills`)

Milestone 58 (`CAP-CORE-PLATFORM-HYBRID` / `v2.2.0`) consolidates sensory ingestion, motor actuation, and agent skill harvesting directly into the core `darkos` package as native in-process engines, eliminating multi-process subprocess overhead while guaranteeing strict CRMA boundary enforcement and backward compatibility.

```mermaid
flowchart TD
    CLI["DarkOS Unified CLI (darkos)"] --> Engines["Native In-Process Engines"]

    subgraph Sensory ["Sensory Plane (darkos.feed)"]
        AST["PythonASTParser"] --> Extractor["RepoExtractor"]
        Extractor --> GraphDB["SQLiteGraphStore"]
        GraphDB --> Dossier["DossierSynthesizer"]
        Dossier --> FeedEngine["SensoryGraphEngine"]
    end

    subgraph Motor ["Motor Plane (darkos.seed)"]
        Parser["AnchorParser (Code-Fence Immunity)"] --> Injector["AnchorInjector (CRMA Safe)"]
        Injector --> SyncEngine["CollectiveSyncEngine"]
        SyncEngine --> Indexer["CollectiveIndexer"]
    end

    subgraph Skills ["Skills Subsystem (darkos.skills)"]
        Validator["SkillValidator (Standard 22)"] --> Catalog["SkillCatalog"]
        Catalog --> Harvester["SkillHarvester"]
    end

    subgraph Shims ["Backward Compatibility (PEP 562)"]
        FeedShim["feed_brain_gh -> darkos.feed"]
        SeedShim["seed_brain_gh -> darkos.seed"]
    end

    Engines --> Sensory
    Engines --> Motor
    Engines --> Skills
    Engines --> Shims
```

### 10.1 Key Invariants
- **Inv-HYBRID-01 (In-Process Execution):** CLI and programmatic invocations run inside the interpreter process without spawning external shell or Python subprocesses.
- **Inv-HYBRID-02 (Code-Fence Immunity):** Anchor parsing masks fenced code blocks (` ``` `) and inline backticks, preventing illustrative markdown snippets from corrupting live sync boundaries.
- **Inv-HYBRID-03 (CRMA Boundary Containment):** Anchor injection enforces target repository root jail confinement; lateral escapes raise immediate security exceptions.
- **Inv-HYBRID-04 (Zero-Broken-Shims):** Legacy tools importing `feed_brain_gh` or `seed_brain_gh` retain identical interface access through PEP 562 dynamic module shims emitting standard `DeprecationWarning`s.

---

## 11. Multi-Scale Architecture Framework: Micro, Meso, and Macro Dimensions

The Dark Software Factory and DarkOS operate across three distinct, rigorously stratified architectural scales: **Micro**, **Meso** (subdivided into Lower-Meso and Upper-Meso), and **Macro**. Each scale is defined by concrete operational boundaries, metrics, and governing standards.

```mermaid
flowchart TD
    subgraph MacroScale ["1. Macro-Scale: Distributed Ecosystem & Fleet Topology (Standards 31, 19, 47)"]
        direction TB
        CRMA["Tiered CRMA Authority Lattice (Poset L, ⊆)"]
        SovereignNodes["Sovereign Repositories (Tiers 20-70)"]
        Cluster["Distributed Raft Appliance Nodes (darkos-cvm)"]
        Wire["Topology-Adaptive Wire Transport (UDS / vsock / QUIC)"]
        CRMA --- SovereignNodes
        SovereignNodes --- Cluster
        Cluster --- Wire
    end

    subgraph MesoScale ["2. Meso-Scale: Subsystem Packages & Component Integration (Standards 33, 02)"]
        direction TB
        subgraph UpperMeso ["Upper-Meso: Inter-Subsystem Registries & Orchestration"]
            CmdRegistry["Command Registry & Base Invariants"]
            EventBus["Event Broker & Shared Seams"]
            SubsystemFacades["Facade Contracts (ingest, feed, seed, skills)"]
        end
        subgraph LowerMeso ["Lower-Meso: Intra-Package Module Clusters"]
            ModuleCluster["Cohesive Module Package (e.g. darkos.ingest)"]
            PkgModels["models.py (Shared Data Contract)"]
            PkgEngines["classifier.py + admitter.py + scorer.py"]
            PkgModels --- PkgEngines
        end
        UpperMeso --> LowerMeso
    end

    subgraph MicroScale ["3. Micro-Scale: File, Function & AST Mechanics (Standards 38, 39, Tenet 31)"]
        direction TB
        AST["AST Syntax Tree & Indentation Depth (<= 4)"]
        SLOC["Stratified Logical SLOC (Domain <= 250, CLI/Model <= 350, Test <= 400)"]
        Funcs["Pure Functions & Early-Return Guard Clauses"]
        Types["Type Contracts & Docstring Exemptions"]
        AST --- SLOC
        SLOC --- Funcs
        Funcs --- Types
    end

    MacroScale ==> MesoScale
    MesoScale ==> MicroScale
```

### 11.1 Scale Definitions & Invariant Matrix

| Scale | Scope & Granularity | Architectural Responsibilities | Measurement Substrate & Budgets | Governing Standards |
| :--- | :--- | :--- | :--- | :--- |
| **Micro-Scale** | Single file, class, function, or AST node | - Functional purity & early returns<br>- Guard clauses over nested branching<br>- Explicit type hinting & docstrings | - Logical SLOC: Domain $\le 250$, CLI/Model $\le 350$, Test $\le 400$<br>- Indentation depth $\le 4$<br>- Max functions: 15 (domain) / 25 (test suites)<br>- Composite complexity score $\le 50.0$ | [Std 38](../standards/38_CONTINUOUS_INTROSPECTION_AND_ENTROPY_MITIGATION.md), [Std 39](../standards/39_DETERMINISM_REPRODUCIBILITY_AND_DUAL_GATE_INTROSPECTION.md), [Tenet 31](./TENETS.md) |
| **Lower-Meso** | Intra-package module cluster (single directory) | - Shared domain dataclasses (`models.py`)<br>- Private helper decoupling<br>- High internal cohesion, single package boundary | - Zero circular imports within package<br>- Max classes $\le 5$ per file<br>- Dedicated package tests (`test/test_<subsystem>.py`) | [Std 33](../standards/33_MODULARITY_COMPOSABILITY_AND_ORTHOGONAL_ASSEMBLY.md), [Std 02](../standards/02_REPO_STRUCTURE_AND_ARCHITECTURE.md) |
| **Upper-Meso** | Inter-subsystem orchestration within repository | - Pluggable command registries (`BaseCommand`)<br>- In-process facade contracts<br>- Lifecycle state machines & daemon loops | - Monotonic DAG import flow between packages<br>- Zero backwards coupling to CLI parsers<br>- Subsystem isolation & dependency inversion | [Std 33](../standards/33_MODULARITY_COMPOSABILITY_AND_ORTHOGONAL_ASSEMBLY.md), [Std 45](../standards/45_CONTINUOUS_CAPABILITY_MANIFEST_AND_MACHINE_PROCESSABLE_REGISTRY.md) |
| **Macro-Scale** | Fleet topology, distributed nodes & cross-repo boundaries | - Sovereign node independence<br>- Cross-Repository Mutation Authority (CRMA)<br>- Anchor-contained non-destructive injection<br>- Distributed Raft consensus across nodes | - Zero lateral writes from application nodes<br>- Strict relative pathing across ecosystems<br>- 7-tier bounded poset semi-lattice (L, ⊆)<br>- Topology-adaptive wire transport negotiation | [Std 31](../standards/31_CROSS_REPOSITORY_BOUNDARY_ISOLATION_AND_TIERED_MUTATION_AUTHORITY.md), [Std 19](../standards/20_TRIADIC_ECOSYSTEM_SYMBIOSIS.md), [Std 47](../standards/47_DARKAGENT_COMMUNICATION_PROTOCOL_AND_WIRE_DSL.md) |

---

## 12. Factory Compliance Verification & Empirical Grading Rubric

Claims of "Factory Compliance" or "Grade A" within the Dark Software Factory ecosystem are strictly grounded in empirical, falsifiable test execution per **Standard 38** and **Tenet 38 (Toulmin Claim Validation)**. A compliance grade is not an arbitrary badge or marketing assertion; it is a mathematical property of passing 11 deterministic binary gates executed by `./scripts/verify_factory_compliance.sh`.

### 12.1 The 11 Deterministic Governance Gates

| Gate # | Governance Domain | Inspected Artifacts & Deterministic Rules | Failure Condition |
| :---: | :--- | :--- | :--- |
| **01** | **Context Memory** | Presence of `planning/` (or `.planning/`), `INTENT.md`, `PROJECT.md`, `ROADMAP.md`, `STATE.md`, `codebase/`, `journal/`, `artifacts/` | Any missing context file |
| **02** | **Living Documentation** | Complete suite: `README.md`, `docs/HOW_TO_USE.md`, `docs/ARCHITECTURE.md`, `docs/REPLAY_PLAYBOOK.md` | Any missing core document |
| **03** | **Security Hygiene** | AST/grep scan of `src/` and `scripts/` for insecure patterns (`curl \| bash`), presence of `security-reports/` | Insecure pipe-to-shell detected |
| **04** | **Relative Pathing** | Standard 22 scan for hardcoded machine-specific absolute markdown links (`file:///home/` or `file:///Users/`) | Absolute URI link found |
| **05** | **Closed-Loop Hookback** | Valid executable `scripts/hookback.sh` and parsed `planning/factory.config.json` | Missing hookback script or config |
| **06** | **Constitutional Tenets** | Verification of constitutional tenets in `FACTORY_INSTRUCTIONS.md` ($\ge 48$ tenets active) | $< 48$ tenets codified |
| **07** | **GSD Decoupling** | Verification that core `scripts/` and `src/` have zero hard dependencies on optional GSD commands | Core GSD import or hard dependency |
| **08** | **Archetype Templates** | Verification of PTIA archetype templates vault in `templates/archetypes/` ($\ge 10$ active templates) | Incomplete template vault |
| **09** | **Changelog Sync** | Standard 44 consolidated master changelog in `docs/CHANGELOG.md` | Missing or unsynced changelog |
| **10** | **Capability Registry** | Synchronous machine-readable `docs/capabilities.json` and human-readable `docs/CAPABILITIES.md` | Missing or invalid capability manifest |
| **11** | **Standards Monotonicity** | Complete set of 50 monotonically numbered standards in `standards/` with zero index collisions | Count $\ne 50$ or duplicate indices detected |

### 12.2 Objective Grading Scale
* **Grade A (Fully Compliant):** $11 / 11$ gates passed ($100\%$ pass rate, $0$ defects). Prerequisites for production release packaging and upstream synchronization.
* **Grade B (Conditionally Compliant):** $9\text{--}10 / 11$ gates passed (e.g. minor documentation drift or missing optional archaeology directory, zero security defects). Permitted for local development; release blocked until remediated.
* **Grade F (Non-Compliant):** $< 9 / 11$ gates passed, OR any security gate (Gate 03) or standards corruption (Gate 11) defect. All mutations halted.







