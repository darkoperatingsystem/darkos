# Standard 28: Sovereign Node Independence & Ambient DarkOS Awareness 🌐🔌

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 10 (Foundational Infrastructure)  
**Applicability:** All Repositories, Packages, Modules, CLI Tooling, and Service Contracts  
**Related Standards:** [Standard 02 (Repo Structure)](./02_REPO_STRUCTURE_AND_ARCHITECTURE.md), [Standard 20 (Relative Pathing)](./22_STRICT_RELATIVE_PATHING_AND_PORTABILITY.md), [Standard 24 (Operational Bootstrap)](./26_OPERATIONAL_BOOTSTRAP_AND_CLOSED_LOOP_HOOKBACK.md), [Standard 25 (Universal Resource Naming)](./27_UNIVERSAL_RESOURCE_NAMING_AND_GLOBAL_SKILL_INSTALLATION.md)

---

## 🏛️ Foundational Axiom
> **"Repositories and codebases must continue to work 100% independently as self-contained sovereign software entities, while remaining ambiently wired and aware of DarkOS (also known as DarkFactory). No repository shall ever require a live DarkOS cluster connection merely to build, test, lint, or run in standard standalone developer environments."**

Tight coupling to proprietary orchestration daemons creates brittle software that cannot be built in isolation or open-sourced. A DarkFactory node must maintain dual viability:
1. **Sovereign Standalone Operation:** Any developer or vanilla CI environment can clone the repo, install dependencies, run tests, and execute the application with zero knowledge of DarkOS.
2. **Ambient DarkOS/DarkFactory Awareness:** The repository carries standardized passive hooks, manifest metadata (`planning/factory.config.json`), and non-destructive injection anchors (`<!-- SEED_BRAIN_GH_START -->`) so that when plugged into a DarkOS ecosystem, it awakens as an integrated, telemetry-broadcasting node.

---

## 1. The Sovereign vs. Connected Matrix

```mermaid
flowchart TD
    subgraph StandaloneMode ["Sovereign Standalone Execution"]
        DEV["Human Engineer / CI Runner"]
        CLONE["git clone <repo>"]
        BUILD["Standard Build & Test\n(pytest / npm test / cargo test)"]
        
        DEV --> CLONE --> BUILD
    end

    subgraph DarkOSMode ["Ambient DarkOS / DarkFactory Collective"]
        DK["DarkOS Swarm Engine (darkos)"]
        CFG["planning/factory.config.json"]
        HOOK["scripts/hookback.sh"]
        FEED["feed-brain-gh (Sensory)"]
        SEED["seed-brain-gh (Motor)"]
        
        DK -->|Reads Manifest| CFG
        DK -->|Triggers Sync| HOOK
        HOOK -->|Indexes AST| FEED
        HOOK -->|Injects Anchors| SEED
    end

    BUILD -.->|Identical Source Code| DarkOSMode
```

---

## 2. Invariant Rules for Sovereign Independence

1. **Zero Runtime Infrastructure Lock-in:**
   - Production source code (`src/`, `lib/`) must **never** import or depend on DarkOS orchestrator packages at runtime.
   - DarkOS tooling exists purely at the dev-ops, planning, and verification stratum (`scripts/`, `planning/`, git hooks).
2. **Graceful Degradation:**
   - If `feed-brain-gh` or `seed-brain-gh` are not installed or offline, `scripts/hookback.sh` and `verify_factory_compliance.sh` must degrade gracefully (warning logged, exit code 0) rather than hard-failing local builds.
3. **Canonical Nomenclature:**
   - The ecosystem engine is formally designated as **DarkOS** or **DarkFactory**.
   - Sibling terms refer to specialized organs (`feed-brain-gh` = sensory, `seed-brain-gh` = motor, `central_skills` = capability vault, `factory_instructions` = constitutional DNA).

---

## 3. Ambient Wiring Contracts

Every repository maintains ambient awareness through three standardized interfaces:
1. **Passive Manifest:** `planning/factory.config.json` registering the node's slug, role, and canonical `darkos://` ecosystem URIs.
2. **Hookback Engine:** `scripts/hookback.sh` serving as the bidirectional communication bridge.
3. **Synergy Anchors:** Standard HTML/Markdown anchor blocks in living documentation (`README.md`, `ROADMAP.md`).
