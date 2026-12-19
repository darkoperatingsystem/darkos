# Standard 04: Testing Standards, Verification Bar & Test Coverage

## Overview
High-integrity engineering requires a multi-tier testing strategy combining deterministic unit tests, property-based fuzzing, real-world domain integration, and compiler/runtime syntax validation.

---

## 1. The 4 Mandatory Testing Disciplines

The Dark Software Factory enforces four complementary testing disciplines as a routine, continuous part of development:

```mermaid
graph TD
    T1["1. Unit Testing (Isolated grammar, AST, logic)"]
    T2["2. Integration Testing (Pipelines, compilers, property fuzzing)"]
    T3["3. Functional Testing (E2E workflows, CLI journeys, REPL)"]
    T4["4. Security Testing (OWASP Top 10, CWE, CVSS 3.1 Grade A)"]

    T1 --> T2 --> T3 --> T4
```

### 1.1 Tier 1: Unit & AST Tests
- Validates isolated functions, parser combinators, lexers, AST constructors, and linter rules.
- Fast execution ($< 1$ second).
- Asserts deterministic error handling on malformed syntax, circular inheritance, undeclared parent concepts, duplicate symbols, and contradictory axioms.

### 1.2 Tier 2: Integration & Property-Based Fuzz Testing
- Multi-component and cross-subsystem verification:
  - Pipeline data flow (Loader $\to$ Parser $\to$ Linter $\to$ ModelIR $\to$ Emitters).
  - QuickCheck / Hypothesis property fuzzing over 100+ randomized inputs verifying roundtrip identity, algebraic laws, and interval boundaries.
  - Downstream toolchain smoke tests (e.g. Python `ast.parse`/`pydantic`, `javac`, `rustc`, `go vet`, Z3 SMT solver).
  - Ingests all real-world domain examples (`examples/`) asserting zero lint errors and non-empty valid emission.

### 1.3 Tier 3: Functional Testing (to the extent possible)
- Validates end-to-end user journeys and macro behaviors:
  - Subprocess CLI execution (`System.Process.readProcessWithExitCode` / `subprocess.run`).
  - Asserts exit code 0 on valid inputs, exit code 1 with clean diagnostics on invalid inputs.
  - Verifies target output file creation (`models.ts`, `models.py`, `openapi.yaml`, `spec.smt2`, `shapes.ttl`, `graph.cypher`).
  - Interactive REPL command evaluations, multi-command script execution, and simulated developer interactions.

### 1.4 Tier 4: Security Testing & Vulnerability Hardening
- Static security audits across frontend, middleware, backend, and scripts.
- Verifies elimination of shell command injection, zero pipe-to-shell, environment-driven secret handling, safe resource context managers, and query literal sanitization.
- Computes CVSS 3.1 scores and asserts **Grade A ($\ge 95/100$)** security posture.

---

## 2. Mandatory Pre-Commit & Pre-Phase Verification Gates

Routine testing is not an optional post-hoc step; it is an active gating invariant:

1. **Continuous Routine Execution:** Unit and integration tests run routinely in background/inner development loops.
2. **Mandatory Pre-Commit Gate:** No `git commit` is permitted without executing the complete multi-tier test suite (Unit, Integration, Functional, and Security) locally with 100% pass rate.
3. **Mandatory Pre-Phase / Major Endeavor Gate:** Before transitioning between roadmap phases, commencing new architectural initiatives, or cutting releases, the full 4-tier suite and security scan must be executed with zero failures.
4. **Local-First Verification & CI Conservation Gate:** All tests, lints, compliance audits, and security checks MUST run and pass locally before pushing branches or opening PRs. Never rely on remote GitHub Actions runners to catch errors or perform exploratory test runs, strictly preserving CI minute quotas.

---

## 2. Comprehensive Test Coverage Standards

Every repository must enforce measurable test coverage thresholds across the entire codebase:
- **Line & Statement Coverage:** at or above the enforced floor (`fail_under` in `pyproject.toml`, currently 86%; target 90%) via coverage tools (`hpc`, `pytest-cov`, `cargo-tarpaulin`, `jacoco`, `go test -cover`).
- **Branch & Decision Coverage:** target 85%, covering all boolean predicates, pattern match branches, and error cases.
- **Domain Axiom & Grammar Coverage:** $100\%$ of all AST node variants, grammar productions, and validation axioms must have dedicated unit and property test coverage.
- **Negative / Fault Injection Coverage:** Dedicated test suites asserting that malformed inputs, cyclic dependencies, contradictory constraints, and illegal types fail cleanly with informative diagnostic messages.

---

## 3. Self-Checking, Cross-Checking & Autonomous Verification Protocol

To achieve a true "Dark Factory" (lights-out development), verification is structured into an automated multi-layer cross-examination hierarchy:

```mermaid
flowchart TD
    subgraph Layer1["1. Self-Checking (Executor Agent)"]
        EXEC["Implementation Worker"] --> SELF_TEST["Run Full Local Test Suite"]
        SELF_TEST --> LINT_CHECK["Warnings Ratchet (ruff/mypy counts never increase)"]
        LINT_CHECK --> COV_CHECK["Coverage Floor (fail_under in pyproject.toml)"]
    end

    subgraph Layer2["2. Cross-Checking (Swarm Peer Agents)"]
        COV_CHECK --> PEER_REV["Autonomous Code Reviewer Subagent"]
        PEER_REV --> SEC_AUDIT["Autonomous Security Auditor Subagent"]
        SEC_AUDIT --> QA_AUDIT["Autonomous Test & Fuzz Auditor Subagent"]
    end

    subgraph Layer3["3. External Cross-AI / Model Diversity"]
        QA_AUDIT --> CROSS_AI["Cross-AI Validation (Orthogonal LLM Review)"]
    end

    subgraph Layer4["4. Human Verification (required unless the domain is promoted)"]
        CROSS_AI --> HUMAN["Human merge review, or sampled holistic audit in promoted domains"]
    end
```

### 3.1 Tier 1: Agent Self-Checking (Executor Loop)
- **Local Pre-Flight Execution:** The primary executing agent must execute the complete test suite locally and inspect terminal outputs before marking any task as complete.
- **Self-Critique & Invariant Check:** The executor validates that no regressions were introduced, no types were weakened, and no assertions were stripped.
- **Warnings Ratchet:** Lint and type-check violation counts may never increase (`scripts/ci_ratchet.py`); the target is zero under each language's strictest practical setting (Rust `-D warnings`, `mypy --strict`).

### 3.2 Tier 2: Cross-Checking by Specialized Subagents
- **Independent Context:** Cross-checking agents run in fresh, isolated subagent contexts with no shared conversational bias.
- **Specialized Auditor Roles:**
  - **Code Reviewer (`code-reviewer`):** Reviews diffs for architectural integrity, cyclomatic complexity, dead code, and naming consistency.
  - **Security Auditor (`security-auditor`):** Scans for command injection, memory safety issues, insecure defaults, and CVSS vulnerabilities.
  - **Test Engineer (`test-engineer` ):** Evaluates test assertions, mocks/stubs validity, and boundary-value coverage.

### 3.3 Tier 3: Cross-AI / Multi-Model Validation
- When operating in high-assurance environments, plans and diffs can be submitted for automated cross-review across distinct model architectures (e.g. Gemini, Claude, GPT) to eliminate single-model blindspots.

### 3.4 Tier 4: Human Verification (Earned Away per Domain, Never Governance)
- **Default (Level 3):** A human reviews and approves every merge and release (`darkos approve`); the decision is recorded with a reason code (Tenet 18).
- **Promoted domains (Level 4, Tenet 50):** In-the-loop review may be removed for a stage only after the domain has been promoted for that stage under the promotion protocol (Standard 51). Humans then review escalations and a sampled holistic audit each round.
- **Governance is permanent:** A named owner holds the charter, thresholds, halt right and acceptance of residual risk in every domain (Tenet 1).

---

## 4. Invariants & Quality Bar

1. **Warnings Ratchet:** Lint and type-check violations may never increase; new code adds no warnings under each language's strictest practical setting (Rust `-D warnings`, Python ruff + mypy ratchet toward `--strict`).
2. **Never Silence or Strip Assertions:** Never drop assertions, suppress type-checker errors, or delete tests to get to a green build. Fix the underlying root cause.
3. **Reproducibility:** Test suites must be 100% deterministic and runnable offline without external internet access.
4. **Evidence Before Assertions:** Success claims require verifiable terminal logs containing test pass metrics and zero failure counts.

