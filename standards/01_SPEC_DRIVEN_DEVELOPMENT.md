# Standard 01: Spec-Driven Development (SDD) & Milestone Planning

## Overview
Spec-Driven Development establishes a strict engineering contract between requirements, architecture, threat models, and code implementation. No code is written until the specification and milestone plan are reviewed and approved.

---

## 1. The 5-Phase SDD Lifecycle

```mermaid
flowchart LR
    A["0. Intent & Go-Ahead Order"] --> B["1. Capability Decomposition"]
    B --> C["2. Written Implementation Plan"]
    C --> D["3. Adversarial Review Checkpoint"]
    D --> E["4. Hands-Off TDD Swarm Execution"]
```

### Phase 0: Intent Ingestion, Socratic Alignment & Go-Ahead Order
- Capture raw user spark, problem framing, and personas in `.planning/intent/YYYY-MM-DD-<name>.md` and register in `.planning/INTENT.md`.
- Conduct Socratic interview to eliminate ambiguity ($S_{\text{clarity}} \ge 0.90$).
- Define explicit **in scope** vs. **out of scope** boundaries.
- Obtain explicit human **Go-Ahead Order** (`[ APPROVED_FOR_AUTONOMOUS_EXECUTION ]`). Once signed, execution transitions into 100% hands-off lights-out mode.

### Phase 1: Capability Decomposition
- Break down monolithic requirements into modular capabilities.
- Define interface contracts between subsystems (e.g. Parser $\to$ AST $\to$ ModelIR $\to$ Emitters).
- Establish invariant rules and data transformations.

### Phase 2: Formal Implementation Plan (`.planning/plans/YYYY-MM-DD-<name>.md`)
Every plan must contain:
1. **Summary & Objective:** Clear 2-3 sentence statement of deliverable.
2. **Current State vs. Proposed Architecture:** Diagramming components, types, and data flows.
3. **Data Types & Contracts (ADTs):** Exact algebraic data type definitions.
4. **Step-by-Step Task Breakdown:** Numbered tasks with explicit file paths and acceptance criteria.
5. **Threat Model & Security Mitigations:** Identifying potential security vulnerabilities and mitigations.
6. **Verification Plan:** Exact automated terminal commands to verify correctness.

### Phase 3: Adversarial Review & Cross-AI Validation
- Cross-examine the plan for edge cases, performance bottlenecks, race conditions, and backwards compatibility.
- Ensure dependency graphs are acyclic.

### Phase 4: Hands-Off Swarm Execution
- Execute tasks in thin, verifiable slices (Red $\to$ Green $\to$ Refactor $\to$ Local Verify $\to$ Next Task).
- Human observes execution in spectator mode via `./scripts/factory_status.sh`.
- If a blocker is discovered, swarm logs blocker in `.planning/STATE.md` and pauses for guidance.
