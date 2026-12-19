# Standard 24: Collaborative Swarm Federation & Hierarchical Arbitration 🤝⚖️

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 50 (Autonomous Swarms)  
**Applicability:** All Multi-Agent Sessions, Workstreams, and Parallel Waves  
**Reference Implementations:** [`skills/dark-software-factory/SKILL.md`](../skills/dark-software-factory/SKILL.md), [DarkOS Cognitive Architecture](../docs/COGNITIVE_ARCHITECTURE.md)

---

## 🏛️ Foundational Axiom
> **"Work collaboratively in parallel swarms, but enforce strict hierarchical arbitration to prevent merge chaos, architecture thrashing, and stochastic entropy."**

Completely decentralized multi-agent swarms without centralized arbitration rapidly devolve into chaos: parallel agents overwrite each other's work, introduce contradictory type definitions, and create conflicting git commits. DarkOS enforces **Federated Collaboration with Sovereign Arbitration**.

---

## 1. Multi-Agent Hierarchy & Roles

```mermaid
flowchart TD
    ARBITER["Sovereign Lead Agent / Arbiter<br/>• Owns .planning/ and Active Session State<br/>• Evaluates Competing Subagent Proposals<br/>• Enforces 4-Tier Verification & Commits"]
    
    subgraph Swarm ["Parallel Collaborative Swarm (Isolated Worktrees)"]
        W1["Worker Agent A (Module 1 / Wave 1)"]
        W2["Worker Agent B (Module 2 / Wave 1)"]
        W3["Adversary Reviewer (Doubt-Driven Auditor)"]
    end

    ARBITER -->|1. Dispatches Bounded Wave Tasks| W1
    ARBITER -->|1. Dispatches Bounded Wave Tasks| W2
    W1 -->|2. Submits Isolated Diff & Tests| ARBITER
    W2 -->|2. Submits Isolated Diff & Tests| ARBITER
    ARBITER -->|3. Requests Stress Test| W3
    W3 -->|4. Adversarial Findings| ARBITER
    ARBITER -->|5. Final Arbitration & Atomic Merge| GIT["Git Branch / Release Tag"]
```

### 1.1 The Sovereign Lead Arbiter
- **Authority:** The primary session agent acts as the sole Arbiter.
- **Responsibilities:**
  - Maintains working memory (`.planning/STATE.md`, `ROADMAP.md`).
  - Decomposes work into non-overlapping SPIDR slices and worktrees.
  - Evaluates competing subagent diffs and makes final architectural determinations.
  - Executes git transactions (commits, tagging, and PR merges).

### 1.2 Collaborative Worker Agents
- **Authority:** Sandboxed execution within dedicated git worktrees or isolated subagent contexts (`dispatching-parallel-agents`, `subagent-driven-development`).
- **Invariants:**
  - Prohibited from committing directly to the main branch.
  - Prohibited from modifying shared `.planning/` state without Arbiter approval.
  - Must deliver complete, verifiable AST patches with accompanying automated tests.

---

## 2. The Conflict Arbitration Protocol

When concurrent subagents produce overlapping diffs or competing designs:
1. **Evaluation Criteria:**
   - *Axiom 1 (Monotonicity):* Adherence to the 7-Stratum Poset Lattice and BFO 2020 ontology.
   - *Axiom 2 (Simplicity & Conciseness):* Fewest lines of code, minimal token footprint, highest readability.
   - *Axiom 3 (Test Rigor):* Superior branch/statement coverage and no new warnings.
   - *Axiom 4 (Security):* Lowest CVSS risk profile and zero insecure patterns.
2. **Arbiter Resolution:**
   The Arbiter selects the winning proposal, instructs conflicting workers to rebase against the new baseline, and logs the arbitration rationale in `.planning/journal/`.
