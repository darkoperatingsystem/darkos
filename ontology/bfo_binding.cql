// ============================================================================
// Dark Software Factory 4-Tier Ontological Graph Mappings (OpenCypher)
// Grounded in BFO 2020 (ISO/IEC 21838-2), CCO, and Factory Domain
// Target: Neo4j Knowledge Graph & feed-brain-gh
// ============================================================================

// 1. Tier 1: BFO Upper Ontology Nodes & Schema Constraints
CREATE CONSTRAINT entity_id IF NOT EXISTS FOR (e:Entity) REQUIRE e.id IS UNIQUE;
CREATE CONSTRAINT concept_name IF NOT EXISTS FOR (c:Concept) REQUIRE c.name IS UNIQUE;

MERGE (bfo_entity:BFO:Concept {name: 'Entity', tier: 1})
MERGE (bfo_continuant:BFO:Concept {name: 'Continuant', tier: 1})
MERGE (bfo_occurrent:BFO:Concept {name: 'Occurrent', tier: 1})
MERGE (bfo_independent:BFO:Concept {name: 'IndependentContinuant', tier: 1})
MERGE (bfo_material:BFO:Concept {name: 'MaterialEntity', tier: 1})
MERGE (bfo_gdc:BFO:Concept {name: 'GenericallyDependentContinuant', tier: 1})
MERGE (bfo_ice:BFO:Concept {name: 'InformationContentEntity', tier: 1})
MERGE (bfo_process:BFO:Concept {name: 'Process', tier: 1})

MERGE (bfo_continuant)-[:SUBCLASS_OF]->(bfo_entity)
MERGE (bfo_occurrent)-[:SUBCLASS_OF]->(bfo_entity)
MERGE (bfo_independent)-[:SUBCLASS_OF]->(bfo_continuant)
MERGE (bfo_material)-[:SUBCLASS_OF]->(bfo_independent)
MERGE (bfo_gdc)-[:SUBCLASS_OF]->(bfo_continuant)
MERGE (bfo_ice)-[:SUBCLASS_OF]->(bfo_gdc)
MERGE (bfo_process)-[:SUBCLASS_OF]->(bfo_occurrent);

// 2. Tier 2: Mid-Level CCO Nodes
MERGE (cco_agent:CCO:Concept {name: 'Agent', tier: 2})-[:SUBCLASS_OF]->(bfo_material)
MERGE (cco_artifact:CCO:Concept {name: 'Artifact', tier: 2})-[:SUBCLASS_OF]->(bfo_material)
MERGE (cco_system:CCO:Concept {name: 'EngineeredSystem', tier: 2})-[:SUBCLASS_OF]->(cco_artifact)
MERGE (cco_act:CCO:Concept {name: 'Act', tier: 2})-[:SUBCLASS_OF]->(bfo_process)
MERGE (cco_directive:CCO:Concept {name: 'DirectiveICE', tier: 2})-[:SUBCLASS_OF]->(bfo_ice)
MERGE (cco_descriptive:CCO:Concept {name: 'DescriptiveICE', tier: 2})-[:SUBCLASS_OF]->(bfo_ice);

// 3. Tier 3: Dark Software Factory Domain Nodes
MERGE (dsf_factory:DSF:Concept {name: 'DarkSoftwareFactory', tier: 3})-[:SUBCLASS_OF]->(cco_system)
MERGE (dsf_tenet:DSF:Concept {name: 'ConstitutionalTenet', tier: 3})-[:SUBCLASS_OF]->(cco_directive)
MERGE (dsf_standard:DSF:Concept {name: 'OperationalStandard', tier: 3})-[:SUBCLASS_OF]->(cco_directive)
MERGE (dsf_poset:DSF:Concept {name: 'PosetStratum', tier: 3})-[:SUBCLASS_OF]->(cco_descriptive)
MERGE (dsf_runtime:DSF:Concept {name: 'ExecutionRuntime', tier: 3})-[:SUBCLASS_OF]->(cco_artifact)
MERGE (dsf_verification:DSF:Concept {name: 'VerificationGate', tier: 3})-[:SUBCLASS_OF]->(cco_act);

// 4. Tier 4: Repository Instance Node Binding
MERGE (repo:Repository:DarkNode {
    id: 'repo://factory_instructions',
    name: 'factory_instructions',
    poset_tier: 10,
    stratum_name: 'Infrastructure'
})
MERGE (repo)-[:INSTANCE_OF]->(dsf_factory)
MERGE (repo)-[:MEMBER_OF_STRATUM]->(dsf_poset)
MERGE (repo)-[:GOVERNED_BY]->(dsf_tenet)
MERGE (repo)-[:ENFORCES]->(dsf_standard);
