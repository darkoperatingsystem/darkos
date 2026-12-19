# Standard 29: Human Primacy & Dual-Audience Artifact Ergonomics 🤝📄

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 10 (Human Ergonomics & Collaboration)  
**Applicability:** All Plans, Specifications, Documentation, Code Comments, and Epistemic Artifacts  
**Related Standards:** [Standard 01 (SDD)](./01_SPEC_DRIVEN_DEVELOPMENT.md), [Standard 06 (Documentation)](./06_DOCUMENTATION_AND_PLAYBOOKS.md), [Standard 13 (Universal Journaling)](./13_UNIVERSAL_JOURNALING_AND_OMNIDIRECTIONAL_FLOW.md)

---

## 🏛️ Foundational Axiom
> **"Human decisions take precedence over machine decisions at all times, and that precedence is operational (Tenet 18), while DarkOS keeps things aligned to the extent it can track and verify state. Plans, workstreams, code, and artifacts must be crafted with equal excellence for both human engineers and AI agents. Write with whatever depth, structure, and clarity is required to satisfy this dual-audience goal."**

Software engineering in a Dark Factory is not an AI-exclusive black box, nor is it a chaotic human playground. It is a symbiotic collaboration where human intent and cognitive ergonomics take primacy, while mechanical, deterministic structure ensures autonomous agents can parse, track, and execute tasks without ambiguity.

---

## 1. The Dual-Audience Ergonomics Spectrum

```
   HUMAN ERGONOMICS                             AI AGENT DETERMINISM
 (Narrative, Context, "Why")                  (State Machine, "What & How")
───────────────┬────────────────────────────────────────────┬───────────────
• Clear executive summaries                  • Strongly typed markdown schemas
• Intuitive visual diagrams (ASCII/Mermaid)  • Quantitative acceptance criteria
• Plain English domain rationale             • Concrete line-numbered file paths
• Explicit architectural trade-offs          • Verifiable verification commands
• Socratic ambiguity resolution              • Atomic, ordered SPIDR task slices
```

Artifacts must never swing to either extreme:
- ❌ **The Cryptic Machine Dump:** Raw JSON blobs, dense minified tables, or cryptic pseudo-code that humans cannot quickly review or audit.
- ❌ **The Fuzzy Human Monologue:** Rambling stream-of-consciousness essays lacking concrete files, line numbers, or runnable test commands that cause AI swarms to hallucinate or drift.

---

## 2. Dual-Audience Architecture for Artifacts

Every plan, specification, roadmap, and journal entry must adhere to the **Dual-Audience Architecture**:

### 2.1 The Human Plane (Intuitive & Strategic)
- **Executive Abstract:** High-level problem statement and strategic motivation written in direct, unambiguous natural language.
- **Visual Topology:** Mermaid flowcharts or ASCII architectural maps illustrating subsystem boundaries and dependency flow.
- **Rationale & Non-Goals:** Explicitly stating *why* an approach was chosen and *what will not be built*.

### 2.2 The Machine Plane (Deterministic & Executable)
- **Standard Semantic Frontmatter:** Structured metadata (Version, Date, Author, Lattice Tier, Status).
- **Explicit File Links:** Clickable, relative paths to code symbols and modules (``core.py``).
- **Executable Verification Commands:** Exact CLI strings with expected exit codes and output patterns (`pytest`, `darkos audit`).
- **Atomic Task Checklists:** Explicit markdown checkboxes (`- [ ]`) tracking bounded execution state.

---

## 3. Human Primacy Invariant

1. **Human Override Authority (Tenet 18, made operational):**
   - In any conflict between automated heuristics and human operator intent, **the human operator's directive strictly overrides**.
   - (a) A human can halt any run, freeze merges and deployments, and demote any domain; the factory cannot override or clear that act.
   - (b) Every human decision on factory work (approve, reject, escalation resolution, promotion, demotion) is recorded in the run ledger with a reason code.
   - (c) Promotion of a domain to a higher autonomy level requires a human signature on the updated assurance case; demotion never does.
   - Human governance is never optional (Tenet 1); only in-the-loop review can be removed, per domain and stage, by evidence (Tenet 50, Standard 51).
2. **Alignment Tracking Bar:**
   - While human workflows take precedence, changes must be mirrored into `.planning/STATE.md` and `.planning/INTENT.md` so DarkOS retains continuous tracking awareness.
   - If a human edits code directly, DarkOS's next cycle automatically reconciles state without fighting or reverting human edits.
