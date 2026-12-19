# Standard 26: Operational Bootstrap & Closed-Loop System Hookback 🚀🔄

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 20 (Fleet Operations)  
**Applicability:** All Scaffolding, Repository Genesis, Git Hooks, and System Synchronization  
**Related Standards:** [Standard 02 (Repo Structure)](./02_REPO_STRUCTURE_AND_ARCHITECTURE.md), [Standard 14 (Seeding & Injection)](./14_COLLECTIVE_INTELLIGENCE_SEEDING_AND_INJECTION.md), [Standard 19 (Triadic Symbiosis)](./20_TRIADIC_ECOSYSTEM_SYMBIOSIS.md), [Standard 20 (Relative Pathing)](./22_STRICT_RELATIVE_PATHING_AND_PORTABILITY.md)

---

## 🏛️ Foundational Axiom
> **"A Dark Factory repository must never be born as an empty skeleton. From the moment of bootstrap, it must be functionally executable with passing tests, and permanently hooked back to the collective ecosystem to preserve systemic harmony."**

Bootstrapping is not mere folder generation. It is the birth of an autonomous, self-verifying, and collectively-aware node. Every bootstrapped repository must:
1. Provide an immediately executable baseline (runnable entrypoint, test suite with 100% pass rate out of the box).
2. Wire an active bidirectional **Hook-Back Engine** (`scripts/hookback.sh`) that synchronizes principles, injects collective intelligence, alerts sensory indexing, and verifies compliance.

---

## 1. The Closed-Loop Harmony Topology

```mermaid
flowchart TD
    subgraph Ecosystem ["Dark Software Factory Collective"]
        FI["factory_instructions\n(Constitutional Standards & Rules)"]
        FB["feed-brain-gh\n(Sensory Graph & Indexing)"]
        SB["seed-brain-gh\n(Motor Injection & Anchor Seeding)"]
        CS["central_skills\n(Collective Agent Skills)"]
    end

    subgraph TargetNode ["Bootstrapped Repository Node"]
        HB["scripts/hookback.sh\n(Hook-Back Engine)"]
        VFY["scripts/verify_factory_compliance.sh\n(Local Quality Gate)"]
        SRC["src/ & test/\n(Functional Baseline Code & Tests)"]
        ANCHOR["README.md & ROADMAP.md\n([SEED_BRAIN_GH_START: collective-harmony])"]
        CFG["planning/factory.config.json\n(Relative Node Pointers)"]
        HOOKS[".git/hooks/pre-commit\n(Deterministic Enforcement)"]
    end

    FI -->|Standards & Verification Scripts| HB
    SB -->|Synergy Injections & Indices| ANCHOR
    HB -->|Registration & Signal Ingestion| FB
    HB -->|Local Skill Harvesting| CS
    HOOKS -->|Triggers Verification & Sync| HB
    HB -->|Audits Compliance| VFY
    VFY -->|Pass Grade A| SRC
```

---

## 2. Mandatory Bootstrap Deliverables

When `bootstrap_repo.sh` is executed on any new or existing target, it MUST deliver:

### A. Functional Codebase Baseline
1. **Source Package (`src/<slug>/`)**:
   - `__init__.py`: Package initialization with semantic versioning.
   - `core.py`: Functional operational engine with health checks and diagnostics.
   - `cli.py`: Complete, interactive CLI entrypoint supporting `--version`, `status`, `run`, and `check`.
2. **Automated Test Suite (`test/`)**:
   - Fully configured unit test harness executing against `src/`.
   - **Zero-Failure Invariant:** 100% test pass out of the box (`pytest` or `python3 -m unittest`).
3. **Packaging Configuration (`pyproject.toml`)**:
   - Modern, PEP 621-compliant project manifest with executable console script entrypoints.

### B. Complete Living Documentation
1. `README.md`: Executive overview, operational instructions, and collective harmony anchor block.
2. `HOW_TO_USE.md`: Step-by-step user manual and CLI usage reference.
3. `ARCHITECTURE.md`: Concrete structural diagram, layer breakdown, and dependency paths.
4. `docs/superpowers/REPLAY_PLAYBOOK.md`: Deterministic autonomous reproduction playbook.
5. `artifacts/README.md`: Incidental tooling preservation directory and guidelines.
6. `journal/README.md` & `journal/YYYY-MM-DD-genesis.md`: Genesis session journal recording intent, execution, and discoveries.

### C. Active Closed-Loop Hook-Back Engine (`scripts/hookback.sh`)
Every repository carries an executable `scripts/hookback.sh` script providing:
- **`--sync`**: Pulls updated standards, syncs collective skills, registers with `feed-brain-gh`, and seeds index anchors via `seed-brain-gh`.
- **`--check`**: Audits ecosystem connectivity, anchor health, and factory compliance.
- **`--pre-commit`**: Fast deterministic gate invoked by `.git/hooks/pre-commit` before any git commit is accepted.

### D. Ambient Anchor Harmony
Living markdown documents carry standardized, non-destructive anchor blocks:
```markdown
<!-- SEED_BRAIN_GH_START: collective-harmony -->
## 🌐 Collective System Harmony
- **Constitutional Base:** `factory_instructions` (Grade A Compliant)
- **Sensory Processing:** Monitored by `feed-brain-gh`
- **Motor Intelligence:** Injected via `seed-brain-gh`
- **Skill Fleet:** Harmonized with `central_skills`
<!-- SEED_BRAIN_GH_END: collective-harmony -->
```

---

## 3. The `factory.config.json` Manifest

Every repository stores its relative ecosystem topology under `planning/factory.config.json`:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "name": "target-repo-name",
  "version": "0.1.0",
  "system_harmony": {
    "factory_instructions": "../factory_instructions",
    "seed_brain": "../../meta/seed-brain-gh",
    "feed_brain": "../../meta/feed-brain-gh",
    "central_skills": "../central_skills"
  },
  "anchors": {
    "harmony_block_id": "collective-harmony"
  }
}
```
*Note: All paths in `factory.config.json` MUST be relative to preserve portability across machines and worktrees (Standard 20).*

---

## 4. Git Lifecycle Hooks

The bootstrapper automatically installs `.git/hooks/pre-commit` and `.git/hooks/pre-push`:
1. **`pre-commit`**: Runs `./scripts/hookback.sh --pre-commit` and `./scripts/verify_factory_compliance.sh .`. Blocks commits on any failure.
2. **`pre-push`**: Runs the functional test suite (`pytest` or equivalent). Blocks remote pushes on test failure to conserve CI minutes.

---

## 5. Verification Checklist

A repository bootstrap is certified as **Operational** when:
- [ ] `pytest` passes with zero failures on fresh checkout.
- [ ] `python3 -m <slug>.cli --help` prints usage with exit code 0.
- [ ] `./scripts/hookback.sh --check` confirms ecosystem connectivity.
- [ ] `./scripts/verify_factory_compliance.sh .` outputs `COMPLIANT (Grade A)`.
- [ ] `.git/hooks/pre-commit` is executable and passes.
