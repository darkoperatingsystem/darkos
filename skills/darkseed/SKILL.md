---
name: darkseed
description: Discovers, queries, and seeds collective ecosystem intelligence into repositories. Bridges local dark factory operations with the multi-repo knowledge graph (feed-brain-gh) and non-destructive injection engine (seed-brain-gh) for omnidirectional knowledge convergence.
---

# DarkSeed: Collective Ecosystem Intelligence & Seeding Protocol

## Overview
`/darkseed` is the **omnidirectional intelligence meta-skill** for Dark Software Factories. It empowers autonomous agents and humans to:
1. **Seek:** Query the collective knowledge graph across all repositories in the organization (`feed-brain-gh`) to discover existing types, compilers, graph queries, and lessons.
2. **Seed:** Non-destructively inject ecosystem synergy blocks, passive agent directives, and living indexes into the local repository using `seed-brain-gh`.
3. **Journal:** Record session discoveries, architecture insights, and creative ideas into `.planning/journal/` for ingestion back into the collective brain.

---

## 🧭 The DarkSeed Workflow

```mermaid
flowchart LR
    AGENT["Dark Factory Agent"] -->|1. /darkseed query| FB["feed-brain-gh (Knowledge Graph)"]
    FB -->|2. Return ASTs, Dossiers & Synergies| AGENT
    AGENT -->|3. seed-brain-gh inject| REPO["Local Repository (.planning/ & docs/)"]
    REPO -->|4. Journal Discoveries| JOURNAL[".planning/journal/"]
    JOURNAL -->|5. Harvest Back to Collective| FB
```

---

## 🛠️ Step-by-Step Execution Protocol

### Step 1: Query the Collective Brain (`feed-brain-gh`)
Before writing code or duplicating abstractions, search the ecosystem:
```bash
# Query cross-repository capabilities and types
feed-brain-gh query "<keyword or domain concept>"

# Search indexed SQLite full-text dossiers
sqlite3 /path/to/feed-brain-gh/graphs/ecosystem_graph.db "SELECT repo_name, capability_types, summary FROM repos WHERE summary MATCH '<query>';"
```

### Step 2: Inject Collective Context Non-Destructively (`seed-brain-gh`)
Inject passive instructions, upstream/downstream synergy anchors, and living indexes:
```bash
# Non-destructively inject ecosystem metadata into local repo
seed-brain-gh inject . --collective-path /path/to/feed-brain-gh

# Inject living ecosystem index
seed-brain-gh seed-indexes .
```

### Step 3: Journal Findings & Ideas (Standard 13)
Record session findings into a new journal entry:
```bash
# Create journal entry
mkdir -p .planning/journal
cat << 'EOF' > .planning/journal/$(date +%Y-%m-%d)-darkseed-session.md
# Engineering Journal: DarkSeed Session

**Date:** $(date -u +"%Y-%m-%d %H:%M:%S UTC")
**Agent:** DarkSeed Intelligence Swarm

## 1. 🎯 Intent & Motivation Log
...

## 2. ⚡ Execution Delta & Changelog
...

## 3. 🔍 Discovery & Forensics Log
...

## 4. 💡 Creative Thoughts & Speculative Ideas
...
EOF
```

### Step 4: Verify Compliance & Monotonicity
1. Verify block marker integrity: `seed-brain-gh verify .`
2. Verify factory compliance: `./scripts/verify_factory_compliance.sh .`
3. Confirm that dependencies adhere to the 7-Stratum Bounded Poset Lattice (u ⊆ v).
