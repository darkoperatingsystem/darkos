# Architectural Decision Record (ADR) & Justification Defense

**ADR ID:** `ADR-YYYY-MM-DD-XX`  
**Title:** [Short Descriptive Title]  
**Status:** [PROPOSED | ACCEPTED | SUPERSEDED]  
**Author(s):** [Human Engineer / Agent Name]  
**Lattice Tier:** [Tier 0 - Tier 70]  
**Related Standards:** [Standard 31 (Modularity)](../standards/33_MODULARITY_COMPOSABILITY_AND_ORTHOGONAL_ASSEMBLY.md), [Standard 32 (Polyglot Substrates)](../standards/34_PRAGMATIC_POLYGLOT_SUBSTRATES_AND_TOOL_SELECTION.md), [Standard 33 (Adversarial Defense)](../standards/35_ADVERSARIAL_ARCHITECTURAL_JUSTIFICATION_AND_DECISION_DEFENSE.md)

---

## 1. Context & Problem Statement
- What is the operational requirement or architectural challenge?
- Why is a decision required now?

---

## 2. Decision Outcome
- What is the chosen architecture, substrate, tool, or protocol?
- Summary of the design delta.

---

## 3. Stability & Rock-Solid Execution Defense
*(Per Standard 33 Section 2.1)*

1. **Failure Mode Analysis:**
   - What could break under stress, concurrency, or unexpected inputs?
   - How does the design handle faults deterministically?
2. **Memory Safety & Resource Bounds:**
   - Are there potential leaks, thread contention, or infinite loops?
   - What bounds are enforced?
3. **Rollback & State Recovery:**
   - How is unverified state rolled back without data corruption?

---

## 4. Adversarial Defense Against Critics
*(Per Standard 33 Section 2.2)*

1. **The Strongest Counter-Argument / Criticism:**
   - *Critic's Viewpoint:* [State the sharpest technical criticism against this choice]
2. **Rebuttal & Strategic Value Trade-off:**
   - [Why the chosen path remains superior despite the acknowledged critique]
3. **Alternatives Considered & Rejected:**
   - **Alternative A:** [Description] -> *Reason Rejected:* [Quantitative rationale]
   - **Alternative B:** [Description] -> *Reason Rejected:* [Quantitative rationale]

---

## 5. Materialized Invariants & Test Assertions
*(How this justification feeds directly into code and verification)*

```darklang
// DarkLang Invariants generated from this ADR
invariants {
    assert [invariant_1]
    assert [invariant_2]
}
```

- **Negative Test Case:** `test/test_adr_xxx_failure_mode.py`
