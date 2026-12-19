# Standard 13: Universal Process Journaling, Discovery Logging & Omnidirectional Knowledge Flow

## 🏛️ Overview

Autonomous swarms and human engineers operating in a Dark Software Factory generate tremendous cognitive value during implementation — discovering subtle compiler quirks, formulating architecture hypotheses, designing creative features, and resolving complex edge cases.

**Standard 13 mandates universal, continuous journaling.** Everything done during a session must be captured in synchronous, structured markdown logs under `.planning/journal/` and `docs/journal/`. This narrative stream is indexed by the sensory brain (`feed-brain-gh`) and seeded across the fleet by `seed-brain-gh`, establishing an **omnidirectional collaborative intelligence architecture** that flows top-down, bottom-up, and laterally.

---

## 1. Omnidirectional Knowledge Flow Architecture

```mermaid
flowchart TD
    subgraph Fleet["Fleet Repositories (Tiers 10-70)"]
        R1["OntoLogic (.planning/journal/)"]
        R2["feed-brain-gh (.planning/journal/)"]
        R3["seed-brain-gh (.planning/journal/)"]
    end

    subgraph Sensory["Ecosystem Sensory Layer (feed-brain-gh)"]
        INGEST["Ingest & Index Journals"]
        GRAPH["Collective Knowledge Graph (OpenCypher / SQLite FTS5)"]
    end

    subgraph Seeder["Ecosystem Seeding Layer (seed-brain-gh / darkseed)"]
        SEED["Non-Destructive Directive & Index Injector"]
    end

    Fleet -->|1. Harvest Local Journals| INGEST
    INGEST --> GRAPH
    GRAPH -->|2. Synthesize Cross-Repo Insights| SEED
    SEED -->|3. Inject Wisdom & Indexes Omnidirectionally| Fleet
```

---

## 2. The 4 Mandatory Journal Components

Every journal entry (`.planning/journal/YYYY-MM-DD-<topic>.md`) must contain four core sections:

1. **Intent & Problem Framing Log:** The raw spark, underlying motive, and architectural scope.
2. **Engineering Changelog & Delta Log:** Exact files modified, APIs introduced, and test coverage achieved.
3. **Discovery & Gotcha Log:** Unexpected discoveries, bug forensics, subtle library behaviors, and lessons learned.
4. **Creative Ideas & Speculative Thoughts Log:** Freeform creative concepts, future architectural directions, and speculative hypotheses.

---

## 3. Mandatory Journal Entry Template

```markdown
# Engineering Journal: [Topic / Session Title]

**Date:** YYYY-MM-DD HH:MM:SS UTC  
**Author / Swarm Agent:** [Agent Name / Human Lead]  
**Related Milestone Plan:** `docs/superpowers/plans/YYYY-MM-DD-<name>.md`  
**Poset Tier / Stratum:** [Tier 10 to Tier 70]

---

## 1. 🎯 Intent & Motivation Log
- What was the core trigger or user request?
- What problem are we solving, and why does it matter to the wider ecosystem?

---

## 2. ⚡ Execution Delta & Changelog
- Specific components constructed or refactored.
- Verifications and test runs executed.

---

## 3. 🔍 Discovery & Forensics Log
- What surprising behaviors, edge cases, orGotchas did we encounter?
- What worked differently than initially assumed?

---

## 4. 💡 Creative Thoughts & Speculative Ideas
- What creative or unexpected ideas emerged during this session?
- How could this capability cross-pollinate other repositories in the collective?
```

---

## 4. Journaling Invariants

1. **Synchronous Commit:** Journal entries must be committed in the same atomic commit as the code changes they describe.
2. **Permanent Preservation:** Never delete historical journal entries. They represent the permanent intellectual archaeology of the system.
3. **Machine-Readable Indexing:** Maintain clean markdown formatting with `#` headers so `feed-brain-gh` can extract AST symbols, cross-repo references, and concept tags via NLP/regex.
