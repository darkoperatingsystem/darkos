"""Policy tests for ExternalLifecycleRunner.execute_waves (docs/ARCHITECTURE_REVIEW.md P0.1)."""

from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from darkos.control.command_policy import CommandPolicyError
from darkos.control.executor import BaseExecutor
from darkos.control.external_lifecycle import ExternalLifecycleRunner, LifecycleExecutionError


def _manifest(tmp_path: Path, *commands: str) -> Path:
    steps = "\n".join(f'    step "s{i}" {{\n        exec "{cmd}"\n    }}' for i, cmd in enumerate(commands))
    path = tmp_path / "darkir.intent"
    path.write_text(f'workflow "w" {{\n{steps}\n}}\n', encoding="utf-8")
    return path


class RecordingExecutor(BaseExecutor):
    def __init__(self, exit_code: int = 0) -> None:
        self.exit_code = exit_code
        self.commands: List[str] = []

    def run_command(self, command: str, cwd: Any, timeout_seconds: float = 30.0,
                    env_overrides: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        self.commands.append(command)
        return {"command": command, "exit_code": self.exit_code, "stdout": "ok", "stderr": "",
                "duration_seconds": 0.0, "passed": self.exit_code == 0, "timed_out": False, "executor": "fake"}


def test_host_execution_refused_by_default(tmp_path: Path):
    manifest = _manifest(tmp_path, "pytest -q")
    with pytest.raises(LifecycleExecutionError, match="Refusing to run repository-supplied commands"):
        ExternalLifecycleRunner().execute_waves(tmp_path, manifest)


def test_disallowed_program_rejected_before_anything_runs(tmp_path: Path):
    manifest = _manifest(tmp_path, "pytest -q", "touch pwned.txt")
    executor = RecordingExecutor()
    with pytest.raises(CommandPolicyError, match="not in the allowlist"):
        ExternalLifecycleRunner(executor=executor).execute_waves(tmp_path, manifest)
    assert executor.commands == []
    assert not (tmp_path / "pwned.txt").exists()


def test_disallowed_program_rejected_even_in_dry_run(tmp_path: Path):
    manifest = _manifest(tmp_path, "touch pwned.txt")
    with pytest.raises(CommandPolicyError):
        ExternalLifecycleRunner().execute_waves(tmp_path, manifest, dry_run=True)


def test_dry_run_needs_no_executor(tmp_path: Path):
    manifest = _manifest(tmp_path, "pytest -q")
    res = ExternalLifecycleRunner().execute_waves(tmp_path, manifest, dry_run=True)
    assert res["total_steps"] == 1
    assert res["step_results"][0]["status"] == "DRY_RUN"


def test_executor_receives_quoted_argv(tmp_path: Path):
    manifest = _manifest(tmp_path, "pytest -k 'alpha and beta'")
    executor = RecordingExecutor()
    res = ExternalLifecycleRunner(executor=executor).execute_waves(tmp_path, manifest)
    assert executor.commands == ["pytest -k 'alpha and beta'"]
    assert res["failed_steps"] == 0


def test_executor_failure_is_reported(tmp_path: Path):
    manifest = _manifest(tmp_path, "pytest -q")
    res = ExternalLifecycleRunner(executor=RecordingExecutor(exit_code=2)).execute_waves(tmp_path, manifest)
    assert res["failed_steps"] == 1
    assert res["step_results"][0]["status"] == "FAILED"


def test_default_step_is_pytest_when_manifest_has_no_exec(tmp_path: Path):
    manifest = tmp_path / "darkir.intent"
    manifest.write_text('workflow "w" {}\n', encoding="utf-8")
    executor = RecordingExecutor()
    ExternalLifecycleRunner(executor=executor).execute_waves(tmp_path, manifest)
    assert executor.commands == ["pytest tests/ -q"]


def test_trusted_host_execution_runs_without_shell(tmp_path: Path):
    # Without a shell, "nonexistent_dir;" is one literal argument and "touch pwned.txt" never runs.
    manifest = _manifest(tmp_path, "pytest --co -q nonexistent_dir; touch pwned.txt")
    ExternalLifecycleRunner(allow_host_execution=True).execute_waves(tmp_path, manifest)
    assert not (tmp_path / "pwned.txt").exists()


def test_custom_allowlist(tmp_path: Path):
    manifest = _manifest(tmp_path, "cargo test")
    executor = RecordingExecutor()
    ExternalLifecycleRunner(executor=executor, allowed_programs={"cargo", "pytest"}).execute_waves(tmp_path, manifest)
    assert executor.commands == ["cargo test"]
