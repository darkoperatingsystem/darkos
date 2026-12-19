---
name: repo-assimilation
description: Quickly assimilates any repository state, architecture, roadmap, active tasks, and engineering constraints in under 30 seconds using the standardized .planning/ context directory.
---

# Repository Assimilation Skill

This skill enables an AI coding agent or human engineer to rapidly assimilate an existing codebase, restore full operational context, and begin executing tasks with zero delay.

---

## 1. Fast Assimilation Sequence

```mermaid
flowchart TD
    A["1. Read .planning/STATE.md"] --> B["2. Read .planning/PROJECT.md"]
    B --> C["3. Read .planning/ROADMAP.md"]
    C --> D["4. Scan .planning/codebase/"]
    D --> E["5. Verify Clean Baseline Locally"]
```

### Protocol Execution:

1. **Read `.planning/STATE.md` (Operational Status):**
   - Identify the active milestone and phase.
   - Inspect the **Immediate Next Actions** list.
   - Note any open blockers, questions, or recent architectural decisions.

2. **Read `.planning/PROJECT.md` (Domain Invariants & Scope):**
   - Check the mission and user personas.
   - Check what is in-scope vs. out-of-scope.
   - Load core architectural invariants (strict typing, security bar, zero warnings).

3. **Read `.planning/ROADMAP.md` (Milestone Graph):**
   - Identify dependencies between current work and future milestones.
   - Check if the current phase requires unblocking preceding phases.

4. **Scan `.planning/codebase/` (Architectural Maps):**
   - Check `codebase/ARCHITECTURE.md` for subsystem boundaries and AST definitions.
   - Check `codebase/DATA_FLOW.md` for pipeline stages.
   - Check `codebase/TESTING.md` for exact local test commands.

5. **Verify Baseline Locally:**
   - Run the local test command from `TESTING.md` (e.g. `stack test`, `pytest`, `cargo test`).
   - Confirm clean git status (`git status`).

---

## 2. Fast Fallback When `.planning/` Is Missing
If `.planning/` does not exist:
1. Scan `README.md`, `ARCHITECTURE.md`, and `docs/superpowers/REPLAY_PLAYBOOK.md`.
2. Inspect package definitions (`package.yaml`, `Cargo.toml`, `pyproject.toml`, `build.gradle`).
3. Run `scripts/init_factory_repo.sh` to bootstrap the standard `.planning/` context structure.
