# DarkLang Language Specification: Syntax, Semantics & DarkIR Reference 📜⚡

**Version:** 2.1.0  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 20 (Formal Compilers) / Tier 50 (Autonomous Swarms)  
**Standard Authority:** [Standard 32: DarkOS Domain-Specific Language (DarkLang) & Multi-Scale Execution IR](../standards/32_DARKOS_DOMAIN_LANGUAGE_AND_EXECUTION_IR.md)  
**Associated Documents:**
- [Why and What Do We Use This Language For?](./DARKLANG_PURPOSE_AND_RATIONALE.md)
- [When and in What Circumstances Do We Use This DSL?](./DARKLANG_WHEN_TO_USE.md)
- [Practical DarkLang Manifest Examples](./DARKLANG_EXAMPLES.md)

---

## 1. Architectural Overview

DarkLang is the domain-specific language of the Dark Software Factory Operating System ([DarkOS](../src/darkos/cli.py)). It unifies **declarative target-state specifications** (invariants, intents, capability contracts) with **deterministic imperative execution workflows** (phases, steps, verification gates, emergency rollbacks).

Every DarkLang source file (`.dark`, `.darklang`, or serialized JSON) compiles into a strongly typed **DarkIR** (Dark Intermediate Representation) AST/DAG. From DarkIR, DarkOS synthesizes execution targets including POSIX shell scripts, in-process Python orchestrator calls, container tasks, and subagent swarm directives.

```mermaid
flowchart TD
    Source["DarkLang Source (.dark / .darklang)"] --> Frontend["DarkLangParser (src/darkos/lang/parser.py)"]
    Frontend --> DarkIR["DarkIRModule (src/darkos/lang/ir.py)"]
    
    subgraph MultiScale ["Multi-Scale Temporal Horizons"]
        Macro["MACRO (Months/Quarters: Strategic Epochs)"]
        Meso["MESO (Days/Weeks: Milestones & Releases)"]
        Micro["MICRO (Hours/Minutes: Phases & Tasks)"]
        Nano["NANO (Seconds/Ms: Atomic Steps & Asserts)"]
        Macro --> Meso --> Micro --> Nano
    end

    DarkIR --> MultiScale

    subgraph Targets ["Backend Compilation Targets"]
        Bash["POSIX Bash Scripts (compile_to_bash())"]
        JSON["JSON Wire AST (to_json())"]
        PyRuntime["DarkOS In-Process Engine"]
        Swarm["Autonomous Agent Directives"]
    end

    DarkIR --> Bash
    DarkIR --> JSON
    DarkIR --> PyRuntime
    DarkIR --> Swarm
```

---

## 2. Lexical Grammar & Token Conventions

### 2.1 Comments & Whitespace
- Line comments begin with `//` or `#` and extend to the end of the line.
- Block comments are not supported; repetitive line comments must be used.
- Whitespace is non-significant except as a token delimiter.

### 2.2 Identifiers & Literals
- **Identifiers:** Sequences of ASCII letters, digits, and underscores starting with a letter or underscore (`[a-zA-Z_][a-zA-Z0-9_]*`).
- **Strings:** Quoted strings delimited by double quotes (`"..."`). Standard escape sequences (`\"`, `\n`, `\t`) are supported.
- **Numbers:** Decimal integers (`0`, `10`, `3600`) representing timeouts, tiers, or concurrency levels.
- **Booleans:** `true` and `false`.

### 2.3 Reserved Keywords
| Category | Keywords |
|:---|:---|
| **Declarations** | `intent`, `workflow`, `phase`, `step`, `target`, `invariants` |
| **Attributes** | `epoch`, `horizon`, `tier`, `author`, `gear`, `timeout`, `concurrency` |
| **Imperative Ops** | `exec`, `run`, `git`, `verify`, `assert` |
| **Horizons** | `macro`, `meso`, `micro`, `nano` |
| **States** | `PENDING`, `DISPATCHED`, `RUNNING`, `VERIFYING`, `CONVERGED`, `BLOCKED`, `HALTED` |

---

## 3. Formal EBNF Grammar

```ebnf
Manifest          ::= IntentDecl? WorkflowDecl*

IntentDecl        ::= "intent" String "{" IntentBody "}"
IntentBody        ::= ( EpochField
                      | HorizonField
                      | TierField
                      | AuthorField
                      | InvariantBlock
                      | TargetBlock )*

EpochField        ::= "epoch" ":" String
HorizonField      ::= "horizon" ":" ("macro" | "meso" | "micro" | "nano")
TierField         ::= "tier" ":" Integer
AuthorField       ::= "author" ":" String

InvariantBlock    ::= "invariants" "{" InvariantRule* "}"
InvariantRule     ::= "assert" Expression

TargetBlock       ::= "target" "{" TargetEntry* "}"
TargetEntry       ::= Identifier ":" String

WorkflowDecl      ::= "workflow" String "{" WorkflowBody "}"
WorkflowBody      ::= ( GearField
                      | TimeoutField
                      | PhaseDecl )*

GearField         ::= "gear" ":" ("1" | "2" | "3")
TimeoutField      ::= "timeout" ":" Integer

PhaseDecl         ::= "phase" String "{" PhaseBody "}"
PhaseBody         ::= ( HorizonField
                      | ConcurrencyField
                      | StepDecl )*

ConcurrencyField  ::= "concurrency" ":" Integer

StepDecl          ::= "step" String "{" StepBody "}"
StepBody          ::= ( HorizonField
                      | ExecStmt
                      | RunStmt
                      | GitStmt
                      | VerifyStmt
                      | AssertStmt )*

ExecStmt          ::= "exec" String
RunStmt           ::= "run" String
GitStmt           ::= "git" RestOfLine
VerifyStmt        ::= "verify" String
AssertStmt        ::= "assert" Expression
```

---

## 4. Semantic Structure & Node Types

### 4.1 `IntentNode` (Declarative Contract)
The `intent` block formalizes the **purpose, scope, and non-negotiable boundaries** of the operation.
- `epoch`: Strategic planning window (e.g. `"2026-Q3"`).
- `horizon`: Temporal scale of the intent (typically `meso` or `macro`).
- `tier`: The Poset stratum tier (e.g. `10` for Core, `50` for Swarms, `60` for Standard Applications).
- `author`: Provenance identifier (e.g. `"Dark Software Factory Swarm"`).
- `invariants`: Formal statements that must remain invariant across the entire workflow.
- `target`: Coordinate map indicating target repository URI (`darkos://...`) or working branch.

### 4.2 `WorkflowNode` (Imperative DAG)
The `workflow` block defines the execution graph:
- `gear`: Variable-gear autonomy setting ([Standard 30](../standards/30_VARIABLE_GEAR_AUTONOMY_AND_CONTINUOUS_OBSERVABILITY.md)):
  - **Gear 1 (Clocked):** Step-by-step human operator approval required at each phase.
  - **Gear 2 (Bounded Autonomous):** Autonomous execution bounded by invariants and auto-rollback.
  - **Gear 3 (Lights-Out):** Unattended continuous swarm execution halting only on invariant violation.
- `timeout`: Maximum wall-clock execution time in seconds.
- `phases`: Ordered sequence of execution phases.

### 4.3 `PhaseNode` & `StepNode` (Micro and Nano Execution)
- `phase`: Logical grouping of related steps executed sequentially or concurrently (`concurrency: N`).
- `step`: The atomic unit of mutation or verification.
  - `exec`: Shell command invocation.
  - `run`: Orchestrator internal command or script run.
  - `git`: Git operation (`git status --porcelain`, `git diff`, `git add`).
  - `verify` / `assert`: Verification expression evaluating against runtime exit codes or outputs.

---

## 5. Multi-Scale Temporal Horizons

Every node in DarkLang is mapped to one of four nested temporal horizons ([Standard 32](../standards/32_DARKOS_DOMAIN_LANGUAGE_AND_EXECUTION_IR.md)):

| Horizon | Granularity | Entity Scope | Responsibilities |
|:---|:---|:---|:---|
| **`macro`** | Months / Quarters | Epoch / Strategic Goal | System-wide re-platforming, cross-fleet architecture, foundational tenets |
| **`meso`** | Days / Weeks | Milestone / Phase | Feature epics, major migrations, release cadence, capability manifest sync |
| **`micro`** | Hours / Minutes | Task / Workflow Wave | Implementation plans, test writing, swarm parallel waves, branch merges |
| **`nano`** | Seconds / Milliseconds | Step / Atomic Cycle | AST mutations, unit test assertions, linting passes, git status checks |

### 5.1 Lifecycle State Machine
Every entity in DarkIR maintains an observable state:
$$\text{State} \in \{\texttt{PENDING}, \texttt{DISPATCHED}, \texttt{RUNNING}, \texttt{VERIFYING}, \texttt{CONVERGED}, \texttt{BLOCKED}, \texttt{HALTED}\}$$

---

## 6. Intermediate Representation (DarkIR)

The Python implementation in [`src/darkos/lang/ir.py`](../src/darkos/lang/ir.py) models the AST using `@dataclass` classes:
- [`DarkIRModule`](../src/darkos/lang/ir.py): Root compilation unit containing `intent` and `workflows`.
- [`IntentNode`](../src/darkos/lang/ir.py): Holds invariants, target coordinates, and temporal metadata.
- [`WorkflowNode`](../src/darkos/lang/ir.py): Encapsulates phase sequence, gear, and timeout.
- [`PhaseNode`](../src/darkos/lang/ir.py): Encapsulates step sequence and concurrency.
- [`StepNode`](../src/darkos/lang/ir.py): Encapsulates atomic command, operation type, and verification rule.

### 6.1 Compilation Targets
1. **JSON Serialization:** `module.to_json()` produces a portable, machine-processable wire format.
2. **POSIX Bash:** `module.compile_to_bash()` produces a self-contained, POSIX-compliant shell script with trap handling and verification assertion checks.
3. **In-Process Python:** Evaluated directly via the DarkOS runtime engine.

---

## 7. Tooling & CLI Integration

DarkOS provides first-class CLI commands for authoring, linting, compiling, and tracking DarkLang manifests ([`src/darkos/commands/lang.py`](../src/darkos/commands/lang.py)):

```bash
# Validate manifest syntax and invariant integrity
darkos lang validate manifest.dark

# Inspect compiled DarkIR abstract syntax tree (JSON)
darkos lang inspect manifest.dark

# Compile DarkLang into an executable POSIX shell script
darkos lang compile manifest.dark --target bash

# Compile DarkLang into structured JSON wire representation
darkos lang compile manifest.dark --target json

# Display real-time multi-scale temporal horizon status
darkos lang status manifest.dark
```
