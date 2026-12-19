# Standard 30: Variable-Gear Autonomy & Continuous Observability ⚙️👁️

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 50 (Autonomous Swarms & Control)  
**Applicability:** All Orchestrators, Swarm Dispatchers, Execution Loops, and Cockpit Telemetry  
**Related Standards:** [Standard 08 (DarkOS)](./08_DARK_FACTORY_OPERATING_SYSTEM.md), [Standard 12 (Incidental Tooling)](./12_INCIDENTAL_TOOLING_AND_PROCESS_ARCHAEOLOGY.md), [Standard 22 (Collaborative Swarms)](./24_COLLABORATIVE_SWARMS_AND_HIERARCHICAL_ARBITRATION.md), [Standard 27 (Human Primacy)](./29_HUMAN_PRIMACY_AND_DUAL_AUDIENCE_ARTIFACTS.md)

---

## 🏛️ Foundational Axiom
> **"We are engineering an autonomous software factory that can run freely or be clocked and cranked step-by-step at the choice of the human operator. The factory operates lights-out and automated, BUT it must remain observable and controllable at all times."**

Autonomy is not an all-or-nothing binary switch. An unobservable, runaway swarm is a catastrophic hazard; conversely, an AI that stops to ask permission for every single keystroke is inefficient. The Dark Software Factory operates with **Variable-Gear Autonomy** governed by **Continuous Observability & Controllability**.

---

## 1. The Variable-Gear Autonomy Spectrum

DarkOS defines three operational gears. The human operator may downshift at any moment; upshifting is bounded by the domain's earned level (Tenet 50, Standard 51):

```mermaid
flowchart LR
    G1["⚙️ Gear 1: Clocked & Cranked\n(Step-by-Step Step-Through)"] <--> G2["⚙️ Gear 2: Bounded Autonomous\n(Phase & Milestone Gating)"]
    G2 <--> G3["⚙️ Gear 3: Full Lights-Out\n(Continuous Swarm Compilation)"]
```

| Gear | Operational Mode | Execution Model | Human Checkpoint Trigger | Eligibility | Use Case |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Gear 1** | **Clocked & Cranked** | Step-by-step cycle execution; waits for human advance command (`darkos step`) | Every individual task or test cycle | Any domain | High-risk migrations, unfamiliar architecture, interactive pair programming |
| **Gear 2** | **Bounded Autonomous** | Autonomous execution through an entire planned phase or milestone | Concluding task wave or formal plan completion; human approves merge and release | Any domain at Level 3 | Routine feature construction, standard refactoring, benchmark audits |
| **Gear 3** | **Full Lights-Out** | Unattended continuous swarm execution across multiple waves | Anti-spinning threshold ($> 3$ failures) or explicit pause | Only domains promoted to Level 4 on all mandatory stages (Tenet 50); automatically downshifted to Gear 2 on demotion, kill-switch engagement or a broken ledger chain | Work inside a promoted domain's charter |

---

## 2. The Twin Invariants: Continuous Observability & Controllability

A lights-out factory is only trustworthy if the operator can look through the glass at any instant and touch the emergency stop.

### 2.1 Continuous Observability (Glass Cockpit)
1. **Real-Time Telemetry Cockpit (`darkos status`):**
   - High-resolution ANSI cockpit rendering live state, git head, intent order, and compliance grade.
2. **Transparent Operational Memory (`planning/STATE.md`):**
   - Always reflects the exact active task, immediate next actions, and any encountered blockers in real time.
3. **Forensic Narrative Stream (`journal/`):**
   - Every session records discoveries, architectural pivots, and hypotheses into dated process logs.

### 2.2 Instant Controllability (Emergency Stop & Gear Shifting)
1. **The Instant Pause / Gear Shift:**
   - The operator can downshift gears at any time (e.g., shifting from Gear 3 to Gear 1 upon encountering an unexpected architectural dilemma).
2. **The Hard Kill-Switch:**
   - Standard signal handling (`SIGINT`, `SIGTERM`) must cleanly serialize active state to `planning/STATE.md` and preserve in-flight worktrees before halting.
3. **Deterministic Rollback:**
   - Because all changes are performed in isolated worktrees or staged atomically, any unverified delta can be rolled back instantly without leaving corrupted repo states.

---

## 3. Implementation in the `darkos` CLI

The DarkOS CLI provides first-class primitives for gear control and observation:

```bash
# Monitor live factory telemetry in spectator mode
darkos status

# Execute in Gear 1 (Clocked step-by-step)
darkos run --gear clocked

# Execute in Gear 2 (Bounded phase execution)
darkos run --gear bounded

# Execute in Gear 3 (Full lights-out autonomous execution)
darkos run --gear lights-out
```
