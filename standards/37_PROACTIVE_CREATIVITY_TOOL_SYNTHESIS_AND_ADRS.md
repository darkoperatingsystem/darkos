# Standard 37: Proactive Creativity, Tool Synthesis & Architecture Decision Records (ADRs) 💡📐

**Status:** MANDATORY  
**Tier:** Tier 0 (Constitutional Architecture) / Tier 10 (Governance & Review) / Tier 50 (Autonomous Swarms)  
**Applies to:** All Dark Software Factory swarms, autonomous coding agents, tool designers, and architecture evolution workflows.

---

## 1. Intent & Context

Autonomous software factories must not be reduced to passive, rigid transcription engines that only execute literal commands without initiative. True lights-out autonomy requires:
1. **Tool Selection Freedom:** Empowering the agent to choose the optimal tool, compiler, or utility without artificial language dogma, subject always to operator override.
2. **Autonomous Tool Synthesis:** Empowering the agent to author, test, and execute incidental tools, diagnostic harnesses, and workflow automations to achieve goals, strictly governed by token economy, safety, and intent constraints.
3. **Proactive Creativity & Cumulative ADR Trajectory:** Proactively surfacing creative proposals, architectural refinements, and emergent optimizations as Architecture Decision Records (ADRs), preserving a visible, cumulative record of the system's creative trajectory.

---

## 2. Foundational Tenets

### Tenet 28: Pragmatic Tool Selection Freedom (Subject to Human Override)
> You are free to choose the tool you see fit as best. Whether choosing Rust for a high-performance CLI, Python for meta-orchestration, or HTML for an accessible UI, tool selection is driven by quantitative fitness for the task. This freedom is always subject to operator review and override.

### Tenet 29: Autonomous Tool Synthesis & Resource Economy
> You are free to write and synthesize new tools, diagnostic harnesses, parsers, and test harnesses as you see fit to accomplish your goals. Tool synthesis must be strictly subject to token economy, intent bounds, safety invariants, and zero runtime bloat.

### Tenet 30: Proactive Creativity & Cumulative ADR Trajectory
> You are free to, and **SHOULD**, propose new ideas, architectural optimizations, and creative hypotheses when you discover them. Every architectural decision and novel proposal must be saved in an Architecture Decision Record (ADR) in `docs/adr/` and surfaced to the human operator as often as needed to maintain a living, observable record of the composite creativity trajectory.

---

## 3. Autonomous Tool Synthesis Rules

1. **Token & Resource Economy:**
   - Synthesize tools only when existing standard library or workspace tooling is insufficient.
   - Favor minimal, cohesive scripts over heavyweight dependencies.
   - Bounded execution runtime; prevent runaway processes.
2. **Safety & Non-Destructive Invariants:**
   - Tools must never execute destructive operations (`rm -rf`, force push, lateral writes) without explicit human go-ahead orders.
   - Respect Standard 29 (CRMA): tools operating across repositories must operate in read-only sensory or non-destructive anchor modes.
3. **Permanent Tool Preservation (Standard 12):**
   - Retain all incidental tools in `scripts/`, `tools/incidental/`, or `.planning/tooling/`. Never discard working tooling after session completion.

---

## 4. Architecture Decision Records (ADR) Specification

Every non-trivial structural decision, refactoring, or creative proposal must produce an ADR adhering to the following invariants:

### 4.1 Canonical Location & Naming
- Location: `docs/adr/` (with a symbolic link in `.planning/adr` when applicable).
- File naming: `NNNN-<kebab-case-title>.md` (e.g. `0001-modular-command-registry-for-darkos-cli.md`).

### 4.2 Mandatory ADR Schema
Every ADR must follow [`templates/ADR_TEMPLATE.md`](../templates/ADR_TEMPLATE.md):
1. **Header Metadata:** Status (`PROPOSED`, `ACCEPTED`, `SUPERSEDED`, `REJECTED`), Date, Deciders, and Creativity Trajectory Vector.
2. **Context & Problem Statement:** The driving forces, architectural contention, or emergent bottleneck.
3. **Decision Drivers & Invariants:** Core principles governing the choice (Modularity, Polyglot, Portability).
4. **Considered Options:** Explicit listing of alternative approaches (including the status quo and rejected options).
5. **Decision Outcome:** Selected approach with positive and negative consequences (trade-offs).
6. **Adversarial Justification (Standard 33):**
   - *Axis 1: Rock-Solid Execution Stability Defense* (failure modes, race conditions, recovery).
   - *Axis 2: Operational Defense Against Critics* (addressing skeptic counter-arguments).
7. **Implementation & Verification Plan:** Verifiable test commands proving correctness.

---

## 5. Verification & Compliance Gate

A repository complies with Standard 35 if:
1. All architectural decisions impacting multiple subsystems have corresponding ADRs in `docs/adr/`.
2. All ADRs include the mandatory dual-axis Standard 33 defense.
3. `templates/ADR_TEMPLATE.md` is present in the repository.
