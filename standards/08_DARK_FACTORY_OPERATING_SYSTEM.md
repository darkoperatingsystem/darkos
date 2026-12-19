# Standard 08: Dark Software Factory Operating System & Autonomous Execution

## Overview
A **Dark Software Factory** (analogous to lights-out manufacturing) is an autonomous, deterministic, and self-orchestrating software development engine. It operates with minimal human intervention to translate high-level specifications and user intent into fully verified, security-hardened, zero-defect production systems.

---

## 1. Core Architectural Pillars of the Dark Factory

```mermaid
flowchart TD
    subgraph Layer1["1. Intake & Perception Layer"]
        SPEC["User Intent / PRD / Issue"] --> PARSE["Intent Extraction & Ambiguity Scorer"]
        PARSE --> ASSIM["Repo Assimilation (.planning/ & Codebase)"]
    end

    subgraph Layer2["2. Autonomous Synthesis & Reasoning"]
        ASSIM --> PLAN["Spec-Driven Milestone Planner"]
        PLAN --> REVIEW["Adversarial Multi-Agent Review"]
        REVIEW --> DECOMP["Capability & Task Graph Decomposition"]
    end

    subgraph Layer3["3. Swarm Execution & TDD Synthesis"]
        DECOMP --> EXEC["Parallel Agent Swarm (Isolated Workspaces)"]
        EXEC --> TDD["Red-Green-Refactor TDD Loop"]
    end

    subgraph Layer4["4. Continuous Verification & Hardening"]
        TDD --> PYRAMID["4-Tier Verification Pyramid"]
        PYRAMID --> SEC["Automated CVSS 3.1 & OWASP Security Audit"]
        SEC --> PATCH["Auto-Patch & Remediation"]
    end

    subgraph Layer5["5. State Persistence & Living Documentation"]
        PATCH --> SYNC["Context & State Sync (.planning/STATE.md)"]
        SYNC --> DOCS["Living Docs & Replay Playbook Sync"]
        DOCS --> REL["Deterministic Packaging & Release"]
    end
```

### Pillar I: Zero-Ambiguity Ingestion & Assimilation
- Autonomous ingestion parses raw feature requests, user stories, or bug reports.
- Ambiguity scoring evaluates requirement completeness ($S_{\text{clarity}} \ge 0.90$). If ambiguity exceeds tolerance, the factory triggers structured probing or generates an explicit assumption matrix.
- Instant assimilation reads the standardized context directory (`.planning/`) to restore architectural mental models in $< 30$ seconds.

### Pillar II: Adversarial Multi-Agent Synthesis
- Autonomous role specialization divides work among purpose-built agents:
  - **Architect / Lead Agent:** Decomposes systems into acyclic dependency graphs and algebraic data contracts.
  - **Adversarial Critic:** Cross-examines plans for race conditions, circular dependencies, edge failures, and security regressions.
  - **Implementation Workers:** Execute isolated tasks inside ephemeral worktrees or sandboxed containers.
  - **Security Auditor:** Enforces Grade A ($\ge 95/100$) security gates and eliminates command injection, pipe-to-shell, and unescaped queries.
  - **Verification / QA Specialist:** Generates property fuzzing suites and asserts downstream compiler validation.

### Pillar III: Deterministic Red-Green-Refactor Loops
- Code synthesis strictly adheres to Test-Driven Development (TDD).
- Invariants:
  1. Write failing test reproducing the requirement or bug.
  2. Implement minimal, strictly typed code to pass the test.
  3. Refactor for performance, modularity, and clean architectural boundaries.
  4. Local verification bar: `./scripts/local_ci.sh` green (warnings ratchet, coverage floor, import contracts, tests).

### Pillar IV: Continuous Routine Testing & Autonomous Self-Healing
- **Multi-Modal Testing Rhythm:** The factory routinely executes Unit, Integration, Functional (E2E workflows/CLI journeys), and Security testing throughout development.
- **Pre-Commit Gate:** 100% test pass across all 4 suites is mandatory before any `git commit`.
- **Pre-Phase Gate:** 100% verification pass before initiating or completing major roadmap phases.
- When tests or builds fail, the factory enters systematic autonomous debugging:
  - Root cause isolation via call-graph backtracking (CodeGraph) and regression delta analysis.
  - Generates minimal reproducible test cases.
  - Applies atomic code fix and verifies that no existing test regressions occur.
  - Logs discovered bugs and architectural lessons to `docs/superpowers/REPLAY_PLAYBOOK.md`.

### Pillar V: Continuous State Synchronization & Lights-Out Packaging
- Every executed task updates `.planning/STATE.md` and `.planning/ROADMAP.md`.
- Living documentation evolves synchronously in the same atomic commit.
- Deterministic packaging produces standalone release bundles with SHA256 checksums.

---

## 2. Dark Factory Invariants & Operating Safeguards

| Dimension | Factory Standard | Hard Violation (Build Break) |
| :--- | :--- | :--- |
| **Type Safety** | Strict static typing across all layers | `any`, `unsafe`, dynamic reflection escapes |
| **Compiler Warnings** | 0 warnings (`-Wall -Werror`) | Any ignored compiler or linter warning |
| **Routine Testing** | Unit + Integration + Functional + Security | Committing without full 4-discipline test pass |
| **Pre-Phase Gate** | 100% verification before phase transitions | Commencing new phases with broken tests/audits |
| **Coverage Bar** | Coverage floor `fail_under` (86% today; target 90%) | Skipped tests, silenced assertions, stubs |
| **Security Posture** | Grade A ($\ge 95/100$), CVSS 0.0 High/Crit | Shell string calls (`system()`), `curl \| sh`, plain credentials |
| **State Continuity** | Synchronous `.planning/` state sync | Unrecorded milestone progress, lost context threads |
| **CI Quota** | Local-first pre-flight test pass | Pushing failing intermediate commits to remote CI |

---

## 3. Autonomous Execution Protocol

To operate in autonomous Dark Factory mode:
1. **Assimilate:** Read `.planning/PROJECT.md`, `.planning/ROADMAP.md`, `.planning/STATE.md`, and `.planning/codebase/`.
2. **Plan:** Draft formal implementation plan under `.planning/plans/YYYY-MM-DD-<name>.md` following [templates/PLAN_TEMPLATE.md](../templates/PLAN_TEMPLATE.md).
3. **Review:** Subject plan to adversarial cross-agent critique.
4. **Execute (TDD):** Execute tasks incrementally in thin verifiable slices (Red $\to$ Green $\to$ Refactor).
5. **Routine Test Gate:** Execute Unit, Integration, Functional, and Security tests before every git commit.
6. **Pre-Phase Gate:** Verify full test suite and security audit before completing phase.
7. **Harden:** Run automated security evaluation, remediate any CVSS findings, and update `.security-reports/`.
8. **Sync:** Update `.planning/STATE.md`, `.planning/ROADMAP.md`, and `docs/superpowers/REPLAY_PLAYBOOK.md`.
9. **Ship:** Create PR via `gh pr create` with full test evidence and merge per authority (human `darkos approve` by default; policy merge only in promoted domains, FACTORY_INSTRUCTIONS §6.2).
