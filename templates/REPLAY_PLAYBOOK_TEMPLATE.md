# [Project Name]: Autonomous Replay Playbook & Architectural Learnings

This document is the **central master reference** for [Project Name]. It consolidates all implementation plans, architectural decisions, discovered bugs, edge cases, and step-by-step execution procedures so that the entire modern pipeline and test suite can be replayed, validated, and extended autonomously in a clean session.

---

## 📑 Central Plans Index

All formal implementation plans are preserved under `docs/plans/`:

1. **`Milestone 1: Name`** — *Scope description and PR link.*
2. **`Milestone 2: Name`** — *Scope description and PR link.*

---

## 🧠 Key Learnings & Architectural Gotchas

### 1. [Category / Subsystem Name]
- **Gotcha:** *Specific description of the bug, edge case, or subtle language behavior discovered.*
- **Solution:** *Deterministic architecture pattern or code fix applied to permanently resolve it.*

---

## 🛠️ Step-by-Step Replay Runbook

### Step 0: Prerequisites & Worktree Setup
```bash
git clone <repo-url>
cd <repo-name>
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"
```

### Step 1: Baseline Verification
```bash
uv run pytest test/ -v
./scripts/verify_factory_compliance.sh .
```

### Step 2: Build & Lint Validation
```bash
uv run ruff check .
uv run mypy src/
```

---

## 📂 Architecture Map

```
<repo-root>/
├── src/
│   └── <package>/
├── test/
├── planning/               # Autonomous context, intent, and roadmap
├── artifacts/incidental/   # Preserved ad-hoc diagnostic and process tooling
├── docs/                   # Living documentation, plans, and architecture
├── scripts/                # Operational and compliance scripts
└── pyproject.toml
```

---

## 🛠️ Incidental Tooling & Process Archaeology Catalog

The following ad-hoc tooling and simulation harnesses were built in-step with engineering plans and are preserved for retrospection (Standard 12):

| Tool Path | Synthesized Date | Triggering Plan / Context | Purpose & Archaeology Insights |
| :--- | :--- | :--- | :--- |
| `artifacts/incidental/<tool>.py` | YYYY-MM-DD | Milestone X | Diagnostic simulator and verification probe |


