# Standard 11: Multi-Repository Ecosystem Ingestion & Knowledge Graph Brain

## 🏛️ Overview
The **Multi-Repository Knowledge Graph Brain** (`feed-brain-gh`) is the sensory ingestion and cross-repo architectural knowledge layer for the Dark Software Factory. It autonomously discovers, indexes, and synthesizes all GitHub repositories across an owner or organization into queryable OpenCypher graphs, Python NetworkX topology databases, and SQLite full-text search indexes.

---

## 1. Architectural Architecture & Data Contract

```mermaid
flowchart LR
    GH[GitHub Account: bsommers] -->|feed-brain-gh scan / clone| INGEST[Ingestion Engine]
    INGEST --> WORKER[Context-Isolated Extractor]
    WORKER -->|Flush Memory / Context| DOSSIER[Agent Dossiers: docs/repos/*.md]
    DOSSIER --> SYNTH[Cross-Repo Synthesizer]
    SYNTH --> CYPHER[OpenCypher: graphs/ecosystem.cql]
    SYNTH --> NETWORKX[NetworkX & Python DB: graphs/build_network_graph.py]
    SYNTH --> SQLITE[SQLite FTS5: graphs/ecosystem_graph.db]
    CYPHER & NETWORKX & SQLITE --> SWARM[Dark Factory Autonomous Swarm]
```

---

## 2. Core Invariants for Factory Ingestion

1. **Context-Isolated Indexing:** Every repository indexing session runs in an isolated execution boundary with immediate memory cleanup (`gc.collect()`) to prevent context window pollution and memory leakage.
2. **Sub-30-Second Assimilation:** Markdown dossiers emitted to `docs/repos/<repo>.md` contain complete AST symbol tables, build commands, entry points, and domain models, enabling new AI agent instances to reason and plan immediately.
3. **Lattice-Based Loop Prevention & Stratification:** Repositories and capabilities are mapped onto a bounded partially ordered set (poset) with stratified tiers (Infrastructure $\to$ Logic $\to$ Data $\to$ Governance $\to$ Swarm $\to$ UI). Back-edges and self-loops are automatically eliminated, guaranteeing that all emitted synergy graphs form a strictly acyclic DAG with zero infinite recursion loops.
4. **Cross-Repo Synergy Discovery:** The synthesizer maps pairwise integration vectors (e.g., First-Order Logic compilation in `OntoLogic` $\leftrightarrow$ Cypher querying in `graphctl`/`n4jcli` $\leftrightarrow$ UI visualization in `uitoolbox` $\leftrightarrow$ token FinOps guardrails in `token-finops`).
5. **Multi-Target Graph Persistence:** Emits property graphs in OpenCypher (`.cql`), GraphML (`.graphml`), Cytoscape JSON, Python NetworkX script, and SQLite (`.db` with FTS5).

---

## 3. Dark Factory Ingestion Playbook

```bash
# Ingest all repositories and build complete knowledge graph
feed-brain-gh run-all --owner bsommers

# Query cross-repo connections and capabilities
feed-brain-gh query "knowledge graph"
```
