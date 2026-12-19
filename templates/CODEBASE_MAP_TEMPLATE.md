# Codebase Map Templates & Schema

This document defines standard template schemas for codebase architecture maps placed under `.planning/codebase/`.

---

## 1. Subsystem Architecture Map (`.planning/codebase/ARCHITECTURE.md`)

```markdown
# Architecture Map & Subsystems: [Project Name]

## 1. High-Level Subsystem Topology
```mermaid
flowchart TD
    ENTRY["app/Main (Entrypoint)"] --> INGEST["src/Ingest (Lexer / Parser)"]
    INGEST --> AST["src/AST (Core Domain Types)"]
    AST --> LINT["src/Linter (Static Semantic Validation)"]
    LINT --> IR["src/IR (Normalized ModelIR)"]
    IR --> EMIT["src/Emitters (Code Generation Sinks)"]
```

## 2. Directory & Module Boundaries
- `src/AST/`: Immutable domain definitions, algebraic data types, and syntax nodes.
- `src/Ingest/`: Lexical analysis, grammar parsers, error positioning.
- `src/Linter/`: Static semantic analysis, contradiction detection, acyclic graph validation.
- `src/IR/`: Intermediate representation transformations and topological ordering.
- `src/Emitters/`: Target code generation sinks (pure functions from `ModelIR -> CodeString`).
- `test/`: 4-tier verification test harness.
```

---

## 2. Data Flow Map (`.planning/codebase/DATA_FLOW.md`)

```markdown
# Data Flow & Transformation Lifecycle

```mermaid
sequenceDiagram
    participant User as CLI / REPL
    participant Ingest as Parser / Ingest
    participant AST as AST Types
    participant Linter as Linter / Validator
    participant IR as ModelIR
    participant Emitter as Target Emitter
    participant Out as Output File / stdout

    User->>Ingest: Source file / expression
    Ingest->>AST: Construct syntax tree
    AST->>Linter: Validate semantics & axioms
    Linter->>IR: Compile & topologically sort
    IR->>Emitter: Render target syntax
    Emitter->>Out: Write verified artifacts
```
```

---

## 3. Engineering Conventions (`.planning/codebase/CONVENTIONS.md`)

```markdown
# Engineering Conventions & Guidelines

- **Compiler Strictness:** Strict warnings enabled (`-Wall -Werror`, `--strict`). 0 warnings allowed.
- **Type Design:** Algebraic Data Types (sum types + product types) over unstructured maps/dictionaries.
- **Error Handling:** Explicit error types (`Either Error a`, `Result<T, E>`) over uncaught runtime exceptions.
- **Testing:** Minimum 90% statement coverage, property fuzzing for all algebraic invariants.
```

---

## 4. Testing & Verification Matrix (`.planning/codebase/TESTING.md`)

```markdown
# Testing Strategy & Command Reference

| Tier | Focus | Execution Command | Latency Bar |
| :--- | :--- | :--- | :--- |
| **Tier 1: Unit** | Grammar, parser, helper routines | `stack test --test-arguments="-m Unit"` | $< 2\text{s}$ |
| **Tier 2: Property** | QuickCheck invariants & fuzzing | `stack test --test-arguments="-m Property"` | $< 10\text{s}$ |
| **Tier 3: Domain** | All-examples compiler smoke tests | `stack test --test-arguments="-m Integration"` | $< 15\text{s}$ |
| **Tier 4: CLI** | Subprocess CLI & exit codes | `stack test --test-arguments="-m CLI"` | $< 5\text{s}$ |
```
