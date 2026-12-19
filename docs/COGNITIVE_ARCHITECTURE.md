# Cognitive Architecture of the Dark Software Factory Operating System (DarkOS) 🧠⚙️

**Document Version:** v1.0.0-PROPOSAL  
**Author:** Dark Software Factory Swarm / Antigravity Lead  
**Status:** PROPOSED FOR HUMAN REVIEW & COLLABORATION  
**Lattice Classification:** Tier 0 (Constitutional Architecture & Meta-Kernel)  
**Related Repositories:** [`factory_instructions`](../), `central_skills`, `feed-brain-gh`, `seed-brain-gh`

---

## 🌌 Executive Abstract & Core Thesis

Traditional software development environments treat software engineering as an ad-hoc series of interactive chat turns. The **Dark Software Factory Operating System (DarkOS)** reconceptualizes software construction as a **deterministic, cybernetic, multi-agent cognitive loop** operating over a mathematically bounded state space.

DarkOS functions as an autonomous, lights-out cognitive substrate. Once human intent is calibrated and formal go-ahead orders are signed, the operating system transitions into 100% hands-off autonomous execution: synthesizing ASTs, executing 4-tier verification pyramids, harvesting collective learnings, and projecting knowledge bidirectionally across the enterprise fleet.

```
                  ┌────────────────────────────────────────────────────────┐
                  │                 HUMAN SPARK & INTENT                   │
                  │   Problem Statement, Scope Contract, Go-Ahead Order    │
                  └───────────────────────────┬────────────────────────────┘
                                              │ Formal Intent Hand-Off
                                              ▼
       ┌──────────────────────────────────────────────────────────────────────────────┐
       │                DARK SOFTWARE FACTORY COGNITIVE ENGINE (DarkOS)               │
       │                                                                              │
       │  ┌──────────────────────┐  Deliberative   ┌───────────────────────────────┐  │
       │  │  Executive Planning  │ ──────────────> │  Swarm Motor & AST Synthesis  │  │
       │  │  (Prefrontal Cortex) │ <────────────── │  (TDD Red-Green-Refactor Loop)│  │
       │  └──────────┬───────────┘    Reflex Arc   └───────────────┬───────────────┘  │
       │             │                                             │                  │
       │             ▼                                             ▼                  │
       │  ┌──────────────────────┐                 ┌───────────────────────────────┐  │
       │  │  Temporal Memory     │                 │  Meta-Cognitive Immune Guard  │  │
       │  │  (.planning / State) │                 │  (Doubt-Driven Adversary)     │  │
       │  └──────────▲───────────┘                 └───────────────┬───────────────┘  │
       │             │                                             │                  │
       └─────────────┼─────────────────────────────────────────────┼──────────────────┘
                     │                                             │
      Sensory Stream │ Ingest ASTs & Journals       Harmonize &    │ Non-Destructive
       (feed-brain)  │                             Seed (seed-brain)│ Injection
                     │                                             │
       ┌─────────────┴─────────────────────────────────────────────▼──────────────────┐
       │             CENTRAL COLLECTIVE INTELLIGENCE VAULT (Tier 10)                  │
       │      Ecosystem Knowledge Graph • Central Skills • Poset Lattice Semi-Order   │
       └──────────────────────────────────────────────────────────────────────────────┘
```

---

## 🏛️ The 7-Layer Cognitive Mind Stack

DarkOS is structured into seven strictly separated architectural planes, inspired by cognitive neuroscience and distributed operating system kernels:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│  LAYER 6: META-COGNITIVE & IMMUNE GOVERNANCE                                │
│  Doubt-Driven Adversarial Review • Nyquist Auditor • Factory Compliance Gate│
├─────────────────────────────────────────────────────────────────────────────┤
│  LAYER 5: MOTOR & EFFECTOR SUBSYSTEM                                        │
│  seed-brain-gh • Invariant Block Injection • AST Synthesizers • SemVer Sync │
├─────────────────────────────────────────────────────────────────────────────┤
│  LAYER 4: EXECUTIVE CONTROLLER & DELIBERATIVE REASONING                     │
│  Socratic Intent Engine • Constraint Contracts • Task DAG Decomposer • TDD  │
├─────────────────────────────────────────────────────────────────────────────┤
│  LAYER 3: EPISTEMIC & LONG-TERM COLLECTIVE MEMORY                           │
│  feed-brain-gh Knowledge Graph • central_skills Vault • Process Archaeology │
├─────────────────────────────────────────────────────────────────────────────┤
│  LAYER 2: PERCEPTION & TEMPORAL WORKING MEMORY                              │
│  .planning/ Active Field • State & Intent Anchors • MemPalace • Graphify    │
├─────────────────────────────────────────────────────────────────────────────┤
│  LAYER 1: SENSORY AFFERENT INGESTION                                        │
│  AST Parsers • Git Commit Streams • CI Telemetry • Log Harvesters           │
├─────────────────────────────────────────────────────────────────────────────┤
│  LAYER 0: PHYSICAL SUBSTRATE & ISOLATION KERNEL                             │
│  Git Worktree Namespaces • POSIX Sandbox • Native Compilers • SQLite Caches │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

### Layer 0: Physical Substrate & Isolation Kernel
- **Worktree Virtualization:** Every task or wave executes within an ephemeral, isolated workspace or git worktree (`using-git-worktrees`), eliminating side-effects on the parent branch.
- **Hermetic Build Toolchains:** GHC, Python virtualenvs, Rust cargo workspaces, and Node runtime isolation.
- **Local Persistence Layer:** Embedded SQLite with WAL mode (`ecosystem_graph.db`) for sub-millisecond local graph querying.

---

### Layer 1: Sensory Afferent Ingestion (`feed-brain-gh`)
- **AST Harvesters:** Continuous Tree-Sitter and Language Server Protocol (LSP) indexing across all local repositories (for example `~/src/**`).
- **Telemetry Ingestion:** Real-time capture of compilation warnings, test failure stacks, linter violations, and git commit deltas.
- **Ambient Drift Detectors:** Monitors dependencies, SemVer version discrepancies, and out-of-sync shared protocols.

---

### Layer 2: Perception & Temporal Working Memory
- **Persistent State File Contexts (`.planning/`):**
  - [`INTENT.md`](../templates/INTENT_TEMPLATE.md): Bound intent contract, problem framing, and signed Go-Ahead order.
  - [`PROJECT.md`](../templates/PROJECT_PURPOSE_TEMPLATE.md): Scopes, target personas, non-goals, and boundary invariants.
  - [`ROADMAP.md`](../templates/ROADMAP_TEMPLATE.md): Structured phases, dependency topology, and progress meters.
  - [`STATE.md`](../templates/STATE_TEMPLATE.md): Active task pointers, active blockers, and immediate next steps.
  - [`codebase/`](../templates/CODEBASE_MAP_TEMPLATE.md): Architectural maps, data flow schemas, and test harnesses.
- **Context Virtualization:** Dynamically pulls relevant slices of code and graph dossiers into the active attention window, preventing prompt saturation.

---

### Layer 3: Epistemic & Long-Term Collective Memory
- **Ecosystem Knowledge Graph:** Centralized graph index mapping capabilities, symbols, and cross-repo dependencies to the **7-Stratum Bounded Poset Lattice (L, ⊆)**:
  $$\text{Tier 10 (Infimum)} \sqsubseteq \text{Tier 20} \sqsubseteq \text{Tier 30} \sqsubseteq \text{Tier 40} \sqsubseteq \text{Tier 50} \sqsubseteq \text{Tier 60} \sqsubseteq \text{Tier 70 (Supremum)}$$
- **Universal Skill Vault (`central_skills`):** Tier 10 central registry of all harvested agent capabilities (Standard 15).
- **Process Archaeology ([`tools/incidental/`](../standards/12_INCIDENTAL_TOOLING_AND_PROCESS_ARCHAEOLOGY.md)):** Preserved ad-hoc diagnostic scripts, parsers, and test harnesses.
- **Universal Process Journals ([`.planning/journal/`](../standards/13_UNIVERSAL_JOURNALING_AND_OMNIDIRECTIONAL_FLOW.md)):** Narrative records of intent, deltas, forensic gotchas, and speculative hypotheses.

---

### Layer 4: Executive Controller & Deliberative Engine
- **Socratic Intent Resolution:** Uses interview techniques (`interview-me`, `spec-driven-development`) to eliminate ambiguity before planning.
- **Constraint Contracts ([`CONSTRAINTS.md`](../standards/01_SPEC_DRIVEN_DEVELOPMENT.md)):** Strict non-negotiable thresholds for coverage ($\ge 90\%$), static typing, lint rules, and zero warnings.
- **Wave-Based Parallel Swarm Dispatcher:** Breaks phases into independent SPIDR slices executed by parallel subagents (`dispatching-parallel-agents`, `subagent-driven-development`).
- **Strict TDD Synthesis Loop:**
  $$\text{Red (Executable Failing Test)} \longrightarrow \text{Green (Minimal AST Patch)} \longrightarrow \text{Refactor (Clean AST)}$$

---

### Layer 5: Motor & Effector Subsystem (`seed-brain-gh` & `/darkseed`)
- **Non-Destructive Invariant Injection:**
  ```markdown
  <!-- SEED_BRAIN_GH_START: <anchor-id> -->
  ... Living graph indexes, upstream/downstream synergy pointers ...
  <!-- SEED_BRAIN_GH_END: <anchor-id> -->
  ```
- **AST Modification Engine:** Employs precise block replacements and syntax tree rewrites rather than destructive whole-file rewrites.
- **Release Automation:** Packages deterministic tarballs with SHA256 signatures (`package_release.sh`).

---

### Layer 6: Meta-Cognitive & Immune Governance
- **Doubt-Driven Adversarial Review:** Spawns a clean-context adversary subagent (`doubt-driven-development`) to cross-examine plans, code diffs, and security boundaries.
- **4-Tier Verification Pyramid:**
  1. *Tier 1 (Unit):* Fast in-memory AST tests ($\ge 90\%$ branch/statement coverage).
  2. *Tier 2 (Integration):* Subsystem boundaries, DB migrations, IPC communications.
  3. *Tier 3 (Functional / E2E):* User journeys, CLI runs, browser devtools verification.
  4. *Tier 4 (Security):* OWASP Top 10 scanning, CVE DB cross-referencing, zero pipe-to-shell audits.
- **Self-Healing Immune Synchronization:** Runs `update_factory_principles.sh` and `harvest_collective_skills.py` to auto-remediate out-of-sync standards.

---

## 🔄 The 3 Cybernetic Feedback Loops

DarkOS operates through three nested, time-scale-separated feedback loops:

```mermaid
flowchart TD
    subgraph Inner ["1. Reflex Loop (Milliseconds to Seconds)"]
        AST_EDIT["AST Modification"] --> TEST["Instant Test Execution"]
        TEST -->|Failure| FIX["AST Auto-Fix"]
        FIX --> TEST
    end

    subgraph Middle ["2. Deliberative Loop (Minutes to Hours)"]
        INTENT["Human Intent Record"] --> PLAN["Wave Planning & DAG"]
        PLAN --> SWARM["Autonomous Swarm Execution"]
        SWARM --> PYRAMID["4-Tier Verification Pyramid"]
        PYRAMID -->|Pass| COMMIT["Atomic Git Commit & Tag"]
    end

    subgraph Outer ["3. Collective Convergence Loop (Continuous)"]
        JOURNAL["Universal Journaling (.planning/journal/)"] --> FEED["feed-brain-gh (Sensory Harvester)"]
        FEED --> KG["Collective Knowledge Graph & Central Skills"]
        KG --> SEED["seed-brain-gh / /darkseed (Motor Seeder)"]
        SEED --> FLEET["Fleet Repositories (Tiers 10-70)"]
        FLEET --> JOURNAL
    end

    Inner --> Middle
    Middle --> Outer
```

### 1. The Inner Reflex Loop ($< 1\text{s}$)
Operates inside the active development worktree. Drives test-driven compilation and AST verification without human intervention.

### 2. The Deliberative Milestone Loop ($1\text{m} - 1\text{h}$)
Orchestrates multi-subagent execution waves against `.planning/ROADMAP.md` milestones. Employs Doubt-Driven Review before releasing code to `main`.

### 3. The Collective Convergence Loop (Continuous / Omnidirectional)
Propagates discoveries across all repositories in the organization. When a bug fix or new skill is developed in one repo, it is harvested into `central_skills` and indexed in `feed-brain-gh`, enabling all other repositories to benefit immediately.

---

## 💡 Key Architectural Innovations & Ideas

### 1. "Zero-Drift" Collective Skill Vault
Every repository serves as both a consumer and a generator of intelligence. By harvesting skills during every scan into `central_skills` (Standard 15), the fleet's collective capability grows monotonically.

### 2. Poset Lattice Monotonicity Contract
Cross-repo dependencies must form a strict Partial Order (L, ⊆). Circular dependencies between repositories (e.g. `Tier 20` depending on `Tier 50`) are rejected at the kernel level by `verify_factory_compliance.sh`.

### 3. Ambient Cognitive Guidance via Non-Destructive Injections
Rather than overwhelming agent prompts with massive static context, `seed-brain-gh` injects targeted, passive guidance blocks (`<!-- SEED_BRAIN_GH_START -->`) directly into the repository's `.planning/codebase/` and `README.md` files.

### 4. Process Archaeology as First-Class Artifacts
Incidental tools (scratch parsers, migration scripts, simulation probes) built during a session are cataloged and committed. Future swarms mine these tools to understand the *why* behind historical decisions.

---

## 🚀 Proposed Implementation Roadmap for DarkOS Kernel

| Phase | Milestone Name | Key Deliverables |
| :--- | :--- | :--- |
| **Phase 1** | **Foundational Kernel & IPC** | Formalize agent message protocol (JSONL envelopes), session worktree manager, and shared SQLite graph daemon. |
| **Phase 2** | **Continuous Sensory Daemon (`feedd`)** | Background filesystem watcher parsing AST changes, updating `feed-brain-gh` in real-time. |
| **Phase 3** | **Autonomous Motor Daemon (`seedd`)** | Scheduled non-destructive injection engine auto-updating living indexes and skill symlinks. |
| **Phase 4** | **Central Telemetry Cockpit UI** | Web-based real-time observer console (D3/Cytoscape topology graph, swarm state, test pass rates, live journals). |
| **Phase 5** | **Self-Hosting DarkOS Swarm** | DarkOS manages its own upgrades, dependency bumps, security audits, and continuous deployments hands-off. |
