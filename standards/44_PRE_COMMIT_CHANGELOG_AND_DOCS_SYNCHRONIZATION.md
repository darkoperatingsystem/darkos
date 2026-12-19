# Standard 44: Continuous Pre-Commit Consolidated Changelog & Synchronous Documentation Maintenance

## 1. Context & Motivation
In fast-moving autonomous AI swarm operations, code mutations and architectural additions often outpace project documentation and release records. When release logs, user manuals, and technical changelogs are deferred to post-facto cleanups, software repositories suffer from documentation drift, stale guides, and historical amnesia.

Standard 42 mandates **Continuous Pre-Commit Consolidated Changelog & Synchronous Documentation Maintenance**:
1. Every software repository must maintain a canonical, reverse-chronological consolidated changelog at `docs/CHANGELOG.md`.
2. No code mutation or architectural delta may be committed (`git commit`) without actively inspecting and updating all impacted living documentation (`README.md`, `docs/HOW_TO_USE.md`, `docs/ARCHITECTURE.md`, `docs/PRODUCT_BROCHURE.md`).
3. Pre-commit hooks (`.git/hooks/pre-commit`), hookback verification (`scripts/hookback.sh`), and compliance linters (`scripts/verify_factory_compliance.sh`) must actively enforce changelog freshness and reject commits where code changes occur without accompanying documentation and changelog updates.

---

## 2. Foundational Invariants

### Inv-DOCS-01: Consolidated Master Changelog (`docs/CHANGELOG.md`)
Every factory repository must maintain `docs/CHANGELOG.md` formatted in standard Keep a Changelog (SemVer) format. Each entry must clearly delineate:
- Semantic release version and UTC timestamp.
- **Added:** New features, commands, modules, standards, or templates.
- **Changed:** Behavioral modifications, architectural refactorings, or performance enhancements.
- **Security:** Vulnerability mitigations, boundary hardening, or permission restrictions.
- **Fixed:** Bug resolutions, test corrections, and errata.
- **Verification Evidence:** Terminal execution test logs and compliance grades.

### Inv-DOCS-02: Pre-Commit Hook Enforcement & Active Linter Verification
Git hooks (`.git/hooks/pre-commit`) and hookback synchronizers (`scripts/hookback.sh`) must verify that:
1. `docs/CHANGELOG.md` exists and is non-empty.
2. If staged modifications contain substantive source code (`src/`), control modules, standards (`standards/`), or directives (`FACTORY_INSTRUCTIONS.md`), `docs/CHANGELOG.md` or living documentation in `docs/` must also be modified in the staged commit.
3. If unrecorded changes are detected, the pre-commit gate aborts execution with an actionable warning.

### Inv-DOCS-03: Multi-Audience Documentation Drift Audit
Before completing any milestone, phase, or major feature:
- Agents must cross-examine all living documentation (`README.md`, `docs/HOW_TO_USE.md`, `docs/ARCHITECTURE.md`, `docs/PRODUCT_BROCHURE.md`).
- Any newly added CLI flags, API endpoints, configuration schemas, or constitutional tenets must be reflected across all documentation assets synchronously within the same commit.

### Inv-DOCS-04: Automated Changelog Generation & Sync CLI Tooling (`darkos changelog`)
DarkOS must provide automated tooling to assist agents and engineers in formatting, appending, and validating changelog entries:
- `darkos changelog status`: Inspects git staged delta against documentation assets.
- `darkos changelog generate`: Formulates candidate Markdown changelog entries from git log, AST diffs, and test outputs.
- `darkos changelog verify`: Validates changelog freshness and formatting before commit.

---

## 3. Standard Pre-Commit Verification Workflow

```mermaid
flowchart TD
    Edit["Code / Standards Modified in Workspace"] --> PreCommit["Pre-Commit Hook Triggered (git commit)"]
    PreCommit --> Audit["darkos changelog verify / scripts/hookback.sh"]
    
    Audit --> CheckDoc{"docs/CHANGELOG.md & Docs Updated?"}
    CheckDoc -->|No| Reject["❌ Abort Commit: Documentation Drift Detected"]
    Reject --> Prompt["Agent inspects changes, updates docs & changelog"]
    Prompt --> PreCommit
    
    CheckDoc -->|Yes| Tests["Run Multi-Tier Tests (pytest test/ -v)"]
    Tests --> Compliance["scripts/verify_factory_compliance.sh"]
    Compliance --> Allow["✅ Commit Allowed (Git Atomic Staging)"]
```

---

## 4. Changelog Schema & Formatting Template

```markdown
## [vX.Y.Z] - YYYY-MM-DD

### Added
- **Feature Name:** Description of capability and module path.

### Changed
- **Component:** Description of architectural or behavioral modification.

### Security
- **Hardening:** Description of STRIDE mitigation and CVSS score.

### Fixed
- **Bug Title:** Description of root cause and resolution.

### Verification Evidence
- `pytest test/` -> 100% passing (N/N tests).
- `./scripts/verify_factory_compliance.sh .` -> Grade A COMPLIANT.
```
