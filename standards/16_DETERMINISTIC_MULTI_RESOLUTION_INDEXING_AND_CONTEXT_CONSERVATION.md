# Standard 16: Deterministic Multi-Resolution Indexing, Context Conservation & Predictability 📐🧠

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 30 (Knowledge Graph)  
**Applicability:** All Repositories, `feed-brain-gh`, `seed-brain-gh`, Agent Workspaces  
**Reference Implementations:** `feed-brain-gh`, `seed-brain-gh`

---

## 🏛️ Foundational Axiom
> **"Conserve context in AI agents while maintaining holistic ecosystem awareness, tracking, and predictable deterministic logical flows."**

Probabilistic Large Language Models (LLMs) excel at generative synthesis but degrade severely when overloaded with indiscriminate code dumps (prompt saturation, context dilution, and attention drift). Unconstrained generative execution also introduces non-determinism, hallucinations, and unpredictable regressions.

The Dark Software Factory mandates:
1. **Hierarchical Multi-Resolution (HMR) Indexing:** Achieving $O(1)$ token overhead with $O(N)$ ecosystem visibility.
2. **Deterministic Process Flow:** Anchoring stochastic agent reasoning to formal state machines, static AST contracts, bounded poset lattices, and 4-tier verification gates.

---

## 1. The 3-Tier Multi-Resolution Hierarchy

```mermaid
flowchart TD
    subgraph Tier0["Resolution Tier 0: Macro-Topological Poset Map (~150 tokens)"]
        T0["Ecosystem Poset Lattice DAG (Tiers 10-70) + Role Summaries + Capability Badges"]
    end

    subgraph Tier1["Resolution Tier 1: Machine-Readable Structural Contract (~400 tokens)"]
        T1["Exported AST Types + Public API Interfaces + CLI Contracts (No Internal Function Bodies)"]
    end

    subgraph Tier2["Resolution Tier 2: Isolated Bounded Deep Slice (~800 tokens)"]
        T2["Target Component + Direct Inbound/Outbound Graph Neighbors + Ephemeral Subprocess"]
    end

    Tier0 -->|Select Target Subsystem| Tier1
    Tier1 -->|Execute Bounded Task| Tier2
```

### Tier 0: Global Poset Lattice Map (~150 Tokens)
- Contains the macro-topology of all repositories, capability badges, and upstream/downstream dependency flows.
- Allows any newly spawned agent to immediately comprehend *where* capabilities live across the organization without loading any raw source files into context.

### Tier 1: Machine-Readable Architectural Contract (~400 Tokens)
- Extracted AST symbol signatures, exported interfaces, CLI flags, schemas, and build commands.
- Provides the exact structural contract needed to compose cross-repo API calls with zero prompt clutter.

### Tier 2: Targeted Isolated Deep Slice (~800 Tokens)
- Deep, single-file or single-component context with inbound/outbound graph relationships.
- Executed inside ephemeral subprocesses or isolated git worktrees with mandatory context flushing upon task completion.

---

## 2. Determinism & Predictability Guardrails

To eliminate stochastic unpredictability in AI coding swarms, the factory enforces:

1. **Poset Lattice Monotonicity:** Graph traversals, build orders, and inter-repo dependencies are strictly directed along lattice tiers ($L(u) \le L(v)$), preventing cyclic deadlocks and non-deterministic build order variations.
2. **Static AST Verification Over Runtime Guesswork:** Code contracts are verified through deterministic abstract syntax tree parsers (e.g. Tree-Sitter, GHC, `mypy`, `tsc`) rather than probabilistic inference.
3. **Formal State Machine Transitions:** Agent swarms must transition through deterministic lifecycle states:
   $$\text{INTENT} \xrightarrow{\text{Signed Go-Ahead}} \text{PLAN} \xrightarrow{\text{TDD Synthesis}} \text{4-TIER VERIFY} \xrightarrow{\text{Pass}} \text{COMMIT}$$
4. **Reproducible Test Hashing:** Every test run records an immutable snapshot of inputs, outputs, and execution metrics to guarantee bit-reproducible CI verification.
5. **Context Garbage Collection:** Agents flush local scratch contexts after each task, preventing conversational memory contamination.

---

## 3. Dark Factory Ingestion & Router Commands

```bash
# Tier 0: Global ecosystem awareness
feed-brain-gh resolve global --tier 0

# Tier 1: Architectural contract for specific repo
feed-brain-gh resolve OntoLogic --tier 1

# Tier 2: Deep symbol slice & graph neighbors
feed-brain-gh resolve OntoLogic --tier 2
```
