"""First container start after `darkos image build` (v3.0.2 clean-VM test): the build warms the
image with the sandbox's run flags, and the red baseline always passes its own timeout on."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List
from unittest.mock import patch

from darkos.control import image as image_mod
from darkos.control.image import WARM_TIMEOUT_S, CVMImageBuilder, warm_image
from darkos.control.test_synth import RED_BASELINE_TIMEOUT_S, SpecTestSynthesizer
from darkos.isolation.cvm import CVMExecutor

_OK = SimpleNamespace(returncode=0, stdout="built", stderr="")


def test_successful_build_warms_the_image() -> None:
    calls: List[Any] = []
    with patch.object(image_mod.subprocess, "run", return_value=_OK), \
            patch.object(image_mod, "warm_image", side_effect=lambda t, rt: calls.append((t, rt)) or "warmed x"):
        res = CVMImageBuilder.build_image(tag="darkos/cvm:latest")
    assert res.success and len(calls) == 1 and calls[0][0] == "darkos/cvm:latest"
    assert res.output.splitlines() == ["built", "warmed x"]


def test_dry_run_and_failed_build_do_not_warm() -> None:
    with patch.object(image_mod, "warm_image") as warm:
        CVMImageBuilder.build_image(dry_run=True)
        with patch.object(image_mod.subprocess, "run", return_value=SimpleNamespace(returncode=1, stdout="", stderr="no")):
            assert not CVMImageBuilder.build_image().success
    warm.assert_not_called()


def test_warm_uses_the_sandbox_executor_with_a_long_timeout() -> None:
    seen: Dict[str, Any] = {}

    def fake_run(self: CVMExecutor, command: str, cwd: Any, timeout_seconds: float = 30.0, **_: Any) -> Dict[str, Any]:
        seen.update(rt=self.container_runtime, image=self.image, cmd=command, timeout=timeout_seconds,
                    args=self._build_container_args(command=command, target_dir=Path(cwd).resolve(),
                                                    container_name="x", env_overrides=None))
        return {"exit_code": 0, "stderr": ""}

    with patch.object(CVMExecutor, "run_command", fake_run):
        note = warm_image("darkos/cvm:latest", "/usr/bin/podman")
    assert note.startswith("warmed darkos/cvm:latest")
    assert seen["rt"] == "podman" and seen["cmd"] == "true" and seen["timeout"] == WARM_TIMEOUT_S >= 300
    assert "--userns=keep-id" in seen["args"] and "--pull=never" in seen["args"]


def test_warm_problems_are_notes_not_failures() -> None:
    with patch.object(CVMExecutor, "run_command", return_value={"exit_code": 125, "stderr": "Error: boom"}):
        assert warm_image("t", "podman").startswith("warning: first start of t exited 125")
    with patch.object(CVMExecutor, "run_command", side_effect=OSError("no runtime")):
        assert "could not start t" in warm_image("t", "podman")


class _Recorder:
    def __init__(self) -> None:
        self.kw: Dict[str, Any] = {}

    def run_command(self, cmd: str, cwd: Path, **kw: Any) -> Dict[str, Any]:
        self.kw = kw
        return {"exit_code": 1, "stdout": "1 failed in 0.01s", "stderr": ""}


def test_red_baseline_passes_its_default_timeout_to_the_executor(tmp_path: Path) -> None:
    t = tmp_path / "tests" / "test_x.py"
    t.parent.mkdir()
    t.write_text("def test_x():\n    assert False\n")
    ex = _Recorder()
    SpecTestSynthesizer().verify_red_baseline(tmp_path, [t], executor=ex)
    assert ex.kw == {"timeout_seconds": RED_BASELINE_TIMEOUT_S} and RED_BASELINE_TIMEOUT_S > 30
