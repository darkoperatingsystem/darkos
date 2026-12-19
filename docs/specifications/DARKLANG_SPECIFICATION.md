# DarkLang Specification: The DarkOS Domain Language & Execution IR 📜⚡

**Version:** 1.0.0-draft  
**Status:** PROPOSED & RATIFIED AS INFRASTRUCTURE SPECIFICATION  
**Author:** Dark Software Factory Swarm / Antigravity Lead  
**Related Standards:** [Standard 30 (DarkLang & IR)](../../standards/32_DARKOS_DOMAIN_LANGUAGE_AND_EXECUTION_IR.md), [Standard 17 (Ontology)](../../standards/17_ONTOLOGY_AND_SEMANTIC_HARMONY.md), [Standard 28 (Variable-Gear Autonomy)](../../standards/30_VARIABLE_GEAR_AUTONOMY_AND_CONTINUOUS_OBSERVABILITY.md)

---

## 1. Architectural Mission

DarkLang is the canonical domain language of the Dark Software Factory Operating System (DarkOS). It fulfills five core engineering requirements:
1. **Dual Declarative & Imperative Semantics:** Seamlessly models *what the target world must satisfy* (invariants, acceptance thresholds, domain topologies) alongside *how actions must execute* (step-by-step DAG workflows, repair loops, atomic tasks).
2. **Intermediate Representation (DarkIR):** Compiles down into a strongly-typed AST/DAG Intermediate Representation that enables DarkOS to synthesize low-level execution scripts (POSIX shell, Python, container jobs, LLM prompts) with maximum efficiency and determinism.
3. **Observability & Extensibility:** Pure, readable, dual-audience syntax easily parsed by human engineers and AI coding models alike.
4. **Multi-Scale Temporal Horizons:** First-class modeling of time horizons spanning nano-scale atomic test assertions, micro-scale task waves, meso-scale release phases, up to macro-scale strategic epochs.
5. **Infrastructure Preservation:** Saved permanently as core infrastructure to drive automated execution, validation, and fleet tracking.

---

## 2. Temporal Horizon Hierarchy

Work is explicitly annotated and scoped across four nested time horizons:

```
[Level 4: MACRO]  Epoch / Initiative    (Months/Quarters)  -> High-level intent & architectural paradigms
      └── [Level 3: MESO]   Milestone / Phase   (Days/Weeks)       -> Feature epics, version releases, migration phases
            └── [Level 2: MICRO]  Task / Plan Wave    (Hours/Minutes)    -> Implementation plans, swarm waves, PR branches
                  └── [Level 1: NANO]   Cycle / Atomic Op   (Seconds/Ms)       -> AST transforms, compiler runs, test asserts
```

---

## 3. Syntactic Grammar (EBNF Overview)

```ebnf
Manifest       ::= ( IntentDecl | WorkflowDecl | PolicyDecl )*

IntentDecl     ::= "intent" String "{" IntentBody "}"
IntentBody     ::= ( "epoch" ":" String
                   | "horizon" ":" ("macro" | "meso" | "micro" | "nano")
                   | "tier" ":" Integer
                   | "author" ":" String
                   | InvariantBlock
                   | TargetBlock )*

InvariantBlock ::= "invariants" "{" ( "assert" Expression )* "}"
TargetBlock    ::= "target" "{" ( Identifier ":" Expression )* "}"

WorkflowDecl   ::= "workflow" String "{" WorkflowBody "}"
WorkflowBody   ::= ( "gear" ":" ("1" | "2" | "3")
                   | "timeout" ":" Duration
                   | PhaseDecl )*

PhaseDecl      ::= "phase" String "{" PhaseBody "}"
PhaseBody      ::= ( "horizon" ":" ("meso" | "micro")
                   | "concurrency" ":" Integer
                   | StepDecl
                   | ParallelBlock )*

StepDecl       ::= "step" String "{" StepBody "}"
StepBody       ::= ( "horizon" ":" ("micro" | "nano")
                   | "when" Expression "{" StepBody "}"
                   | "exec" Expression
                   | "run" Expression
                   | "git" Expression
                   | "verify" Expression
                   | "assert" Expression )*

ParallelBlock  ::= "parallel" "for" Identifier "in" Expression "{" StepDecl* "}"
```

---

## 4. DarkIR Schema Specification (JSON Schema Equivalent)

When DarkLang is parsed, it compiles into the following typed Intermediate Representation:

```json
{
  "$schema": "https://darkos.org/schemas/v1/darkir.json",
  "version": "1.0.0",
  "intent": {
    "name": "WorkspaceEcosystemMigration",
    "horizon": "MESO",
    "tier": 10,
    "invariants": [
      { "id": "inv-01", "expr": "no_absolute_paths", "severity": "FATAL" },
      { "id": "inv-02", "expr": "zero_destructive_mv", "severity": "FATAL" },
      { "id": "inv-03", "expr": "test_coverage >= 0.90", "severity": "HIGH" }
    ],
    "target": {
      "root": "darkos://ecosystem",
      "domains": 9
    }
  },
  "workflows": [
    {
      "name": "EcosystemProvisionAndAudit",
      "gear": 2,
      "phases": [
        {
          "name": "ScaffoldDomains",
          "horizon": "MICRO",
          "steps": [
            {
              "name": "EnsureDirectoryHierarchy",
              "horizon": "NANO",
              "op": "EXEC",
              "cmd": "darkos.workspace.scaffold('darkos://ecosystem')",
              "verification": "filesystem.exists('darkos://ecosystem/autonomous-ai')"
            }
          ]
        },
        {
          "name": "FleetVerification",
          "horizon": "MICRO",
          "steps": [
            {
              "name": "AuditCompliance",
              "horizon": "NANO",
              "op": "RUN",
              "cmd": "darkos.audit('darkos://ecosystem')",
              "assertion": "compliance.grade == 'A'"
            }
          ]
        }
      ]
    }
  ]
}
```

---

## 5. Execution State Machine & Multi-Scale Telemetry

Every entity (Intent, Phase, Step) tracks real-time execution state:

| State | Description | Next Transitions |
| :--- | :--- | :--- |
| `PENDING` | Scheduled in DAG, prerequisites incomplete | `DISPATCHED` |
| `DISPATCHED` | Ready for assignment to worker/subagent | `RUNNING` |
| `RUNNING` | Active execution on designated worker/process | `VERIFYING`, `BLOCKED`, `HALTED` |
| `VERIFYING` | Running unit, integration, and invariant checks | `CONVERGED`, `RUNNING` (Retry), `BLOCKED` |
| `CONVERGED` | 100% verified against invariants, passing tests | Terminal Success |
| `BLOCKED` | Awaiting human decision or external dependency | `DISPATCHED`, `HALTED` |
| `HALTED` | Emergency stopped or anti-spinning abort | Terminal Failure / Manual Rollback |

---

## 6. Lowering & Compilation Targets

DarkIR modules compile to:
1. **Low-Level Shell Scripts (`.sh`):** High-speed POSIX/bash execution harnesses with built-in trap handlers and ANSI logging.
2. **In-Process Python (`darkos.lang.evaluator`):** Directly executed within DarkOS CLI and test runners.
3. **LLM Swarm Prompt Checklists:** Structured instructions containing line anchors and invariant rules passed to autonomous subagents.
