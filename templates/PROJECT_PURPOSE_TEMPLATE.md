# Project Purpose & Core Domain Invariants: [Project Name]

## 1. Executive Mission & Problem Statement
*Describe the core purpose of the project, why it exists, and the primary problem it solves.*

---

## 2. Target User Personas & Use Cases
- **Primary Persona:** [e.g. Systems Engineer / Security Auditor / AI Agent]
- **Primary Use Case:** [e.g. Compiling declarative domain policies into 14 multi-target codebases]
- **Secondary Use Case:** [e.g. SMT-LIB2 automated formal proof validation]

---

## 3. Scope Boundaries

### In Scope
- [Capability 1]
- [Capability 2]
- [Capability 3]

### Out of Scope
- [Explicit Non-Goal 1]
- [Explicit Non-Goal 2]

---

## 4. Non-Negotiable Architectural Invariants

1. **Strict Type Safety:** All core AST and IR data structures must be modeled as closed Algebraic Data Types (ADTs).
2. **Deterministic Output:** Compilers and emitters must produce byte-for-byte deterministic outputs for identical inputs.
3. **Zero Compiler Warnings:** All code must compile cleanly with zero warnings under strict flags (`-Wall -Werror`).
4. **Local-First Verification:** 100% test pass rate locally before pushing or opening PRs.
5. **Security Baseline:** Grade A ($\ge 95/100$) security posture; zero command injection or pipe-to-shell patterns.

---

## 5. Technology Stack & Runtime Contracts

- **Core Language:** [e.g. Haskell GHC 9.6 / Rust 1.75 / Python 3.11 / Go 1.22]
- **Build System:** [e.g. Stack / Cargo / Poetry / Gradle]
- **Target Platforms:** Linux (x86_64, aarch64), macOS (Apple Silicon), Windows (WSL2)
- **Primary Dependencies:** [List key production dependencies and versions]
