# Standard 21: DarkOS Orchestration Architecture (`climah` / `mad` ⟷ `feed-brain-gh` ⟷ `cvm`) 🏛️⚡

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 10 (Foundational Infrastructure) / Tier 60 (Tooling & Sandboxes)  
**Applicability:** All Dark Software Factory autonomous agents, CLI orchestrators, and execution environments.  
**Related Standards:** [Standard 19 (Triadic Ecosystem Symbiosis)](./20_TRIADIC_ECOSYSTEM_SYMBIOSIS.md), [Standard 31 (Modularity)](./33_MODULARITY_COMPOSABILITY_AND_ORTHOGONAL_ASSEMBLY.md), [Standard 32 (Polyglot Substrates)](./34_PRAGMATIC_POLYGLOT_SUBSTRATES_AND_TOOL_SELECTION.md), [Standard 36 (Continuous Introspection)](./38_CONTINUOUS_INTROSPECTION_AND_ENTROPY_MITIGATION.md), [Standard 37 (Determinism, Reproducibility & Dual-Gate Introspection)](./39_DETERMINISM_REPRODUCIBILITY_AND_DUAL_GATE_INTROSPECTION.md)

---

## 1. Core Principle & Architectural Intent

The DarkOS (Dark Factory) ecosystem strictly enforces a **tripartite orchestration model** that decouples:
1. **The Human/Machine C2 Command Interface & Multi-Agent Router** (`climah` and `mad`)
2. **The Semantic Context & Memory Router** (`feed-brain-gh` / `reading-list`)
3. **The Isolated Autonomous Execution Environment** (`cvm`)

Decoupling these concerns eliminates monolithic agent bloat, prevents cognitive context explosion, and ensures secure, deterministic, and hermetically reproducible autonomous operations.

```mermaid
flowchart TD
    subgraph C2 ["1. Command, Control & Multi-AI Routing (climah / mad)"]
        CL["climah (Rust Static Binary)<br/>• Dispatches goals to agents<br/>• Orchestrates Claude/Codex/Antigravity<br/>• Streams unified terminal telemetry"]
        MAD["mad (Intelligent Routing System)<br/>• Deterministic model routing (Claude Code ⟷ agy)<br/>• OKF Markdown context fetcher<br/>• Zero-loss rate-limit handoffs"]
    end

    subgraph MemoryRouter ["2. Semantic Context Router (feed-brain-gh / reading-list)"]
        FB["feed-brain-gh (Deterministic Memory)<br/>• BFO 2020 & SE ontologies<br/>• Poset semi-lattice math (no cycles)<br/>• Dynamic bounded context slices (Tiers 0-2)"]
    end

    subgraph Sandbox ["3. Autonomous Execution Sandbox (cvm)"]
        CVM["cvm (Docker Execution Container)<br/>• Isolated ephemeral sandbox<br/>• Safe compilation & test execution<br/>• Zero unauthorized host mutations"]
    end

    Human["Human Operator / Event Trigger"] -->|Dispatch Goal| CL
    CL -->|Route & Arbitrate Model Execution| MAD
    MAD -->|Launch Autonomous Session| CVM
    CVM -->|Query Bounded Semantic Slice| FB
    FB -->|Return Deterministic Topology| CVM
    CVM -->|Stream Execution Telemetry| CL
    CL -->|Display Live Cockpit| Human
```

---

## 2. The Tripartite Components

### 2.1 The Principal Interface & Routing Layer: `climah` & `mad`
- **Role & Ontological Binding:** Command and Control (C2) Orchestrator and Cross-AI Router bound to `dsfo:CognitiveRouterRole` (`bfo:0000023`).
- **Substrates:** 
  - `climah`: Zero-dependency Rust static binary driving CLI agents with high-performance terminal UI.
  - `mad`: Deterministic multi-agent intelligent routing across Claude Code Pro and Google AI Ultra (`agy`), providing token conservation, OKF context injection, and zero-loss rate-limit arbitration. A pluggable, removable reference provider resolved via `SubstrateRegistry`.
- **Function:** Dispatches, monitors, and routes engineering tasks to the optimal model tier without manual intervention.

### 2.2 The Semantic Router: `feed-brain-gh` & `reading-list`
- **Role & Ontological Binding:** Deterministic Memory & Context Orchestrator bound to `dsfo:SemanticContextProviderRole` (`bfo:0000023`).
- **Substrates:** High-performance graph engine (OpenCypher, SQLite FTS5) and ontology compiler. `feed-brain-gh` and `reading-list` are pluggable, removable reference providers resolved via `SubstrateRegistry`.
- **Function:** Maps the ecosystem via BFO 2020 ontologies, prevents infinite agent loops using semi-lattice poset mathematics (L, ⊆), and dynamically routes bounded token contexts (Tier 0/1/2 slices) to active agents to strictly conserve context windows ($O(1)$ token conservation per Standard 16).

### 2.3 The Execution Sandbox: `cvm`
- **Role & Ontological Binding:** Autonomous Execution Environment bound to `dsfo:ExecutionSandboxProviderRole` (`bfo:0000023`).
- **Substrate:** Hardened, isolated Docker container environment (`bsommers/cvm`). A pluggable, removable reference provider resolved via `SubstrateRegistry`.
- **Function:** Provides a secure, isolated sandbox where orchestrated agents execute tasks, compile code, download dependencies, and run test suites without risk of mutating the host operating system or leaking ambient host state. Guarantees 100% reproducible execution baselines (per Standard 37).

### 2.4 Ontological Role Indirection & Pluggable Substrates (`Inv-Onto-Bind-01`)
All tripartite orchestration capabilities bind strictly to Tier 3 DSF-O `dsfo:SubstrateRole` constructs (`dsfo:CognitiveRouterRole`, `dsfo:SemanticContextProviderRole`, and `dsfo:ExecutionSandboxProviderRole`). Concrete ecosystem repositories (`mad`, `reading-list`, `feed-brain-gh`, and `cvm`, alongside `bil`, `bilz`, `clif2OntoLogic`, `PostOffice`, and `mgtls`) are pluggable, removable reference providers resolved via `SubstrateRegistry`. Consumer bridges and CLI entrypoints must never hardcode repository names or paths.

### 2.5 Fail-Closed Isolation
- Execution isolation MUST fail closed. When no sandbox (Docker or CVM) is available, executor selection MUST raise `IsolationUnavailable` and MUST NOT silently fall back to host `/bin/sh`.
- Host execution MUST require explicit operator opt-in: `DARKOS_ALLOW_HOST_EXEC=1` or `allow_host=True`. Code paths MUST NOT enable it by default.

---

## 3. Operational Lifecycle & Dual-Gate Execution

1. **Goal Dispatch:** A human operator or automated trigger uses **`climah`** to dispatch an intent or goal to an agent.
2. **Pre-Planning Introspection Gate:** Prior to formulating implementation plans, the agent queries **`feed-brain-gh`** to map ecosystem topology, resolve dependencies, and verify structural complexity budgets (Standard 37 Gate 1).
3. **Sandbox Initialization:** `climah` provisions an isolated **`cvm`** container instance with mounted repository worktrees.
4. **Pre-Action Introspection Gate:** Immediately before applying mutations or executing code in the sandbox, the agent re-verifies AST blast radius and complexity budgets (Standard 37 Gate 2).
5. **Execution & Verification:** The agent compiles code, runs multi-tier tests (`pytest`, `cargo test`), and verifies compliance within `cvm`.
6. **Telemetry & Hookback:** Execution logs stream back to `climah`, and upon clean verification, trigger closed-loop hookbacks (`scripts/hookback.sh`) per Standard 24.
