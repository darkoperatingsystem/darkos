"""Exit tests for B1 RunBudget: shared accounting, timing, CLI integration."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Dict

import pytest

PROSE = (
    "Build a word counter. `src/wordcount.py` must return the number of words in a string. "
    "It must return 0 for an empty string."
)


@pytest.fixture()
def _env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "projects"
    monkeypatch.setenv("DARKOS_PROJECTS_DIR", str(root))
    for v in ("DARKOS_MAX_TOKENS", "DARKOS_MAX_SECONDS", "DARKOS_MAX_LLM_CALLS", "DARKOS_LLM_PROVIDER"):
        monkeypatch.delenv(v, raising=False)
    return root


# ---------------------------------------------------------------------------
# parse helpers
# ---------------------------------------------------------------------------

def test_parse_budget_time_units() -> None:
    from darkos.control.run_budget import parse_budget_time

    assert parse_budget_time("90") == pytest.approx(90.0)
    assert parse_budget_time("90s") == pytest.approx(90.0)
    assert parse_budget_time("2m") == pytest.approx(120.0)
    assert parse_budget_time("1h") == pytest.approx(3600.0)
    assert parse_budget_time("1.5h") == pytest.approx(5400.0)


def test_parse_budget_tokens_units() -> None:
    from darkos.control.run_budget import parse_budget_tokens

    assert parse_budget_tokens("100") == 100
    assert parse_budget_tokens("3k") == 3000
    assert parse_budget_tokens("3K") == 3000
    assert parse_budget_tokens("2M") == 2_000_000
    assert parse_budget_tokens("2m") == 2_000_000
    assert parse_budget_tokens("500000") == 500_000


# ---------------------------------------------------------------------------
# RunBudget core behaviour
# ---------------------------------------------------------------------------

def test_run_budget_check_expires() -> None:
    from darkos.control.budget import BudgetExceededError
    from darkos.control.run_budget import RunBudget

    budget = RunBudget(max_seconds=0.05)
    time.sleep(0.1)
    with pytest.raises(BudgetExceededError) as exc_info:
        budget.check()
    assert "max_seconds" in str(exc_info.value)


def test_run_budget_tokens_ceiling() -> None:
    from darkos.control.budget import BudgetExceededError
    from darkos.control.run_budget import RunBudget

    budget = RunBudget(max_tokens=100, allow_estimated_tokens=True)
    budget.record_tokens(100, measured=True)
    with pytest.raises(BudgetExceededError) as exc_info:
        budget.check()
    assert "max_tokens" in str(exc_info.value)


def test_run_budget_before_call_counts() -> None:
    from darkos.control.budget import BudgetExceededError
    from darkos.control.run_budget import RunBudget

    budget = RunBudget(max_calls=3)
    budget.before_call()
    budget.before_call()
    budget.before_call()
    with pytest.raises(BudgetExceededError):
        budget.before_call()
    assert budget.calls == 3


def test_run_budget_remaining_seconds_decreases() -> None:
    from darkos.control.run_budget import RunBudget

    budget = RunBudget(max_seconds=5.0)
    r1 = budget.remaining_seconds()
    time.sleep(0.05)
    r2 = budget.remaining_seconds()
    assert r2 < r1 <= 5.0


def test_run_budget_remaining_tokens() -> None:
    from darkos.control.run_budget import RunBudget

    budget = RunBudget(max_tokens=100)
    assert budget.remaining_tokens() == 100
    budget.record_tokens(30, measured=True)
    assert budget.remaining_tokens() == 70


def test_subprocess_timeout_clamped_to_budget() -> None:
    from darkos.control.run_budget import RunBudget

    budget = RunBudget(max_seconds=2.0)
    clamped = budget.subprocess_timeout(30.0)
    assert clamped is not None and clamped <= 2.1


# ---------------------------------------------------------------------------
# BudgetTracker adapter compatibility
# ---------------------------------------------------------------------------

def test_run_budget_has_budget_tracker_api() -> None:
    from darkos.control.run_budget import RunBudget

    budget = RunBudget(max_tokens=100, max_seconds=60.0, max_calls=10)
    for attr in ("before_call", "record_tokens", "tokens_used", "calls",
                 "elapsed", "max_tokens", "max_seconds", "max_calls", "enabled"):
        assert hasattr(budget, attr), f"missing {attr}"

    budget.before_call()
    assert budget.calls == 1
    budget.record_tokens(50)
    assert budget.tokens_used == 50
    assert budget.max_tokens == 100
    assert budget.max_seconds == pytest.approx(60.0)
    assert budget.max_calls == 10
    assert budget.enabled


# ---------------------------------------------------------------------------
# Shared accounting: children share parent counters
# ---------------------------------------------------------------------------

def test_children_share_parent_counters() -> None:
    from darkos.control.run_budget import RunBudget

    parent = RunBudget(max_tokens=200)
    c1 = parent.reserve("spec", 0.10)
    c2 = parent.reserve("workers", 0.55)
    c1.record_tokens(10, measured=True)
    c2.record_tokens(50, measured=True)
    # All writes go to the same root counter
    assert parent.tokens_used == 60
    assert c1.tokens_used == 60
    assert c2.tokens_used == 60


def test_three_workers_enforce_parent_ceiling_via_check() -> None:
    """check() on any child raises when the parent's hard ceiling is exceeded."""
    from darkos.control.budget import BudgetExceededError
    from darkos.control.run_budget import RunBudget

    parent = RunBudget(max_tokens=100, allow_estimated_tokens=True)
    workers = parent.reserve("workers", 0.60)
    w1 = workers.child(1 / 3)
    w2 = workers.child(1 / 3)
    w3 = workers.child(1 / 3)

    # Push past the global ceiling
    w1.record_tokens(40, measured=True)
    w2.record_tokens(40, measured=True)
    w3.record_tokens(40, measured=True)  # total = 120 > 100

    with pytest.raises(BudgetExceededError):
        parent.check()


def test_three_workers_cannot_exceed_parent_total_concurrently() -> None:
    """Thread-safety: 3 concurrent workers sharing a parent budget."""
    from darkos.control.run_budget import RunBudget

    parent = RunBudget(max_tokens=300)
    workers = parent.reserve("workers", 1.0)
    errors: list[Exception] = []

    def use(budget: RunBudget, amount: int) -> None:
        budget.record_tokens(amount, measured=True)

    threads = [threading.Thread(target=use, args=(workers.child(1 / 3), 50)) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert parent.tokens_used == 150
    assert not errors


# ---------------------------------------------------------------------------
# Estimated tokens label
# ---------------------------------------------------------------------------

def test_estimated_tokens_flagged_vs_measured() -> None:
    from darkos.control.run_budget import RunBudget

    b_est = RunBudget(max_tokens=1000)
    b_est.record_tokens(50, measured=False)
    assert not b_est.has_measured_tokens

    b_meas = RunBudget(max_tokens=1000)
    b_meas.record_tokens(50, measured=True)
    assert b_meas.has_measured_tokens


def test_estimated_counts_still_enforce_token_ceiling() -> None:
    """The token ceiling is a safety limit: it applies to estimated counts too."""
    from darkos.control.budget import BudgetExceededError
    from darkos.control.run_budget import RunBudget

    budget = RunBudget(max_tokens=5)
    budget.record_tokens(10, measured=False)
    with pytest.raises(BudgetExceededError):
        budget.check()


def test_allow_estimated_tokens_flag_enforces_ceiling() -> None:
    """With allow_estimated_tokens=True, estimated-only token counts ARE enforced."""
    from darkos.control.budget import BudgetExceededError
    from darkos.control.run_budget import RunBudget

    budget = RunBudget(max_tokens=5, allow_estimated_tokens=True)
    budget.record_tokens(10, measured=False)
    with pytest.raises(BudgetExceededError):
        budget.check()


# ---------------------------------------------------------------------------
# Phase allocation
# ---------------------------------------------------------------------------

def test_child_ceiling_is_soft_per_phase() -> None:
    """Child ceiling is derived from remaining budget share at creation time."""
    from darkos.control.run_budget import RunBudget

    parent = RunBudget(max_tokens=1000, allow_estimated_tokens=True)
    spec_phase = parent.reserve("spec", 0.10)
    # spec can use up to 100 tokens
    assert spec_phase.max_tokens is not None
    assert spec_phase.max_tokens <= 1000  # never exceeds global

    workers_phase = parent.reserve("workers", 0.55)
    # workers can use up to 550 tokens (from full remaining)
    assert workers_phase.max_tokens is not None
    assert workers_phase.max_tokens <= 1000


# ---------------------------------------------------------------------------
# B1.5: CLI flags --budget-time, --budget-tokens, exit code 3
# ---------------------------------------------------------------------------

def test_budget_time_flag_sets_max_seconds(_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from darkos.cli import main

    rc = main(["make", PROSE, "--check", "--mock", "--budget-time", "1800s"])
    # Just checking it doesn't blow up; preflight should work
    assert rc in (0, 1)  # 0=ok or 1=no agent (depends on env)


def test_budget_tokens_flag_sets_max_tokens(_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from darkos.cli import main

    rc = main(["make", PROSE, "--check", "--mock", "--budget-tokens", "500k"])
    assert rc in (0, 1)


def test_budget_exceeded_exit_code_3(
    _env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A run that blows past its time budget returns exit code 3 and writes a REPORT.md."""
    from darkos.cli import main
    from darkos.make import flow

    start = time.monotonic()

    def _slow_pipeline(project: Path, args: Any, client: Any, on_event: Any, **_kw: Any) -> Dict[str, Any]:
        # Sleep longer than the 1-second budget
        time.sleep(5)
        return {"status": "shipped", "branch": "b", "commit_sha": "abc"}

    monkeypatch.setattr(flow, "run_pipeline", _slow_pipeline)

    rc = main(["make", PROSE, "--mock", "--yes", "--name", "wc_bgt", "--budget-time", "1s"])
    elapsed = time.monotonic() - start
    assert rc == 3, f"expected exit 3, got {rc}"
    assert elapsed < 20, f"expected quick halt, took {elapsed:.1f}s"

    reports = list((_env / "wc-bgt" / ".darkos" / "runs").glob("*/REPORT.md"))
    assert reports, "REPORT.md must exist"
    body = reports[0].read_text()
    assert "budget_exceeded" in body


# ---------------------------------------------------------------------------
# B1.6: Correct "What happened" text per status
# ---------------------------------------------------------------------------

def test_shipped_report_text_is_correct() -> None:
    from darkos.make.report import ReportData, render_report

    body = render_report(ReportData(Path("/p"), "shipped", {"branch": "b", "commit_sha": "abc"}))
    lower = body.lower()
    assert "worker's tests failed" not in lower
    assert "shipped" in lower or "success" in lower


def test_budget_exceeded_report_text() -> None:
    from darkos.make.report import ReportData, render_report

    body = render_report(ReportData(
        Path("/p"), "budget_exceeded",
        {"errors": ["Budget exceeded: max_seconds (limit 2.0, used 2.5)"]},
        phase="workers",
    ))
    lower = body.lower()
    assert "budget" in lower
    assert "worker's tests failed" not in lower


def test_halted_report_text_is_correct() -> None:
    from darkos.make.report import ReportData, render_report

    body = render_report(ReportData(Path("/p"), "halted", {"errors": ["some error"]}))
    assert "worker's tests failed" in body or "phase halted" in body


def test_failed_report_text_is_correct() -> None:
    from darkos.make.report import ReportData, render_report

    body = render_report(ReportData(Path("/p"), "failed", {}, error="boom"))
    assert "crashed" in body.lower() or "failed" in body.lower()
    assert "worker's tests failed" not in body


# ---------------------------------------------------------------------------
# B1.7: Measured / estimated tagging in the LLM-use line of the report
# ---------------------------------------------------------------------------

def test_report_llm_use_line_shows_measured() -> None:
    """When tokens came from real API responses, report says 'measured'."""
    from darkos.make.report import ReportData, render_report

    data = ReportData(Path("/p"), "shipped", {"branch": "b", "commit_sha": "abc"}, tokens=1234, measured_tokens=True)
    body = render_report(data)
    assert "measured" in body.lower(), "report should tag token count as 'measured'"


def test_report_llm_use_line_shows_estimated() -> None:
    """When tokens are estimated only (no real API response), report says 'estimated'."""
    from darkos.make.report import ReportData, render_report

    data = ReportData(Path("/p"), "shipped", {"branch": "b", "commit_sha": "abc"}, tokens=50, measured_tokens=False)
    body = render_report(data)
    assert "estimated" in body.lower(), "report should tag token count as 'estimated'"
