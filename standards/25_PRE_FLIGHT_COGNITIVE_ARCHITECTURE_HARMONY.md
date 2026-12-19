# Standard 25: Pre-Flight Cognitive Architecture & Harmony Verification Gate 🛫🧠

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 50 (Autonomous Swarms)  
**Applicability:** All Implementation Plans, Milestone Roadmaps, and Task Waves  
**Reference Document:** [DarkOS Cognitive Architecture](../docs/COGNITIVE_ARCHITECTURE.md)

---

## 🏛️ Foundational Axiom
> **"Always audit implementation plans for harmony with the DarkOS Cognitive Architecture before touching code or dispatching swarms."**

Jumping straight into code execution without verifying architectural alignment results in uncoordinated token burn, broken poset lattice strata, leaky context boundaries, and severe regressions. Every implementation plan must pass a **Pre-Flight Cognitive Architecture Harmony Audit**.

---

## 1. The Pre-Flight Cognitive Harmony Matrix

Before executing any plan under `docs/superpowers/plans/` or `.planning/plans/`, the Lead Arbiter must formally verify that the plan satisfies all 7 layers of the DarkOS Mind Stack:

```mermaid
flowchart TD
    DRAFT["Draft Implementation Plan"] --> AUDIT{"Pre-Flight Harmony Gate"}
    
    AUDIT -->|Check 1: Substrate| C1["Ephemeral Worktree Isolated?"]
    AUDIT -->|Check 2: Sensory| C2["Prior Art Checked in feed-brain-gh?"]
    AUDIT -->|Check 3: Memory| C3["Intent Bound & Go-Ahead Signed in INTENT.md?"]
    AUDIT -->|Check 4: Lattice| C4["Poset Monotonicity (u ⊑ v) & BFO Respected?"]
    AUDIT -->|Check 5: Executive| C5["TDD Red-Green-Refactor Loops Explicitly Specified?"]
    AUDIT -->|Check 6: Motor| C6["Non-Destructive Injections & Relative Pathing?"]
    AUDIT -->|Check 7: Governance| C7["4-Tier Verification & Adversarial Review Mandated?"]
    
    C1 & C2 & C3 & C4 & C5 & C6 & C7 -->|All PASS| GO["[ APPROVED_FOR_AUTONOMOUS_EXECUTION ]"]
    C1 & C2 & C3 & C4 & C5 & C6 & C7 -->|Any FAIL| REVISE["Halt & Re-Plan (Zero Execution)"]
```

| Layer | Mind Stack Dimension | Mandatory Pre-Flight Verification Question |
| :--- | :--- | :--- |
| **Layer 0** | **Substrate & Sandbox** | Is execution isolated in dedicated worktrees (`using-git-worktrees`) with hermetic dependencies? |
| **Layer 1** | **Sensory Afference** | Did the plan query `feed-brain-gh` to identify existing symbols and avoid redundant reimplementation? |
| **Layer 2** | **Working Memory** | Is user intent confirmed in `.planning/INTENT.md` with explicit non-goals and a signed Go-Ahead order? |
| **Layer 3** | **Long-Term Memory** | Does the planned architecture adhere to the 7-Stratum Poset Lattice and BFO 2020 semantic harmony? |
| **Layer 4** | **Executive Deliberation**| Are tasks decomposed into thin, verifiable SPIDR slices with strict Red-Green-Refactor test loops? |
| **Layer 5** | **Motor Synthesis** | Are all document updates non-destructive (block anchors) and strictly using relative paths (Standard 20)? |
| **Layer 6** | **Immune Governance** | Are 4-tier verification (Unit, Integration, Functional, Security) and Doubt-Driven review mandated? |

---

## 2. Plan Template Harmony Header

Every formal implementation plan must include the Pre-Flight Harmony Checklist:

```markdown
### ✈️ Pre-Flight Cognitive Architecture Audit
- [ ] Substrate: Isolated worktree allocated with clean baseline git state.
- [ ] Sensory: feed-brain-gh queried for existing types, schemas, and prior art.
- [ ] Memory: INTENT.md updated, quantitative acceptance criteria defined, Go-Ahead signed.
- [ ] Lattice: Monotonic dependency flow (u ⊑ v) verified with zero cycle risk.
- [ ] Executive: Structured TDD waves defined with explicit test assertions.
- [ ] Motor: Non-destructive injection blocks specified; zero absolute paths committed.
- [ ] Governance: 4-tier verification and Doubt-Driven adversarial review integrated.
```
If any box cannot be checked, the plan is non-compliant and execution may not commence.
