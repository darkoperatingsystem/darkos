"""Red baseline tests for budget-halt journaling in FactoryRuntime._finalize_session."""

from pathlib import Path

from darkos.isolation.runtime import _finalize_session


def test_finalize_session_writes_journal_on_budget_halt(tmp_path: Path) -> None:
    state = {
        "status": "halted",
        "errors": ["Budget exceeded: max_tokens (limit 500, used 1000)"],
        "test_results": {"passed": False, "exit_code": 1, "duration_seconds": 0.4, "executor": "subprocess"},
        "history": [],
    }
    _finalize_session(state, tmp_path, milestone="M68", active_phase="P-budget")

    journals = sorted((tmp_path / "journal").glob("*.md"))
    assert len(journals) == 1, f"Expected 1 journal entry, found {journals}"
    content = journals[0].read_text(encoding="utf-8")
    assert "Budget exceeded" in content
    assert "max_tokens" in content
    assert state.get("journal_path") == str(journals[0])


def test_finalize_session_does_not_claim_budget_exceeded_on_non_budget_halt(tmp_path: Path) -> None:
    state = {
        "status": "halted",
        "errors": ["Anti-spinning triggered: reached max iterations (4) without completion."],
        "test_results": {"passed": False, "exit_code": 1, "duration_seconds": 0.4, "executor": "subprocess"},
        "history": [],
    }
    _finalize_session(state, tmp_path, milestone="M68", active_phase="P-spin")

    journal_dir = tmp_path / "journal"
    if journal_dir.is_dir():
        for jf in journal_dir.glob("*.md"):
            assert "Budget exceeded" not in jf.read_text(encoding="utf-8")
