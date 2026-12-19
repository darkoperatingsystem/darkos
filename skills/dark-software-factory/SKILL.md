---
name: dark-software-factory
description: Master orchestration skill for Dark Software Factory autonomous operations. Drives the complete transition from human idea, specification, and go-ahead orders into 100% hands-off lights-out execution — including swarm coordination, TDD synthesis, 4-tier verification, security hardening, context persistence, and release packaging.
---

# Master Dark Software Factory Orchestrator

## Overview
This is the **master autonomous operational skill** for high-integrity software engineering. It bridges human creative intent with lights-out, zero-defect execution. 

Once the human engineer provides initial ideas, requirements, and the explicit **"Go-Ahead Order"**, the system transitions into **100% Hands-Off Autonomous Operation**. The human steps back into observer/dashboard mode while the agent swarm drives the entire engineering lifecycle to completion.

---

## 🧭 The 2-Phase Operational Model

```mermaid
flowchart TD
    subgraph Phase0["Phase 0: Human Collaboration & Go-Ahead"]
        IDEA["1. Human Idea & Intent"] --> SPEC["2. Spec & Ambiguity Refinement"]
        SPEC --> PLAN["3. Written Milestone Plan (.planning/plans/)"]
        PLAN --> ORDER{"4. Human Go-Ahead Order (PROCEED)"}
    end

    subgraph Phase1["Phase 1+: Hands-Off Autonomous Execution (Lights-Out)"]
        ORDER -->|Autonomous Hand-Off| ASSIM["5. Instant Assimilation (< 30s)"]
        ASSIM --> ADVERSARIAL["6. Independent Adversarial Cross-Check"]
        ADVERSARIAL --> TDD["7. Parallel TDD Swarm Execution"]
        TDD --> VERIFY["8. 4-Tier Verification Pyramid (>= 90% Cov)"]
        VERIFY --> SEC["9. CVSS 3.1 Security Audit & Auto-Patch (Grade A)"]
        SEC --> PACK["10. Deterministic Release & Checksums"]
        PACK --> SYNC["11. Living Docs & State Sync (.planning/STATE.md)"]
        SYNC --> MERGE["12. PR Creation, Auto-Merge & Deploy"]
    end
```

---

## 🛠️ Step-by-Step Master Execution Protocol

### Phase 0: Human Collaboration & Alignment (Interactive)
1. **Intake & Socratic Refinement:**
   - Elicit user intent, problem domain, target users, and non-negotiables.
   - Clarify edge cases and explicit non-goals (out-of-scope boundaries).
2. **Draft Formal Milestone Plan:**
   - Author `.planning/plans/YYYY-MM-DD-<feature>.md` using [templates/PLAN_TEMPLATE.md](../../templates/PLAN_TEMPLATE.md).
   - Specify Algebraic Data Types (ADTs), intermediate representations (ModelIR), and threat models.
3. **Receive Formal Go-Ahead Order:**
   - Present the plan summary and verification commands to the human.
   - Await the explicit go-ahead order (`proceed`, `approved`, `execute`).

---

### Phase 1+: Hands-Off Autonomous Execution (Lights-Out)
*At this point, the human is in spectator mode. The agent swarm executes without requiring input or approval.*

#### Step 1: Rapid Assimilation ($< 30\text{s}$)
- Read `.planning/STATE.md` to establish current operational baseline.
- Read `.planning/PROJECT.md` to load non-negotiable invariants.
- Read `.planning/codebase/ARCHITECTURE.md` and `TESTING.md`.

#### Step 2: Adversarial Multi-Agent Cross-Check
- Spawn independent auditor subagents (`code-reviewer`, `security-auditor`, `test-engineer`).
- Cross-examine the implementation plan for:
  - Circular module dependencies or missing topological sort ordering.
  - Exception leak points (must return `Either`/`Result` types).
  - Security vulnerabilities (CWE/OWASP injection vectors).
  - Test coverage deficits ($< 90\%$ statement/branch).

#### Step 3: Swarm TDD Synthesis (Red-Green-Refactor)
- Branch: `git checkout -b feature/<milestone-name>`.
- In thin, verifiable slices:
  - **Red:** Author failing unit and property tests first.
  - **Green:** Write strictly typed implementation code to satisfy tests.
  - **Refactor:** Optimize data structures, eliminate redundancy, enforce clean layer boundaries.
  - **Zero Warnings:** Compile with `-Wall -Werror` / `--strict` with 0 warnings.

#### Step 4: Continuous Multi-Modal Testing & Pre-Commit Verification Gate
Execute all 4 verification tiers locally as a routine discipline:
1. **Tier 1 (Unit & AST):** Validate syntax parsing, AST constructors, and helper routines ($< 2\text{s}$).
2. **Tier 2 (Integration & Property Fuzzing):** Subsystem pipeline tests, QuickCheck properties over 100+ randomized inputs, and downstream compiler smoke tests (Python `pydantic`, `javac`, `rustc`, Z3).
3. **Tier 3 (Functional Testing):** End-to-end user workflows, CLI subprocess drivers, and REPL interactions (to the extent possible).
4. **Tier 4 (Security Testing):** Automated OWASP/CWE static scan, credential checks, and CVSS 3.1 Grade A ($\ge 95/100$) validation.
5. **Coverage Bar Check:** Assert $\ge 90\%$ statement/branch coverage.
6. **Mandatory Pre-Commit Invariant:** Never run `git commit` without a 100% green pass across all four tiers.

#### Step 5: Automated Security Audit & Remediation
1. Audit for zero insecure patterns:
   - No shell execution strings (`system()`, `shell=True`). Use discrete argument vectors (`callProcess`, `subprocess.run(["cmd", "arg"])`).
   - No pipe-to-shell (`curl | bash`).
   - No hardcoded secrets (use `os.getenv` with safe fallbacks).
   - Safe context managers for file descriptors.
2. Ensure **Grade A ($\ge 95/100$)** security score.
3. Auto-patch any discovered flaws and commit timestamped `.security-reports/scan-YYYY-MM-DD.md`.

#### Step 6: Pre-Phase / Major Endeavor Verification Gate
- Prior to completing a milestone phase, initiating new architectural initiatives, or cutting releases, re-run the full 4-tier test suite and security audit.
- Confirm zero regressions and 0 compiler warnings.

#### Step 7: Deterministic Packaging & Release Bundling
1. Run release packaging script: `./scripts/package_release.sh`.
2. Generate SHA256 checksums (`<package>.tar.gz.sha256`).

#### Step 8: Continuous Context & Living Docs Sync
1. Synchronously update `.planning/STATE.md` with completed tasks and next roadmap milestones.
2. Update `.planning/ROADMAP.md` phase statuses to `[COMPLETED]`.
3. Append architectural lessons, discovered gotchas, and reproduction steps into `docs/superpowers/REPLAY_PLAYBOOK.md`.
4. Update `README.md`, `HOW_TO_USE.md`, and `ARCHITECTURE.md` in the same commit.

#### Step 9: Preserve Incidental Tooling (Standard 12: Process Archaeology)
1. Never discard or delete scratch tools, one-off parsers, reproduction spikes, or diagnostic harnesses built during the session.
2. Commit all incidental scripts to `scripts/incidental/`, `tools/`, or `.planning/tooling/`.
3. Ensure every incidental tool includes a Standard 12 Archaeology Metadata Header.
4. Index tools in `docs/superpowers/REPLAY_PLAYBOOK.md`.

#### Step 10: Atomic Commit & Auto-Merge
1. Pre-commit check passed $\to$ Batch changes into clean Conventional Commits:
   ```bash
   git add -A
   git commit -m "feat(<scope>): implement <milestone-name> with full verification"
   ```
2. Push to remote and open PR via GitHub CLI:
   ```bash
   git push -u origin feature/<milestone-name>
   gh pr create --title "feat(<scope>): implement <milestone-name>" --body "..."
   gh pr merge --merge --delete-branch
   git checkout main && git pull
   ```
3. Report final completion telemetry to human dashboard via `./scripts/factory_status.sh`.
