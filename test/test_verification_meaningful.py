"""G7: verification verdicts reflect parsed pytest counts, 0 collected is a failure,
and red->green evidence is recorded by the safety officer gate."""

import subprocess
from pathlib import Path

from darkos.control.git import GitCommitter
from darkos.control.roles import safety_officer_node

PYTEST_MIXED = (
    "collected 4 items\n"
    "...F\n"
    "=========== short test summary info ===========\n"
    "FAILED test/test_a.py::test_x - assert 1 == 2\n"
    "========== 1 failed, 3 passed in 0.52s =========="
)
PYTEST_ALL_PASS = "collected 4 items\n....\n==== 4 passed in 0.31s ===="
PYTEST_ZERO = "collected 0 items\n\n=============== no tests ran in 0.01s ==============="


class _FakeExecutor:
    def __init__(self, returncode: int, stdout: str):
        self.returncode = returncode
        self.stdout = stdout
        self.commands: list = []

    def run_command(self, command, cwd, **_kw):
        self.commands.append(command)
        return {
            "command": command, "exit_code": self.returncode, "stdout": self.stdout, "stderr": "",
            "duration_seconds": 0.1, "passed": self.returncode == 0, "timed_out": False, "executor": "fake",
        }


def _state(tmp_path: Path, test_results: dict) -> dict:
    return {
        "milestone": "M1", "active_phase": "p", "target_dir": str(tmp_path), "status": "running",
        "command_to_run": "pytest -q", "code_diff": "", "security_verdict": "pending",
        "security_violations": [], "errors": [], "history": [], "test_results": test_results,
    }


def _git(d: Path, *a: str) -> str:
    return subprocess.run(["git", *a], cwd=d, capture_output=True, text=True, check=True).stdout


def test_parser_extracts_counts_from_pytest_summary():
    from darkos.control.verification import parse_pytest_summary

    counts = parse_pytest_summary(PYTEST_MIXED)
    assert counts["passed"] == 3 and counts["failed"] == 1 and counts["collected"] == 4
    assert parse_pytest_summary(PYTEST_ZERO)["collected"] == 0
    assert parse_pytest_summary("no summary here") is None


def test_zero_collected_is_failure_even_with_exit_zero():
    from darkos.control.verification import evaluate_verification

    outcome = evaluate_verification({"exit_code": 0, "passed": True, "stdout": PYTEST_ZERO})
    assert outcome.passed is False
    assert "0 tests collected" in outcome.reason


def test_failed_tests_with_exit_zero_is_failure():
    from darkos.control.verification import evaluate_verification

    outcome = evaluate_verification({"exit_code": 0, "passed": True, "stdout": PYTEST_MIXED})
    assert outcome.passed is False


def test_no_summary_keeps_exit_code_verdict():
    from darkos.control.verification import evaluate_verification

    assert evaluate_verification({"exit_code": 0, "passed": True, "stdout": ""}).passed is True
    assert evaluate_verification({"exit_code": 1, "passed": False, "stdout": ""}).passed is False


def test_journal_reports_parsed_counts_not_fixed_claim(tmp_path):
    results = {"exit_code": 1, "passed": False, "duration_seconds": 0.5, "executor": "subprocess",
               "stdout": PYTEST_MIXED}
    text = GitCommitter.generate_journal_entry(tmp_path, "M1", "p", results).read_text(encoding="utf-8")
    assert "100% assertions satisfied" not in text
    assert "3 passed, 1 failed" in text
    assert "**Verification Verdict:** FAILED" in text


def test_journal_zero_collected_verdict_is_failed(tmp_path):
    results = {"exit_code": 0, "passed": True, "duration_seconds": 0.1, "executor": "subprocess",
               "stdout": PYTEST_ZERO}
    text = GitCommitter.generate_journal_entry(tmp_path, "M1", "p", results).read_text(encoding="utf-8")
    assert "**Verification Verdict:** FAILED" in text
    assert "0 tests collected" in text


def test_commit_message_reports_real_counts(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@t")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "README.md").write_text("x")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "-c", "commit.gpgsign=false", "commit", "-qm", "init")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\n")
    results = {"exit_code": 0, "passed": True, "duration_seconds": 0.3, "executor": "subprocess",
               "stdout": PYTEST_ALL_PASS}
    res = GitCommitter.commit_on_pass(tmp_path, "M1", "p", results)
    assert res.success and res.commit_sha
    assert "4 passed" in res.message


def test_commit_refused_when_zero_tests_collected(tmp_path):
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@t")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "README.md").write_text("x")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "-c", "commit.gpgsign=false", "commit", "-qm", "init")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\n")
    results = {"exit_code": 0, "passed": True, "duration_seconds": 0.1, "executor": "subprocess",
               "stdout": PYTEST_ZERO}
    res = GitCommitter.commit_on_pass(tmp_path, "M1", "p", results)
    assert res.success is False and res.commit_sha is None


def test_safety_officer_zero_collected_fails_gate(tmp_path):
    ex = _FakeExecutor(0, PYTEST_ZERO)
    out = safety_officer_node(_state(tmp_path, {}), executor=ex)
    assert out["test_results"]["passed"] is False


def test_safety_officer_records_red_to_green_evidence(tmp_path):
    before = {"passed": False, "exit_code": 1, "stdout": PYTEST_MIXED}
    ex = _FakeExecutor(0, PYTEST_ALL_PASS)
    out = safety_officer_node(_state(tmp_path, before), executor=ex)
    assert out["test_results"]["passed"] is True
    assert out["test_results"]["red_green"] == {"red_failed": 1, "green_passed": 4, "green_failed": 0}
