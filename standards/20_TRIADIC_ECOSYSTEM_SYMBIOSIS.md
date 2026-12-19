# Standard 20: Triadic Ecosystem Symbiosis (`feed-brain-gh` ⟷ `factory_instructions` ⟷ `seed-brain-gh`) 🌐🔄

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 10 (Foundational Infrastructure)  
**Applicability:** All Repositories, `factory_instructions`, `feed-brain-gh`, `seed-brain-gh`  
**Reference Implementations:** `feed-brain-gh`, `seed-brain-gh`, [`factory_instructions`](./)

---

## 🏛️ Foundational Axiom
> **"The Dark Software Factory operates as an inseparable cognitive triad: Constitutional Directives (`factory_instructions`), Sensory Graph Harvester (`feed-brain-gh`), and Motor Knowledge Seeder (`seed-brain-gh`)."**

No repository in the Dark Software Factory ecosystem operates in isolation. The three core meta-repositories form an integrated, closed-loop cybernetic organism:

```mermaid
flowchart TD
    subgraph CoreTriad ["The Dark Software Factory Cognitive Triad"]
        FI["factory_instructions (Constitutional Kernel)<br/>• Principles & Standards (01-23)<br/>• Cognitive Architecture (DarkOS)<br/>• Bootstrappers & Verification"]
        FB["feed-brain-gh (Sensory Harvester)<br/>• AST & Symbol Parsers<br/>• OpenCypher / SQLite Graph<br/>• Multi-Resolution Router (Tier 0-2)"]
        SB["seed-brain-gh (Motor Effector)<br/>• Non-Destructive Block Injector<br/>• Living Index Generator<br/>• /darkseed Meta-Skill Protocol"]
    end

    subgraph Fleet ["Target Repositories (Tiers 10-70)"]
        R_APPS["Fleet Repositories (.planning/, README.md, src/)"]
    end

    FI -->|Defines Standards & Invariants| FB
    FI -->|Defines Seeding & Injection Specs| SB
    Fleet -->|1. Harvest ASTs & Journals| FB
    FB -->|2. Query Intelligence & Synergies| SB
    SB -->|3. Non-Destructive Invariant Injection| Fleet
    SB -->|4. Harvest New Skills| FI
```

---

## 1. Triadic Responsibilities & Contracts

### 1.1 Constitutional Kernel: `factory_instructions`
- **Role:** The legislative and judicial core.
- **Outputs:** Non-negotiable principles, engineering standards, verification scripts (`verify_factory_compliance.sh`), DarkOS cognitive architecture, and repository bootstrappers (`bootstrap_repo.sh`).
- **Invariant:** Must remain the authoritative single source of truth for factory standards.

### 1.2 Sensory Harvester: `feed-brain-gh`
- **Role:** The sensory and perceptual cortex.
- **Outputs:** Ingests ASTs, commits, PR telemetry, and universal journals into the unified knowledge graph (`ecosystem_graph.db`).
- **Invariant:** Operates strictly read-only on scanned repositories; produces hierarchical multi-resolution context slices ($O(1)$ token overhead).

### 1.3 Motor Effector: `seed-brain-gh`
- **Role:** The efferent and motor nervous system.
- **Outputs:** Projects collective knowledge back into fleet repositories via demarcated HTML comment anchors (`<!-- SEED_BRAIN_GH_START --> ... <!-- SEED_BRAIN_GH_END -->`).
- **Invariant:** Must be 100% non-destructive and idempotent.

---

## 2. Cross-Repository Symbiosis Protocol

1. **Continuous Synchronization:** When `factory_instructions` updates a principle or standard, `seed-brain-gh` propagates living index anchors, and `feed-brain-gh` re-indexes the ecosystem graph.
2. **Zero-Drift Assurance:** Any change to ontology schemas, lattice tiers, or tool contracts must pass verification across all three repositories before publishing.
3. **Graceful Degradation:** If any single node of the triad is temporarily unreachable, local repositories continue operating autonomously using cached `.planning/` state.
