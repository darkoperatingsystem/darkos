# Standard 03: Development Hygiene, Git Workflow & CI Conservation

## Overview
This standard defines the rules for branching, atomic commits, PR creation, merge procedures, and CI quota conservation.

---

## 1. Zero Waste, Pre-Commit Verification & CI Conservation
- **Mandatory Pre-Commit Gate:** Never run `git commit` without running and passing 100% of all local tests:
  - **Unit Tests:** AST, grammar, parser combinators, helper logic.
  - **Integration Tests:** Pipelines, ModelIR, property fuzzing (QuickCheck), downstream compiler smoke tests.
  - **Functional Tests:** Subprocess CLI drivers, REPL simulations, end-to-end workflows.
  - **Security Tests:** Static security scans, zero command injection, Grade A posture.
- **Mandatory Pre-Phase / Milestone Gate:** Before commencing or concluding any major roadmap phase or architectural endeavor, re-verify the full test and security suite.
- **Run the full test suite locally:**
  - Haskell: `stack test --ghc-options="-Wall -Werror"`
  - Java/JVM: `./gradlew test`
  - Python: `pytest --strict-markers`
  - Rust: `cargo test --all-targets`
  - Go: `go test -v ./...`
- **Avoid intermediate WIP pushes & Conserve CI Quota:**
  - **Free Tier Quota Strict Preservation:** The ecosystem operates under finite GitHub Actions monthly runner minutes. Redundant or speculative remote CI runs consume critical pipeline quota.
  - **Local-First Execution Invariant:** Always execute tests, linters, and type checkers locally first (`pytest`, `cargo test`, `./scripts/verify_factory_compliance.sh .`). Never use remote GitHub Actions runners as an exploratory debug harness.
  - **Batching Commits Locally:** Batch intermediate iterations into clean, atomic commits locally. Never push intermediate "WIP" or broken commits that trigger redundant remote CI builds.
  - **PR Creation Only on Green:** Create pull requests only after local verification confirms a 100% green bar.

---

## 2. Git Branching & Commit Conventions

### Branch Strategy
- Main branch: `main` (always green, production-ready).
- Feature branches: `feature/<short-descriptive-name>` (e.g. `feature/web-smt-emitters-and-repl`).
- Bugfix branches: `fix/<issue-name>` (e.g. `fix/cypher-path-merge-duplication`).
- Refactoring branches: `refactor/<subsystem>` (e.g. `refactor/model-ir-compilation`).

### Commit Formatting (Conventional Commits)
Format: `<type>(<scope>): <concise subject>`

Types:
- `feat`: New feature or emitter capability
- `fix`: Bug fix or security remediation
- `test`: Test suite expansion or property fuzz tests
- `refactor`: Code restructuring with zero behavior change
- `docs`: Documentation updates, playbooks, or manuals
- `ci`: CI pipeline and packaging automation

Examples:
```bash
feat(emitters): add TypeScript/Zod and OpenAPI 3.1 emitters
fix(security): sanitize shell process calls and cypher string literals
test(repl): add interactive command evaluation and load tests
docs(playbook): add Milestone 12 and update architecture map
```

---

## 3. Pull Request & Merge Workflow (GitHub CLI)

```mermaid
flowchart LR
    A["1. Local Verification (Green)"] --> B["2. git checkout -b feature/<name>"]
    B --> C["3. git add & git commit"]
    C --> D["4. git push -u origin feature/<name>"]
    D --> E["5. gh pr create --title ... --body ..."]
    E --> F["6. Merge per authority (human approve, or policy merge in promoted domains)"]
    F --> G["7. git checkout main & git pull"]
```

### Execution Commands:
```bash
# 1. Create feature branch & commit
git checkout -b feature/my-feature
git add -A
git commit -m "feat: implement my-feature"

# 2. Push to remote
git push -u origin feature/my-feature

# 3. Create PR via GitHub CLI
gh pr create --title "feat: implement my-feature" --body "### Summary of Changes..."

# 4. Merge per authority (FACTORY_INSTRUCTIONS §6.2, Tenet 50):
#    Level 3 (default): a human merges (`darkos approve` or a human-merged PR).
#    Level 4 (promoted domains only): `darkos merge --policy`.
#    An agent never runs `gh pr merge` directly.

# 5. Switch back to main and synchronize
git checkout main
git pull origin main
git status
```
