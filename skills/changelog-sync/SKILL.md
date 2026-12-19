---
name: changelog-sync
description: Inspects workspace changes, synchronizes living documentation across the repository, and updates docs/CHANGELOG.md before git commits.
author: Dark Software Factory Swarm
version: 1.0.0
category: Documentation & Quality Gates
tier: Tier 50 (Autonomous Swarms & Skills)
---

# 📝 Continuous Changelog & Documentation Sync Skill (`changelog-sync`)

The `changelog-sync` skill enforces Tenet 44 and Standard 44 across Dark Software Factory repositories, ensuring that no code mutation or architectural addition is committed without actively updating `docs/CHANGELOG.md` and synchronizing impacted living documentation.

---

## 🎯 Purpose & Scope

This skill is invoked before committing code changes or completing milestones to:
1. **Inspect Workspace Diffs:** Detect staged and unstaged code changes across `src/`, `standards/`, `templates/`, `scripts/`, and `FACTORY_INSTRUCTIONS.md`.
2. **Audit Documentation Drift:** Verify that `README.md`, `docs/HOW_TO_USE.md`, `docs/ARCHITECTURE.md`, `docs/PRODUCT_BROCHURE.md`, and other user-facing documents reflect all new CLI commands, APIs, options, and tenets.
3. **Generate & Append Changelog Entries:** Maintain `docs/CHANGELOG.md` in Keep a Changelog (SemVer) format with `Added`, `Changed`, `Security`, `Fixed`, and `Verification Evidence` sections.
4. **Enforce Pre-Commit Verification:** Run `darkos changelog verify` and `scripts/hookback.sh --pre-commit` to prevent documentation drift.

---

## 🛠️ Step-by-Step Workflow

### Step 1: Check Changelog & Documentation Status
Run the DarkOS changelog inspection command:
```bash
# Check if staged or unstaged code mutations have accompanying doc updates
darkos changelog status
```

### Step 2: Synchronize Impacted Living Documentation
Review the modified subsystems and update all corresponding documentation files:
- **Architecture & Design:** `docs/ARCHITECTURE.md`, `docs/COGNITIVE_ARCHITECTURE.md`
- **CLI Commands & User Guides:** `docs/HOW_TO_USE.md`, `README.md`
- **Product Overview & Features:** `docs/PRODUCT_BROCHURE.md`
- **Standards & Tenets:** `standards/README.md`, `docs/TENETS.md`, `FACTORY_INSTRUCTIONS.md`

### Step 3: Generate and Append Changelog Entry
Draft the release entry for `docs/CHANGELOG.md`:
```bash
# Preview auto-generated entry from git changes
darkos changelog generate --version vX.Y.Z

# Or append directly with custom summary
darkos changelog append --version vX.Y.Z --type added --entry "Feature description"
```

Manual format template:
```markdown
## [vX.Y.Z] - YYYY-MM-DD

### Added
- **Subsystem/Module:** Detailed description of newly added capabilities.

### Changed
- **Subsystem/Module:** Behavioral refactoring or architectural enhancement.

### Security
- **Hardening:** STRIDE mitigation or boundary enforcement.

### Fixed
- **Bug/Issue:** Root cause fix and test coverage.

### Verification Evidence
- `pytest test/ -v` -> 100% passing.
- `./scripts/verify_factory_compliance.sh .` -> Grade A COMPLIANT.
```

### Step 4: Verify Pre-Commit Freshness
Execute pre-commit verification before creating git commits:
```bash
# Verify changelog freshness against git index
darkos changelog verify

# Run hookback pre-commit suite
./scripts/hookback.sh --pre-commit
```

---

## 🔒 Foundational Invariants

- **Inv-DOCS-01 (Canonical Changelog Location):** Master changelog resides at `docs/CHANGELOG.md` with a root symlink `CHANGELOG.md -> docs/CHANGELOG.md`.
- **Inv-DOCS-02 (Zero-Drift Commits):** Every commit with substantive source code modifications must touch `docs/CHANGELOG.md` or living documentation.
- **Inv-DOCS-03 (Synchronous Verification Evidence):** All changelog release entries must include concrete verification logs and compliance grades.
- **Inv-DOCS-04 (Global Skill Availability):** This skill is maintained at `skills/changelog-sync/SKILL.md` and installed globally at `~/.gemini/config/skills/changelog-sync/SKILL.md`.
