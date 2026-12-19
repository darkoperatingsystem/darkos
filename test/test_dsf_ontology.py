"""
Unit & Integration Tests for Software Factory Domain Ontology (DSF-O) & Modular Architecture (Phase 54.3).
Validates DSF-O class hierarchy, BFO/CCO subsumption, inverse properties, and complexity budgets.
"""

from pathlib import Path
import pytest

from darkos.control.fleet import PosetStratum
from darkos.ontology.ontofire_bridge import OntoFireBridge
from darkos.ontology.ontology import OntologySpider, OntoFireBridge as ReexportedBridge
from darkos.ontology.ontology_reasoner import OntologyReasoner
from darkos.ontology.ontology_schemas import generate_component_schema_ttl


@pytest.fixture
def populated_reasoner() -> OntologyReasoner:
    """Fixture providing a reasoner loaded with normative corpus and DSF-O."""
    reasoner = OntologyReasoner()
    reasoner.load_normative_corpus()
    dsfo_path = Path("ontology/tier3_dsf_o.ttl")
    assert dsfo_path.is_file()
    reasoner.parse_turtle(dsfo_path.read_text(encoding="utf-8"))
    return reasoner


def test_dsfo_consistency_and_satisfiability(populated_reasoner: OntologyReasoner):
    """Verify that all DSF-O classes are logically satisfiable without concept collapse."""
    res = populated_reasoner.check_consistency()
    assert res.is_consistent is True
    assert len(res.unsatisfiable_classes) == 0
    assert res.total_classes >= 75


def test_dsfo_continuant_subsumption(populated_reasoner: OntologyReasoner):
    """Verify that DSF-O physical and digital artifacts descend from BFO Material/GenericallyDependent."""
    # Material entities (bfo:0000040)
    assert populated_reasoner.is_subclass_of("dsfo:CodeRepository", "bfo:0000040") is True
    assert populated_reasoner.is_subclass_of("dsfo:CodeRepository", "cco:Artifact") is True

    assert populated_reasoner.is_subclass_of("dsfo:SourceFile", "bfo:0000040") is True
    assert populated_reasoner.is_subclass_of("dsfo:SourceFile", "cco:InformationBearingArtifact") is True

    # Generically dependent continuants (bfo:0000031)
    assert populated_reasoner.is_subclass_of("dsfo:ASTSyntaxNode", "bfo:0000031") is True
    assert populated_reasoner.is_subclass_of("dsfo:ASTSyntaxNode", "cco:InformationContentEntity") is True

    assert populated_reasoner.is_subclass_of("dsfo:DarkIRManifest", "cco:DirectiveInformationContentEntity") is True

    # Agents
    assert populated_reasoner.is_subclass_of("dsfo:AutonomousAgent", "cco:AutonomousSoftwareAgent") is True
    assert populated_reasoner.is_subclass_of("dsfo:SwarmWorker", "dsfo:AutonomousAgent") is True

    # Pluggable Substrate Roles (bfo:0000023)
    assert populated_reasoner.is_subclass_of("dsfo:SubstrateRole", "bfo:0000023") is True
    assert populated_reasoner.is_subclass_of("dsfo:CognitiveRouterRole", "dsfo:SubstrateRole") is True
    assert populated_reasoner.is_subclass_of("dsfo:FormalLogicVerifierRole", "dsfo:SubstrateRole") is True


def test_dsfo_occurrent_and_quality_subsumption(populated_reasoner: OntologyReasoner):
    """Verify that DSF-O processes, events, and qualities descend from appropriate BFO/CCO roots."""
    # Processes (bfo:0000015)
    assert populated_reasoner.is_subclass_of("dsfo:SoftwareCompilationProcess", "bfo:0000015") is True
    assert populated_reasoner.is_subclass_of("dsfo:TestSuiteExecution", "cco:TestingProcess") is True
    assert populated_reasoner.is_subclass_of("dsfo:WaveTaskExecution", "cco:AutomatedProcess") is True

    # Process Boundaries (bfo:0000035)
    assert populated_reasoner.is_subclass_of("dsfo:GitCommitEvent", "bfo:0000035") is True
    assert populated_reasoner.is_subclass_of("dsfo:ReleaseCutEvent", "bfo:0000035") is True

    # Qualities & Defects (bfo:0000019)
    assert populated_reasoner.is_subclass_of("dsfo:SecurityVulnerability", "cco:DefectQuality") is True
    assert populated_reasoner.is_subclass_of("dsfo:ComplexityViolation", "cco:CodeComplexityQuality") is True
    assert populated_reasoner.is_subclass_of("dsfo:TestCoverageQuality", "cco:ReliabilityQuality") is True


def test_dsfo_inverse_properties_complete():
    """Verify that all object properties declared in DSF-O have explicit inverse pairs."""
    content = Path("ontology/tier3_dsf_o.ttl").read_text(encoding="utf-8")
    inverse_pairs = [
        ("dsfo:containsFile", "dsfo:fileInRepository"),
        ("dsfo:hasPartNode", "dsfo:nodePartOf"),
        ("dsfo:executesProcess", "dsfo:executedBy"),
        ("dsfo:hasDefect", "dsfo:defectOf"),
        ("dsfo:hasAttribution", "dsfo:attributedTo"),
        ("dsfo:bearsRole", "dsfo:roleOf"),
    ]
    for prop1, prop2 in inverse_pairs:
        assert f"owl:inverseOf {prop2}" in content or f"owl:inverseOf {prop1}" in content


def test_complexity_budget_and_decomposition():
    """Assert strict adherence to <= 250 LOC complexity budget across modularized ontology code."""
    ontology_py = Path("src/darkos/control/ontology.py")
    ontofire_bridge_py = Path("src/darkos/control/ontofire_bridge.py")

    assert ontology_py.is_file()
    assert ontofire_bridge_py.is_file()

    loc_ontology = len(ontology_py.read_text(encoding="utf-8").splitlines())
    loc_bridge = len(ontofire_bridge_py.read_text(encoding="utf-8").splitlines())

    assert loc_ontology <= 250, f"ontology.py exceeds 250 LOC: {loc_ontology}"
    assert loc_bridge <= 250, f"ontofire_bridge.py exceeds 250 LOC: {loc_bridge}"

    # Verify re-export compatibility
    assert OntoFireBridge is ReexportedBridge


def test_component_schema_generation_dsfo_alignment():
    """Verify that generated Tier 4 component schemas include DSF-O types."""
    ttl = generate_component_schema_ttl(
        repo_name="test_repo",
        stratum_tier=PosetStratum.INFRASTRUCTURE,
        capabilities=[{"id": "CAP-TEST", "name": "Test Capability"}],
    )
    assert "@prefix dsfo: <https://darkos.org/ontology/dsfo#> ." in ttl
    assert "dsfo:CodeRepository" in ttl
    assert "dsfo:AutonomousAgent" in ttl
