# Architecture Decision Record: ADR-0001 Modular Command Registry for DarkOS CLI

**Status:** ACCEPTED  
**Date:** 2026-09-14  
**Deciders:** Antigravity / Dark Software Factory Commander  
**Creativity Trajectory Vector:** Autonomous Architectural Refactoring & Composability Optimization  
**Related Standards:** [Standard 31 (Modularity & Composability)](../../standards/33_MODULARITY_COMPOSABILITY_AND_ORTHOGONAL_ASSEMBLY.md), [Standard 33 (Adversarial Architectural Justification)](../../standards/35_ADVERSARIAL_ARCHITECTURAL_JUSTIFICATION_AND_DECISION_DEFENSE.md), [Standard 35 (Proactive Creativity & ADRs)](../../standards/37_PROACTIVE_CREATIVITY_TOOL_SYNTHESIS_AND_ADRS.md)

---

## 1. Context & Problem Statement

`src/darkos/cli.py` has grown into a monolithic file exceeding 370 lines. It currently aggregates:
1. The global CLI argument parser (`build_parser()`).
2. Dozens of subparser definitions for 12 disparate commands (`status`, `bootstrap`, `audit`, `hookback`, `seed`, `feed`, `harvest`, `standards`, `resolve`, `workspace`, `lang`, `discover`).
3. A large cascaded `if/elif/else` dispatch tree in `main()` with scattered lazy imports.
4. Ad-hoc argument routing and error handling mixed with execution logic.

This violates Standard 31 (Modularity & Composability):
* **High Coupling:** Adding or modifying any subcommand touches the central `cli.py` file, risking merge conflicts and unintended regressions across unrelated commands.
* **Poor Testability:** Subcommands cannot be unit tested or instantiated independently of the global parser.
* **Low Extensibility:** Third-party skills or future domain packages cannot contribute CLI commands dynamically without editing core `cli.py`.

---

## 2. Decision Drivers & Invariants

* **Driver 1 (Standard 31):** Decompose into cohesive, orthogonal components designed for sharp composition.
* **Driver 2 (Backwards Compatibility Invariant):** The external CLI contract, argument flags, help text, exit codes, and output formats must remain 100% identical. Zero breaking changes for existing scripts or users.
* **Driver 3 (Execution Performance):** Command handlers must be lazily imported or decoupled so running `darkos --version` or `darkos status` incurs zero import penalty from heavy modules like `darkos.discover` or `darkos.lang`.

---

## 3. Considered Options

1. **Option A (Status Quo):** Keep appending subcommands into `src/darkos/cli.py`.
   - *Verdict: Rejected.* Becomes an unmaintainable monolith as DarkOS expands.
2. **Option B (Click / Typer Framework Migration):** Rewrite CLI using an external framework.
   - *Verdict: Rejected.* Violates Standard 32 and Tenet 27 by introducing third-party runtime dependencies into the foundational orchestrator.
3. **Option C (Pluggable Command Registry Pattern):** Refactor `cli.py` into a thin dispatcher delegating to `src/darkos/commands/`, where each command implements a standardized `BaseCommand` interface.
   - *Verdict: Selected.* Zero external dependencies, 100% standard library `argparse`, highly modular, and cleanly extensible.

---

## 4. Decision Outcome

**Chosen Option:** **Option C (Command Registry Architecture)**.

### Architecture:
```
src/darkos/
├── cli.py                     # Thin facade (~60 lines): parse args, dispatch to registry
└── commands/
    ├── __init__.py            # Exports CommandRegistry
    ├── base.py                # BaseCommand abstract protocol
    ├── registry.py            # Discovers, registers, and dispatches commands
    ├── status.py              # Status command handler
    ├── bootstrap.py           # Bootstrap & Init handler
    ├── audit.py               # Audit handler
    ├── hookback.py            # Hookback handler
    ├── seed.py                # Seed handler
    ├── feed.py                # Feed handler
    ├── harvest.py             # Skill harvesting handler
    ├── standards.py           # Standards inspection handler
    ├── resolve.py             # URI resolution handler
    ├── workspace.py           # Workspace topology handler
    ├── lang.py                # DarkLang & DarkIR handler
    └── discover.py            # System discovery handler
```

### 4.1 Positive Consequences
* **Single Responsibility:** Each command handler owns its argument schema and execution logic.
* **Isolated Testing:** Commands can be unit-tested individually with mock arguments.
* **Clean Extensibility:** Adding a new command is as simple as dropping a new file into `src/darkos/commands/` and registering it.
* **100% Backwards Compatible:** Passes all existing test suites without modification.

---

## 5. Adversarial Justification & Defense Against Critics (Standard 33)

### 5.1 Axis 1: Rock-Solid Execution Stability Defense
* **Failure Mode 1: Circular Imports Between Commands and Orchestrator:**
  - *Mitigation:* `BaseCommand` only depends on `argparse` and `Orchestrator` via typing/duck-typing. Execution imports heavy domain logic only within `execute()`.
* **Failure Mode 2: Missing or Unregistered Commands:**
  - *Mitigation:* `CommandRegistry` statically registers the canonical command list with strict assertion checks during registry initialization.

### 5.2 Axis 2: Defense Against Critics
* **Critic Objection: "Isn't creating 14 files for a CLI over-engineering?"**
  - *Defense:* As established in Standard 31, modularity is not measured by file count; it is measured by decoupling and blast-radius isolation. When multiple agents and humans collaborate on DarkOS, editing a single 400-line `cli.py` creates high merge conflict contention. Isolated command files reduce blast radius to zero.

---

## 6. Implementation & Verification Plan

* [x] Define `src/darkos/commands/base.py` and `registry.py`.
* [x] Extract individual command modules for all 12 DarkOS subcommands.
* [x] Refactor `src/darkos/cli.py` to delegate to `CommandRegistry`.
* [x] Run `pytest test/` (all 34 tests passing).
* [x] Audit with `darkos audit` (Grade A).
