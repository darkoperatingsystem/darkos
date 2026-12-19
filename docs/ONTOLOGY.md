# Ontological Architecture & Operational Purpose in DarkOS

**Capability:** `CAP-ONTOLOGY-REALIST`  
**Governing Standard:** Standard 17 (*4-Tier Realist Ontological Framework & Semantic Subsumption*)  
**Theoretical Foundations:** BFO 2020 (ISO/IEC 21838-2) & Common Core Ontologies (CCO)  
**Implementation Modules:** `src/darkos/ontology/ontology.py`, `src/darkos/ontology/ontology_schemas.py`  

---

## 1. Executive Overview

In DarkOS, ontologies are not passive documentation; they are **active, machine-actionable runtime data structures**. The 4-Tier Realist Ontological Framework provides the formal semantic foundation for multi-agent coordination, SMT invariant verification, cross-repository dependency querying, and type-safe wire communications across all 64+ repositories in the Dark Software Factory ecosystem.

```mermaid
flowchart TD
    subgraph OntologicalStack ["4-Tier Realist Ontological Stack"]
        T1["Tier 1: Basic Formal Ontology (BFO 2020 / ISO/IEC 21838-2)<br/><i>Continuants (Entities) vs. Occurrents (Processes)</i>"]
        T1 --> T2["Tier 2: Common Core Ontologies (CCO)<br/><i>InformationEntity, ArtifactIdentifier, Agent, Event Models</i>"]
        T2 --> T3["Tier 3: Dark Software Factory Domain Ontology (DSF)<br/><i>Repository, SwarmWorker, Sandbox, CapabilityRecord, PosetStratum</i>"]
        T3 --> T4["Tier 4: Repository AST & Component Fleet Models<br/><i>64+ Sovereign Repositories, Exported Types, Public Interfaces</i>"]
    end

    OntologicalStack --> TriModal["Tri-Modal Compiler Engine (src/darkos/ontology/ontology_schemas.py)"]
    TriModal --> SMT["1. SMT Satisfiability (Z3 / CVC5)<br/><i>Proves architectural invariants & zero-drift safety</i>"]
    TriModal --> KG["2. OpenCypher / Graph Querying (Neo4j)<br/><i>Sub-millisecond dependency & impact traversals</i>"]
    TriModal --> Wire["3. Type-Safe Inter-Agent RPC (DarkMesh)<br/><i>DAWP binary wire packets with verified contracts</i>"]
```

---

## 2. Core Operational Functions

### 2.1 Eliminating Multi-Agent Semantic Drift & Hallucinations
When autonomous AI agents operate independently across dozens of repositories, they frequently drift into conflicting definitions of what constitutes a "task", "artifact", "capability", or "dependency".

- **The Realist Solution:** Every system concept inherits strictly from BFO 2020 top-level categories:
  - **Independent Continuants:** Sovereign Repositories, CVM Sandboxes, Virtual Disk Images.
  - **Specifically Dependent Continuants:** Capability Records, Security Policies, Agent Roles.
  - **Occurrents (Processes):** Speculative Swarm Syntheses, Test Executions, Poset Wave Dispatches, Migrations.
- Because all agents, linters, and compilers share this universal upper ontology, multi-agent swarms operate with zero semantic ambiguity.

---

### 2.2 Automated SMT Satisfiability & Invariant Verification
DarkOS compiles ontology manifests into the **OntoLogic DSL** (`src/darkos/ontology/ontology_schemas.py`) for SMT solvers (Z3 / CVC5):

- **Pre-Execution Proofs:** Before a speculative swarm mutates a repository or modifies Poset dependencies, the SMT solver evaluates the satisfiability of the proposed state transition.
- **Enforced Invariants:**
  - **No Dependency Cycles:** $\forall A, B: \text{DependsOn}(A, B) \implies \neg \text{DependsOn}(B, A)$.
  - **Monotonic Poset Ordering:** $\forall A, B: A \subset B \implies \text{PosetTier}(A) < \text{PosetTier}(B)$.
  - **Sovereign Boundary Isolation (Standard 31):** No lateral write operations across repository boundaries without explicit mediation.
- If a proposed mutation is unsatisfiable, the transaction is rejected prior to any disk writes.

---

### 2.3 High-Speed Knowledge Graph Traversals (OpenCypher / Neo4j)
The ecosystem graph is projected into OpenCypher (`graphs/ecosystem.cql`):

- Enables instant cross-repository topological and impact queries without brute-force filesystem scanning:
  ```cypher
  // Find all downstream Tier 60 repositories affected by a change in feed-brain-gh
  MATCH (upstream:Repository {name: "feed-brain-gh"})<-[:DEPENDS_ON*]-(downstream:Repository)
  WHERE downstream.lattice_stratum = 60
  RETURN downstream.name, downstream.primary_language, downstream.domain
  ```
- Accelerates repository assimilation for newly spawned agents from minutes to sub-second graph lookups.

---

### 2.4 Type-Safe Inter-Agent RPC & Wire Serialization (DarkMesh)
Under Standard 47 (`DarkMesh`), distributed agents communicate across processes, containers, and hypervisors via binary packets (`DAWPFrame` in `src/darkos/control/mesh_frame.py`):

- Packet payloads, capability inputs, and outputs are strictly typed against CCO/DSF schemas (`InformationEntity`, `DirectiveInformationEntity`, `ArtifactIdentifier`).
- Guarantees that heterogeneous agents (InProcess, Subprocess, Container CVM, KVM VM) deserialize valid contracts without memory corruption or schema drift.

---

### 2.5 Autonomous Fleet Spidering & Continuous Alignment (`OntologySpider`)
The `OntologySpider` engine (`src/darkos/ontology/ontology.py`):

- Continuously crawls repository ASTs across the 9 semantic domains.
- Extracts exported classes, functions, and interfaces.
- Reconciles code reality with the 4-tier ontological lattice, ensuring documentation and knowledge graphs reflect actual implemented code.

---

## 3. Tri-Modal Projection Architecture

The DarkOS ontology compiler (`src/darkos/ontology/ontology_schemas.py`) supports tri-modal projection from a single unified schema:

| Mode | Format | Primary Consumer | Operational Purpose |
| :--- | :--- | :--- | :--- |
| **1. W3C RDF / Turtle** | `.ttl` / RDF Triples | Semantic Web & Reasoning Engines | Long-term knowledge interchange & external SPARQL federated queries. |
| **2. OntoLogic DSL** | `.onto` / SMT Clauses | Z3 / CVC5 Theorem Provers | Formal automated theorem proving and architectural invariant checks. |
| **3. OpenCypher** | `.cql` / Property Graph | Neo4j / Graph Databases | Real-time ecosystem dependency queries, impact analysis, and visualization. |

---

## 4. Operational CLI Commands

```bash
# Verify ontological consistency and satisfiability
darkos ontology verify

# Run SMT theorem proving on proposed architecture changes
darkos ontology prove --invariants

# Export tri-modal schemas to disk
darkos ontology export --format turtle --output ontology/ecosystem.ttl
darkos ontology export --format ontologic --output ontology/ecosystem.onto
darkos ontology export --format cypher --output graphs/ecosystem.cql

# Run the autonomous component fleet spider across all 9 domains
darkos ontology spider --all-domains
```
