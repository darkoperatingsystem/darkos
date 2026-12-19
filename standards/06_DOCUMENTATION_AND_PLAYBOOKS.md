# Standard 06: Documentation Integrity, Playbooks & Architecture Blueprints

## Overview
Documentation must be treated with the same engineering rigor as production code. Outdated, incorrect, or missing documentation is considered a critical bug.

---

## 1. The Core Repository Documentation Suite

Every production repository must maintain 4 standard living documents:

### 1. `README.md` (Executive Entrypoint)
- High-level value proposition and system summary.
- Key features and supported targets/capabilities.
- CLI usage cheat-sheet with copy-pasteable examples.
- Build, test, and release quickstart commands.

### 2. `HOW_TO_USE.md` (Practical User & Operator Manual)
- Comprehensive installation instructions (source, binaries, Docker).
- Complete CLI flag matrix with defaults and descriptions.
- Interactive REPL walkthroughs and practical tutorials.
- Troubleshooting guide and common failure modes.

### 3. `ARCHITECTURE.md` (System Design & Invariants)
- High-level compilation / execution pipeline diagrams (Mermaid / D2).
- Subsystem descriptions and boundary contracts.
- Invariants, data structures, and security threat model.

### 4. `docs/superpowers/REPLAY_PLAYBOOK.md` (Master Replay Playbook)
- Central master reference documenting every milestone, PR, bug fix, gotcha, and edge case.
- Step-by-step reproduction runbook (from fresh clone to complete multi-target test pass).
- Complete annotated architecture file map.

---

## 2. Documentation Invariants & Hygiene

1. **Preserve Historical Context:** Never delete architectural context, lessons learned, or rationale from replay playbooks.
2. **Synchronous Updates:** Every commit that modifies code behavior, CLI flags, or emitter targets must update `README.md`, `HOW_TO_USE.md`, `ARCHITECTURE.md`, and `REPLAY_PLAYBOOK.md` in the same commit.
3. **Diagrams as Code:** Use Mermaid (`flowchart`, `graph`, `sequenceDiagram`) or D2 syntax embedded in markdown files to ensure diagrams are version-controlled and diffable.
4. **Clickable Links:** Always format references as clickable file links using relative paths or the `file://` scheme.
