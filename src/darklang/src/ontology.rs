//! DarkLang Native Realist Ontology Reasoner (Standard 17 & Standard 32).
//! Evaluates BFO 2020 (ISO/IEC 21838-2), CCO v1.5, and DSF-O subsumption and disjointness.

use std::collections::{HashMap, HashSet};
use std::sync::LazyLock;

/// Known subclass pairs in the normative BFO, CCO, and DSF-O hierarchies.
const DIRECT_SUBCLASSES: &[(&str, &str)] = &[
    // Tier 1: BFO 2020
    ("bfo:Continuant", "bfo:Entity"),
    ("bfo:Occurrent", "bfo:Entity"),
    ("bfo:IndependentContinuant", "bfo:Continuant"),
    ("bfo:SpecificallyDependentContinuant", "bfo:Continuant"),
    ("bfo:GenericallyDependentContinuant", "bfo:Continuant"),
    ("bfo:MaterialEntity", "bfo:IndependentContinuant"),
    ("bfo:ImmaterialEntity", "bfo:IndependentContinuant"),
    ("bfo:Process", "bfo:Occurrent"),
    ("bfo:Quality", "bfo:SpecificallyDependentContinuant"),
    ("bfo:RealizableEntity", "bfo:SpecificallyDependentContinuant"),
    ("bfo:Role", "bfo:RealizableEntity"),
    ("bfo:Disposition", "bfo:RealizableEntity"),

    // Tier 2: CCO v1.5
    ("cco:Agent", "bfo:MaterialEntity"),
    ("cco:AutonomousSoftwareAgent", "cco:Agent"),
    ("cco:Artifact", "bfo:MaterialEntity"),
    ("cco:InformationBearingArtifact", "cco:Artifact"),
    ("cco:InformationContentEntity", "bfo:GenericallyDependentContinuant"),
    ("cco:DirectiveInformationContentEntity", "cco:InformationContentEntity"),
    ("cco:VirtualMachine", "cco:Artifact"),
    ("cco:AutomatedProcess", "bfo:Process"),
    ("cco:CompilationProcess", "cco:AutomatedProcess"),
    ("cco:TestingProcess", "cco:AutomatedProcess"),
    ("cco:DefectQuality", "bfo:Quality"),
    ("cco:CodeComplexityQuality", "bfo:Quality"),
    ("cco:ReliabilityQuality", "bfo:Quality"),

    // Tier 3: DSF-O
    ("dsfo:CodeRepository", "cco:Artifact"),
    ("dsfo:SourceFile", "cco:InformationBearingArtifact"),
    ("dsfo:ASTSyntaxNode", "cco:InformationContentEntity"),
    ("dsfo:DarkIRManifest", "cco:DirectiveInformationContentEntity"),
    ("dsfo:AutonomousAgent", "cco:AutonomousSoftwareAgent"),
    ("dsfo:SwarmWorker", "dsfo:AutonomousAgent"),
    ("dsfo:ExecutionSandbox", "cco:VirtualMachine"),
    ("dsfo:SoftwareCompilationProcess", "cco:CompilationProcess"),
    ("dsfo:TestSuiteExecution", "cco:TestingProcess"),
    ("dsfo:WaveTaskExecution", "cco:AutomatedProcess"),
    ("dsfo:SecurityVulnerability", "cco:DefectQuality"),
    ("dsfo:ComplexityViolation", "cco:CodeComplexityQuality"),
    ("dsfo:TestCoverageQuality", "cco:ReliabilityQuality"),
];

/// Fundamental disjoint pairs in BFO 2020.
const DISJOINT_PAIRS: &[(&str, &str)] = &[
    ("bfo:Continuant", "bfo:Occurrent"),
    ("bfo:IndependentContinuant", "bfo:SpecificallyDependentContinuant"),
    ("bfo:IndependentContinuant", "bfo:GenericallyDependentContinuant"),
    ("bfo:SpecificallyDependentContinuant", "bfo:GenericallyDependentContinuant"),
    ("bfo:MaterialEntity", "bfo:ImmaterialEntity"),
    ("bfo:RealizableEntity", "bfo:Quality"),
    ("bfo:Role", "bfo:Disposition"),
];

struct OntologyHierarchy {
    parents: HashMap<String, Vec<String>>,
    all_concepts: HashSet<String>,
}

static HIERARCHY: LazyLock<OntologyHierarchy> = LazyLock::new(|| {
    let mut parents: HashMap<String, Vec<String>> = HashMap::new();
    let mut all_concepts = HashSet::new();

    for &(child, parent) in DIRECT_SUBCLASSES {
        all_concepts.insert(child.to_string());
        all_concepts.insert(parent.to_string());
        parents.entry(child.to_string()).or_default().push(parent.to_string());
    }

    OntologyHierarchy {
        parents,
        all_concepts,
    }
});

/// Normalizes concept identifier to standard prefixed form (e.g. bfo:Continuant, dsfo:SwarmWorker).
pub fn normalize_concept(raw: &str) -> String {
    let trimmed = raw.trim().trim_matches('"').trim_matches('<').trim_matches('>');
    if let Some(suffix) = trimmed.strip_prefix("http://purl.obolibrary.org/obo/BFO_") {
        return format!("bfo:{}", suffix);
    }
    if let Some(suffix) = trimmed.strip_prefix("http://www.ontologyrepository.com/CommonCoreOntologies/") {
        return format!("cco:{}", suffix);
    }
    if let Some(suffix) = trimmed.strip_prefix("https://darkos.org/ontology/dsfo#") {
        return format!("dsfo:{}", suffix);
    }
    if let Some(suffix) = trimmed.strip_prefix("http://bsommers.github.io/factory_instructions/domain#") {
        return format!("dsf:{}", suffix);
    }
    trimmed.to_string()
}

/// Checks whether a concept exists in the normative BFO 2020, CCO, or DSF-O taxonomy.
pub fn is_valid_concept(concept: &str) -> bool {
    let norm = normalize_concept(concept);
    HIERARCHY.all_concepts.contains(&norm)
}

/// Returns the reflexive-transitive closure of superclasses for a given concept.
pub fn get_superclasses(concept: &str) -> HashSet<String> {
    let norm = normalize_concept(concept);
    let mut ancestors = HashSet::new();
    let mut queue = vec![norm];

    while let Some(curr) = queue.pop() {
        if ancestors.insert(curr.clone()) {
            if let Some(p_list) = HIERARCHY.parents.get(&curr) {
                for p in p_list {
                    if !ancestors.contains(p) {
                        queue.push(p.clone());
                    }
                }
            }
        }
    }
    ancestors
}

/// Tests reflexive-transitive subsumption: returns true if child is a subclass of parent.
pub fn subsumes(parent: &str, child: &str) -> bool {
    let norm_parent = normalize_concept(parent);
    let norm_child = normalize_concept(child);
    if norm_parent == norm_child {
        return true;
    }
    get_superclasses(&norm_child).contains(&norm_parent)
}

/// Tests whether two concepts are mutually disjoint under BFO 2020 axioms.
pub fn are_disjoint(c1: &str, c2: &str) -> bool {
    let anc1 = get_superclasses(c1);
    let anc2 = get_superclasses(c2);

    for &(d1, d2) in DISJOINT_PAIRS {
        if (anc1.contains(d1) && anc2.contains(d2)) || (anc1.contains(d2) && anc2.contains(d1)) {
            return true;
        }
    }
    false
}
