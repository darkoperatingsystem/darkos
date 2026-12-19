# Standard 50: Quarantined External Ingestion, Quality Scoring & Admission Gating

**Status:** RATIFIED  
**Category:** Ingestion, Governance & Ecosystem Hygiene (Tier 10 / Tier 11)  
**Applies to:** Multi-repository crawlers, sensory graph ingestion (`darkos.feed`), skill harvesting (`darkos.skills`), and ecosystem categorization.

---

## 1. Context & Purpose

Sweeping an entire GitHub user account or third-party organization (such as all repositories under one GitHub account) presents substantial risks of ecosystem pollution, dependency bloat, security vulnerabilities, and context dilution. Blindly admitting abandoned, incomplete, unformatted, or irrelevant repositories directly into active fleet operations or canonical skill harvesting degrades graph queries and inflates agent context windows.

Standard 50 mandates a **quarantine-first ingestion workflow**: all candidate external repositories must be staged in an isolated, read-only quarantine boundary, evaluated against a multi-dimensional 6-pillar quality scoring engine, and passed through deterministic admission thresholds before admission into the Dark Software Factory fleet, sensory graph, or skill harvest.

---

## 2. Invariants & Requirements

1. **Quarantine Isolation Invariant:**
   - External repositories ingested via crawler or git clone MUST land in an isolated staging root (`~/.cache/darkos/quarantine/` or designated `.quarantine/` workspace).
   - Quarantined code is strictly read-only and non-executable during initial assessment. No pre-commit hooks, build scripts, or code execution are permitted.
2. **6-Pillar Quality Scoring Matrix (100-Point Scale):**
   - Every candidate repository must be scored across 6 weighted dimensions:
     - **Pillar 1: Codebase Health & AST Integrity (20 pts):** Syntax parseability, language detection, cyclomatic complexity $\le 10$, file sizes $\le 250$ LOC, zero syntax errors.
     - **Pillar 2: Testing & Verification Rigor (20 pts):** Test directory existence (`test/`, `tests/`), runnable test manifests (`pytest`, `cargo test`, `jest`), test count, and assertion density.
     - **Pillar 3: Documentation & Intent Clarity (20 pts):** Presence of `README.md`, clear purpose statement, architecture/usage guides, and licensing.
     - **Pillar 4: Buildability & Packaging Integrity (15 pts):** Standard build files (`pyproject.toml`, `Cargo.toml`, `package.json`), pinned dependency manifests, lockfiles.
     - **Pillar 5: Security Hygiene & Secrets Scanning (15 pts):** Zero hardcoded API keys, private credentials, or high-risk CVE patterns.
     - **Pillar 6: Ecosystem Relevance & 9-Domain Taxonomy Fit (10 pts):** Semantic alignment with the factory's 9 core domains.
3. **Admission Threshold & Grading Gates:**
   - **Grade A ($\ge 85$ pts):** Full admission into fleet knowledge graph and canonical skill harvesting.
   - **Grade B ($70\text{--}84$ pts):** Admitted to knowledge graph; skills harvested under `provisional` tag.
   - **Grade C ($50\text{--}69$ pts):** Held in quarantine for autonomous uplift/remediation; excluded from skill harvesting.
   - **Grade D/F ($< 50$ pts):** Rejected; marked inactive, excluded from fleet operations.
4. **Automated Taxonomy Categorization:**
   - Admitted repositories are deterministically classified into the 9-domain factory taxonomy (`autonomous-ai`, `knowledge-system`, `control-plane`, `compiler-runtime`, `infrastructure-fabric`, `security-governance`, `data-intelligence`, `developer-experience`, `specialized-app`).
5. **Gated Skill Harvest:**
   - Skill harvesting (`darkos.skills`) MUST only harvest from repositories achieving Grade A or Grade B status.

---

## 3. Quarantined Ingestion Architecture

```mermaid
flowchart TD
    GH["GitHub Account / Org (e.g. bsommers)"] --> Crawl["Crawler: gh repo list"]
    Crawl --> Staging["Quarantine Staging Area (~/.cache/darkos/quarantine/)"]
    Staging --> ScoreEngine["6-Pillar Quality Scoring Engine"]
    ScoreEngine --> Decision{"Quality Grade Assessment"}
    Decision -->|Grade A (>=85) / Grade B (70-84)| Admit["Admit to Fleet & Categorize (9-Domain Taxonomy)"]
    Decision -->|Grade C (50-69)| Remediate["Quarantine Staging: Autonomous Remediation Candidate"]
    Decision -->|Grade D/F (<50) or Security Breach| Reject["Reject & Purge from Fleet Knowledge Graph"]
    Admit --> Feed["Sensory Ingestion (darkos.feed)"]
    Admit --> Harvest["Selective Skill Harvesting (darkos.skills)"]
```

---

## 4. Quality Scoring Formula

$$\text{Total Score} = S_{\text{AST}} + S_{\text{Test}} + S_{\text{Docs}} + S_{\text{Build}} + S_{\text{Sec}} + S_{\text{Taxonomy}}$$

$$\text{Grade} = \begin{cases} 
\text{A} & \text{if } \text{Total Score} \ge 85 \\ 
\text{B} & \text{if } 70 \le \text{Total Score} < 85 \\ 
\text{C} & \text{if } 50 \le \text{Total Score} < 70 \\ 
\text{D/F} & \text{if } \text{Total Score} < 50 \text{ or Security Failure} 
\end{cases}$$

---

## 5. Verification & Validation

- **Quarantine Gating:** Verified by `darkos ingest --quarantine` and unit test suites.
- **Scoring Engine:** Verified by `test/test_quarantine_scoring.py`.
- **Factory Compliance:** Audited by `./scripts/verify_factory_compliance.sh .`.
