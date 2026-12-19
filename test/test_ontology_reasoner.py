"""
Unit & Integration Tests for In-Process Description Logic Reasoner & SMT Co-Solver Bridge (Phase 54.2).
Validates subsumption closure, cycle detection, disjointness checking, and SMT invariants.
"""

import json
import pytest
from unittest.mock import patch

from darkos.cli import main
from darkos.ontology.ontology_reasoner import (
    ConsistencyResult,
    OntologicalCycleError,
    OntologyClass,
    OntologyReasoner,
)
from darkos.ontology.ontology_smt import OntologySMTBridge, SMTInvariantReport


def test_subsumption_transitive_closure():
    """Verify transitive subsumption resolution (A ⊑ B ⊑ C ⟹ A ⊑ C)."""
    reasoner = OntologyReasoner()
    reasoner.add_class(OntologyClass(iri="A", subclass_of={"B"}))
    reasoner.add_class(OntologyClass(iri="B", subclass_of={"C"}))
    reasoner.add_class(OntologyClass(iri="C", subclass_of=set()))

    closure = reasoner.compute_subsumption_closure()
    assert "C" in closure["A"]
    assert "B" in closure["A"]
    assert "A" in closure["A"]
    assert reasoner.is_subclass_of("A", "C") is True
    assert reasoner.is_subclass_of("C", "A") is False


def test_cycle_detection_fails_closed():
    """Verify circular subclass loops raise OntologicalCycleError (Inv-Reasoner-01)."""
    reasoner = OntologyReasoner()
    reasoner.add_class(OntologyClass(iri="X", subclass_of={"Y"}))
    reasoner.add_class(OntologyClass(iri="Y", subclass_of={"Z"}))
    reasoner.add_class(OntologyClass(iri="Z", subclass_of={"X"}))

    with pytest.raises(OntologicalCycleError):
        reasoner.compute_subsumption_closure()


def test_disjointness_concept_collapse():
    """Verify that inheriting from disjoint classes marks child unsatisfiable (Inv-Reasoner-02)."""
    reasoner = OntologyReasoner()
    reasoner.add_class(OntologyClass(iri="Continuant", disjoint_with={"Occurrent"}))
    reasoner.add_class(OntologyClass(iri="Occurrent", disjoint_with={"Continuant"}))
    reasoner.add_class(OntologyClass(iri="HybridMonster", subclass_of={"Continuant", "Occurrent"}))

    res = reasoner.check_consistency()
    assert res.is_consistent is False
    assert "HybridMonster" in res.unsatisfiable_classes
    assert any("collapsed to bottom" in v for v in res.violations)


def test_smt_predicate_generation():
    """Verify SMT formula translation and transitivity axioms."""
    reasoner = OntologyReasoner()
    reasoner.add_class(OntologyClass(iri="bfo:Continuant", disjoint_with={"bfo:Occurrent"}))
    reasoner.add_class(OntologyClass(iri="bfo:Occurrent", disjoint_with={"bfo:Continuant"}))

    preds = OntologySMTBridge.generate_smt_predicates(reasoner)
    joined = "\n".join(preds)
    assert "(declare-sort Concept 0)" in joined
    assert "(assert (forall ((x Concept)) (subClassOf x x)))" in joined
    assert "bfo_Continuant" in joined and "bfo_Occurrent" in joined


def test_smt_context_disjointness_detection():
    """Verify SMT evaluation flags manifest entities assigned disjoint types."""
    reasoner = OntologyReasoner()
    reasoner.add_class(OntologyClass(iri="Continuant", disjoint_with={"Occurrent"}))
    reasoner.add_class(OntologyClass(iri="Occurrent", disjoint_with={"Continuant"}))

    contexts = [
        {"name": "valid_agent", "types": ["Continuant"]},
        {"name": "invalid_entity", "types": ["Continuant", "Occurrent"]},
    ]

    report = OntologySMTBridge.evaluate_invariants(reasoner, contexts)
    assert report.all_passed is False
    assert any("invalid_entity" in f["message"] for f in report.failed_invariants)


def test_normative_corpus_reasoning_benchmark():
    """Load normative corpus and benchmark consistency check (< 15 ms)."""
    reasoner = OntologyReasoner()
    total_loaded = reasoner.load_normative_corpus()
    assert total_loaded >= 50

    res = reasoner.check_consistency()
    assert res.is_consistent is True
    assert len(res.unsatisfiable_classes) == 0
    assert res.execution_ms < 15.0

    # Test real BFO subsumption hierarchy
    assert reasoner.is_subclass_of("cco:AutonomousSoftwareAgent", "bfo:0000001") is True
    assert reasoner.is_subclass_of("cco:AutonomousSoftwareAgent", "cco:Agent") is True
    assert reasoner.is_subclass_of("cco:AutonomousSoftwareAgent", "bfo:0000040") is True


def test_cli_reasoner_verify(capsys):
    """Verify 'darkos ontology reasoner verify --json' command."""
    with patch("sys.argv", ["darkos", "ontology", "reasoner", "verify", "--json"]):
        ret = main()
        assert ret == 0
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert data["is_consistent"] is True
        assert data["unsatisfiable_classes"] == 0
        assert data["smt_invariants"]["all_passed"] is True


def test_cli_reasoner_subsumption(capsys):
    """Verify 'darkos ontology reasoner subsumption' command."""
    with patch("sys.argv", [
        "darkos", "ontology", "reasoner", "subsumption",
        "cco:AutonomousSoftwareAgent", "bfo:0000001", "--json"
    ]):
        ret = main()
        assert ret == 0
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert data["is_subclass"] is True
        assert data["is_disjoint"] is False


@pytest.mark.native("ontologic")
def test_cli_verify_consistency_flag(capsys):
    """Verify 'darkos ontology verify --consistency --json' command."""
    with patch("sys.argv", ["darkos", "ontology", "verify", "--consistency", "--json"]):
        ret = main()
        assert ret == 0
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert data["verified"] is True
        assert data["consistency_check"]["consistent"] is True
