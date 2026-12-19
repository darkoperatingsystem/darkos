# Standard 48: Recursive Capability Propagation & Subordinate Repository Manifestation

**Status:** RATIFIED  
**Category:** Fleet Orchestration & Knowledge Seeding (Tier 30)  
**Applies to:** Capability queries (`darkos capabilities`), fleet scanner, subordinate repository onboarding, and recursive self-discovery.

---

## 1. Context & Purpose
In stratified Dark Software Factory ecosystems (Poset Tiers 10–70), high-tier orchestrators (Tier 10 Infrastructure, Tier 50 Autonomous Swarms) interact with subordinate and assimilated sovereign repositories. Previously, capability inquiries were passive read-only inspections.

Standard 46 establishes that **capability inquiries and fleet audits must actively trigger structural self-improvement across subordinate and assimilated repositories**. When capabilities are queried across the fleet hierarchy, DarkOS must recursively discover, verify, map, and write standardized `docs/capabilities.json` and `docs/CAPABILITIES.md` manifests into subordinate workspaces.

---

## 2. Invariants & Requirements

1. **Active Structural Improvement Invariant:**
   - A capability inquiry across repository boundaries must never be purely passive.
   - When a parent or sovereign node inspects a subordinate repository, it must automatically project the standardized capability manifest schema if absent, or reconcile stale capability mappings if functionality has mutated.
2. **Standardized Capability Manifest Schema v2:**
   - Every assimilated repository must adhere to `darkos-capability-v2.schema.json`.
   - Manifests must catalog:
     - Project identity, Poset Stratum tier, and upstream parent node.
     - Granular capabilities (`id`, `name`, `category`, `status`, `entrypoints`, `inputs`, `outputs`, `verification_command`, `tags`).
     - Quick answers for rapid automated tooling assimilation ($< 5\,\text{ms}$).
     - Self-discovery heuristics (AST pattern signatures, entrypoint detectors).
3. **Non-Destructive Manifest Projection:**
   - Manifest updates must respect sovereign repository boundaries (Standard 29). Modifications are confined strictly to `docs/capabilities.json`, `docs/CAPABILITIES.md`, and clean root symlinks.
4. **Recursive Upstream Aggregation:**
   - Parent nodes aggregate subordinate capabilities into a unified fleet index, enabling recursive self-discovery and multi-scale capability maps across the entire Dark Factory.

---

## 3. Propagation & Ingestion Lifecycle

```mermaid
sequenceDiagram
    participant O as Orchestrator / Parent Node
    participant R as Subordinate Repository
    participant M as Subordinate docs/capabilities.json
    participant C as Parent Fleet Registry

    O->>R: Inquire Capabilities (darkos capabilities --sync-subordinates)
    alt Manifest Missing or Stale
        O->>R: Scan AST & Entrypoints
        O->>M: Write / Update docs/capabilities.json & docs/CAPABILITIES.md
    end
    M-->>O: Return Verified Subordinate Capabilities
    O->>C: Aggregate into Fleet Hierarchy Index
```

---

## 4. Verification & Validation
- **Command:** `darkos capabilities --sync-subordinates`
- **CLI Gate:** `darkos capabilities --verify`
- **Linter:** `./scripts/verify_factory_compliance.sh .`
