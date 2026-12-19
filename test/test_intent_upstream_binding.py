"""Tests for Phase 69.1 Wave W1 Task T1c: upstream intent register parsing & DarkIR spec binding."""

from dataclasses import dataclass
from pathlib import Path
from typing import Tuple

import pytest

from darkos.control.intent import (
    IntentIngestor,
    IntentRegisterEntry,
    extract_active_intent_entry,
    parse_intent_register,
)
from darkos.control.intent_compiler import IntentTranspiler
from darkos.control.spec_gate import SpecDocument

REPO_ROOT = Path(__file__).resolve().parents[1]
requires_darklang = pytest.mark.native("darklang")

SYNTHETIC_REGISTER_WITH_TRAILING_PENDING = """# Master Intent Register

| Intent ID | Initiative | Sponsor | Status | Go-Ahead Signed | Target Plan |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `INTENT-2026-11-01-01` | Seal Intent Anchor | Human Lead | `APPROVED_GO_AHEAD` | 2026-11-01 | `v2.1.0-anchor` |
| `INTENT-2026-11-02-01` | Unapproved Speculative Rewrite | Human Lead | `PENDING_OPERATOR_REVIEW` | Awaiting Review | `v2.2.0-draft` |

## Active Intent Details

### `INTENT-2026-11-01-01`: Seal Intent Anchor
- **Raw User Spark:** "Seal planning/INTENT.md into a deterministic anchor."
- **Problem Framing:** Implement canonical SHA-256 sealing in `src/darkos/control/intent_anchor.py`.
- **Go-Ahead Authorization:** `[ APPROVED_FOR_AUTONOMOUS_EXECUTION ]`
- **Assigned Swarm:** Dark Factory Commander
- **Target Paths:** `src/darkos/control/intent_anchor.py`, `test/test_intent_anchor.py`
- **Non-Goals:**
  - Do not modify `src/darkos/evolve/gate_lock.py`
  - Do not alter `.github/workflows/`
- **Acceptance Criteria:**
  - [ ] `uv run pytest test/test_intent_anchor.py -q` passes with exit code 0
  - [ ] `src/darkos/control/intent_anchor.py` remains <= 190 LOC

| `INTENT-2026-11-02-01` | Unapproved Speculative Rewrite | Human Lead | `PENDING_OPERATOR_REVIEW` | Awaiting Review | `v2.2.0-draft` |

### `INTENT-2026-11-02-01`: Unapproved Speculative Rewrite
- **Raw User Spark:** "Draft idea only, do not run yet."
- **Problem Framing:** Hold until human approval is signed.
- **Go-Ahead Authorization:** `[ PENDING_OPERATOR_REVIEW - DO NOT EXECUTE WITHOUT EXPLICIT APPROVAL ]`
"""

SYNTHETIC_REGISTER_SUBHEADINGS = """# Master Intent Register

### `INTENT-2026-11-10-01`: Subheading Grammar Entry
- **Raw User Spark:** "Verify subheading lists."
- **Problem Framing:** Support subheadings for optional fields in register entries.
- **Status:** `APPROVED_GO_AHEAD`

#### Target Paths
- `src/darkos/control/intent.py`
- `src/darkos/control/intent_compiler.py`

#### Non-Goals
- Do not touch `src/darkos/isolation/runtime.py`

#### Acceptance Criteria
- [ ] `src/darkos/control/intent.py` remains <= 230 LOC
- [ ] `src/darkos/control/intent_compiler.py` remains <= 235 LOC
"""

NUMBERED_INTENT = """# Intent Record

## 1. Problem Statement
Implement deterministic scheduler verification in `src/darkos/control/poset.py`.

## 5. Quantitative Acceptance Criteria
- [ ] `uv run pytest test/test_poset.py -q` exits 0
"""


@dataclass(frozen=True)
class _MockReq:
    req_id: str
    text: str


@dataclass(frozen=True)
class _MockNonGoal:
    ng_id: str
    text: str
    forbidden_paths: Tuple[str, ...] = ()


@dataclass(frozen=True)
class _MockRichSpec:
    domain: str
    requirements: Tuple[_MockReq, ...]
    non_goals: Tuple[_MockNonGoal, ...]


def test_parse_real_repo_intent_register() -> None:
    """Real planning/INTENT.md parses cleanly with interleaved tables and statuses."""
    intent_text = (REPO_ROOT / "planning" / "INTENT.md").read_text(encoding="utf-8")
    entries = parse_intent_register(intent_text)
    by_id = {e.intent_id: e for e in entries}

    assert len(entries) >= 10
    assert "INTENT-2026-03-14-04" in by_id
    assert "INTENT-2026-09-14-01" in by_id
    assert "INTENT-2026-09-15-02" in by_id
    assert "INTENT-2026-09-15-03" in by_id

    # Interleaved table row after INTENT-2026-03-14-04 must not bleed into its fields
    e04 = by_id["INTENT-2026-03-14-04"]
    assert e04.status == "APPROVED_GO_AHEAD"
    assert "INTENT-2026-09-14-01" not in e04.assigned_swarm
    assert "bootstrap" in e04.raw_user_spark.lower()
    assert "bootstrap_repo.sh" in e04.problem_framing

    # Pending vs Approved status fidelity
    pending = by_id["INTENT-2026-09-15-02"]
    assert pending.status == "PENDING_OPERATOR_REVIEW"
    assert "PENDING_OPERATOR_REVIEW" in pending.go_ahead_authorization

    approved = by_id["INTENT-2026-09-15-03"]
    assert approved.status == "APPROVED_GO_AHEAD"
    assert "APPROVED_FOR_AUTONOMOUS_EXECUTION" in approved.go_ahead_authorization
    assert "Milestones 35, 36, and 37" in approved.problem_framing

    active = extract_active_intent_entry(intent_text)
    assert active is not None
    assert active.intent_id == "INTENT-2026-09-15-03"

    ctx = IntentIngestor.extract_active_intent(REPO_ROOT)
    assert "Milestones 35, 36, and 37" in ctx.problem_statement


def test_extract_active_skips_trailing_pending_and_parses_optional_fields(tmp_path: Path) -> None:
    """Trailing PENDING_OPERATOR_REVIEW entry is skipped in favor of latest APPROVED_GO_AHEAD."""
    entries = parse_intent_register(SYNTHETIC_REGISTER_WITH_TRAILING_PENDING)
    assert [e.intent_id for e in entries] == ["INTENT-2026-11-01-01", "INTENT-2026-11-02-01"]

    active = extract_active_intent_entry(SYNTHETIC_REGISTER_WITH_TRAILING_PENDING)
    assert isinstance(active, IntentRegisterEntry)
    assert active.intent_id == "INTENT-2026-11-01-01"
    assert active.status == "APPROVED_GO_AHEAD"
    assert active.target_paths == ["src/darkos/control/intent_anchor.py", "test/test_intent_anchor.py"]
    assert active.non_goals == [
        "Do not modify `src/darkos/evolve/gate_lock.py`",
        "Do not alter `.github/workflows/`",
    ]
    assert len(active.acceptance_criteria) == 2
    assert active.to_dict()["intent_id"] == "INTENT-2026-11-01-01"

    planning = tmp_path / "planning"
    planning.mkdir()
    (planning / "INTENT.md").write_text(SYNTHETIC_REGISTER_WITH_TRAILING_PENDING, encoding="utf-8")
    ctx = IntentIngestor.extract_active_intent(tmp_path)
    assert "canonical SHA-256 sealing" in ctx.problem_statement
    assert len(ctx.acceptance_criteria) == 2
    assert "intent_anchor.py" in ctx.acceptance_criteria[0]


def test_register_subheading_format_and_only_pending_fallback() -> None:
    """Optional #### subheadings parse cleanly, and pending-only registers fall back deterministically."""
    entry = extract_active_intent_entry(SYNTHETIC_REGISTER_SUBHEADINGS)
    assert entry is not None
    assert entry.intent_id == "INTENT-2026-11-10-01"
    assert entry.target_paths == ["src/darkos/control/intent.py", "src/darkos/control/intent_compiler.py"]
    assert entry.non_goals == ["Do not touch `src/darkos/isolation/runtime.py`"]
    assert len(entry.acceptance_criteria) == 2

    pending_only = (
        "### `INTENT-2026-11-12-01`: Only Pending\n"
        "- **Problem Framing:** Awaiting review.\n"
        "- **Go-Ahead Authorization:** `[ PENDING_OPERATOR_REVIEW ]`\n"
    )
    fallback = extract_active_intent_entry(pending_only)
    assert fallback is not None
    assert fallback.intent_id == "INTENT-2026-11-12-01"
    assert fallback.status == "PENDING_OPERATOR_REVIEW"


def test_numbered_format_backward_compatibility(tmp_path: Path) -> None:
    """Numbered ## 1. / ## 5. INTENT.md continues to work with zero regression."""
    assert parse_intent_register(NUMBERED_INTENT) == []
    assert extract_active_intent_entry(NUMBERED_INTENT) is None

    planning = tmp_path / "planning"
    planning.mkdir()
    (planning / "INTENT.md").write_text(NUMBERED_INTENT, encoding="utf-8")
    ctx = IntentIngestor.extract_active_intent(tmp_path)
    assert "deterministic scheduler verification" in ctx.problem_statement
    assert ctx.acceptance_criteria == ["`uv run pytest test/test_poset.py -q` exits 0"]


def test_transpile_to_darkir_spec_document_assertions_and_non_goals() -> None:
    """transpile_to_darkir(..., spec=spec) emits deterministic REQ-* and NG-* / forbidden_path invariants."""
    transpiler = IntentTranspiler()
    spec = SpecDocument(
        milestone="M6",
        phase="Phase 69.1",
        domain="control-plane",
        intent_name="RedThreadBinding",
        problem_statement="Bind upstream spec clauses into DarkIR.",
        acceptance_criteria=[
            "src/darkos/control/intent.py parses planning/INTENT.md register grammar",
            "src/darkos/control/intent_compiler.py emits deterministic REQ and NG assertions",
        ],
        target_paths=["src/darkos/control/intent.py", "src/darkos/control/intent_compiler.py"],
        non_goals=[
            "Do not modify `src/darkos/control/roles.py` or `.github/workflows/`",
            "Do not use read/write locks or http://example.com calls",
        ],
    )

    baseline = transpiler.transpile_to_darkir("Bind upstream spec clauses")
    assert "assert req." not in baseline
    assert "assert non_goal." not in baseline

    bound_a = transpiler.transpile_to_darkir("Bind upstream spec clauses", spec=spec)
    bound_b = transpiler.transpile_to_darkir("Bind upstream spec clauses", spec=spec)
    assert bound_a == bound_b  # deterministic

    assert 'repo: "darkos://ecosystem/control-plane/target"' in bound_a
    req1_pos = bound_a.index("assert req.REQ_001 == satisfied")
    req2_pos = bound_a.index("assert req.REQ_002 == satisfied")
    ng1_pos = bound_a.index("assert non_goal.NG_001 == forbidden")
    fp1_pos = bound_a.index('assert forbidden_path.NG_001 != "src/darkos/control/roles.py"')
    fp2_pos = bound_a.index('assert forbidden_path.NG_001 != ".github/workflows/"')
    ng2_pos = bound_a.index("assert non_goal.NG_002 == forbidden")
    assert req1_pos < req2_pos < ng1_pos < fp1_pos < fp2_pos < ng2_pos

    # Non-path slashes like read/write and URLs must not produce bogus forbidden_path predicates
    assert '!= "read/write"' not in bound_a
    assert '!= "http://example.com"' not in bound_a


def test_transpile_to_darkir_extracts_explicit_string_clause_ids() -> None:
    """Plain-string REQ-\\d+ / NG-\\d+ prefixes are preserved in DarkIR identifiers with deterministic fallback."""
    transpiler = IntentTranspiler()
    spec = SpecDocument(
        milestone="M6",
        phase="Phase 69.1",
        domain="control-plane",
        intent_name="ExplicitStringIDs",
        problem_statement="Preserve explicit REQ and NG IDs from plain-string clauses.",
        acceptance_criteria=[
            "REQ-010: Preserve explicit non-sequential requirement ID",
            "Fallback positional requirement without explicit prefix",
            "[REQ-020] Bracketed requirement ID also preserved",
        ],
        target_paths=["src/darkos/control/intent_compiler.py"],
        non_goals=[
            "NG-007: Do not modify `src/darkos/evolve/gate_lock.py`",
            "Fallback positional non-goal without prefix",
        ],
    )

    darkir = transpiler.transpile_to_darkir("Preserve explicit clause IDs", spec=spec)
    assert "assert req.REQ_010 == satisfied // Preserve explicit non-sequential requirement ID" in darkir
    assert "assert req.REQ_002 == satisfied // Fallback positional requirement without explicit prefix" in darkir
    assert "assert req.REQ_020 == satisfied // Bracketed requirement ID also preserved" in darkir
    assert "assert req.REQ_001 ==" not in darkir
    assert "assert non_goal.NG_007 == forbidden // Do not modify `src/darkos/evolve/gate_lock.py`" in darkir
    assert 'assert forbidden_path.NG_007 != "src/darkos/evolve/gate_lock.py"' in darkir
    assert "assert non_goal.NG_002 == forbidden // Fallback positional non-goal without prefix" in darkir
    assert "assert non_goal.NG_001 ==" not in darkir


def test_register_nested_bold_bullets_stray_h3_and_trailing_table_spaces() -> None:
    """Nested bold bullets stay in active_list, stray ### stops bleed, and trailing table spaces parse cleanly."""
    register = (
        "| `INTENT-2026-11-20-01` | Hardened Parser | Human Lead | `APPROVED_GO_AHEAD` | 2026-11-20 | `v2.3.0-hardened` |   \n"
        "\n"
        "### `INTENT-2026-11-20-01`: Hardened Parser\n"
        "- **Problem Framing:** Harden register parser edge cases.\n"
        "- **Non-Goals:**\n"
        "  - **Security:** Do not modify `src/darkos/evolve/gate_lock.py`\n"
        "  - **Infra:** Do not alter `.github/workflows/`\n"
        "- **Acceptance Criteria:**\n"
        "  - [ ] Nested bold items remain captured in non_goals\n"
        "\n"
        "### Notes\n"
        "- Stray bullet under non-intent heading must not bleed into acceptance_criteria\n"
    )
    entries = parse_intent_register(register)
    assert len(entries) == 1
    entry = entries[0]
    assert entry.target_plan == "v2.3.0-hardened"
    assert entry.non_goals == [
        "**Security:** Do not modify `src/darkos/evolve/gate_lock.py`",
        "**Infra:** Do not alter `.github/workflows/`",
    ]
    assert entry.acceptance_criteria == ["Nested bold items remain captured in non_goals"]


def test_transpile_to_darkir_duck_typed_clauses_and_secret_scrubbing() -> None:
    """Supports structured RequirementClause/NonGoalClause duck types and scrubs secrets."""
    transpiler = IntentTranspiler()
    rich_spec = _MockRichSpec(
        domain="security-compliance",
        requirements=(
            _MockReq("REQ-010", "Verify key handling without leaking sk-123456789012345678901234"),
        ),
        non_goals=(
            _MockNonGoal(
                "NG-007",
                "Never touch `src/darkos/evolve/gate_lock.py`",
                forbidden_paths=("src/darkos/evolve/gate_lock.py", "src/darkos/isolation/runtime.py"),
            ),
        ),
    )

    darkir = transpiler.transpile_to_darkir("Verify security anchor", spec=rich_spec)
    assert "assert req.REQ_010 == satisfied" in darkir
    assert "sk-123456789012345678901234" not in darkir
    assert "assert non_goal.NG_007 == forbidden" in darkir
    assert darkir.count('assert forbidden_path.NG_007 != "src/darkos/evolve/gate_lock.py"') == 1
    assert 'assert forbidden_path.NG_007 != "src/darkos/isolation/runtime.py"' in darkir


@requires_darklang
def test_compile_and_verify_with_spec_passes_rust_smt_solver() -> None:
    """Spec-bound DarkIR passes native Rust DarkLang SMT verification even with ontology-like prose."""
    transpiler = IntentTranspiler()
    spec = SpecDocument(
        milestone="M6",
        phase="Phase 69.1",
        domain="control-plane",
        intent_name="SpecBoundSMT",
        problem_statement="Verify spec-bound DarkIR compiles cleanly in darklang.",
        acceptance_criteria=[
            "Ensure clauses are disjoint_with unrelated tasks and subclass_of valid contracts",
            "Emit deterministic REQ-002 assertions",
        ],
        target_paths=["src/darkos/control/intent_compiler.py"],
        non_goals=["Do not modify `src/darkos/evolve/gate_lock.py`"],
    )
    is_valid, darkir, report = transpiler.compile_and_verify("Verify spec-bound DarkIR", spec=spec)
    assert is_valid is True, f"SMT check failed: {report}"
    assert report.get("errors_count", 0) == 0
    assert "assert req.REQ_001 == satisfied" in darkir
    assert 'assert forbidden_path.NG_001 != "src/darkos/evolve/gate_lock.py"' in darkir


def test_upstream_binding_loc_budgets() -> None:
    """Enforce Phase 69.1 Task T1c LOC budgets: intent.py <= 230, intent_compiler.py <= 235."""
    intent_loc = len((REPO_ROOT / "src/darkos/control/intent.py").read_text(encoding="utf-8").splitlines())
    compiler_loc = len((REPO_ROOT / "src/darkos/control/intent_compiler.py").read_text(encoding="utf-8").splitlines())
    assert intent_loc <= 230, f"intent.py exceeds 230 LOC: {intent_loc}"
    assert compiler_loc <= 235, f"intent_compiler.py exceeds 235 LOC: {compiler_loc}"
