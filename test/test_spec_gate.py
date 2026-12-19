"""Tests for Phase 1 SpecGate ingestion, ambiguity scoring, and SMT verification."""

from pathlib import Path
from unittest.mock import MagicMock

from darkos.control.intent_compiler import IntentTranspiler
from darkos.control.spec_gate import AmbiguityFinding, SpecDocument, SpecGate


def _write_repo_planning(repo: Path, intent_body: str, state_body: str = "") -> None:
    planning = repo / ".planning"
    planning.mkdir(parents=True, exist_ok=True)
    (planning / "INTENT.md").write_text(intent_body, encoding="utf-8")
    if state_body:
        (planning / "STATE.md").write_text(state_body, encoding="utf-8")


CRISP_INTENT = """# Intent

## 1. Problem Statement
Implement `src/darkos/control/spec_gate.py` to validate specs before synthesis.

## 5. Quantitative Acceptance Criteria
- [ ] `src/darkos/control/spec_gate.py` must return `ambiguity_score <= 0.25` for crisp specs.
- [ ] `uv run pytest test/test_spec_gate.py -q` passes with exit code 0.

## 6. Non-Goals
- Do not modify `src/darkos/control/roles.py` in Phase 1.
"""

AMBIGUOUS_INTENT = """# Intent

## 1. Problem Statement
Build something nice TBD.

## 5. Quantitative Acceptance Criteria
- [ ] Make it good
"""


def test_ambiguous_intent_halts_and_skips_transpiler(tmp_path: Path) -> None:
    _write_repo_planning(
        tmp_path,
        AMBIGUOUS_INTENT,
        "**Active Milestone:** M2\n**Active Phase:** Phase 1\n",
    )
    mock_transpiler = MagicMock(spec=IntentTranspiler)
    mock_transpiler.infer_domain.return_value = "control-plane"
    mock_transpiler.derive_intent_name.return_value = "BuildSomethingNice"

    gate = SpecGate(ambiguity_threshold=0.25, allow_mock_smt=True, transpiler=mock_transpiler)
    spec = gate.ingest_and_score(tmp_path)

    assert isinstance(spec, SpecDocument)
    assert spec.ambiguity_score > 0.25
    assert any(f.severity == "blocker" for f in spec.findings)

    verified = gate.verify_invariants(spec)
    assert verified.smt_verified is False
    mock_transpiler.compile_and_verify.assert_not_called()


def test_crisp_intent_passes_with_verified_transpiler(tmp_path: Path) -> None:
    _write_repo_planning(
        tmp_path,
        CRISP_INTENT,
        "**Active Milestone:** M3\n**Active Phase:** Phase 1\n",
    )
    mock_transpiler = MagicMock(spec=IntentTranspiler)
    mock_transpiler.infer_domain.return_value = "control-plane"
    mock_transpiler.derive_intent_name.return_value = "ImplementSpecGate"
    mock_transpiler.compile_and_verify.return_value = (
        True,
        'intent "ImplementSpecGate" {}',
        {"is_valid": True, "errors_count": 0},
    )

    gate = SpecGate(ambiguity_threshold=0.25, allow_mock_smt=False, transpiler=mock_transpiler)
    spec = gate.ingest_and_score(tmp_path)

    assert spec.milestone == "M3"
    assert spec.phase == "Phase 1"
    assert spec.ambiguity_score <= 0.25
    assert "src/darkos/control/spec_gate.py" in spec.target_paths
    assert len(spec.non_goals) == 1

    verified = gate.verify_invariants(spec)
    assert verified.smt_verified is True
    assert verified.darkir_manifest == 'intent "ImplementSpecGate" {}'
    mock_transpiler.compile_and_verify.assert_called_once()


def test_transpiler_failure_fails_closed(tmp_path: Path) -> None:
    _write_repo_planning(tmp_path, CRISP_INTENT)
    mock_bridge = MagicMock()
    mock_bridge.is_available.return_value = True

    mock_transpiler = MagicMock(spec=IntentTranspiler)
    mock_transpiler.bridge = mock_bridge
    mock_transpiler.infer_domain.return_value = "control-plane"
    mock_transpiler.derive_intent_name.return_value = "ImplementSpecGate"
    mock_transpiler.compile_and_verify.return_value = (
        False,
        'intent "ImplementSpecGate" {}',
        {"is_valid": False, "error": "SMT invariant violated"},
    )

    gate = SpecGate(ambiguity_threshold=0.25, allow_mock_smt=False, transpiler=mock_transpiler)
    spec = gate.ingest_and_score(tmp_path)
    verified = gate.verify_invariants(spec)

    assert verified.smt_verified is False
    assert any(
        isinstance(f, AmbiguityFinding) and f.severity == "blocker" and "SMT invariant violated" in f.reason
        for f in verified.findings
    )


def test_missing_bridge_allows_mock_only_when_enabled(tmp_path: Path) -> None:
    _write_repo_planning(tmp_path, CRISP_INTENT)
    mock_bridge = MagicMock()
    mock_bridge.is_available.return_value = False

    mock_transpiler = MagicMock(spec=IntentTranspiler)
    mock_transpiler.bridge = mock_bridge
    mock_transpiler.infer_domain.return_value = "control-plane"
    mock_transpiler.derive_intent_name.return_value = "ImplementSpecGate"
    mock_transpiler.compile_and_verify.return_value = (
        False,
        'intent "ImplementSpecGate" {}',
        {"is_valid": False, "error": "darklang binary missing"},
    )

    strict_gate = SpecGate(allow_mock_smt=False, transpiler=mock_transpiler)
    strict_spec = strict_gate.verify_invariants(strict_gate.ingest_and_score(tmp_path))
    assert strict_spec.smt_verified is False

    mock_gate = SpecGate(allow_mock_smt=True, transpiler=mock_transpiler)
    mock_spec = mock_gate.verify_invariants(mock_gate.ingest_and_score(tmp_path))
    assert mock_spec.smt_verified is True
