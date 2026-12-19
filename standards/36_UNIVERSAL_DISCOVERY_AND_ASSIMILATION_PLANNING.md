# Standard 36: Universal System Discovery, Inventory & Assimilation Planning 🧭📦

**Status:** MANDATORY  
**Tier:** Tier 0 (Constitutional Architecture) / Tier 10 (Foundational Infrastructure) / Tier 30 (Knowledge Graph Ingestion)  
**Applies to:** All Dark Software Factory environments, host workstations, remote nodes, and assimilation planning workflows.

---

## 1. Intent & Context

Before a Dark Software Factory or autonomous swarm can ingest, harmonize, or seed an existing software ecosystem, it must know what exists. Real-world operator workstations (such as developer laptops, macOS environments, and multi-disk Linux workstations) frequently contain dozens or hundreds of projects scattered across disparate directories (`~`, `~/Projects`, `~/src`, `~/Desktop`, `~/Downloads`), with varying degrees of version control, uncommitted work, and disk bloat (`node_modules`, `.venv`, `target/`).

Attempting blind, automated ingestion without a pre-flight discovery and cataloging phase leads to:
1. Inadvertently ingesting temporary or corrupt workspaces.
2. Overwriting or clobbering uncommitted, untracked human work.
3. Choking knowledge graph builders (`feed-brain-gh`) with bloated caches (`node_modules`, `.venv`).
4. Running invasive or lateral operations without human approval, violating Standard 29 (CRMA).

**Standard 34 establishes the universal discovery and pre-flight cataloging protocol for DarkOS.**

---

## 2. Foundational Tenet 27: System Inventory, Discovery & Pre-Ingestion Assimilation

> **Tenet 27:** The Dark Software Factory must provide zero-dependency, non-destructive discovery and cataloging tools capable of running across any host operating system (macOS, Linux, containers) to scan, map, and classify software entities before assimilation. Discovery operates strictly as a read-only sensory probe. Automated execution on external host filesystems occurs **exclusively at the explicit behest and authorization of the human operator**.

---

## 3. Mandatory Discovery Requirements

### 3.1 Zero-Dependency Portability
The discovery engine (`darkos discover` / `scripts/darkos_discover.py`) must rely exclusively on Python 3 standard library modules (`os`, `sys`, `pathlib`, `json`, `subprocess`, `socket`, `platform`, `re`, `argparse`). It must execute immediately on a default macOS installation (`/usr/bin/python3`) or minimal Linux container without requiring `pip install` or virtual environments.

### 3.2 Non-Destructive, Read-Only Invariant
The discovery scanner must NEVER modify, mutate, move, or delete any file or directory during scanning. It operates strictly as a read-only sensor.

### 3.3 Safe Traversal & System Root Filtering
To prevent scanning freezes, memory exhaustion, or scanning system caches, the scanner must enforce:
1. **Bounded Traversal Depth:** Configurable `--max-depth` (default: 5).
2. **System Root Exclusions:** Automatic exclusion of `/System`, `/Library`, `/Applications`, `/Volumes`, `/private`, `~/.Trash`, `~/Library/Caches`, `.npm`, `.cargo/registry`, `.cache`, and container mount volumes.
3. **Atomic Repository Boundary:** Once a `.git` directory is detected, the scanner treats the directory as an atomic project entity and does NOT recursively descend into its internal tree searching for sub-repositories (unless submodules are explicitly flagged).

### 3.4 Multi-Axis Entity Classification
Every discovered project must be classified across:
1. **Entity Type:** `git_repo`, `non_git_code`, `workspace`, or `doc_archive`.
2. **Health Status:** `clean`, `dirty` (uncommitted/untracked files), `detached_head`, or `no_remotes`.
3. **Technology Stack:** Primary programming language, secondary languages, and active frameworks (e.g. Tokio, FastAPI, React).
4. **Stratum Tier:** Mapping into the 7-tier bounded poset semi-lattice (L, ⊆) (Tier 10 Infrastructure $\to$ Tier 70 UI).
5. **Canonical Domain:** Mapping into the 9-domain DarkOS ecosystem taxonomy (`core`, `meta`, `grok`, `apps`, `tools`, `infra`, `ui`, `data`, `experiments`).
6. **Bloat Detection:** Detection and sizing of reclaimable directories (`node_modules`, `.venv`, `target/`, `Pods/`, `DerivedData/`).

### 3.5 Dual-Audience Output Delivery
Per Standard 27, the scanner must generate dual-audience outputs:
1. **Human-Readable Executive Markdown Report:** High-level summary metrics, capability breakdown, domain taxonomy table, immediate action items (dirty repos), and complete catalog.
2. **Machine-Readable JSON Catalog:** Canonical schema (`darkos://schemas/discovery-catalog-v1.json`) formatted for direct consumption by `feed-brain-gh` (sensory knowledge graph) and `seed-brain-gh` (motor synergy injection).

---

## 4. Execution Governance & Operator Behest Protocol

In strict compliance with Standard 28 (Variable-Gear Autonomy) and Standard 29 (CRMA):
- **No Unsolicited Workstation Scans:** Swarm agents are strictly prohibited from launching filesystem scans across external or host directories without an explicit command or go-ahead order from the operator.
- **Operator Invocation Options:**
  - Standalone script:
    ```bash
    python3 scripts/darkos_discover.py /path/to/scan --output catalog.json --report report.md
    ```
  - Unified DarkOS CLI:
    ```bash
    darkos discover /path/to/scan --max-depth 4 --report DISCOVERY_REPORT.md
    ```
  - Agent Delegation: The operator explicitly commands the agent: *"run discovery on ~/projects"*.

---

## 5. Verification & Compliance Gate

A repository or system conforms to Standard 34 if:
1. `darkos discover --help` and `scripts/darkos_discover.py --help` are present and executable.
2. `pytest test/test_discover.py` passes 100% of unit and integration tests.
3. Discovery outputs conform strictly to the `darkos://schemas/discovery-catalog-v1.json` schema.
