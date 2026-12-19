# Standard 17: Ontology and Semantic Harmony

**Status:** RATIFIED  
**Category:** Knowledge Representation & Semantic Reasoning (Tier 20)  
**Applies to:** Multi-agent swarms, capability registries, knowledge graphs (`feed-brain-gh`), AST symbol extractors, and component fleet spidering.

---

## 1. Context & Purpose
In large-scale autonomous multi-agent systems, semantic drift represents an existential architectural failure mode. When independent agents or sovereign nodes define core concepts ("Agent", "Capability", "Artifact", "Process", "Standard", "VerificationGate") with ad-hoc strings or incompatible schemas, cross-repository reasoning and boundary enforcement degrade into non-deterministic heuristics.

Standard 17 establishes that **all data models, knowledge graphs, AST symbols, and multi-agent contracts MUST root their abstractions in a formal 4-Tier Realist Ontological Subsumption Hierarchy** anchored in **Basic Formal Ontology (BFO 2020 - ISO/IEC 21838-2)** and mid-level **Common Core Ontologies (CCO)**.

---

## 2. Invariants & Realist Ontological Commitments

1. **Upper-Ontology Rooting Invariant:**
   - Every entity defined in domain or component schemas MUST strictly subclass a continuant or occurrent in BFO 2020.
   - Zero orphan or floating concepts are permitted.
2. **4-Tier Subsumption Hierarchy:**
   - **Tier 1 (Foundational Upper Ontology):** BFO 2020 (ISO/IEC 21838-2) & Relation Ontology (RO):
     - Continuants (`bfo:Continuant`): `bfo:IndependentContinuant`, `bfo:MaterialEntity`, `bfo:SpecificallyDependentContinuant`, `bfo:Quality`, `bfo:RealizableEntity`, `bfo:Role`, `bfo:Disposition`, `bfo:GenericallyDependentContinuant`, `bfo:InformationContentEntity`.
     - Occurrents (`bfo:Occurrent`): `bfo:Process`, `bfo:TemporalRegion`.
   - **Tier 2 (Mid-Level Core Ontologies):** Common Core Ontologies (CCO) suite:
     - Agent Ontology (AgO): `cco:Agent`, `cco:AutonomousSoftwareAgent`, `cco:Swarm`.
     - Artifact Ontology (AO): `cco:Artifact`, `cco:EngineeredSystem`, `cco:SoftwareArtifact`.
     - Information Entity Ontology (IEO): `cco:DirectiveInformationContentEntity` (specifications, plans), `cco:DescriptiveInformationContentEntity` (telemetry, test logs).
     - Event Ontology (EO): `cco:Act`, `cco:PlannedProcess`, `cco:ActOfVerification`.
   - **Tier 3 (Domain Ontologies):** Dark Software Factory Domain (DSF):
     - Specializes CCO concepts for DarkOS factory operations: `dsf:DarkSoftwareFactory`, `dsf:ConstitutionalTenet`, `dsf:OperationalStandard`, `dsf:PosetStratum`, `dsf:CVMContainerSandbox`, `dsf:KVMVirtualAppliance`, `dsf:ToulminArgument`, `dsf:VerificationGate`.
   - **Tier 4 (Component / Application Ontologies):** Sovereign component repository bindings:
     - Component repositories (`factory_instructions`, `feed-brain-gh`, `seed-brain-gh`, `OntoLogic`, `central_skills`, `climah`, `token-finops`) mapped to stratum tiers and capability records.
3. **Tri-Modal Artifact Projection Invariant:**
   - Ontological definitions must be synchronously projected into three complementary representations:
     - W3C RDF/Turtle (`.ttl`): Web ontology and description logic reasoning.
     - OntoLogic DSL (`.logic`): SMT satisfiability checking and Z3 model solving.
     - OpenCypher (`.cql`): Neo4j graph property model ingestion for `feed-brain-gh`.
4. **Non-Destructive Seeding Invariant (Standard 14 & 29):**
   - Fleet spidering (`darkos ontology spider`) must confine all filesystem mutations strictly to `<repo>/ontology/`.
   - Sovereign application code and parent workspace files are 100% immutable during spider operations.
5. **Ontological Role Indirection & Pluggable Substrate Law (`Inv-Onto-Bind-01`):**
   - All DarkOS control-plane capabilities MUST bind to Tier 3 DSF-O `dsfo:SubstrateRole` subclasses (`bfo:0000023` Role: `dsfo:ConstitutionalKernelRole`, `dsfo:FormalLogicVerifierRole`, `dsfo:OntologyTranslatorRole`, `dsfo:SemanticContextProviderRole`, `dsfo:CryptographicPKIProviderRole`, `dsfo:SecurityVerifierRole`, `dsfo:CognitiveRouterRole`, `dsfo:DistributedMeshBusRole`, `dsfo:ExecutionSandboxProviderRole`) via `SubstrateRegistry` (`dsfo:bearsRole` / `dsfo:roleOf`), never hardcoding repository names or sibling directory paths in consumer bridges.
   - Provider repositories bear roles (`dsfo:bearsRole`) and can be plugged in, unplugged, or replaced without mutating consumer control-plane code.

---

## 3. Subsumption Lattice Diagram

```
                       bfo:Entity
                       /        \
             bfo:Continuant    bfo:Occurrent
                /        \              \
     bfo:Independent   bfo:Dependent    bfo:Process
       Continuant       Continuant           \
           |                |           cco:PlannedProcess
     bfo:MaterialEntity   bfo:GDC            \
           |                |           cco:ActOfVerification
      cco:Artifact      bfo:ICE              \
           |                |           dsf:VerificationGate
      cco:Software-     cco:Directive-
        Artifact          ICE
           |                |
      dsf:DarkOS-       dsf:Factory-
        Appliance         Instruction
```

---

## 4. Dark Factory Agent Operations

When an agent operates in any repository across the fleet, it must:
1. Ingest the local `ontology/` schema mapping to semantically contextualize its environment.
2. Ensure any newly synthesized capabilities or AST abstractions subclass existing domain entities.
3. Verify logical satisfiability using the compiled `ontologic` SMT engine (`darkos ontology lint` or `darkos ontology verify`).
4. Rely on `feed-brain-gh` Neo4j semantic graph queries rather than unstructured keyword grepping.

---

## 5. Verification & Validation

- **Status Check:** `darkos ontology status`
- **Completeness & SMT Verification:** `darkos ontology verify`
- **Fleet Spidering Simulation:** `darkos ontology spider --dry-run`
- **Compliance Gate:** `./scripts/verify_factory_compliance.sh .`
