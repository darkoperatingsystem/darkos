# Standard 31: Cross-Repository Boundary Isolation & Tiered Mutation Authority (CRMA) 🛡️🌐

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 10 (Governance & Security) / Tier 50 (Autonomous Swarms)  
**Applicability:** All Swarm Agents, Cross-Repo Orchestrators, Injection Engines, and Application Repositories  
**Related Standards:** [Standard 10 (Central Skills)](./10_CENTRAL_SKILLS_AND_UTILITY_LAYER.md), [Standard 11 (Ecosystem Ingestion)](./11_ECOSYSTEM_KNOWLEDGE_GRAPH_AND_GH_INGESTION.md), [Standard 14 (Collective Seeding)](./14_COLLECTIVE_INTELLIGENCE_SEEDING_AND_INJECTION.md), [Standard 19 (Triadic Ecosystem Symbiosis)](./20_TRIADIC_ECOSYSTEM_SYMBIOSIS.md), [Standard 22 (Collaborative Swarms)](./24_COLLABORATIVE_SWARMS_AND_HIERARCHICAL_ARBITRATION.md), [Standard 26 (Sovereign Node Independence)](./28_SOVEREIGN_NODE_INDEPENDENCE_AND_AMBIENT_DARKOS_AWARENESS.md), [Standard 27 (Human Primacy)](./29_HUMAN_PRIMACY_AND_DUAL_AUDIENCE_ARTIFACTS.md), [Standard 38 (Continuous Introspection & Stratified Budgets)](./38_CONTINUOUS_INTROSPECTION_AND_ENTROPY_MITIGATION.md)

---

## 🏛️ Foundational Axiom
> **"In general, we try not to make changes in other repositories without VERY careful consideration and human approval. However, due to the nature of the autonomy, we depend on a certain layer of components possessing this capability."**

Uncontrolled cross-repository writes create catastrophic blast radiuses: silent cascading breakages, merge collisions across concurrent development streams, broken CI pipelines, and loss of human auditability. Consequently, **sovereignty and repository boundary isolation are the default law**.

Simultaneously, autonomous fleet coherence cannot exist if every repository is an isolated island. The Dark Software Factory resolves this tension through **Tiered Cross-Repository Mutation Authority (CRMA)**.

---

## 1. The Sovereign Boundary Invariant

By default, an autonomous coding agent executing within Repository $A$ is **strictly forbidden** from writing, modifying, deleting, or creating files within Repository $B$.

```mermaid
flowchart TD
    subgraph S1 ["Standard Application Repositories (Tiers 20-70)"]
        A1["Repo A (e.g., flowscope)"]
        A2["Repo B (e.g., oscal-xdr)"]
        A1 -.->|"❌ BLOCKED (Lateral Mutation Prohibited)"| A2
    end

    subgraph S2 ["Triadic Ecosystem Coordination Layer (Tiers 0-10)"]
        O1["factory_instructions / darkos (Orchestration)"]
        S_INJ["seed-brain-gh (Motor Injection)"]
        C_SKILL["central_skills (Skill Vault)"]
        F_SENS["feed-brain-gh (Sensory Ingestion)"]
    end

    O1 ==>|"✅ Standards & Hooks Sync"| A1
    O1 ==>|"✅ Standards & Hooks Sync"| A2
    S_INJ ==>|"✅ Non-Destructive Anchor Ingestion"| A1
    S_INJ ==>|"✅ Non-Destructive Anchor Ingestion"| A2
    F_SENS -.->|"🔍 READ-ONLY AST Analysis"| A1
    F_SENS -.->|"🔍 READ-ONLY AST Analysis"| A2
```

### 1.1 Invariant Principles
1. **Blast-Radius Containment:** A bug or hallucination in one agent's plan must never corrupt sibling codebases.
2. **Decoupled Release Cycles:** Repositories version and release independently; lateral code mutation breaks SemVer guarantees.
3. **Traceable Git Provenance:** Every repository commit must reflect intent originating within and verified by that repository's local test suite.

---

## 2. Tiered Cross-Repository Mutation Authority (CRMA) Matrix

Authority to cross repository boundaries is strictly stratified according to the 7-stratum capability lattice (L, ⊆):

| Stratum / Component | Lattice Tier | Cross-Repo Read Authority | Cross-Repo Write Authority | Permitted Mutation Scope & Constraints |
| :--- | :--- | :--- | :--- | :--- |
| **`factory_instructions` / `darkos`** | **Tier 0** (Constitutional Orchestration) | Full Ecosystem Read | **Managed Fleet Sync** | May propagate canonical standards (`standards/`), verification scripts (`scripts/`), pre-commit hooks, and manifests (`planning/factory.config.json`) via explicit tools (`update_factory_principles.sh`). Never mutates application source (`src/`). |
| **`central_skills`** | **Tier 10** (Utility & Vault Layer) | Full Ecosystem Read | **Global Skill Install** | May harvest distributed agent skills and install them into global agent discovery paths (`~/.gemini/config/skills/`). Never mutates target repo code. |
| **`seed-brain-gh`** | **Tier 10** (Autonomous Motor Layer) | Full Ecosystem Read | **Anchor-Bounded Injection** | Authorized for additive, non-destructive injection strictly within immutable comment blocks (`<!-- SEED_BRAIN_START -->...<!-- SEED_BRAIN_END -->`) in docs, directives, and manifests. Never overwrites application code. |
| **`feed-brain-gh`** | **Tier 30** (Autonomous Sensory Layer) | Full Ecosystem Read | **STRICTLY PROHIBITED (Read-Only)** | Extracts ASTs, topologies, and commit histories. Emits knowledge graphs exclusively to its own repository or stdout. |
| **Application & Payload Repositories** | **Tiers 20–70** (Domain Payloads) | Target Repo Only (or Relative Read per Std 18) | **STRICTLY PROHIBITED (Zero Lateral Writes)** | Bounded 100% to local repo root. Lateral writes to other repos require explicit interactive human approval. |

---

## 3. Operational Guardrails for Authorized Components

Authorized cross-repo components must adhere to strict defensive invariants:

### 3.1 The Non-Destructive Invariant
Cross-repo updates must **never overwrite, delete, or reformat existing repository source code**. All mutations must be:
1. **Additive:** Appending or updating isolated management files (`scripts/hookback.sh`, `standards/`, `planning/factory.config.json`).
2. **Anchor-Bounded:** Contained inside immutable, machine-parseable markers per [Standard 14](./14_COLLECTIVE_INTELLIGENCE_SEEDING_AND_INJECTION.md).
3. **Idempotent:** Executing the mutation $N$ times produces identical results without generating redundant diffs.

### 3.2 Pre-Mutation Verification Gate
Before an authorized orchestrator touches a target repository:
1. It must verify the target working tree is clean (`git status --porcelain`). If untracked or uncommitted changes exist, it must abort or require human confirmation.
2. It must run local syntax checks or linting on the generated payload before writing.

---

## 4. Human Approval Protocol for Cross-Repo Code Changes (CRCR)

When an autonomous agent executing in Repository $A$ discovers that completing its intent requires a code, schema, or API change in Repository $B$:

```mermaid
sequenceDiagram
    participant AgentA as Agent in Repo A
    participant Operator as Human Operator
    participant AgentB as Agent in Repo B

    AgentA->>AgentA: Identifies required API change in Repo B
    Note over AgentA: 🛑 STOP: Lateral write blocked by CRMA
    AgentA->>Operator: Present Cross-Repo Change Request (CRCR)
    Note over Operator: Operator evaluates impact & approves
    Operator->>AgentB: Authorize work on Repo B
    AgentB->>AgentB: Implement, test, and release API change in Repo B
    AgentB-->>Operator: Verification passing (Grade A)
    Operator->>AgentA: Signal Repo B updated & ready
    AgentA->>AgentA: Resume implementation in Repo A
```

### 4.1 Cross-Repo Change Request (CRCR) Schema
The agent must generate an explicit CRCR in `planning/STATE.md` or as an interactive inquiry:
1. **Source Repo & Task:** Current repository and active intent ID.
2. **Target Repo:** Exact path/URI of the downstream or upstream repository.
3. **Rationale:** Why the change cannot be accommodated within the local repository boundary.
4. **Proposed Delta:** Minimal API, type, or contract modification required.
5. **Human Decision Gate:** Waits for explicit human approval before touching or dispatching agents to Repo B.

---

## 5. Verification & Compliance Auditing

The `darkos audit` command enforces CRMA compliance:
- Verifies that standard application repositories contain zero cross-repo write scripts.
- Verifies that cross-repo injection tooling (`seed-brain-gh`) contains boundary checkers ensuring mutations are anchor-contained.
- Audits git commit logs across the fleet to detect and flag any unauthorized lateral commit spikes.

---

## 6. Relationship to Internal File Complexity & Tenet 31

While Standard 31 establishes **macro architectural boundary isolation** between distinct repository nodes in the fleet, autonomous agents often encounter internal module complexity limits within a single node:
1. **Tenet 31 & Standard 38 Governance:** Internal source file complexity, logical LOC budgets, and AST branching limits are formally governed by **[Tenet 31 (Continuous Self-Introspection)](../docs/TENETS.md)** and **[Standard 38 (Continuous Self-Introspection, Complexity Forecasting & Stratified Complexity Budgets)](./38_CONTINUOUS_INTROSPECTION_AND_ENTROPY_MITIGATION.md)**.
2. **Stratified Complexity Budgets:** Coding agents adhering to repo quality standards must observe the stratified logical SLOC tiers defined in Standard 38:
   - **Core Domain Logic & State Machines:** $\le 250$ SLOC
   - **CLI Commands & Subparsers:** $\le 350$ SLOC
   - **Data Models, Schemas & Enums:** $\le 350$ SLOC
   - **Test Suites & Verification Fixtures:** $\le 400$ SLOC
   - *(Note: Comments, docstrings, type annotations, and blank lines are explicitly exempt from SLOC counts).*
3. **Harmonized Boundary Resolution:** When refactoring to meet internal file complexity budgets, agents must never breach repository boundaries via lateral writes. All decompositions must remain strictly internal to the local repository or proceed via the formal CRCR protocol defined in Section 4.
