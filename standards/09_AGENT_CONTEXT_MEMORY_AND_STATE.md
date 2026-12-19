# Standard 09: Repository Context, State Memory & Agent Assimilation

## Overview
Every software repository operating under Factory Instructions must maintain a standardized, living context directory (canonical: `.planning/` or `docs/planning/`). 

This directory serves as the **persistent shared brain and operational cockpit** for both human engineers and autonomous AI coding agents (Antigravity, Claude Code, Cursor, Copilot, Codex, Aider). It enables any agent or developer to drop into an unfamiliar codebase, assimilate state in under 30 seconds, pick up active workstreams, and execute tasks without context drift or hallucination.

---

## 1. Canonical Context Directory Layout (`.planning/`)

```
<repo-root>/
└── .planning/                     # Persistent Agent & Human Operating Memory
    ├── INTENT.md                  # Master Intent Register & Go-Ahead tracker
    ├── intent/                    # Raw human sparks, socratic Q&A, and signed orders
    │   └── YYYY-MM-DD-<slug>.md
    ├── PROJECT.md                 # Core purpose, domain scope, invariants, personas
    ├── ROADMAP.md                 # Milestone phases, workstream tracks, status
    ├── STATE.md                   # Real-time operational state, active tasks, blockers
    ├── codebase/                  # Machine-readable codebase architecture maps
    │   ├── ARCHITECTURE.md        # Subsystem boundaries, ADTs, design patterns
    │   ├── DATA_FLOW.md           # Pipeline transformations, IR models, IO sinks
    │   ├── CONVENTIONS.md         # Coding standards, lint rules, naming patterns
    │   ├── INTEGRATIONS.md        # External APIs, third-party libraries, CLI drivers
    │   └── TESTING.md             # Verification pyramid, test commands, coverage bar
    ├── plans/                     # Formal, timestamped milestone implementation plans
    │   ├── 2026-03-10-core-ast.md
    │   └── 2026-03-12-emitters.md
    └── playbooks/                 # Living replay runbooks and recovery guides
        └── REPLAY_PLAYBOOK.md
```

---

## 2. Core Context Artifacts & Invariants

### 2.0 `INTENT.md` & `intent/` (Intent Ingestion & Signed Go-Ahead)
- **Content:** The raw human user spark, problem framing, socratic alignment Q&A, boundary constraints, and the signed **Go-Ahead Order** (`[ APPROVED_FOR_AUTONOMOUS_EXECUTION ]`).
- **Invariant:** Authorizes the hand-off from collaborative human refinement to 100% hands-off autonomous swarm execution.
- **Template:** See [templates/INTENT_TEMPLATE.md](../templates/INTENT_TEMPLATE.md).

### 2.1 `PROJECT.md` (Project Purpose & Scope)
- **Content:** The overarching mission, user personas, problem statement, quantitative success criteria, and non-negotiable architectural invariants.
- **Invariant:** Must define explicit domain boundaries (what is strictly **in scope** vs. **out of scope**).
- **Template:** See [templates/PROJECT_PURPOSE_TEMPLATE.md](../templates/PROJECT_PURPOSE_TEMPLATE.md).

### 2.2 `ROADMAP.md` (Milestones & Workstreams)
- **Content:** Sequenced list of project milestones, phases, deliverables, and acceptance criteria.
- **Status Tags:** `[PLANNED]`, `[IN_PROGRESS]`, `[COMPLETED]`, `[BLOCKED]`.
- **Invariant:** Tracks dependencies between phases so parallel agents can safely claim unblocked work tracks.
- **Template:** See [templates/ROADMAP_TEMPLATE.md](../templates/ROADMAP_TEMPLATE.md).

### 2.3 `STATE.md` (Active Operational State)
- **Content:** Snapshot of the current moment:
  - Current active milestone and phase.
  - Active workstreams and agent assignments.
  - Recent decisions and architectural pivots.
  - Active blockers or open questions.
  - **Immediate next actions** (ordered list of exact next tasks).
- **Invariant:** Must be updated synchronously at the conclusion of every completed plan, phase, or major bug fix.
- **Template:** See [templates/STATE_TEMPLATE.md](../templates/STATE_TEMPLATE.md).

### 2.4 `codebase/` (Living Architectural Maps)
- Pre-computed, authoritative maps of the codebase:
  - **`ARCHITECTURE.md`:** Component graph, type system definitions, layer boundaries.
  - **`DATA_FLOW.md`:** Input $\to$ Parser $\to$ AST $\to$ IR $\to$ Emitters $\to$ Artifacts.
  - **`CONVENTIONS.md`:** Formatting, error handling styles, import ordering, typing rules.
  - **`INTEGRATIONS.md`:** External dependencies, versions, subprocess invocations.
  - **`TESTING.md`:** Unit, property, integration, and CLI test suites with commands.
- **Invariant:** Updated whenever new modules, emitters, or dependencies are introduced.
- **Template:** See [templates/CODEBASE_MAP_TEMPLATE.md](../templates/CODEBASE_MAP_TEMPLATE.md).

---

## 3. The 30-Second Fast Assimilation Protocol

When an AI agent or engineer enters a codebase, they execute the **Assimilation Sequence**:

```mermaid
flowchart LR
    A["1. Read .planning/STATE.md"] --> B["2. Read .planning/PROJECT.md"]
    B --> C["3. Read .planning/ROADMAP.md"]
    C --> D["4. Scan .planning/codebase/"]
    D --> E["5. Ready to Execute Immediate Task"]
```

### Agent Assimilation Steps:
1. **Step 1: Check Active State (`.planning/STATE.md`)**
   - Identify what phase is currently in flight and what the immediate next actions are.
2. **Step 2: Check Domain Invariants (`.planning/PROJECT.md`)**
   - Load domain constraints, security posture, and non-negotiables into context.
3. **Step 3: Check Roadmap Alignment (`.planning/ROADMAP.md`)**
   - Understand the current milestone scope and dependencies.
4. **Step 4: Consult Architectural Maps (`.planning/codebase/`)**
   - Review relevant subsystem contracts before touching code.
5. **Step 5: Resume Execution with Zero Latency:**
   - Pick up the highest priority item from `STATE.md`'s Immediate Next Actions.

---

## 4. Maintenance & Synchronization Rules

1. **Atomic Sync:** Context files are never left stale. If a commit changes behavior, types, or tasks, the corresponding `.planning/` files must be updated in the **same atomic commit**.
2. **Deterministic Handoffs:** When an agent finishes a turn or work session, it writes the exact remaining tasks, verified test commands, and open notes directly into `STATE.md`.
3. **Human & Multi-Agent Interoperability:** All context files use standard GitHub-Flavored Markdown with explicit Mermaid diagrams. No proprietary binary formats or closed agent state databases are permitted.
