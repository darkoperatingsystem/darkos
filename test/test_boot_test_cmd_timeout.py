"""Tests for `--test-cmd` and `--test-timeout` on `darkos boot` and `FactoryRuntime`."""

import argparse
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Union
from unittest.mock import patch

import pytest

from darkos.cli import build_parser, main
from darkos.commands.boot import BootCommand
from darkos.commands.registry import CommandRegistry
from darkos.control.boot_session import format_banner, run_spec_to_ship
from darkos.control.budget import BudgetTracker
from darkos.control.command_policy import CommandPolicyError
from darkos.control.executor import BaseExecutor, SubprocessExecutor
from darkos.control.intent import IntentContext
from darkos.control.roles import FactoryState, safety_officer_node
from darkos.control.runtime import FactoryRuntime


class _RecordingExecutor(BaseExecutor):
    """Test double capturing command and timeout_seconds passed by safety_officer_node."""

    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []

    def run_command(
        self,
        command: str,
        cwd: Union[Path, str],
        timeout_seconds: float = 30.0,
        env_overrides: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        self.calls.append({"command": command, "cwd": Path(cwd), "timeout_seconds": timeout_seconds})
        return {
            "command": command,
            "exit_code": 0,
            "stdout": "1 passed in 0.01s\n",
            "stderr": "",
            "duration_seconds": 0.01,
            "passed": True,
            "timed_out": False,
            "executor": "recording",
        }


def test_boot_parser_accepts_test_cmd_and_timeout(tmp_path: Path) -> None:
    parser = build_parser(CommandRegistry())

    defaults = parser.parse_args(["boot", str(tmp_path)])
    assert defaults.test_cmd == ""
    assert defaults.test_timeout is None

    parsed = parser.parse_args([
        "boot",
        str(tmp_path),
        "--test-cmd",
        "pytest -q test/test_foo.py",
        "--test-timeout",
        "12.5",
    ])
    assert parsed.test_cmd == "pytest -q test/test_foo.py"
    assert parsed.test_timeout == 12.5


@pytest.mark.parametrize("bad_timeout", ["inf", "-inf", "nan", "0", "-5", "-0.1"])
def test_boot_rejects_invalid_test_timeout(tmp_path: Path, bad_timeout: str, capsys) -> None:
    with patch("darkos.commands.boot.FactoryRuntime") as mock_runtime:
        rc = main([
            "boot",
            str(tmp_path),
            "--mock",
            "--executor",
            "subprocess",
            f"--test-timeout={bad_timeout}",
        ])
    out = capsys.readouterr().out
    assert rc == 1
    assert "--test-timeout" in out
    mock_runtime.assert_not_called()


@pytest.mark.parametrize("raw", ["inf", "-inf", "nan"])
def test_budget_tracker_from_env_rejects_non_finite_seconds(raw: str) -> None:
    with pytest.raises(ValueError, match="finite"):
        BudgetTracker.from_env(env={"DARKOS_MAX_SECONDS": raw})


def test_boot_forwards_test_cmd_and_timeout_to_executor(tmp_path: Path) -> None:
    rec = _RecordingExecutor()
    real_runtime_cls = FactoryRuntime

    def _runtime_with_rec(**kwargs: Any) -> FactoryRuntime:
        kwargs["executor"] = rec
        return real_runtime_cls(**kwargs)

    parser = build_parser(CommandRegistry())
    args = parser.parse_args([
        "boot",
        str(tmp_path),
        "--mock",
        "--executor",
        "subprocess",
        "--test-cmd",
        "pytest -q test/test_only_this.py",
        "--test-timeout",
        "4.5",
    ])
    with patch("darkos.commands.boot.FactoryRuntime", side_effect=_runtime_with_rec):
        rc = BootCommand().execute(args)

    assert rc == 0
    assert len(rec.calls) == 1
    assert rec.calls[0]["command"] == "pytest -q test/test_only_this.py"
    assert rec.calls[0]["timeout_seconds"] == 4.5


def test_safety_officer_node_timeout_forwarding(tmp_path: Path) -> None:
    rec = _RecordingExecutor()
    state_with_timeout: FactoryState = {
        "target_dir": str(tmp_path),
        "command_to_run": "pytest -q",
        "code_diff": "",
        "test_timeout": 7.25,
    }  # type: ignore[typeddict-item]
    res1 = safety_officer_node(state_with_timeout, executor=rec)
    assert res1["security_verdict"] == "approved"
    assert rec.calls[-1]["timeout_seconds"] == 7.25

    state_default: FactoryState = {
        "target_dir": str(tmp_path),
        "command_to_run": "pytest -q",
        "code_diff": "",
    }  # type: ignore[typeddict-item]
    res2 = safety_officer_node(state_default, executor=rec)
    assert res2["security_verdict"] == "approved"
    assert rec.calls[-1]["timeout_seconds"] == 30.0


def test_factory_runtime_scoped_test_cmd_pass_and_timeout_fail(tmp_path: Path) -> None:
    fast_test = tmp_path / "test_fast.py"
    fast_test.write_text("def test_ok():\n    assert 1 + 1 == 2\n", encoding="utf-8")

    rt_pass = FactoryRuntime(
        target_dir=tmp_path,
        max_iterations=1,
        executor=SubprocessExecutor(),
        test_timeout=10.0,
    )
    passed_state = rt_pass.run_sync(
        instruction="Run scoped fast command",
        thread_id="scoped_pass",
        command_to_run='python3 -c "import sys; sys.exit(0)"',
    )
    assert passed_state["status"] == "shipped"
    assert passed_state["test_results"]["passed"] is True
    assert passed_state["test_results"]["timed_out"] is False

    rt_slow = FactoryRuntime(
        target_dir=tmp_path,
        max_iterations=1,
        executor=SubprocessExecutor(),
        test_timeout=0.3,
    )
    t0 = time.monotonic()
    slow_state = rt_slow.run_sync(
        instruction="Run slow command",
        thread_id="scoped_timeout",
        command_to_run='python3 -c "import time; time.sleep(5)"',
    )
    elapsed = time.monotonic() - t0
    assert slow_state["status"] == "halted"
    assert slow_state["test_results"]["timed_out"] is True
    assert slow_state["test_results"]["passed"] is False
    assert elapsed < 3.0, f"Expected timeout near 0.3s, took {elapsed:.2f}s"


@pytest.mark.parametrize("bad_cmd", ["pytest && echo pwned", "pytest ; id", "pytest | cat", "pytest $(whoami)"])
def test_shell_metacharacters_in_test_cmd_rejected(tmp_path: Path, bad_cmd: str) -> None:
    with pytest.raises((CommandPolicyError, ValueError)):
        SubprocessExecutor.run_command(bad_cmd, cwd=tmp_path, timeout_seconds=2.0)

    rt = FactoryRuntime(
        target_dir=tmp_path,
        max_iterations=1,
        executor=SubprocessExecutor(),
        test_timeout=2.0,
    )
    with pytest.raises((CommandPolicyError, ValueError)):
        rt.run_sync(instruction="Reject shell injection", thread_id="shell_reject", command_to_run=bad_cmd)


def test_format_banner_displays_llm_cli_test_cmd_and_timeout(tmp_path: Path) -> None:
    args = argparse.Namespace(
        spec_to_ship=False,
        max_iterations=5,
        mock=False,
        executor="subprocess",
        image="darkos/cvm:latest",
        memory="2g",
        cpus="2.0",
        allow_network=False,
        llm_cli="claude",
        test_cmd="pytest -q test/test_foo.py",
        test_timeout=15.0,
    )
    banner = "\n".join(format_banner(tmp_path, "M28", "Phase 28", "Fix bug", IntentContext(), args))
    assert "  LLM Provider      : cli (claude)" in banner
    assert "  Test Command      : pytest -q test/test_foo.py" in banner
    assert "  Test Timeout      : 15.0s" in banner

    plain_args = argparse.Namespace(
        spec_to_ship=False,
        max_iterations=5,
        mock=True,
        executor="subprocess",
        image="darkos/cvm:latest",
        memory="2g",
        cpus="2.0",
        allow_network=False,
        llm_cli=None,
        test_cmd="",
        test_timeout=None,
    )
    plain_banner = "\n".join(format_banner(tmp_path, "M28", "Phase 28", "Fix bug", IntentContext(), plain_args))
    assert "LLM Provider" not in plain_banner
    assert "Test Command" not in plain_banner
    assert "Test Timeout" not in plain_banner


def test_run_spec_to_ship_forwards_test_cmd_and_timeout_when_supported(tmp_path: Path) -> None:
    captured: Dict[str, Any] = {}

    class _FakeShipPipeline:
        def __init__(
            self,
            ambiguity_threshold: float = 0.25,
            allow_mock_smt: bool = False,
            llm_client: Any = None,
            executor_kind: str = "subprocess",
            budget: Any = None,
            on_event: Any = None,
            test_cmd: str = "",
            test_timeout: Optional[float] = None,
        ) -> None:
            captured["test_cmd"] = test_cmd
            captured["test_timeout"] = test_timeout

        def run(self, target_dir: Path, milestone: str, phase: str, instruction: str) -> Dict[str, Any]:
            return {"status": "shipped"}

    args = argparse.Namespace(
        ambiguity_threshold=0.25,
        mock=True,
        executor="subprocess",
        test_cmd="pytest -q test/test_a.py",
        test_timeout=9.0,
    )
    with patch("darkos.control.ship_pipeline.ShipPipeline", _FakeShipPipeline):
        res = run_spec_to_ship(tmp_path, "M28", "Phase 28", "Ship it", args)

    assert res["status"] == "shipped"
    assert captured == {"test_cmd": "pytest -q test/test_a.py", "test_timeout": 9.0}


def test_run_spec_to_ship_forwards_allow_mock_smt_without_mock(tmp_path: Path) -> None:
    """--allow-mock-smt must reach ShipPipeline even when --mock is off (real-client dogfood)."""
    captured: Dict[str, Any] = {}

    class _FakeShipPipeline:
        def __init__(self, **kwargs: Any) -> None:
            captured.update(kwargs)

        def run(self, target_dir: Path, milestone: str, phase: str, instruction: str) -> Dict[str, Any]:
            return {"status": "shipped"}

    args = argparse.Namespace(
        ambiguity_threshold=0.25,
        mock=False,
        allow_mock_smt=True,
        executor="subprocess",
        test_cmd="",
        test_timeout=None,
        max_tokens=None,
        max_seconds=None,
        max_llm_calls=None,
        lang=None,
    )
    with patch("darkos.control.ship_pipeline.ShipPipeline", _FakeShipPipeline):
        res = run_spec_to_ship(tmp_path, "M28", "Phase 28", "Ship it", args)

    assert res["status"] == "shipped"
    assert captured.get("allow_mock_smt") is True
