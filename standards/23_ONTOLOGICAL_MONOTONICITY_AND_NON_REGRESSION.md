# Standard 23: Ontological Monotonicity & Non-Regression ("Do Not Break Downstream") 🏛️🛡️

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 20 (Formal Logic & Compilers)  
**Applicability:** All Schemas, Type Contracts, Knowledge Graphs, and Cross-Repo APIs  
**Reference Implementations:** [Standard 17: Ontology & Semantic Harmony](./17_ONTOLOGY_AND_SEMANTIC_HARMONY.md), `OntoLogic`

---

## 🏛️ Foundational Axiom
> **"Ontologies, shared type contracts, and AST schemas must remain monotonically consistent. Never alter an abstraction, rename a field, or change semantic definitions if it breaks downstream consumers ('Do Not Break Someone Else')."**

In an interconnected ecosystem, breaking an ontology schema at Tier 20 (`OntoLogic`) or Tier 30 (`feed-brain-gh`) cascades failures across all downstream agent swarms, UI compilers, and client repositories.

---

## 1. The Monotonicity & Backward-Compatibility Invariant

1. **Strict Non-Destructive Evolution:** Changes to shared ontologies, protobuf definitions, GraphQL schemas, OpenCypher labels, and AST data structures must be **strictly additive**.
2. **Field Deletion & Type Mutation Prohibited:**
   - Existing fields, relations, or symbol identifiers may NEVER be renamed or deleted in a single step.
   - Types of existing fields may NEVER be mutated to incompatible types (e.g. integer $\to$ string).
3. **The Expand-and-Contract Migration Pattern:**
   When an ontology must evolve, it must strictly follow the 3-phase migration protocol:

```mermaid
sequenceDiagram
    participant UP as Upstream Producer (Tier 20/30)
    participant DOWN as Downstream Consumer (Tier 50/70)
    
    Note over UP,DOWN: Phase 1: Expand (Additive)
    UP->>UP: Add new_field alongside existing_field
    UP-->>DOWN: Both fields available simultaneously
    
    Note over UP,DOWN: Phase 2: Migrate (Client Adoption)
    DOWN->>DOWN: Refactor client code to consume new_field
    DOWN-->>UP: Verification pass confirms zero dependencies on existing_field
    
    Note over UP,DOWN: Phase 3: Contract (Safe Deprecation)
    UP->>UP: Mark existing_field as @deprecated (SemVer minor)
    UP->>UP: Remove existing_field ONLY on next SemVer MAJOR release
```

---

## 2. Cross-Repository Dependency Impact Auditing

Before any pull request modifying shared schemas or ontology definitions is approved:
1. **Downstream Blast-Radius Query:** Run `feed-brain-gh query-dependents <symbol_name>` to discover all repositories that import or reference the symbol.
2. **Multi-Repo Test Matrix:** Compile and test all dependent repositories against the modified ontology branch.
3. **Arbiter Sign-Off:** The Central Arbiter must confirm that zero downstream breaking changes exist before merge.
