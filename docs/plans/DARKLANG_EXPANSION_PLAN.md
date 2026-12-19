# DarkLang Language Expansion & Evolution Roadmap (2026–2027) 📜🚀

**Strategic Plan for Expanding DarkLang into the Universal Self-Hosting Operating Substrate of DarkOS**

**Document Version:** 1.0.0  
**Status:** APPROVED ARCHITECTURAL ROADMAP  
**Author:** Dark Software Factory Swarm / Antigravity Lead  
**Related Specifications:** [Universal DarkLang Specification (v2.0)](../specifications/DARKLANG_UNIVERSAL_SPECIFICATION.md), [Standard 30 (DarkLang & IR)](../../standards/32_DARKOS_DOMAIN_LANGUAGE_AND_EXECUTION_IR.md), [Standard 31 (Modularity)](../../standards/33_MODULARITY_COMPOSABILITY_AND_ORTHOGONAL_ASSEMBLY.md), [Standard 36 (Continuous Introspection)](../../standards/38_CONTINUOUS_INTROSPECTION_AND_ENTROPY_MITIGATION.md)

---

## 1. Executive Summary & Strategic Vision

DarkLang began as an Intermediate Representation (DarkIR) for compiling task DAGs into shell harnesses. However, as the Dark Software Factory expands into lights-out multi-agent autonomy, natural language prompts and fragmented shell scripts introduce semantic drift, untyped failures, and unobservable execution loops.

The **DarkLang Expansion Plan** elevates DarkLang from a passive manifest into an **active, self-hosting compilation and execution engine**. It models the entire factory ecosystem—constitutional axioms, capability lattices, multi-agent swarms, verification pyramids, and cybernetic self-introspection—and compiles down to bare-metal deterministic execution targets.

---

## 2. The 5-Phase Language Expansion Roadmap

```
Phase 1: AST / DarkIR v2 Engine & Full 8-Strata Grammar
   │
   ▼
Phase 2: Static Verification, Invariant Solver & Semantic Linter
   │
   ▼
Phase 3: Multi-Target Lowering Emitters (Bash, GHA, Compose, OpenCypher)
   │
   ▼
Phase 4: Native Swarm Runtime Execution Engine (`darkos run`)
   │
   ▼
Phase 5: Autonomous Cybernetic JIT Optimization & Self-Refactoring
```

---

### Phase 1: AST / DarkIR v2 Engine & Full 8-Strata Grammar
* **Objective:** Expand the in-memory AST and intermediate representation to model all 8 structural strata defined in the Universal Specification.
* **Key Deliverables:**
  1. `src/darkos/lang/ir2.py`: Extended dataclasses for `ConstitutionalManifest`, `TopologyManifest`, `SwarmManifest`, `IntrospectionManifest`, and `VerificationGate`.
  2. `src/darkos/lang/lexer.py` & `parser2.py`: Full recursive-descent parser supporting complete EBNF grammar with rich line-numbered syntax error diagnostics.
  3. `src/darkos/lang/serializer.py`: Bidirectional serialization across `.dark`, JSON AST, and YAML formats.
* **Verification Gate:** 100% parse pass across all canonical domain manifests with zero syntax ambiguities.

---

### Phase 2: Static Verification, Invariant Solver & Semantic Linter
* **Objective:** Catch architectural errors, deadlock cycles, and budget violations at *compile-time* before code or swarms execute.
* **Key Deliverables:**
  1. `darkos lang check <file.dark>`: CLI subcommand for static type checking and invariant validation.
  2. **Topological Cycle Detector:** Mathematical DAG sort verifying that stratum dependencies obey the (L, ⊆) poset invariant (monotonic upward flow; zero back-edges).
  3. **CRMA Authority Checker:** Verifies that steps targeting external repositories declare appropriate `crma_authority` permissions.
  4. **Complexity Budget Pre-Flight:** Cross-references planned steps against `ComplexityBudget` limits.
* **Verification Gate:** Catches 100% of cyclic dependencies and invalid stratum hops in synthetic test suites.

---

### Phase 3: Multi-Target Lowering Emitters
* **Objective:** Compile DarkIR into heterogeneous production runtimes without external vendor lock-in.
* **Key Deliverables:**
  1. **POSIX Shell Emitter (`--target bash`):** Emits hardened, standalone POSIX/Bash scripts with strict `set -euo pipefail`, trap handlers, and real-time color logging.
  2. **GitHub Actions Emitter (`--target gha`):** Compiles DarkLang workflows into native `.github/workflows/pipeline.yml` CI definitions, conserving runner minutes per Tenet 9.
  3. **Container / Compose Substrate (`--target compose`):** Generates `docker-compose.yml` declarations for multi-container swarm isolation.
  4. **Knowledge Graph Emitter (`--target cypher`):** Compiles topology, node, and stratum declarations directly into OpenCypher queries for immediate ingestion into `feed-brain-gh`.
* **Verification Gate:** Emitted bash and GHA workflows pass shellcheck, yamllint, and local dry-run execution.

---

### Phase 4: Native Swarm Runtime Execution Engine (`darkos run`)
* **Objective:** Enable DarkOS to natively execute DarkLang workflows, managing multi-agent swarms, worktree isolation, and variable-gear autonomy.
* **Key Deliverables:**
  1. `darkos run <manifest.dark> [--gear 1|2|3]`: Central execution command.
  2. **Variable-Gear Transmission:**
     - *Gear 1 (Clocked):* Halts at every step, prompting operator for `[Proceed/Inspect/Abort]`.
     - *Gear 2 (Interactive Co-Pilot):* Autonomous phase execution with human approval checkpoints between phases.
     - *Gear 3 (Lights-Out):* 100% hands-off autonomous execution with live telemetry streaming to `darkos status`.
  3. **Worktree Allocator:** Automatically provisions ephemeral git worktrees for isolated parallel steps, merging verified diffs via hierarchical arbitration.
  4. **Emergency Stop Interrupt:** Instant POSIX signal (`SIGINT` / `kill -TERM`) handler halting execution gracefully without corrupting git state.
* **Verification Gate:** End-to-end execution of a multi-phase feature lifecycle in Gear 3 with zero operator intervention.

---

### Phase 5: Autonomous Cybernetic JIT Optimization & Self-Refactoring
* **Objective:** Enable DarkLang execution plans to introspect runtime telemetry and optimize themselves dynamically.
* **Key Deliverables:**
  1. **JIT Invariant Rewriter:** Analyzes previous run durations and dynamically injects parallelization waves for independent repository tasks.
  2. **Automated Entropy Rebalancing:** When `darkos introspect` detects `HIGH` or `CRITICAL` risk during a workflow step, the runtime dynamically splices an autonomous refactoring phase into the active execution DAG.
  3. **Closed-Loop ADR Synthesis:** Automatically materializes accepted refactorings as committed ADRs in `docs/adr/`.
* **Verification Gate:** System autonomously detects a synthetic monolithic file, generates an ADR, refactors it into modules, verifies tests pass, and resumes the primary workflow.

---

## 3. Invariants & Guardrails

1. **Deterministic Execution:** The same DarkLang manifest given identical inputs must produce identical execution ASTs and outputs.
2. **Zero Runtime Bloat:** Core compiler and runtime must execute purely using Python standard library or compiled native binaries (Rust/Zig per Standard 32).
3. **Dual-Audience Legibility:** DarkLang source code must remain as legible to a human reviewing an RFC as it is to an AI parser compiling an IR.
4. **Non-Destructive Rollback:** If any verification gate fails and recovery loops exhaust retries ($>3$), the runtime rolls back ephemeral worktrees cleanly and preserves diagnostic logs in `.planning/journal/`.
