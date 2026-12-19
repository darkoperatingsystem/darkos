# When and in What Circumstances Do We Use This DSL? 🚦⏱️

**Operational Decision Framework & Circumstance Matrix for DarkLang**

**Standard Authority:** [Standard 32: DarkOS Domain-Specific Language (DarkLang) & Multi-Scale Execution IR](../standards/32_DARKOS_DOMAIN_LANGUAGE_AND_EXECUTION_IR.md)  
**Associated Documents:**
- [DarkLang Language Specification](./DARKLANG_SPECIFICATION.md)
- [Why and What Do We Use This Language For?](./DARKLANG_PURPOSE_AND_RATIONALE.md)
- [Practical DarkLang Manifest Examples](./DARKLANG_EXAMPLES.md)

---

## 1. The Operational Decision Tree

When beginning an engineering task in the Dark Software Factory, use this decision tree to determine whether to author a DarkLang manifest or use alternative representations:

```mermaid
flowchart TD
    Start["Task Initiated"] --> Q1{"Is task a multi-step workflow requiring<br/>invariants, gates, or autonomous swarms?"}
    
    Q1 -- "NO (Trivial 1-file edit / exploratory)" --> Alt["Use standard inline edit / scratch script"]
    Q1 -- "YES" --> Q2{"Does it span multiple time horizons<br/>or operate in Gear 2/3?"}
    
    Q2 -- "YES" --> DarkLang["Author DarkLang Manifest (.dark)<br/>Compile to DarkIR via darkos lang"]
    Q2 -- "NO (Single task plan)" --> Plan["Author Markdown Implementation Plan<br/>(docs/plans/ or .planning/)"]
    
    DarkLang --> Validate["darkos lang validate <manifest.dark>"]
    Validate --> Execute["darkos lang compile --target bash | darkos orchestrator"]
```

---

## 2. Representation Comparison Matrix

| Technology | Primary Purpose | Strengths | Limitations | When to Choose |
|:---|:---|:---|:---|:---|
| **DarkLang (`.dark`)** | Declarative + Imperative Factory Orchestration | Strict invariants, multi-scale temporal tracking, AST compilation, gear transmission | Not suitable for general-purpose application logic | Multi-phase autonomous workflows, release pipelines, swarm federation |
| **Python (`src/`)** | Core Domain Logic & CLI Tools | Rich ecosystem, high performance, full language expressiveness | Imperative only, lacks built-in temporal horizon semantics | Application business logic, algorithms, libraries |
| **Bash (`scripts/`)** | Low-Level System Utilities | Native OS execution, zero dependencies | Brittle error handling, unobservable, unsafe | Ad-hoc system bootstrap, low-level wrapper hooks |
| **Markdown (`PLAN.md`)** | Human-Facing Strategy & Architecture | Expressive prose, diagrams, tables, rich readability | Not directly executable by machine parsers | High-level PRDs, architectural decision records, intent registers |
| **JSON / YAML** | Machine-Readable Configuration | Simple serialization, universal interchange | Static only, zero control flow or dynamic recovery | Data interchange, static capability catalogs (`capabilities.json`) |

---

## 3. Circumstances When You MUST Use DarkLang

You **must** author or compile a DarkLang manifest in any of the following scenarios:

### 3.1 Autonomous Multi-Agent Execution (Gear 2 or Gear 3)
Whenever executing autonomous engineering swarms without synchronous human intervention ([Standard 30](../standards/30_VARIABLE_GEAR_AUTONOMY_AND_CONTINUOUS_OBSERVABILITY.md)), a DarkLang manifest is mandatory. The `gear: 2` or `gear: 3` declaration bounds the swarm's authority, establishes non-negotiable invariants, and triggers immediate halts if constraints are violated.

### 3.2 Operations with Strict Architectural Invariants
When an operation must maintain strict factory invariants across multi-file mutations:
- `assert test_coverage >= 0.90`
- `assert no_absolute_paths`
- `assert lateral_writes == blocked`
- `assert zero_destructive_mv`

DarkLang ensures these invariants are statically validated and verified at every phase boundary.

### 3.3 Multi-Scale Temporal Operations
When an engineering initiative bridges distinct time horizons:
- Coordinating a quarterly initiative (`macro`) down through monthly milestones (`meso`), daily task waves (`micro`), and atomic test runs (`nano`).
- Using `darkos lang status` to provide real-time status across all four horizons simultaneously.

### 3.4 Cross-Repository Fleet Operations & Mesh Communication
When synchronizing across the 9-domain ecosystem coordinates ([Standard 47](../standards/47_DARKAGENT_COMMUNICATION_PROTOCOL_AND_WIRE_DSL.md) and [Standard 31](../standards/31_CROSS_REPOSITORY_BOUNDARY_ISOLATION_AND_TIERED_MUTATION_AUTHORITY.md)):
- Dispatching code reviewer and security auditor swarms across container or VM boundaries.
- Fleet-wide drift reconciliation and ontology synchronization.

### 3.5 High-Integrity Release Pipelines
During production release execution:
- Guaranteeing pre-commit changelog synchronization ([Standard 44](../standards/44_PRE_COMMIT_CHANGELOG_AND_DOCS_SYNCHRONIZATION.md)).
- Guaranteeing machine-readable capability manifest synchronization ([Standard 45](../standards/45_CONTINUOUS_CAPABILITY_MANIFEST_AND_MACHINE_PROCESSABLE_REGISTRY.md)).
- Enforcing zero-warning compilation and 100% test pass rates before version tagging.

---

## 4. Circumstances When You SHOULD NOT Use DarkLang

DarkLang is intentionally scoped as an orchestration and governance language. Do **not** use DarkLang in the following cases:

1. **Writing General Application Logic:** Algorithms, database query handlers, HTTP servers, or user interfaces belong in standard programming languages (`Python`, `Rust`, `TypeScript`).
2. **Trivial Single-File Edits:** Minor typo fixes, documentation touch-ups, or single-line bugfixes do not warrant a full DarkLang manifest. Use direct code modifications accompanied by `uv run pytest`.
3. **Open-Ended Exploratory Brainstorming:** During initial Socratic ideation or speculative design before requirements crystallize, use conversational dialogue or freeform markdown notes.
4. **Interactive REPL Probing:** Ad-hoc debugging probes, quick one-line bash tests, or manual inspections are best executed directly in the shell.

---

## 5. Lifecycle Integration: From Intent to Release

Here is how DarkLang integrates across the complete Dark Software Factory lifecycle:

```
1. INTENT PHASE
   Operator defines strategic goal in planning/INTENT.md
                  │
                  ▼
2. SPECIFICATION PHASE
   Agent or operator translates goal into manifest.dark
   - Declares invariants, target repo/branch, and gear
   - Defines ordered phases (Prepare -> Implement -> Verify)
                  │
                  ▼
3. PRE-FLIGHT VALIDATION
   darkos lang validate manifest.dark
   - Validates AST syntax, invariant grammar, and coordinate paths
                  │
                  ▼
4. COMPILATION & DISPATCH
   darkos lang compile manifest.dark --target bash
   - Synthesizes deterministic execution script with invariant assertions
                  │
                  ▼
5. OBSERVABILITY & STATUS
   darkos lang status manifest.dark
   - Tracks real-time convergence across Macro, Meso, Micro, and Nano horizons
                  │
                  ▼
6. POST-FLIGHT CONVERGENCE
   Verification gates pass -> Changelog & Capability manifests sync -> Release committed
```
