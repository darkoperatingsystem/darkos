# Standard 32: DarkOS Domain-Specific Language (DarkLang) & Multi-Scale Execution IR 📜⚡

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 20 (Formal Logic & Compilers) / Tier 50 (Autonomous Swarms)  
**Applicability:** All Orchestrators, Swarm Dispatchers, Intent Parsers, and Execution Loops  
**Related Standards:** [Standard 01 (SDD)](./01_SPEC_DRIVEN_DEVELOPMENT.md), [Standard 08 (DarkOS)](./08_DARK_FACTORY_OPERATING_SYSTEM.md), [Standard 17 (Ontology & Semantics)](./17_ONTOLOGY_AND_SEMANTIC_HARMONY.md), [Standard 27 (Human Primacy & Dual-Audience)](./29_HUMAN_PRIMACY_AND_DUAL_AUDIENCE_ARTIFACTS.md), [Standard 28 (Variable-Gear Autonomy)](./30_VARIABLE_GEAR_AUTONOMY_AND_CONTINUOUS_OBSERVABILITY.md)

---

## 🏛️ Foundational Axiom
> **"DarkOS must be driven by a unified domain language that is both declarative and imperative, backed by a strongly typed Intermediate Representation (DarkIR). The language must be observable, understandable, extensible, and human/machine readable — providing continuous status and work tracking across multiple time-scales, from low-level atomic execution cycles all the way to broad, long-running strategic intents."**

Natural language prompts alone are non-deterministic and ambiguous; raw bash scripts are imperative, brittle, and unobservable; rigid JSON configs are purely declarative, verbose, and unable to model dynamic execution loops. 

The Dark Software Factory resolves this triad through **DarkLang** and **DarkIR**: a domain-specific specification and orchestration language that pairs high-level declarative intent with deterministic imperative workflows.

---

## 1. The Dual-Paradigm Architecture (Declarative + Imperative)

```mermaid
flowchart TD
    subgraph HumanAgent ["Dual-Audience Source Layer"]
        DL["DarkLang Source Code (.dark / .darklang)"]
    end

    subgraph Compiler ["DarkOS Language Frontend"]
        PARSE["AST Parser & Invariant Type-Checker"]
        IR_GEN["IR Synthesizer (DarkIR DAG)"]
        DL --> PARSE
        PARSE --> IR_GEN
    end

    subgraph CoreIR ["DarkIR Intermediate Representation"]
        IR_DAG["Strongly Typed Operation & State DAG\n(Multi-Scale Temporal Horizons)"]
        IR_GEN --> IR_DAG
    end

    subgraph BackendTargets ["Pluggable Backend Compilation Targets"]
        B1["Bash / POSIX Shell Scripts (Low-Level Execution)"]
        B2["Python DarkOS Orchestrator Engine (In-Process)"]
        B3["Container & Kubernetes Task Definitions (OCI/Job)"]
        B4["Subagent Swarm Prompts & Checklists (LLM Prompts)"]
        IR_DAG --> B1
        IR_DAG --> B2
        IR_DAG --> B3
        IR_DAG --> B4
    end
```

### 1.1 Declarative Sub-Language (What Must Be True)
Defines target states, domain invariants, capability constraints, acceptance gates, and semantic bindings:
- **Intents:** Strategic outcomes, goals, and business deliverables.
- **Invariants:** Formal constraints that must never be violated (e.g., `no_absolute_paths`, `coverage >= 0.90`, `zero_lateral_writes`).
- **Topology:** Repositories, nodes, URIs, and resource requirements.
- **Verification Contracts:** Criteria that must evaluate to `true` before phase graduation.

### 1.2 Imperative Sub-Language (How Work Executes)
Defines deterministic operational steps, control flow, error recovery, and tool invocations:
- **Workflows & Phases:** Sequential or parallel DAG task tracks.
- **Atomic Operations:** File mutations, git commits, build executions, test assertions.
- **Dynamic Loops:** Anti-spinning retries with bounded backoff (`retry max: 3`).
- **Emergency Handlers:** Signal trapping, state serialization, and atomic rollback triggers.

---

## 2. Multi-Scale Temporal Lattice (Time-Horizon Tracking)

Work in the Dark Software Factory spans vastly different temporal dimensions. DarkLang and DarkIR natively model and track execution state across **4 nested time horizons**:

| Temporal Horizon | Unit of Time | Primary Entity | Operational Scope | Example DarkLang Primitive |
| :--- | :--- | :--- | :--- | :--- |
| **Level 4: MACRO** | Months / Quarters | **Epoch / Initiative** | High-level strategic evolution, architectural paradigms, fleet re-platforming | `epoch "2026-Autonomous-Mesh"` |
| **Level 3: MESO** | Days / Weeks | **Milestone / Phase** | Epics, version releases, multi-repository migrations, capability strata | `milestone "v1.19.0" { phase "Scaffold" }` |
| **Level 2: MICRO** | Hours / Minutes | **Task / Plan Wave** | Implementation plans, feature modules, subagent swarms, test suites | `task "ImplementDriftAudit" { wave: 1 }` |
| **Level 1: NANO** | Seconds / Milliseconds | **Cycle / Atomic Op** | AST transforms, file writes, compiler runs, test assertions, git commits | `step "VerifyAST" { exec "pytest test/" }` |

### 2.1 Unified Temporal State Machine
Every node across all four horizons shares a uniform lifecycle state:
$$\text{State} \in \{\text{PENDING}, \text{DISPATCHED}, \text{RUNNING}, \text{VERIFYING}, \text{CONVERGED}, \text{BLOCKED}, \text{HALTED}\}$$

---

## 3. Concrete DarkLang Syntax Example

```darklang
// ==============================================================================
// DarkLang Manifest: Pristine Workspace Restructuring & Verification
// ==============================================================================

intent "WorkspaceEcosystemMigration" {
    epoch: "2026-Q3"
    horizon: meso
    tier: 10
    author: "Dark Software Factory Lead"

    invariants {
        assert no_absolute_paths
        assert zero_destructive_mv
        assert test_coverage >= 0.90
        assert lateral_writes == blocked
    }

    target {
        root: darkos://ecosystem
        domains: 9
    }
}

workflow "EcosystemProvisionAndAudit" {
    gear: 2 // Bounded Autonomous
    timeout: 3600s

    phase "ScaffoldDomains" {
        horizon: micro
        step "EnsureDirectoryHierarchy" {
            horizon: nano
            exec darkos.workspace.scaffold(target: "darkos://ecosystem")
            verify filesystem.exists("darkos://ecosystem/autonomous-ai")
        }
    }

    phase "PristineCloning" {
        horizon: micro
        concurrency: 4

        parallel for repo in ecosystem.repositories {
            step "CloneNode" {
                horizon: nano
                when repo.missing_in_target {
                    git clone repo.remote -> repo.canonical_path
                    verify git.status(repo.canonical_path) == clean
                }
            }
        }
    }

    phase "FleetVerification" {
        horizon: micro
        step "AuditCompliance" {
            horizon: nano
            run darkos.audit(target: "darkos://ecosystem")
            assert compliance.grade == "A"
        }
        step "ExecuteTestSuites" {
            horizon: nano
            run pytest("test/")
            assert test.exit_code == 0
        }
    }
}
```

---

## 4. The DarkOS Intermediate Representation (DarkIR)

The Intermediate Representation (DarkIR) decouples the human-readable language frontend from concrete target execution platforms.

### 4.1 Core Invariants of DarkIR
1. **Strongly Typed Directed Acyclic Graph (DAG):** Circular execution dependencies are prohibited by construction.
2. **Deterministic Serialization:** DarkIR serializes Losslessly to JSON and YAML for context storage in `planning/ir/`.
3. **Multi-Target Lowering (Compilation Passes):**
   - **Pass 1 (Type & Invariant Checking):** Validates that all invariants are syntactically sound and non-contradictory.
   - **Pass 2 (DAG Scheduling & Wave Parallelization):** Decomposes tasks into concurrent dependency waves.
   - **Pass 3 (Backend Emission):** Lowers DarkIR into target shell scripts, Python orchestrators, or subagent prompts.

---

## 5. Tooling & CLI Integration

DarkOS provides first-class primitives for DarkLang:
- `darkos lang validate <manifest.dark>`: Statically type-checks invariants and syntax.
- `darkos lang inspect <manifest.dark>`: Displays the compiled DarkIR DAG and multi-scale temporal schedule.
- `darkos lang compile <manifest.dark> --target [bash|python|json]`: Lowers DarkLang to low-level target runtime.
- `darkos lang run <manifest.dark> [--gear 1|2|3]`: Executes the compiled workflow through the DarkOS orchestrator.
