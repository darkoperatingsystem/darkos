"""P1.2: isolation fails closed; no silent downgrade from sandbox to host shell."""

from pathlib import Path
from unittest.mock import patch

import pytest

from darkos.control.cvm import CVMExecutor
from darkos.control.executor import (
    ALLOW_HOST_EXEC_ENV,
    ExecutorFactory,
    IsolationUnavailable,
    SubprocessExecutor,
    TrustedHostCommand,
    host_exec_allowed,
)
from darkos.control.roles import safety_officer_node


def _no_sandbox():
    return patch("darkos.isolation.cvm.CVMExecutor.is_available", return_value=False)


def test_auto_without_sandbox_raises(monkeypatch):
    monkeypatch.delenv(ALLOW_HOST_EXEC_ENV, raising=False)
    with _no_sandbox(), pytest.raises(IsolationUnavailable) as exc:
        ExecutorFactory.get_executor("auto")
    assert ALLOW_HOST_EXEC_ENV in str(exc.value)
    assert "allow_host=True" in str(exc.value)


def test_auto_without_sandbox_allow_host(monkeypatch):
    monkeypatch.delenv(ALLOW_HOST_EXEC_ENV, raising=False)
    with _no_sandbox():
        assert isinstance(ExecutorFactory.get_executor("auto", allow_host=True), SubprocessExecutor)


def test_auto_env_opt_in(monkeypatch):
    monkeypatch.setenv(ALLOW_HOST_EXEC_ENV, "1")
    assert host_exec_allowed() is True
    with _no_sandbox():
        assert isinstance(ExecutorFactory.get_executor("auto"), SubprocessExecutor)
    monkeypatch.setenv(ALLOW_HOST_EXEC_ENV, "0")
    assert host_exec_allowed() is False


def test_explicit_host_kind_allowed(monkeypatch):
    monkeypatch.delenv(ALLOW_HOST_EXEC_ENV, raising=False)
    assert isinstance(ExecutorFactory.get_executor("host"), SubprocessExecutor)


def test_cvm_defaults_no_fallback(tmp_path: Path):
    assert CVMExecutor().fallback_on_error is False
    assert ExecutorFactory.get_executor("docker").fallback_on_error is False
    cvm = CVMExecutor(container_runtime="definitely-not-a-runtime")
    res = cvm.run_command("pytest", cwd=tmp_path)
    assert res["passed"] is False
    assert res["executor"] == "cvm"
    assert "not found" in res["stderr"]


def test_roles_without_executor_fails_closed(monkeypatch, tmp_path: Path, host_executor):
    monkeypatch.delenv(ALLOW_HOST_EXEC_ENV, raising=False)
    state = {"command_to_run": "pytest --version", "code_diff": "", "target_dir": str(tmp_path)}
    with _no_sandbox(), pytest.raises(IsolationUnavailable):
        safety_officer_node(state)
    out = safety_officer_node(state, executor=host_executor)
    assert out["security_verdict"] == "approved"
    assert out["test_results"]["executor"] == "subprocess"


def test_subprocess_rejects_shell_features_unless_trusted(tmp_path: Path, host_executor):
    with pytest.raises(ValueError):
        host_executor.run_command("echo a && echo b", cwd=tmp_path)
    with pytest.raises(ValueError):
        host_executor.run_command("echo $(id)", cwd=tmp_path)
    res = host_executor.run_command(TrustedHostCommand("echo a && echo b"), cwd=tmp_path)
    assert res["passed"] and "a" in res["stdout"] and "b" in res["stdout"]


def test_subprocess_argv_and_plain_str(tmp_path: Path, host_executor):
    assert host_executor.run_command(["echo", "hi;there"], cwd=tmp_path)["stdout"].strip() == "hi;there"
    assert host_executor.run_command("echo plain", cwd=tmp_path)["stdout"].strip() == "plain"
    assert host_executor.run_command("no-such-prog-xyz", cwd=tmp_path)["exit_code"] == 127
