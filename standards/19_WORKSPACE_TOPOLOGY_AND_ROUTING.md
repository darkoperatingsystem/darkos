# Standard 19: Workspace Topology & Routing 📂🗺️

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 10 (Foundational Infrastructure)  
**Applicability:** All Repositories, Workspaces, Swarm Agents, and Orchestrators  
**Related Standards:** [Standard 20 (Relative Pathing)](./22_STRICT_RELATIVE_PATHING_AND_PORTABILITY.md), [Standard 25 (Universal Resource Naming)](./27_UNIVERSAL_RESOURCE_NAMING_AND_GLOBAL_SKILL_INSTALLATION.md), [Standard 26 (Sovereign Node Independence)](./28_SOVEREIGN_NODE_INDEPENDENCE_AND_AMBIENT_DARKOS_AWARENESS.md), [Standard 29 (CRMA)](./31_CROSS_REPOSITORY_BOUNDARY_ISOLATION_AND_TIERED_MUTATION_AUTHORITY.md)

---

## 1. Core Principle
The ecosystem operates on a deterministic, 9-domain semantic directory structure. Absolute filesystem paths (e.g., `/home/<user>/src/...`) are strictly prohibited to ensure 100% portability across human developer workstations, container runtimes, and isolated Dark Factory nodes.

---

## 2. The 9-Domain Semantic Matrix
All repositories reside in their assigned canonical domain root under `~/ecosystem/` (or `DARKOS_ROOT`):

```
<ecosystem-root>/
├── data-science/             # Math, Statistical Modeling & FinOps (ApEn4PM, dp, DataArchitect, token-finops)
├── cybersecurity/            # Risk, Hardening & Vulnerability Scanners (oscal-xdr, security-skills, RiskGraph, synth, lss, npcat)
├── autonomous-ai/            # Swarms, Orchestrators & Agents (factory_instructions, central_skills, seed-brain-gh, eval, climah)
├── software-engineering/     # Compilers, Exporters, IDEs & Meta (feed-brain-gh, diagrams-as-code, pydiff, uitoolbox)
├── infrastructure-devops/    # K8s, Clouds, Registries & Networks (airflow, prox-k8s, docker-nexus3, rancher-catalog, hpc)
├── hardware-iot/             # Microcontrollers, Telemetry & Sensors (MPU6050_driver, HiveMQEdgeI2C, raspberry-hivemq)
├── ontologies-semantics/     # BFO/OWL Ontologies & Graph Models (OntoLogic, OntoSemKG, onto-corpus-idx)
├── systems-programming/      # Low-Level Runtimes & DSLs (gael, flowscope)
└── media-rendering/          # Audio, 3D Graphics & Visualizers (OpenGLTutorial, greener-noise)
```

---

## 3. Autonomous Tooling: `darkos workspace`

To prevent manual file shuffling and hazardous in-place `mv` disruptions, DarkOS incorporates a built-in workspace engine (`darkos.workspace.WorkspaceManager`):

### 3.1 Non-Destructive Scaffolding
Creates the 9 domain directories without modifying existing files:
```bash
darkos workspace scaffold [target_root]
```

### 3.2 Periodic & Ad-Hoc Drift Audit
Compares the legacy workspace (e.g., `~/src`) against the ecosystem root (e.g., `~/ecosystem`), detecting:
- Uncommitted local modifications (`git status --porcelain`)
- Unpushed local commits (`git log @{u}..HEAD`)
- Untracked `.env` and configuration secrets
- Repositories missing from the target structure
- Out-of-sync git commit HEADs
```bash
# ANSI formatted summary and table
darkos workspace drift --source-root ~/src --target-root ~/ecosystem

# Machine-readable JSON output for automated CI/agent pipelines
darkos workspace drift --json
```

### 3.3 Pristine Remote Cloning
Clones clean repositories from remote git sources directly into their canonical domain folder, stripping gigabytes of dirty local build artifacts (`.venv`, `node_modules`, `.pytest_cache`):
```bash
# Clone all taxonomy repositories
darkos workspace clone --target-root ~/ecosystem

# Clone specific repository
darkos workspace clone flowscope feed-brain-gh
```

### 3.4 Automated Synchronization
Executes scaffolding, remote cloning, and drift reporting in a single atomic pass:
```bash
darkos workspace sync --target-root ~/ecosystem --source-root ~/src
```

---

## 4. Cross-Repo Traversal & Invariants
- **Strict Relative Paths:** Inter-repository traversal must always use `../../<domain>/<repo>` or canonical `darkos://<domain>/<repo>` URIs.
- **Isolation During Transition:** Legacy source trees (e.g., `~/src`) remain 100% untouched during migration. Cutover occurs only after the target ecosystem passes all compliance and test gates.

