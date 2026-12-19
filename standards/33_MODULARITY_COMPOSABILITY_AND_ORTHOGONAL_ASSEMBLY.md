# Standard 33: Modularity, Composability & Orthogonal Assembly 🧩🔗

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 20 (Formal Logic & Software Architecture)  
**Applicability:** All Repositories, Subsystems, Agent Skills, Tooling, and Data Contracts  
**Related Standards:** [Standard 02 (Architecture)](./02_REPO_STRUCTURE_AND_ARCHITECTURE.md), [Standard 10 (Central Skills)](./10_CENTRAL_SKILLS_AND_UTILITY_LAYER.md), [Standard 21 (Ontological Monotonicity)](./23_ONTOLOGICAL_MONOTONICITY_AND_NON_REGRESSION.md), [Standard 26 (Sovereign Independence)](./28_SOVEREIGN_NODE_INDEPENDENCE_AND_AMBIENT_DARKOS_AWARENESS.md), [Standard 30 (DarkLang & IR)](./32_DARKOS_DOMAIN_LANGUAGE_AND_EXECUTION_IR.md)

---

## 🏛️ Foundational Axiom
> **"Be modular where it makes sense for composability. Tools, features, and structures should be broadly reusable and composable to the greatest extent possible without compromising intent fulfillment and quality."**

Monolithic architectures create tight coupling, hidden side-effects, and fragile deployment cascades. Conversely, premature and excessive abstraction produces fragmented, hollow libraries that obscure domain logic.

The Dark Software Factory mandates **Purposeful Modularity for Frictionless Composability**: decomposing systems into cohesive, self-contained, and independently testable modules designed for frictionless composition across tools, swarms, and runtimes.

---

## 1. Principles of Composability without Compromise

```mermaid
flowchart LR
    subgraph M1 ["Modular Subsystems"]
        A["Parsing / Lexing Module"]
        B["Validation & Invariant Engine"]
        C["Rendering / Sink Emitter"]
    end

    subgraph Pipeline ["Composable Assembly (DAG)"]
        A --> B --> C
    end

    subgraph Guarantee ["The Non-Compromise Invariant"]
        G1["✅ Reusable across CLI, GUI, and CI"]
        G2["✅ Zero dilution of domain intent"]
        G3["✅ Zero performance penalty"]
    end

    Pipeline --> Guarantee
```

### 1.1 The Orthogonality Invariant
Modules must remain orthogonal: a change in module $X$ (e.g., swapping a CLI renderer for an HTML canvas) must have zero effect on module $Y$ (e.g., AST invariant validation).

### 1.2 The Sharp Composition Rule
- **Avoid Premature Generalized Mush:** Do not write abstractions that attempt to solve every hypothetical future use-case at the cost of clarity and performance.
- **Compose Sharply:** Build focused, high-precision tools with well-defined input/output boundaries (Unix philosophy, strongly typed structs, pure data transformations) that can be linked effortlessly into higher-level workflows.

---

## 2. Architectural Design Rules for Modular Components

1. **Independent Testability:** Every module must be testable in total isolation with zero mocks or network dependencies.
2. **Explicit Interface Contracts:** Public boundaries between modules must expose strongly-typed domain models (ADTs, structs, dataclasses) rather than generic untyped dictionaries or loose strings.
3. **Pluggable Decoupling:** Sinks, formatters, and external integrations (filesystem, git, network, LLM providers) must be decoupled from the core logic engine via clean adapters.
4. **Zero Hidden State:** Modules must not depend on hidden global state or ambient environment variables; all dependencies must be explicitly passed into constructors or functional calls.
