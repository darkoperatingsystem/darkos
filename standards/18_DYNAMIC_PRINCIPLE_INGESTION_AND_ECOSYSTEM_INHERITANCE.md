# Standard 18: Dynamic Principle Ingestion & Asynchronous Ecosystem Inheritance 📜🔄

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 10 (Foundational Infrastructure)  
**Applicability:** Master Corpus (`factory_instructions`), Central Skills (`central_skills`), All Bootstrapped Repositories  
**Reference Scripts:** [`scripts/bootstrap_repo.sh`](../scripts/bootstrap_repo.sh), `scripts/update_factory_principles.sh`

---

## 🏛️ Foundational Axiom
> **"Any human utterance beginning with `Principle:` is a constitutional mandate that must be dynamically ingested into the master corpus, preserved in harmony, and inherited asynchronously by the community without destructive hard pushes."**

---

## 1. Principle Ingestion Lifecycle

Whenever the human operator declares a principle (`Principle: <text>`), the autonomous agent engine must execute the following non-negotiable pipeline:

```mermaid
flowchart TD
    SPARK["Human: 'Principle: <directive>'"] --> PARSE["1. Ingestion Parser"]
    PARSE --> CORPUS["2. Master Corpus Codification (factory_instructions)"]
    CORPUS --> TENET["Update FACTORY_INSTRUCTIONS.md Tenets"]
    CORPUS --> STANDARD["Author / Update standards/*.md"]
    CORPUS --> SYNC["3. Sync to Central Skills (central_skills)"]
    SYNC --> BOOTSTRAP["4a. Genesis Inheritance (bootstrap_repo.sh)"]
    SYNC --> SEED["4b. Asynchronous Flow (seed-brain-gh / /darkseed)"]
    BOOTSTRAP --> NEW_REPOS["All New Repositories Inherit Automatically"]
    SEED --> FLEET["Existing Fleet Inherits Additively (NOT A Hard Push)"]
```

---

## 2. Harmonization & Non-Destructive Inheritance Rules

### Rule 1: Master Corpus Ingestion
1. The directive is formulated into a permanent numbered Tenet in [`FACTORY_INSTRUCTIONS.md`](../FACTORY_INSTRUCTIONS.md).
2. A formal specification document is added to `standards/<NN>_<NAME>.md`.
3. An engineering journal entry is recorded in `.planning/journal/`.

### Rule 2: Genesis Inheritance for Bootstrapped Repositories
- Every repository initialized via [`scripts/bootstrap_repo.sh`](../scripts/bootstrap_repo.sh) must inherit the entire updated corpus of standards, templates, and compliance verification scripts.
- No newly created repository may lag behind the master corpus.

### Rule 3: Asynchronous Community Flow ("NOT a Hard Push")
- Principles flow down to existing connected repositories **asynchronously and additively**, never through destructive git force pushes or uncoordinated overwrites.
- Ingestion occurs via:
  - Non-destructive block seeding (`seed-brain-gh inject` / `/darkseed`).
  - Selective pull via `update_factory_principles.sh <target-repo>`.
  - Upstream dependency alignment during planned milestone reviews.
- Local repository changes and customizations outside the standardized anchors are unconditionally preserved.

---

## 3. Verification & Compliance Gate

- Running `./scripts/verify_factory_compliance.sh` verifies that:
  1. The master corpus retains all codified principles.
  2. Standard templates reflect current constitutional requirements.
  3. No breaking hard-push artifacts or unstaged file corruptions exist.
