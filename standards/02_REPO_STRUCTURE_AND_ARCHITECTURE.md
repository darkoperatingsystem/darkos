# Standard 02: Repository Structure & Architecture Patterns

## Overview
A clean repository structure enforces modularity, clear layer boundaries, decoupled data representations, and predictable file locations across all engineering projects.

---

## 1. Canonical Repository Layout

```
<repo-root>/
├── app/ / cmd/                 # CLI entrypoint; option parsing; target dispatch
├── src/ / lib/ / pkg/          # Pure library business logic
│   ├── Types.hs                # Core AST, data types, Algebraic Data Types (ADTs)
│   ├── Parser.hs               # Syntax parsing & lexical analysis
│   ├── Loader.hs               # Multi-file dependency graph & diamond deduplication
│   ├── Linter.hs               # Static semantic analysis, graph DFS, contradiction checks
│   ├── IR.hs                   # Intermediate Representation (ModelIR)
│   ├── REPL.hs                 # Interactive shell & dynamic expression evaluator
│   └── Emitters/               # Pure backend code rendering sinks
├── test/ / tests/              # Multi-tier verification test specs
│   ├── Spec.hs                 # Central test runner / discovery
│   ├── unit/                   # Unit test specs (*Spec.hs, test_*.py, *_test.go)
│   ├── property/               # Property-based fuzz tests (QuickCheck / Hypothesis)
│   └── integration/            # End-to-end multi-target verification suites
├── ontologic-lib/ / stdlib/    # Standard Library modules & schemas
├── examples/                   # Real-world domain specifications & fixtures
├── docs/                       # Living architectural knowledge base
│   ├── ARCHITECTURE.md         # Architecture blueprint & data flow diagrams
│   ├── HOW_TO_USE.md           # User manual & CLI reference
│   ├── superpowers/
│   │   ├── REPLAY_PLAYBOOK.md  # Master autonomous replay playbook
│   │   └── plans/              # Historical milestone plans & RFCs
├── scripts/                    # Automation scripts (packaging, release, setup)
├── .security-reports/          # Version-controlled security scans & CVSS audits
├── README.md                   # Executive project overview & feature index
└── Makefile / package.yaml     # Deterministic local build orchestration
```

---

## 2. Compiler Decoupling Pattern: Frontend $\to$ ModelIR $\to$ Backend

To prevent combinatorial explosion and tight coupling, every multi-target compiler or transpiler must adopt the **Intermediate Representation (IR)** pattern:

```mermaid
flowchart TD
    subgraph Frontend
        SRC[".logic / Source File"] --> P[Parser]
        P --> AST["Frontend AST"]
    end

    subgraph "Verification & Normalization"
        AST --> L[Linter & Semantic Validator]
        L --> COMP[Compiler Engine]
        COMP --> IR["Normalized Intermediate Representation (ModelIR)"]
    end

    subgraph "Pure Rendering Backend"
        IR --> E1["Emitter 1 (TypeScript)"]
        IR --> E2["Emitter 2 (OpenAPI)"]
        IR --> E3["Emitter 3 (SMT-LIB2)"]
        IR --> E4["Emitter 4 (Python / Java / Rust / Go)"]
    end
```

### Architectural Invariants:
1. **Frontend Isolation:** Parsers know nothing about backend targets (Java, Python, SMT). They only produce ASTs.
2. **Intermediate Representation (IR):** The IR resolves symbol references, flattens or structures inheritance hierarchies, normalizes types, and filters out non-translatable constructs.
3. **Pure Emitters:** Emitters are deterministic, pure functions from `ModelIR -> CodeString` (or structured files). They contain zero parsing logic.
4. **Topological Ordering:** Emitters emitting language files that evaluate classes imperatively (e.g. Python) must sort classes topologically (`topSort`) to prevent runtime `NameError` or undefined class bugs.
5. **Identifier Sanitization:** Emitters must translate qualified domain identifiers (e.g. `ocsf:Event`, `attack:T1059`) to target-safe identifiers (e.g. `ocsf_Event`).
