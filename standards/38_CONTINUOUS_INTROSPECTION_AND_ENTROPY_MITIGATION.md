# Standard 38: Continuous Self-Introspection, Complexity Forecasting & Autonomous Entropy Mitigation 🧠📉

**Status:** MANDATORY  
**Tier:** Tier 0 (Constitutional Architecture) / Tier 10 (Governance & Health) / Tier 50 (Autonomous Swarms)  
**Applies to:** All Dark Software Factory repositories, codebases, compilers, and autonomous coding agents.

---

## 1. Intent & Context

Left unchecked, autonomous coding swarms and human contributors inevitably suffer from **complexity creep**:
1. Files expand into monolithic behemoths ($>300$ LOC, dozens of responsibilities).
2. Functions accumulate deeply nested conditional branches (indentation depth $>4$).
3. Coupling and fan-in explode as central files import dozens of internal and external modules.
4. Systems develop high cognitive debt, slowing agent execution and increasing regression probability.

Standard 38 establishes a mandatory, closed-loop **self-introspection and cybernetic self-improvement architecture**. The factory must monitor its own structural metrics, forecast complexity creep *before* files become unmaintainable behemoths, and automatically trigger refactoring recommendations and draft ADRs.

---

## 2. Foundational Tenets

### Tenet 31: Continuous Self-Introspection & Complexity Forecasting
> Systems must continuously measure and inspect their own internal architectural metrics—including logical lines of code (SLOC, excluding comments and blank lines), AST branching depth, function fan-in/fan-out, and module coupling. Complexity creep must be forecasted proactively before source files cross into monolithic behemoth territory ($\ge 250$ SLOC for domain logic, $\ge 350$ SLOC for CLI/models, $\ge 400$ SLOC for test suites, or $>5$ disparate responsibilities).

### Tenet 32: Cybernetic Self-Improvement & Entropy Self-Correction
> The Dark Software Factory operates as a closed-loop automated feedback system. When self-introspection telemetry detects architectural entropy, complexity budget violations, or structural bloat, the system must self-correct by generating autonomous refactoring plans, drafting Architecture Decision Records (ADRs in `docs/adr/`), and executing orthogonal decompositions per Standard 38 and Standard 33.

---

## 3. Mandatory Stratified Complexity Budgets

Every Dark Factory repository must adhere to the stratified `ComplexityBudget`. 

### 3.1 Logical SLOC Measurement Substrate
Complexity budgets are measured strictly in **Logical Source Lines of Code (SLOC)**:
- **Exemptions:** Comments, docstrings, type annotations, and blank lines are explicitly excluded from the SLOC metric. Comprehensive docstrings, architectural rationale, and strict typing contracts must never be penalized or sacrificed to satisfy line count limits.
- **Physical Ceiling:** While logical SLOC is the enforcement substrate, physical file size should not exceed $1.5\times$ the logical budget under normal circumstances.

### 3.2 Stratified Complexity Tiers

| Code Category | File Archetype / Patterns | Max Logical SLOC | Warning Level | Max Functions | Max Indent Depth |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Core Domain Logic & State Machines** | `src/**/engine.py`, `src/**/planner.py`, `src/**/admitter.py` | `250 SLOC` | `> 200 SLOC` | `15` | `4 levels` |
| **CLI Commands & Subparsers** | `src/**/commands/*.py`, `src/**/cli/*.py`, `cli.py` | `350 SLOC` | `> 300 SLOC` | `15` | `4 levels` |
| **Data Models, Schemas & Enums** | `src/**/models.py`, `src/**/schemas/*.py`, `types.py` | `350 SLOC` | `> 300 SLOC` | `15` | `4 levels` |
| **Test Suites & Verification Fixtures** | `test/test_*.py`, `test/**/fixtures.py` | `400 SLOC` | `> 350 SLOC` | `25` | `4 levels` |

### 3.3 Universal Non-LOC Invariants
Across all file archetypes, the following structural limits remain mandatory:
- **Max Indentation Nesting Depth:** $\le 4$ levels (flatten nested branches via early returns and guard clauses).
- **Max Module Coupling (Fan-In Imports):** $\le 20$ imports (decouple via dependency injection, interfaces, or facades).
- **Max Classes per File:** $\le 5$ classes (split domain models into cohesive schema packages).
- **Composite Complexity Score:** $\le 50.0$ (immediate refactoring review when $> 35.0$).

---

## 4. Entropy Risk Levels & Autonomous Response

1. **LOW (Entropy Score $< 30.0$):**
   - Clean, modular codebase; zero budget violations.
   - Autonomous execution proceeds unhindered.
2. **MODERATE (Entropy Score $30.0\text{--}50.0$):**
   - Minor complexity accumulation or deep nesting.
   - Warning logged in `.planning/STATE.md`.
3. **HIGH (Entropy Score $50.0\text{--}75.0$ or 2+ budget violations):**
   - Approaching behemoth status.
   - Introspection engine generates automated refactoring advisory.
4. **CRITICAL (Entropy Score $> 75.0$ or SLOC $> \text{Budget} + 100$):**
   - **BEHEMOTH DETECTED.**
   - Introspection engine automatically synthesizes a draft Architecture Decision Record (`docs/adr/ADR-DRAFT-...`) proposing concrete decomposition (Command Registry, Strategy, Facade).
   - Flagged as a priority refactoring milestone in `planning/ROADMAP.md`.

---

## 5. Introspection CLI & Automation Protocol

### 5.1 On-Demand Introspection
```bash
# Run self-introspection across codebase
darkos introspect

# Inspect specific subsystem with JSON output
darkos introspect src/darkos --json

# Generate draft ADR for highest-risk behemoth
darkos introspect src/darkos --draft-adr docs/adr/draft-refactor.md
```

### 5.2 Pre-Commit & Pre-Phase Introspection Gate
Before concluding any major development phase, agents must execute `darkos introspect`. Any file reaching `CRITICAL` risk must be refactored or documented with an approved ADR before phase completion.

---

## 6. Verification Gate

A repository conforms to Standard 38 if:
1. `darkos introspect --help` is present and functional.
2. `pytest test/test_introspect.py` passes 100%.
3. Automated draft ADR generation conforms strictly to `templates/ADR_TEMPLATE.md`.
