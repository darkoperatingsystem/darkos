# Standard 43: Hermetic CVM Container Image, Bootable ISO Appliance & Self-Updating Birth Lifecycle

## 1. Context & Motivation
Autonomous software engineering in Dark Software Factories requires execution environments that can be packaged into portable, self-contained physical or virtual artifacts. Rather than relying exclusively on live network package managers during execution, the Dark Factory must be capable of generating:
1. **Hermetic Container Images (`darkos/cvm:latest`, `darkos/appliance:latest`):** Pre-seeded with the DarkOS CLI, canonical archetype template vaults, constitutional standards, and testing toolchains.
2. **Bootable Live ISO Images (`darkos-cvm-<version>.iso`):** Standalone bare-metal or hypervisor-bootable operating system appliances that initialize on first boot without requiring external installer intervention.
3. **Autonomous Birth Lifecycle:** On initial spawn or boot, the appliance automatically inspects its target workspace, bootstraps missing factory topology via Standard 40 PTIA, validates compliance (Grade A), and begins autonomous operation.
4. **Post-Birth Continuous Update Acquisition:** Once birthed, the appliance maintains sovereign node independence while capable of polling upstream repositories (`factory_instructions`, `central_skills`) for updated standards, templates, and directives, applying them non-destructively.

---

## 2. Foundational Invariants

### Inv-APPL-01: Hermetic Image & ISO Build Invariant
All container image and ISO creation tooling must operate deterministically. Build recipes must pin base distributions (e.g. `python:3.11-slim` or minimal Debian/Alpine), package dependencies, and toolchain versions. The resulting image or ISO must be capable of offline verification without unpinned transient downloads.

### Inv-APPL-02: Pre-Seeded DNA & Archetype Vault Embedding
Appliance images and bootable ISOs must bake in the complete constitutional DNA:
- Full DarkOS CLI & control layer (`darkos`).
- Canonical Archetype Vault (`templates/archetypes/node/`).
- Master standards & tenets corpus (`standards/`, `FACTORY_INSTRUCTIONS.md`).
- Multi-agent operating contracts (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`).
- Core testing and linting tools (`pytest`, `flake8`, `mypy`, `black`).

### Inv-APPL-03: Autonomous Birth & Zero-Touch First-Boot Scaffolding
Upon initial execution or system boot, the birth service (`darkos-birth` or `darkos birth`):
1. Detects whether the active workspace (`/workspace` or local root) contains an initialized factory node.
2. If uninitialized, executes `darkos init` / `RepositoryScaffolder.bootstrap_repository` autonomously.
3. Runs the 4-tier verification and factory compliance check (`./scripts/verify_factory_compliance.sh .`).
4. Logs an immutable birth record to `planning/replays/bootstrap_trace.json` and starts background services.

### Inv-APPL-04: Post-Birth Upstream Update Acquisition
Once connected to a network, birthed nodes must be capable of querying upstream remotes or central skill repositories:
- `darkos update` pulls updated standards, archetypes, and compliance scripts.
- Injected blocks are reconciled using non-destructive anchor markers (`<!-- SEED_BRAIN_GH_START -->`).
- Custom local code and business logic are strictly preserved.

### Inv-APPL-05: Sovereign Node Isolation & Non-Destructive Update Discipline
Updates must never overwrite local state, custom test fixtures, or business logic. In the event of a conflict between an upstream standard and local modifications, the system preserves local code, writes a diagnostic drift report to `planning/codebase/DRIFT_REPORT.md`, and alerts the operator.

---

## 3. Appliance Architecture & Birth Lifecycle

```mermaid
flowchart TD
    Build["darkos image build / darkos iso build"] --> Artifact["darkos/cvm:latest | darkos-cvm.iso"]
    Artifact --> Birth["Container / VM First Boot (Birth Lifecycle)"]
    
    subgraph Birth_Phase ["Birth & Zero-Touch Scaffolding"]
        Birth --> Detect{"/workspace initialized?"}
        Detect -->|No| Init["darkos init /workspace (PTIA Scaffolding)"]
        Detect -->|Yes| Verify["scripts/verify_factory_compliance.sh"]
        Init --> Verify
        Verify --> Replay["Record planning/replays/bootstrap_trace.json"]
    end
    
    subgraph Post_Birth ["Post-Birth Continuous Operation"]
        Replay --> Listen["Autonomous Execution Engine / Swarm"]
        Listen --> UpdateCheck["darkos update / darkos fleet sync"]
        UpdateCheck --> Sync["Non-Destructive Anchor Ingestion"]
    end
```

---

## 4. CLI Interface & Tooling Specifications

- **Container Image Builder:**
  ```bash
  darkos image build --tag darkos/cvm:latest --context .
  ```
- **Live ISO Appliance Builder:**
  ```bash
  darkos iso build --output darkos-cvm-1.32.0.iso
  ```
- **Autonomous Birth Entrypoint:**
  ```bash
  darkos birth --workspace /workspace --tier 60 --auto-update
  ```
- **Post-Birth Upstream Synchronizer:**
  ```bash
  darkos update --check-only
  darkos update --upstream https://github.com/darkoperatingsystem/darkos.git
  ```
