"""
Unit & Integration Tests for Phase 65.3: Tier 20 Bounded Invariant Logic (bil/bilz) & clif2OntoLogic Bridge.
Verifies BIL formula validation, domain bound enforcement, CLIF-to-OntoLogic translation, and CLI.
"""

import json
from pathlib import Path
import pytest

from darkos.cli import main
from darkos.control.bil_bridge import BilLogicBridge


def test_bil_check_valid_and_invalid_specifications(tmp_path: Path) -> None:
    """Verifies BilLogicBridge validates balanced BIL formulas and flags contradictions/syntax errors."""
    valid_spec = "(invariant (forall (x Agent) (implies (Active x) (Attested x))))"
    res_ok = BilLogicBridge.check_invariants(valid_spec, max_bound=32)
    assert res_ok["valid"] is True
    assert res_ok["invariants_count"] >= 2
    assert res_ok["max_bound"] == 32

    unbalanced_spec = "(invariant (forall (x Agent) (Active x))"
    res_bad = BilLogicBridge.check_invariants(unbalanced_spec)
    assert res_bad["valid"] is False
    assert any("parenthesis" in e for e in res_bad["errors"])

    unsat_spec = "(assert false)"
    res_unsat = BilLogicBridge.check_invariants(unsat_spec)
    assert res_unsat["valid"] is False
    assert any("Unsatisfiable" in e for e in res_unsat["errors"])

    # File-based check
    spec_file = tmp_path / "domain.bil"
    spec_file.write_text(valid_spec, encoding="utf-8")
    res_file = BilLogicBridge.check_invariants(spec_file, max_bound=16)
    assert res_file["valid"] is True
    assert res_file["source"] == str(spec_file.resolve())


def test_clif_to_ontologic_translation(tmp_path: Path) -> None:
    """Verifies Common Logic (.clif) expressions translate cleanly to OntoLogic (.logic) syntax."""
    clif_sample = """
    (cl-text BfoContinuantAxioms
      (cl-comment 'Continuant disjointness axiom')
      (forall (x) (if (IndependentContinuant x) (Continuant x)))
      (forall (x y) (if (bearerOf x y) (IndependentContinuant x)))
    )
    """
    out_file = tmp_path / "translated.logic"
    res = BilLogicBridge.translate_clif_to_ontologic(clif_sample, output_path=out_file)
    assert res["success"] is True
    assert res["module_name"] == "BfoContinuantAxioms"
    assert res["axioms_translated"] == 2
    assert out_file.is_file()
    logic_text = out_file.read_text(encoding="utf-8")
    assert "Ontology BfoContinuantAxioms {" in logic_text
    assert "Axiom clif_axiom_1:" in logic_text


def test_cli_darkos_ontology_bil_commands(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Verifies `darkos ontology bil [status|check|translate]` CLI subcommands."""
    ret_st = main(["ontology", "bil", "status", "--json"])
    assert ret_st == 0
    st_data = json.loads(capsys.readouterr().out)
    assert "bil_checkout_present" in st_data
    assert "clif2ontologic_present" in st_data

    ret_chk = main([
        "ontology", "bil", "check",
        "(invariant (forall (n Node) (Compliant n)))",
        "--bound", "24", "--json",
    ])
    assert ret_chk == 0
    chk_data = json.loads(capsys.readouterr().out)
    assert chk_data["valid"] is True
    assert chk_data["max_bound"] == 24

    clif_file = tmp_path / "sample.clif"
    clif_file.write_text("(cl-text SampleOnto (forall (a) (Agent a)))", encoding="utf-8")
    out_logic = tmp_path / "sample.logic"
    ret_tr = main([
        "ontology", "bil", "translate",
        str(clif_file), "-o", str(out_logic), "--json",
    ])
    assert ret_tr == 0
    tr_data = json.loads(capsys.readouterr().out)
    assert tr_data["success"] is True
    assert out_logic.is_file()
