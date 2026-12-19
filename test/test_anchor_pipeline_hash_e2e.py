"""Regression: refine --seal anchors must hash identically in the ship pipeline (no hand-built anchors)."""

from pathlib import Path

from darkos.control.boot_session import DEFAULT_INSTRUCTION, DEFAULT_MILESTONE, DEFAULT_PHASE, resolve_intent
from darkos.control.intent_anchor import load_anchor
from darkos.control.intent_refiner import IntentRefiner
from darkos.control.llm_mock import MockLLMClient
from darkos.control.ship_pipeline import ShipPipeline

INTENT = """# Intent: Calculator Feature

## 1. Problem Statement
Implement `src/calc.py` to provide deterministic arithmetic helpers.

## 5. Quantitative Acceptance Criteria
- [ ] `src/calc.py` must pass all unit tests and return exit code 0.

## 6. Non-Goals
- Do not modify unrelated CLI commands.
"""


def _seal(tmp_path: Path) -> Path:
    (tmp_path / "planning").mkdir()
    (tmp_path / "planning" / "INTENT.md").write_text(INTENT, encoding="utf-8")
    (tmp_path / "planning" / "STATE.md").write_text("**Active Milestone:** Milestone 70\n\n1. [ ] Wire calc helpers into the CLI\n", encoding="utf-8")
    res = IntentRefiner(allow_mock_smt=True).refine(tmp_path, seal=True, headless=True)
    assert res.converged and res.anchor is not None, res.errors
    return tmp_path


def test_sealed_anchor_hash_matches_ship_pipeline_via_boot_resolution(tmp_path: Path) -> None:
    root = _seal(tmp_path)
    anchor = load_anchor(root)
    m, p, instruction, _ = resolve_intent(root, DEFAULT_MILESTONE, DEFAULT_PHASE, DEFAULT_INSTRUCTION)
    state = ShipPipeline(allow_mock_smt=True, llm_client=MockLLMClient(), sign=False).run(root, milestone=m, phase=p, instruction=instruction)
    assert not any("anchor_spec_hash_mismatch" in e for e in state["errors"]), state["errors"]
    assert "Immediate Actions" in instruction  # boot swaps in a synthesized instruction; anchored runs must ignore it
    assert state["spec_hash"] == anchor.spec_hash


def test_tampered_intent_still_halts_anchored_run(tmp_path: Path) -> None:
    root = _seal(tmp_path)
    (root / "planning" / "INTENT.md").write_text(INTENT.replace("deterministic", "arbitrary"), encoding="utf-8")
    state = ShipPipeline(allow_mock_smt=True, llm_client=MockLLMClient(), sign=False).run(root)
    assert state["status"] == "halted" and any("source_intent_sha_mismatch" in e for e in state["errors"])


REGISTER = """### `INTENT-2026-12-01-01`: Calc
- **Status:** `{status}`
- **Problem Framing:** Implement `src/calc.py` for deterministic arithmetic helpers.
- **Acceptance Criteria:**
  - [ ] `src/calc.py` must pass all unit tests and return exit code 0.
- **Non-Goals:**
  - Do not modify unrelated CLI commands.
- **Target Paths:**
  - `src/calc.py`
"""


def test_seal_refuses_unapproved_register_entries(tmp_path: Path) -> None:
    from darkos.control.intent import extract_active_intent_entry
    for status in ("UNAPPROVED", "NOT APPROVED", "PENDING_OPERATOR_REVIEW"):
        repo = tmp_path / status.replace(" ", "_")
        (repo / "planning").mkdir(parents=True)
        (repo / "planning" / "INTENT.md").write_text(REGISTER.format(status=status), encoding="utf-8")
        assert extract_active_intent_entry((repo / "planning" / "INTENT.md").read_text(), approved_only=True) is None
        res = IntentRefiner(allow_mock_smt=True).refine(repo, seal=True, headless=True)
        assert res.anchor is None and any("not APPROVED_GO_AHEAD" in e for e in res.errors)
    ok = tmp_path / "ok"
    (ok / "planning").mkdir(parents=True)
    (ok / "planning" / "INTENT.md").write_text(REGISTER.format(status="APPROVED_GO_AHEAD"), encoding="utf-8")
    assert IntentRefiner(allow_mock_smt=True).refine(ok, seal=True, headless=True).anchor is not None


def test_headless_refuses_generated_clauses_without_accept(tmp_path: Path) -> None:
    (tmp_path / "planning").mkdir()
    (tmp_path / "planning" / "INTENT.md").write_text("# I\n\n## 1. Problem Statement\nImplement `src/calc.py` helpers.\n", encoding="utf-8")
    before = (tmp_path / "planning" / "INTENT.md").read_text()
    res = IntentRefiner(allow_mock_smt=True).refine(tmp_path, seal=True, headless=True)
    assert res.anchor is None and any("--accept-generated" in e for e in res.errors)
    assert (tmp_path / "planning" / "INTENT.md").read_text() == before


def test_verify_anchor_rejects_non_ascii_hash_fields(tmp_path: Path) -> None:
    from dataclasses import replace
    from darkos.control.intent_anchor import verify_anchor
    anchor = _seal(tmp_path) and load_anchor(tmp_path)
    for field, val in (("spec_hash", "h\u00e9llo"), ("anchor_sha256", 5), ("hmac_sha256", "\u00e9")):
        ok, errs = verify_anchor(replace(anchor, **{field: val}))
        assert not ok and errs
