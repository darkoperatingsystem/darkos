# Repository Architecture: Software Engineering Factory Instructions & DarkOS Kernel

## 1. High-Level Subsystem Topology

```mermaid
flowchart TD
    ROOT["factory_instructions/ (Repository Root)"] --> DIRECTIVES["FACTORY_INSTRUCTIONS.md & README.md (47 Tenets)"]
    ROOT --> STANDARDS["standards/ (Standards 01 to 48 Monotonic)"]
    ROOT --> CONTROL["src/darkos/ (DarkOS Control Kernel, CLI & Engines)"]
    ROOT --> ONTOLOGY["src/darkos/ontology/ (4-Tier Realist Ontologies & Spider)"]
    ROOT --> TEMPLATES["templates/ (Planning & 32 PTIA Node Archetypes)"]
    ROOT --> SKILLS["skills/ (Harvested & Harmonized Swarm Skills)"]
    ROOT --> DOCKER["docker/ (Dockerfile.cvm, Dockerfile.appliance, Services)"]
    ROOT --> SCRIPTS["scripts/ (hookback.sh, verify_factory_compliance.sh, bootstrap)"]
    ROOT --> PLANNING[".planning/ (Persistent Context, Intent, Roadmap & State)"]
    ROOT --> TESTS["test/ (215 Pytest Unit, Integration & Resilience Tests)"]

    subgraph ControlKernel ["DarkOS Control Kernel (src/darkos/)"]
        CTL_CLI["cli.py & commands/ (22 Subcommands)"]
        CTL_RUNTIME["control/runtime.py & machinery.py (LangGraph State Graph)"]
        CTL_ROLES["control/roles.py (LineLead, SafetyOfficer, FloorLead)"]
        CTL_SYNTH["control/synthesizer.py (Transactional Code Synthesizer)"]
        CTL_LLM["control/llm.py & circuit_breaker.py (Multi-Tier LLM Cascade)"]
        CTL_CVM["control/cvm.py & executor.py (COW Sandbox & Fallbacks)"]
        CTL_FLEET["control/fleet.py (Poset Stratum, Cleanliness Gate & FleetLock)"]
        CTL_IMAGE["control/image.py (CVM Image, Live ISO & Birth Lifecycle)"]
        CTL_LANG["lang/ (DarkLang DSL & DarkIR Multi-Scale Horizons)"]
        CTL_INTRO["introspect/ (Dual-Gate Complexity Analyzer)"]
        CTL_CHANGELOG["control/changelog.py (Standard 44 Pre-Commit Gate)"]
        CTL_WS["workspace.py (9-Domain Semantic Routing & Drift Audit)"]
    end

    CONTROL --> ControlKernel
```

---

## 2. Directory Map & Module Responsibilities

### Root Constitutional Directives & Standards
- `FACTORY_INSTRUCTIONS.md`: Consolidated master operating directives, 47 foundational tenets, and constitutional invariants.
- `standards/`: 48 formal engineering standards numbered monotonically `01` through `48` covering SDD (01), testing bar (04), security (05), workspace topology (19), triadic symbiosis (20), relative pathing (22), CRMA (31), DarkLang (32), determinism (39), PTIA (42), CVM sandboxing (43), pre-commit changelog sync (44), capability manifests (45), KVM disk appliances (46), DarkAgent communication (47), and recursive capability propagation (48).
- `docs/STANDARDS.md` & `standards/README.md`: Master indices of all 48 uncollided standards.

### DarkOS Source Core (`src/darkos/`)
- `cli.py`: Central CLI entry point with command dispatcher and global flags (`--version`, `--target-dir`).
- `commands/`: Modular command definitions registered in `src/darkos/commands/registry.py`:
  - `status`: Live cockpit rendering node topology, health, and compliance badges.
  - `boot`: Multi-agent autonomous factory boot loop with LangGraph machinery.
  - `fleet`: Cross-repository fleet synchronization (`status`, `sync`, `inject`, `verify`) with `FleetLock`.
  - `init`: Python-native repository scaffolder with Poset stratum assignment.
  - `image`: Hermetic container and live bootable ISO builder (`darkos image build`, `darkos iso build`).
  - `standards`: Standards registry inspector (`darkos standards [--json]`).
  - `changelog`: Pre-commit changelog and documentation freshness validator (`darkos changelog verify`).
  - `capabilities`: Line-level capability manifest query and schema verifier (`darkos capabilities [--verify]`).
  - `logo`: MS-DOS CP437 16-color ANSI retro splash screen renderer (`darkos logo [--plain]`).
  - `workspace`: 9-domain semantic workspace scaffolder, clone engine, and drift detector.
  - `introspect`: AST cyclomatic complexity, behemoth forecasting, and dual-gate validator.
  - `lang`: DarkLang compiler, lexer, and DarkIR execution pipeline.
  - `audit`, `bootstrap`, `birth`, `update`: Ecosystem maintenance commands.
- `control/`: Autonomous execution kernel:
  - `runtime.py`: `FactoryRuntime` coordinating multi-agent execution loops, intent ingestion, and commit triggering.
  - `machinery.py`: LangGraph state machine formulation with conditional edges and state checkpoints.
  - `roles.py`: Role nodes (`line_lead_node`, `safety_officer_node`, `floor_lead_node`).
  - `synthesizer.py`: `CodeSynthesizer` with in-memory pre-mutation snapshotting, AST diff inspection, and rollback.
  - `llm.py` & `circuit_breaker.py`: Multi-tier provider cascade (Cloud $\to$ Local Ollama/vLLM $\to$ Offline heuristic) with 3-state circuit breaker.
  - `executor.py`: `BaseExecutor`, `SubprocessExecutor`, and `ExecutorFactory`.
  - `cvm.py`: `CVMExecutor` with ephemeral container sandboxing, Copy-on-Write (COW) isolation, and user namespace mapping (`--userns=keep-id`).
  - `fleet.py`: `FleetSynchronizer`, `FleetLock` (POSIX fcntl mutual exclusion), `FleetTransaction` (two-phase rollback), and non-destructive anchor engine.
  - `image.py`: `CVMImageBuilder`, `CVMISOBuilder` (with toolchain probing), and `BirthLifecycle`.
  - `init.py`: `RepositoryScaffolder` parameter projection engine.
  - `intent.py`: `IntentIngestor` parsing `planning/INTENT.md` and `planning/STATE.md`.
  - `git.py`: `GitCommitter` creating Standard 13 four-part synchronous journals and atomic commits.
  - `paths.py`: Universal repository root resolver `find_factory_root()`.
  - `safety.py`: `SafetyOfficer` enforcing path containment, blocking raw devices, and filtering shell execution.
  - `harvest.py`: `SkillHarvester` discovering, indexing, and harmonizing distributed agent skills into `central_skills`.
  - `changelog.py`: `ChangelogManager` parsing and updating `docs/CHANGELOG.md`.
- `ontology/`: 4-Tier Realist Ontologies (BFO 2020, CCO, DSF) and spidering engine (`RealistOntologyEngine`).
- `workspace.py`: 9-domain semantic taxonomy (`~/ecosystem/`) and drift detection engine (`WorkspaceManager`).
- `introspect/`: AST metrics parser, nesting analyzer, and complexity reporting engine.
- `lang/`: DarkLang lexer, parser, and 4-tier temporal horizon DarkIR compiler.

### Ancillary Subsystems
- `docker/`: Ephemeral container and appliance definitions (`Dockerfile.cvm`, `Dockerfile.appliance`, `darkos-birth.service`).
- `templates/`: Canonical planning templates and 32 standalone node archetype templates in `templates/archetypes/node/`.
- `skills/`: Autonomous agent skills (`dark-software-factory`, `darkseed`, `factory-report`, `changelog-sync`, `repo-assimilation`, `update-factory-principles`).
- `scripts/`: Operational scripts (`hookback.sh`, `verify_factory_compliance.sh`, `bootstrap_repo.sh`, `build_cvm_image.sh`, `build_cvm_iso.sh`) and deprecation wrappers (`factory_status.sh`, `darkos_discover.py`, `harvest_collective_skills.py`, `migrate_workspace.py`, `init_factory_repo.sh`, `show_dos_logo.sh`).
- `test/`: 220 automated unit, property, and end-to-end integration tests across 19 test modules (`pytest test/ -v`).
- `.planning/`: Standardized context directory (`INTENT.md`, `PROJECT.md`, `ROADMAP.md`, `STATE.md`, `codebase/`, `phases/`).
