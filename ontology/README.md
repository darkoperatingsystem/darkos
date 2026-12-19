# 4-Tier Realist Ontological Framework & OntoLogic Pipeline

This directory defines the foundational semantic architecture of the **Dark Software Factory Operating System (DarkOS)**. Grounded in the **Basic Formal Ontology (BFO 2020 - ISO/IEC 21838-2)**, this framework enables semantic interoperability, multi-agent reasoning, automated capability discovery, and knowledge graph ingestion across the entire multi-repository fleet.

---

## 🏛️ The 4-Tier Ontological Hierarchy

```mermaid
flowchart TD
    subgraph Tier1 ["Tier 1: Foundational Upper Ontology (ISO/IEC 21838-2)"]
        BFO["BFO 2020 (Basic Formal Ontology)"]
        RO["RO (Relation Ontology)"]
        BFO_C["Continuant (Independent, SpecificallyDependent, GenericallyDependent)"]
        BFO_O["Occurrent (Process, TemporalRegion)"]
        BFO --> BFO_C
        BFO --> BFO_O
    end

    subgraph Tier2 ["Tier 2: Mid-Level Core Ontologies (CCO Suite)"]
        AgO["Agent Ontology (AgO: Agent, AutonomousSoftwareAgent, Swarm)"]
        AO["Artifact Ontology (AO: Artifact, EngineeredSystem, SoftwareArtifact)"]
        IEO["Information Entity Ontology (IEO: DirectiveICE, DescriptiveICE, DesignativeICE)"]
        EO["Event Ontology (EO: Act, PlannedProcess, ActOfVerification)"]
    end

    subgraph Tier3 ["Tier 3: Domain Ontologies (Dark Software Factory & Systems)"]
        DSF["DarkSoftwareFactory (cco:EngineeredSystem)"]
        Directives["ConstitutionalTenet & OperationalStandard (cco:DirectiveICE)"]
        Topology["PosetStratum Lattice (cco:DescriptiveICE)"]
        Runtimes["CVMContainerSandbox & KVMVirtualAppliance (cco:Artifact)"]
        Evidence["ToulminArgument & DualGateIntrospection (bfo:InformationContentEntity)"]
    end

    subgraph Tier4 ["Tier 4: Component / Application Ontologies (Fleet Nodes)"]
        Nodes["Sovereign Repository Nodes\n(factory_instructions, feed-brain-gh, seed-brain-gh, climah, darkos, token-finops)"]
        Caps["Capability Records & API Entrypoints (Standard 43)"]
    end

    Tier1 --> Tier2
    Tier2 --> Tier3
    Tier3 --> Tier4
```

---

## 📁 Directory Manifest

| File | Tier | Format | Description |
| :--- | :--- | :--- | :--- |
| [`tier1_bfo_2020.ttl`](tier1_bfo_2020.ttl) | Tier 1 | W3C RDF/Turtle | Formal BFO 2020 (ISO/IEC 21838-2) Upper Ontology. |
| [`bfo_2020.logic`](bfo_2020.logic) | Tier 1 | OntoLogic DSL | Native OntoLogic DSL specification for BFO 2020. |
| [`tier2_cco_midlevel.ttl`](tier2_cco_midlevel.ttl) | Tier 2 | W3C RDF/Turtle | Mid-level Common Core Ontologies (CCO: AgO, AO, IEO, EO). |
| [`cco_core.logic`](cco_core.logic) | Tier 2 | OntoLogic DSL | Native OntoLogic DSL specification for CCO Mid-Level. |
| [`tier3_factory_domain.ttl`](tier3_factory_domain.ttl) | Tier 3 | W3C RDF/Turtle | Dark Software Factory domain concepts, tenets, standards, runtimes. |
| [`factory_domain.logic`](factory_domain.logic) | Tier 3 | OntoLogic DSL | Native OntoLogic DSL specification for Factory Domain. |
| [`domain_schema.ttl`](domain_schema.ttl) | Unified | W3C RDF/Turtle | Master root schema importing all tiers and binding root node. |
| [`bfo_binding.cql`](bfo_binding.cql) | Graph | OpenCypher | Property graph mapping for Neo4j and `feed-brain-gh`. |

---

## ⚙️ OntoLogic Toolchain & Compilation

The factory natively integrates with **OntoLogic** (Haskell-based formal ontology compiler and reasoning engine):

```bash
# Lint and validate logic syntax
ontologic -i ontology/factory_domain.logic -t lint

# Generate Mermaid architectural diagram
ontologic -i ontology/factory_domain.logic -t mermaid -o docs/diagrams/

# Generate Pydantic Python AST models
ontologic -i ontology/factory_domain.logic -t python -o src/darkos/models/

# Run SMT solver consistency and satisfiability check (Z3 backend)
ontologic -i ontology/factory_domain.logic --solve
```

---

## 🕷️ Component Fleet Spidering & Ontology Seeding

To propagate ontological foundations across component repositories:

```bash
# Spider component repositories and generate Tier 4 ontology bindings
darkos ontology spider --root ~/src/grok --dry-run
darkos ontology spider --root ~/src/grok

# Verify ontological consistency across the fleet
darkos ontology verify
```

The spidering engine:
1. Discovers sovereign repository nodes via POSIX markers (`.git`, `factory.config.json`, `docs/capabilities.json`).
2. Extracts Poset Stratum tier, capabilities, and Python AST symbols.
3. Synthesizes a component-specific `ontology/component_schema.ttl` and `ontology/bfo_binding.cql`.
4. Establishes bidirectional subsumption links back to Tier 1 BFO and Tier 3 Factory Domain.
