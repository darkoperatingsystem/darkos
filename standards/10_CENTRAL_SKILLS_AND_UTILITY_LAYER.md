# Standard 10: Central Skills Repository, Capability Lattice Poset & Principle Synchronization

## 🏛️ Overview
High-assurance autonomous software engineering across multi-agent swarms requires a mathematically stratified capability hierarchy. 

To eliminate circular reasoning, mutually recursive deadlocks, and scattered directive drift across repositories, the Dark Software Factory establishes:
1. A **7-Stratum Bounded Semi-Lattice Poset (L, ⊆)** formally defined in `feed-brain-gh`.
2. A **Tier 10 Central Skills & Utility Layer** (`central_skills`) providing foundational utilities, compliance checkers, and factory directives.
3. A **Deterministic Principle Synchronization Protocol** (`update_factory_principles.sh`) that propagates standards and links skills to global agent discovery (`~/.gemini/config/skills/`).

---

## 1. Mathematical Capability Lattice Stratification (L, ⊆)

Every repository, subsystem, and capability within the Dark Software Factory ecosystem is assigned a discrete stratum tier within a bounded partially ordered set (poset) semi-lattice:

| Tier | Stratum Name | Capability Types (`CapabilityType`) | Description & Role |
| :--- | :--- | :--- | :--- |
| **Tier 10** | **Foundational Infrastructure & Base Utility ($\bot$ Infimum)** | `INFRASTRUCTURE_K8S`, `UTILITY_BACKUP`, `UTILITY_LAYER` | Zero upstream dependencies. Consumed universally by all higher strata. Hosts `central_skills`, container base images, and core OS harness. |
| **Tier 20** | **Core Compilers, Type Systems & Formal Logic** | `ONTOLOGY_LOGIC`, `COMPILER_IR` | Formal grammars, AST parsers, intermediate representations (IR), model verification, bounded invariant logic, and type systems bound to `dsfo:FormalLogicVerifierRole` and `dsfo:OntologyTranslatorRole` (`bil`, `bilz`, and `clif2OntoLogic` are pluggable, removable reference providers resolved via `SubstrateRegistry`). |
| **Tier 30** | **Knowledge Graphs & Data Architecture** | `KNOWLEDGE_GRAPH`, `DATA_ARCHITECT` | Property graphs (OpenCypher, NetworkX, SQLite FTS5), relational schemas, and cross-repo architectural knowledge extraction (`feed-brain-gh`). |
| **Tier 40** | **Governance, Security & FinOps** | `SECURITY_SCANNING`, `FINOPS_TOKEN_TRACKING`, `METRICS_MONITORING` | CVSS 3.1 & OWASP security audits, token quota trackers, CI budget guards, and telemetry monitors. |
| **Tier 50** | **Autonomous AI Agent Swarms & Skills** | `AI_AGENT_ORCHESTRATION`, `SKILLS_SIDEWAYS`, `EVALUATION_FRAMEWORK` | Autonomous dark factory orchestrators (`dark-software-factory`), multi-agent evaluation suites, and sideways skill execution. |
| **Tier 60** | **Developer Tooling & CLI Drivers** | `DEVELOPER_TOOLING` | High-level CLI commands, terminal cockpits (`factory_status.sh`), repo bootstrappers, and interactive developer replays. |
| **Tier 70** | **User Interfaces & Presentation Layer ($\top$ Supremum)** | `UI_FRONTEND` | Visual web cockpits, design systems, graphical telemetry views, and human inspection consoles. |
| **Tier 80** | **Other / Unclassified** | `OTHER` | Unclassified or auxiliary domain assets. |

---

## 2. Lattice-Based Loop Prevention & Cycle Elimination Engine

Mutual recursion and circular dependencies between autonomous swarms and repositories cause infinite execution loops and context collapse. The factory strictly enforces the **Poset Monotonicity Invariant**:

```mermaid
flowchart TD
    subgraph Tier10["Tier 10: Infrastructure & Utility (central_skills)"]
        T10["Infimum ⊥"]
    end
    subgraph Tier20["Tier 20: Compilers & Logic (OntoLogic)"]
        T20["AST, IR, Compilers"]
    end
    subgraph Tier30["Tier 30: Knowledge Graphs (feed-brain-gh)"]
        T30["Cypher, NetworkX, DB"]
    end
    subgraph Tier40["Tier 40: Governance & FinOps"]
        T40["Security & Token Tracking"]
    end
    subgraph Tier50["Tier 50: Autonomous Swarms & Skills"]
        T50["Dark Factory Orchestration"]
    end
    subgraph Tier60["Tier 60: Developer Tooling"]
        T60["CLI Drivers & Status Cockpits"]
    end
    subgraph Tier70["Tier 70: User Interfaces (uitoolbox)"]
        T70["Supremum ⊤"]
    end

    Tier10 --> Tier20
    Tier20 --> Tier30
    Tier30 --> Tier40
    Tier40 --> Tier50
    Tier50 --> Tier60
    Tier60 --> Tier70
```

### 2.1 Monotonic Dependency Rules
1. **Upstream $\to$ Downstream Ordering:** For any dependency or synergy edge $(u, v)$, the stratum rank must satisfy:
   $$\text{stratum}(u) \le \text{stratum}(v)$$
2. **Back-Edge Inhibition:** If an edge $(u, v)$ would introduce a cycle ($\text{has\_path}(G, v, u) = \text{True}$), the back-edge is automatically inhibited and diagnosed (`INHIBITED_BACK_EDGE`).
3. **Self-Loop Rejection:** Self-referential loops ($u = v$) are rejected immediately (`SELF_LOOP_REJECTED`).
4. **Guaranteed Directed Acyclic Graph (DAG):** The resulting inter-repository ecosystem graph is provably a DAG with a valid topological sort.

---

## 3. Tier 10 Central Skills Repository Anatomy (`central_skills`)

The Tier 10 central skills repository is an optional sibling checkout, located through configuration (for example `~/src/central_skills`):

```
central_skills/
├── standards/                              # Synchronized factory standards (01 to 11)
│   ├── 01_SPEC_DRIVEN_DEVELOPMENT.md
│   ├── ...
│   └── 10_CENTRAL_SKILLS_AND_UTILITY_LAYER.md
├── skills/                                 # Production agent skills
│   ├── dark-software-factory/SKILL.md      # Master lights-out autonomous orchestrator
│   ├── repo-assimilation/SKILL.md          # < 30s context onboarding protocol
│   ├── update-factory-principles/SKILL.md  # Synchronizes factory principles & directives
│   ├── security-evaluate/SKILL.md          # CVSS 3.1 & OWASP vulnerability audit
│   ├── security-remediate/SKILL.md         # Automated security patching engine
│   └── benchmark-audit/SKILL.md            # Multi-agent eval suite validator
├── scripts/                                # Universal automation harnesses
│   ├── bootstrap_repo.sh                   # One-command factory repo bootstrapper
│   ├── update_factory_principles.sh        # Distributes principles updates to downstream repos
│   ├── verify_factory_compliance.sh        # Universal compliance audit engine
│   ├── factory_status.sh                   # Real-time terminal telemetry cockpit
│   └── init_factory_repo.sh                # Initialization script
├── templates/                              # Master canonical factory templates
│   ├── INTENT_TEMPLATE.md
│   ├── PROJECT_PURPOSE_TEMPLATE.md
│   ├── ROADMAP_TEMPLATE.md
│   ├── STATE_TEMPLATE.md
│   ├── PLAN_TEMPLATE.md
│   └── PULL_REQUEST_TEMPLATE.md
├── .planning/                              # Self-context memory
└── README.md
```

---

## 4. Principle: Bounded Autonomous Work & Productive Convergence

All skills within the Central Skills Repository enforce the **Bounded Convergence Invariant**:

### 4.1 Bounded Intent & Scope Gates
1. **Mandatory Intent Confirmation:** Never generate implementation code or perform non-trivial refactoring without confirmed intent recorded in `.planning/INTENT.md` and authorized via a signed Go-Ahead Order (`[ APPROVED_FOR_AUTONOMOUS_EXECUTION ]`).
2. **Explicit Non-Goals:** Every task must record explicit non-goals to prevent scope creep.

### 4.2 Productive Convergence vs. Wheel-Spinning
- **Authorization for Indefinite Work:** Autonomous swarms are authorized to execute continuously and indefinitely *so long as* each iteration produces measurable forward delta:
  - New passing test cases.
  - Increased statement/branch coverage (toward the 90% target).
  - Clean compiler passes with zero warnings (`-Wall -Werror`).
  - Verified security fixes and synchronized living documentation.
- **Anti-Spinning Loop Detection:**
  - If an autonomous agent encounters $> 3$ consecutive failed attempts on the same compiler error or test failure without delta convergence, it must halt immediately.
  - The agent logs an actionable blocker in `.planning/STATE.md` under `Blockers & Open Questions` and pauses for guidance rather than burning tokens in endless retries.

### 4.3 Ontological Formal Verification Binding (`Inv-Onto-Bind-01`)
Normative formal logic verification and ontology translation requirements are bound to Tier 3 DSF-O ontological roles:
- **`dsfo:FormalLogicVerifierRole`**: SMT solving, bounded invariant verification, and model checking. Reference substrates (`bil`, `bilz`, `OntoLogic`) are pluggable, removable providers resolved via `SubstrateRegistry`.
- **`dsfo:OntologyTranslatorRole`**: Common Logic (ISO/IEC 24707) and ontology translation into executable logic. Reference substrates (`clif2OntoLogic`) are pluggable, removable providers resolved via `SubstrateRegistry`.
Control-plane bridges bind to these ontological roles rather than hardcoded repository names or sibling directory paths.

---

## 5. Principle Synchronization Protocol (`update_factory_principles.sh`)

When factory operating standards, tenets, or skills evolve:
1. Update master directives in `factory_instructions/FACTORY_INSTRUCTIONS.md` and `standards/`.
2. Run `scripts/update_factory_principles.sh` to:
   - Synchronize skills, scripts, templates, and standards to `central_skills/`.
   - Update global agent discovery symlinks in `~/.gemini/config/skills/`.
   - Optionally update downstream repositories with the latest compliance audit scripts.
