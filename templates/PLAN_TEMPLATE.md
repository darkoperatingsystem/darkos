# Plan: [Milestone / Feature Name]

**Date:** YYYY-MM-DD  
**Status:** [PROPOSED / APPROVED / IN_PROGRESS / COMPLETED]  
**Author:** [Agent / Engineer Name]

---

## 1. Executive Summary & Objective
*Brief 2-3 sentence overview of the goal, motivation, and deliverables.*

---

## 2. Architectural Blueprint & Data Flow
*Describe the architecture, algebraic data types (ADTs), and data flow transformations.*

```mermaid
flowchart LR
    A[Input / Source] --> B[Parser / Ingest]
    B --> C[ModelIR]
    C --> D[Emitters / Output]
```

---

## 3. Step-by-Step Implementation Tasks

### Task 1: [Task Name]
- **Files to touch:** `path/to/file.hs`, `test/path/Spec.hs`
- **Description:** Clear description of the changes.
- **Verification:** Command to run locally (e.g. `stack test --match "Task 1"`).

### Task 2: [Task Name]
- **Files to touch:** `path/to/another.hs`
- **Description:** Clear description of the changes.
- **Verification:** Command to run locally.

---

## 4. Invariants, Failure Modes & Threat Model
- **Security Invariants:** (e.g. zero shell injection, parameterization)
- **Architectural Invariants:** (e.g. acyclic graphs, topological sort)
- **Known Edge Cases:** (e.g. negative bounds, circular imports)

---

## 5. Routine Verification & Pre-Commit Testing Checklist

- [ ] **Unit Tests:** Grammar rules, AST constructors, pure helper functions pass with zero errors.
- [ ] **Integration Tests:** Pipeline normalization, downstream compiler syntax checks (Python/Java/Rust/SMT), property fuzzing pass.
- [ ] **Functional Tests (to extent possible):** CLI subprocess execution, REPL command simulation, output artifacts verified.
- [ ] **Security Tests:** Zero command injection, zero pipe-to-shell, environment-driven secrets, CVSS Grade A ($\ge 95/100$).
- [ ] **Coverage Bar:** $\ge 90\%$ statement coverage and $\ge 85\%$ branch coverage verified.
- [ ] **Zero Warnings:** Clean local compilation with strict warnings enabled (`-Wall -Werror`, `--strict`).

### Terminal Verification Commands:
```bash
# Haskell
stack test --ghc-options="-Wall -Werror"

# Python
pytest --strict-markers --cov=src --cov-fail-under=90

# Rust
cargo test --all-targets

# Java / Gradle
./gradlew test check

# Security Audit
./scripts/verify_factory_compliance.sh .
```
