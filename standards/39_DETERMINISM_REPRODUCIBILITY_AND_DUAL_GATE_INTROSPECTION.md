# Standard 39: Determinism, Reproducibility & Dual-Gate Introspection 🎯🔬

**Status:** MANDATORY  
**Tier:** Tier 0 (Constitutional Architecture) / Tier 10 (Foundational Infrastructure) / Tier 50 (Autonomous Swarms)  
**Applies to:** All Dark Software Factory repositories, codebases, compilers, and autonomous coding agents.  
**Related Standards:** [Standard 19 (DarkOS Orchestration Architecture)](./21_DARKOS_ORCHESTRATION_ARCHITECTURE.md), [Standard 03 (Dev Hygiene)](./03_DEV_HYGIENE_AND_GIT_WORKFLOW.md), [Standard 04 (Testing Bar)](./04_TESTING_AND_VERIFICATION_BAR.md), [Standard 31 (Modularity)](./33_MODULARITY_COMPOSABILITY_AND_ORTHOGONAL_ASSEMBLY.md), [Standard 36 (Continuous Introspection)](./38_CONTINUOUS_INTROSPECTION_AND_ENTROPY_MITIGATION.md)

---

## 1. Intent & Foundational Philosophy

Autonomous lights-out software engineering cannot function in stochastic, non-reproducible environments. When execution outcomes fluctuate between runs, autonomous agents get trapped in endless regression loops, false-positive alerts, and cognitive hallucination spirals.

Standard 37 codifies three non-negotiable operational invariants:
1. **Primacy of Determinism:** Given identical inputs, seeds, and AST topologies, execution must produce bit-for-bit identical outputs.
2. **Absolute Reproducibility:** Every build, test, and artifact must execute identically across developer workstations, ephemeral CI runners, and sandboxed containers (`cvm`).
3. **Dual-Gate Introspection:** Introspection is not an afterthought or post-mortem; systems must verify complexity budgets **as they are planning**, and **again immediately before executing mutations**.

---

## 2. Foundational Tenets

### Tenet 33: Primacy of Determinism
> Systems, compilers, code generators, and execution pipelines must favor determinism above all else. Given identical inputs, seeds, schemas, and AST states, system execution must produce bit-for-bit identical outputs, eliminating non-deterministic stochastic drift, race conditions, and transient flakiness.

### Tenet 34: Absolute Reproducibility
> Every build, test run, verification gate, and synthesized artifact must be 100% reproducible across machines, clean worktrees, sandboxed containers (`cvm`), and temporal epochs. Dependencies, environment states, compiler toolchains, and execution sandboxes must be pinned, hermetic, and verifiable without reliance on ambient host mutations.

### Tenet 35: Dual-Gate Introspection (Pre-Planning & Pre-Action)
> Self-introspection is an active continuous gate, not a post-mortem. Autonomous swarms and compilers must evaluate complexity budgets, cognitive debt, and architectural invariants at two mandatory gates: (1) **Pre-Planning Introspection** (analyzing existing structure and forecasting impact before finalizing plans), and (2) **Pre-Action Introspection** (re-verifying complexity budgets and blast radius immediately before executing code mutations or tool invocations). If entropy or violations are detected at either gate, execution halts for decomposition or human escalation.

---

## 3. Determinism Invariants

To eliminate stochastic drift across autonomous swarm operations:

1. **Deterministic Pseudo-Random Seeds:**
   - Any process employing randomized algorithms (e.g., fuzzing, sampling, property-based testing) must accept and pin an explicit seed parameter (e.g., `--seed 42` or hash of input AST).
   - Seeds must be recorded in `.planning/STATE.md` and test logs for deterministic replayability.

2. **Canonical Lexicographical Ordering:**
   - Dictionaries, JSON keys, symbol tables, dependency lists, and AST traversals must be canonically sorted prior to hashing, emitting, or comparing.
   - Zero reliance on insertion-order non-determinism across polyglot language runtimes.

3. **Pure State Transformations & Poset Monotonicity:**
   - Core compilers and data transformations must operate as pure functions with zero side-effects.
   - Ecosystem knowledge states must transition monotonically (u ⊆ v) along the poset semi-lattice without cyclic back-edges.

4. **Zero-Flakiness Guarantee:**
   - Intermittent or non-deterministic test failures are classified as **P0 Critical Defects**. Any test exhibiting flaky behavior must be quarantined and fixed immediately; never ignored or bypassed.

---

## 4. Absolute Reproducibility & Sandboxed Execution

To guarantee hermetic reproducibility across all environments:

1. **Pinned Toolchains & Lockfiles:**
   - All repository dependencies must be pinned to exact checksums in immutable lockfiles (`uv.lock`, `Cargo.lock`, `package-lock.json`).
   - Compiler versions (Python, Rust, Node) must be declared in `.tool-versions` or Docker base images.

2. **Isolated Sandbox Execution (`cvm`):**
   - Per Standard 19, autonomous agent execution, untrusted code compilation, and full test suites run within isolated, containerized sandboxes (`cvm`).
   - Sandboxes ensure zero leakage of ambient host environment variables, unsanitized user paths, or host state mutations.

3. **Hermetic Build Verification:**
   - Builds and release packages must be verifiable using clean, cold worktree checkouts (`git worktree add ...`).
   - If a build succeeds on a developer machine but fails on a clean worktree or container sandbox, the build is invalid.

---

## 5. The Dual-Gate Introspection Protocol

Every autonomous engineering workflow must pass through two explicit introspection gates:

```mermaid
flowchart TD
    Start["User Spark / Goal Dispatch (climah)"] --> Gate1{"Gate 1: Pre-Planning Introspection<br/>(darkos introspect --gate planning)"}
    
    Gate1 -->|Entropy Low / Budget OK| Plan["Formulate Implementation Plan & Architecture"]
    Gate1 -->|Entropy High / Behemoth Detected| Replan["Mandate Refactoring / Decomposition in Plan"]
    
    Replan --> Plan
    Plan --> Gate2{"Gate 2: Pre-Action Introspection<br/>(darkos introspect --gate action)"}
    
    Gate2 -->|Mutation Within Budget| Execute["Apply File Modifications & Execute Code"]
    Gate2 -->|Violation / Budget Exceeded| Halt["Halt Mutation & Synthesize Draft ADR (Standard 38)"]
    
    Halt --> Replan
    Execute --> Verify["Multi-Tier Verification & Tests (cvm)"]
    Verify --> Complete["Closed-Loop Hookback (Standard 24)"]
```

### 5.1 Gate 1: Pre-Planning Introspection (`--gate planning`)
- **When:** Executed immediately after goal ingestion and Socratic ambiguity elimination, *before* drafting `PLAN.md`.
- **Purpose:** Assesses current codebase health, measures logical SLOC (excluding comments and blanks), AST nesting depth, and existing complexity debt across target files.
- **Enforcement:**
  - If target files already exceed stratified `ComplexityBudget` limits (Domain SLOC $> 200$, CLI/Model SLOC $> 300$, Test SLOC $> 350$, nesting depth $>3$), the plan **must** include an explicit refactoring or decomposition phase (Standard 38 / Standard 33) before introducing new features.
  - Prevents blind accretion of new code onto pre-existing monoliths.

### 5.2 Gate 2: Pre-Action Introspection (`--gate action`)
- **When:** Executed immediately before writing/modifying code files or launching autonomous build mutations.
- **Purpose:** Verifies that the proposed modifications do not breach stratified `ComplexityBudget` limits ($\le 250$ Domain SLOC, $\le 350$ CLI/Model SLOC, $\le 400$ Test SLOC, depth $\le 4$, functions $\le 15$ [$\le 25$ tests], imports $\le 20$, composite score $\le 50.0$).
- **Enforcement:**
  - If a file mutation would cause a file to breach its stratified SLOC ceiling or generate `CRITICAL` entropy risk, the mutation is blocked.
  - The introspection engine immediately synthesizes a draft ADR proposing an orthogonal pattern (Command Registry, Strategy, Facade) to decompose the file.

---

## 6. CLI Verification & Automation

```bash
# Execute Pre-Planning Introspection Gate
darkos introspect src/ --gate planning

# Execute Pre-Action Introspection Gate (blocks if budget exceeded)
darkos introspect src/ --gate action

# Full Audit Introspection (routine CI gate)
darkos introspect src/ --gate audit --max-loc 250
```
