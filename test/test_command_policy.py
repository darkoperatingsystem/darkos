"""Tests for the untrusted command policy (docs/ARCHITECTURE_REVIEW.md P0.1)."""

import sys
from pathlib import Path

import pytest

from darkos.control.command_policy import (
    DEFAULT_ALLOWED_PROGRAMS,
    CommandPolicyError,
    parse_command,
    run_argv,
)


def test_default_allowlist_is_pytest_only():
    assert DEFAULT_ALLOWED_PROGRAMS == frozenset({"pytest"})


def test_parse_simple_command():
    assert parse_command("pytest tests/ -q") == ["pytest", "tests/", "-q"]


def test_parse_keeps_quoted_arguments_together():
    assert parse_command("pytest -k 'alpha and beta'") == ["pytest", "-k", "alpha and beta"]


@pytest.mark.parametrize("raw", ["", "   "])
def test_empty_command_rejected(raw):
    with pytest.raises(CommandPolicyError, match="Empty command"):
        parse_command(raw)


def test_unbalanced_quotes_rejected():
    with pytest.raises(CommandPolicyError, match="Unparseable"):
        parse_command("pytest 'unterminated")


@pytest.mark.parametrize("raw", ["rm -rf /", "bash -c 'id'", "curl http://x", "python -c 'print(1)'"])
def test_program_not_in_allowlist_rejected(raw):
    with pytest.raises(CommandPolicyError, match="not in the allowlist"):
        parse_command(raw)


@pytest.mark.parametrize("raw", ["./pytest -q", "/usr/bin/pytest -q", "bin/pytest"])
def test_program_given_as_path_rejected(raw):
    with pytest.raises(CommandPolicyError, match="not in the allowlist"):
        parse_command(raw)


@pytest.mark.parametrize(
    "raw",
    ["pytest ; touch x", "pytest && touch x", "pytest | tee x", "pytest > out", "pytest $(touch x)", "pytest `id`"],
)
def test_shell_syntax_rejected(raw):
    with pytest.raises(CommandPolicyError, match="Shell syntax"):
        parse_command(raw)


def test_custom_allowlist():
    assert parse_command("echo hi", allowed_programs={"echo"}) == ["echo", "hi"]
    with pytest.raises(CommandPolicyError):
        parse_command("pytest -q", allowed_programs={"echo"})


def test_run_argv_host_does_not_use_a_shell(tmp_path: Path):
    # Under a shell, ';' would start a second command that creates the marker file.
    code, out, _err = run_argv(["echo", "hi;", "touch", "marker"], cwd=tmp_path)
    assert code == 0
    assert "hi; touch marker" in out
    assert not (tmp_path / "marker").exists()


def test_run_argv_passes_extra_env(tmp_path: Path):
    code, out, _err = run_argv(
        [sys.executable, "-c", "import os; print(os.environ['DARKOS_TEST_VAR'])"],
        cwd=tmp_path,
        extra_env={"DARKOS_TEST_VAR": "value-42"},
    )
    assert code == 0
    assert out.strip() == "value-42"


def test_run_argv_missing_program_returns_127(tmp_path: Path):
    code, _out, err = run_argv(["darkos-no-such-program-xyz"], cwd=tmp_path)
    assert code == 127
    assert "not found" in err


def test_run_argv_timeout_returns_minus_one(tmp_path: Path):
    code, _out, err = run_argv([sys.executable, "-c", "import time; time.sleep(5)"], cwd=tmp_path, timeout=0.5)
    assert code == -1
    assert "Timed out" in err


def test_run_argv_delegates_to_executor(tmp_path: Path):
    calls = []

    class RecordingExecutor:
        def run_command(self, command, cwd, timeout_seconds=30.0, env_overrides=None):
            calls.append((command, Path(cwd), timeout_seconds))
            return {"exit_code": 3, "stdout": "out", "stderr": "err"}

    result = run_argv(["pytest", "-k", "a and b"], cwd=tmp_path, timeout=12.0, executor=RecordingExecutor())
    assert result == (3, "out", "err")
    assert calls == [("pytest -k 'a and b'", tmp_path, 12.0)]
