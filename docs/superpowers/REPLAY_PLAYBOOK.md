# Factory Instructions: Autonomous Replay Playbook & Architectural Learnings 🔄📖

This document is the **central master replay reference** for the Factory Instructions repository (`darkos`). It consolidates all architectural decisions, discovered patterns, and step-by-step execution procedures so that the entire factory operating system can be replayed, validated, and extended autonomously.

---

## 📑 Central Standards & Governance Index

1. **[`FACTORY_INSTRUCTIONS.md`](../../FACTORY_INSTRUCTIONS.md)** — Consolidated master manual and 48 foundational tenets.
2. **[`standards/README.md`](../../standards/README.md)** — Monotonic catalog of all 49 operational standards (Standards 01 to 49).
3. **[`docs/HOW_TO_USE.md`](../HOW_TO_USE.md)** — Comprehensive operator manual and DarkOS CLI reference.
4. **[`docs/ARCHITECTURE.md`](../ARCHITECTURE.md)** — Technical architecture blueprint and runtime models.
5. **[`docs/CAPABILITIES.md`](../CAPABILITIES.md)** — Verified functional capability catalog (Standard 45).
6. **[`docs/ONTOLOGY.md`](../ONTOLOGY.md)** — 4-tier BFO 2020 / CCO realist ontologies and SMT satisfiability engine.
7. **[`docs/CHANGELOG.md`](../CHANGELOG.md)** — Consolidated reverse-chronological release log (Standard 44).

---

## 🧠 Key Learnings & Architectural Gotchas

### 1. Zero-Context Agent Drift & Rapid Assimilation
- **Gotcha:** Multi-agent swarms or new agent sessions suffer amnesia when state is kept in transient chat history or unstructured notes.
- **Solution:** Enforce persistent `.planning/` directory (`INTENT.md`, `PROJECT.md`, `ROADMAP.md`, `STATE.md`, `codebase/`) for deterministic $< 30$s context assimilation.

### 2. Incidental Tooling Preservation (Standard 12)
- **Gotcha:** Discarding ad-hoc scripts or simulation fixtures after a milestone forces future swarms to re-invent diagnostic tools from scratch.
- **Solution:** Enforce Standard 12 zero-deletion invariant; preserve all incidental harnesses with provenance metadata in `artifacts/incidental/` or `tools/`.

### 3. Poset Semi-Lattice & Deadlock Prevention (Standard 10 & 11)
- **Gotcha:** Circular cross-repository dependencies trigger execution deadlocks during automated fleet operations.
- **Solution:** Enforce monotonic DAG dependency order along the 7-stratum Poset semi-lattice $(L, \subseteq)$ and wave decomposition (`PosetWaveScheduler`).

### 4. Boundary Isolation & Non-Destructive Mutations (Standard 31)
- **Gotcha:** Uncontrolled lateral writes across repositories cause merge thrashing and regression cascades.
- **Solution:** Sovereign repository boundaries; lateral modifications are strictly restricted to authorized coordination components (`feed-brain-gh`, `seed-brain-gh`, `darkos`).

### 5. Universal Astral 'uv' Primacy (Standard 49 / Tenet 48)
- **Gotcha:** Python package resolution and virtual environment creation using legacy pip/venv introduces compounding latency in continuous swarms.
- **Solution:** Mandate Astral `uv` (`uv venv`, `uv pip`, `uv run`) with transparent fallback to system python.

---

## 🛠️ Step-by-Step Autonomous Replay Runbook

### Step 1: Clone & Worktree Inspection
```bash
git clone <repo-url>
cd factory_instructions
```

### Step 2: Hermetic Environment Provisioning (Standard 49)
```bash
uv venv .venv
source .venv/bin/activate
uv pip install -e .
```

### Step 3: Fast Shell & Python Syntax Preflight
```bash
bash -n scripts/*.sh
uv run python3 -m py_compile src/darkos/**/*.py
```

### Step 4: Factory Compliance Audit (11-Dimension Gate)
```bash
./scripts/verify_factory_compliance.sh .
```

### Step 5: Multi-Tier Test Suite Execution
```bash
# Execute unit, integration, and security verification tests
uv run pytest test/ -v

# Run quiet full regression suite (all 348+ tests)
uv run pytest test/ -q
```

### Step 6: Multi-Plane Ecosystem Inspection
```bash
# Check-only 5-plane inspection (Zero writes)
darkos scan --plane all
```

---

## 🛠️ Incidental Tooling & Process Archaeology Catalog

Per [Standard 12](../../standards/12_INCIDENTAL_TOOLING_AND_PROCESS_ARCHAEOLOGY.md), the following ad-hoc tooling and simulation harnesses are preserved for retrospection:

| Tool Path | Synthesized Date | Triggering Plan / Context | Purpose & Archaeology Insights |
| :--- | :--- | :--- | :--- |
| [`scripts/generate_dos_logo.py`](../../scripts/generate_dos_logo.py) | 2026-09-14 | Asset Generation | Generates 16-color DOS ANSI.SYS graphics, plain text, and launcher. |
| [`scripts/show_dos_logo.sh`](../../scripts/show_dos_logo.sh) | 2026-09-14 | Terminal Display | Renders the 1990s DOS splash screen in any terminal. |
| `graphs/build_network_graph.py` | 2026-09-14 | Graph Synthesis | Builds NetworkX graph topology and topological sort validation. |
| `artifacts/incidental/check_links.py` | 2026-09-14 | Link Diagnostics | Audits markdown relative links across the repository. |
| `artifacts/incidental/fix_all_links.py` | 2026-09-14 | Link Normalization | Batch-rewrites broken intra-repository relative links. |
| `artifacts/incidental/refactor_readme.py` | 2026-09-15 | Layout Refactor | Automated section reorganizer for root README.md. |

---

## 📂 Ecosystem Architecture Map

```
~/ecosystem/ (9 Canonical Semantic Domains per Standard 19)
├── autonomous-ai/
│   ├── factory_instructions/   # Constitutional Kernel & DarkOS Engine
│   ├── central_skills/         # Tier 10 Curated Skill Vault
│   ├── seed-brain-gh/          # Non-Destructive Motor Anchor Injector
│   └── climah/                 # Command & Control Interface
├── software-engineering/
│   ├── feed-brain-gh/          # Sensory Cortex & Multi-Repo Graph Brain
│   ├── diagrams-as-code/       # Visual Architecture Compilers
│   └── pydiff/                 # AST Code Mutation Engine
├── ontologies-semantics/
│   ├── OntoLogic/              # BFO 2020 / CCO Formal Reasoning Engine
│   └── OntoSemKG/              # Semantic Knowledge Graph
├── systems-programming/        # Low-Level Sandboxes & DSL Compilers
├── cybersecurity/              # Risk & Vulnerability Hardening
├── data-science/               # Mathematical & Statistical Modeling
├── infrastructure-devops/      # K8s, Cloud & Virtualization Appliances
├── hardware-iot/               # Edge Brokers & Microcontrollers
└── media-rendering/            # Shaders, 3D & Visualizers
```
