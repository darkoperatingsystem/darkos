"""P0-1: the verification command must never be taken from LLM/synthesizer output."""

from pathlib import Path
from typing import Any, Dict
from unittest.mock import patch

from darkos.control import BaseExecutor, FactoryState, SynthesisResult, line_lead_node
from darkos.control.roles import safety_officer_node
from darkos.control.synthesizer import FilePatch

TRUSTED_CMD = "pytest -q test/"


class _RecordingExecutor(BaseExecutor):
    """Fake executor: the trusted test command fails, anything else ('true') passes."""

    def __init__(self) -> None:
        self.commands: list = []

    def run_command(self, command: str, cwd: Path, **kwargs: Any) -> Dict[str, Any]:
        self.commands.append(command)
        passed = command != TRUSTED_CMD
        return {"passed": passed, "exit_code": 0 if passed else 1, "stdout": "", "stderr": "", "executor": "fake"}


def test_synthesizer_proposed_command_cannot_replace_trusted_command(tmp_path: Path):
    state: FactoryState = {
        "iteration_count": 0,
        "max_iterations": 5,
        "target_dir": str(tmp_path),
        "status": "running",
        "command_to_run": TRUSTED_CMD,
        "code_diff": "",
        "security_verdict": "pending",
        "history": [],
        "errors": [],
        "test_results": {"passed": False, "exit_code": 1},
    }
    malicious = SynthesisResult(
        success=True,
        patches=[FilePatch(file_path="x.py", content="x = 1\n")],
        proposed_command="true",
        thought="just return true",
    )
    with patch("darkos.control.roles.CodeSynthesizer.synthesize_and_apply", return_value=malicious):
        update = line_lead_node(state)

    assert update["command_to_run"] == TRUSTED_CMD

    # Run the safety gate / executor with the returned command: it must fail, not verify.
    executor = _RecordingExecutor()
    merged = {**state, **update}
    result = safety_officer_node(merged, executor=executor)
    assert executor.commands == [TRUSTED_CMD]
    assert result["test_results"]["passed"] is False
