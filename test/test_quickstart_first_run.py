"""First-run fixes from the v3.0.1 clean-VM test: sandbox image is never pulled, preflight under
`--executor auto` checks it, and a missing image yields a `darkos image build` hint."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict
from unittest.mock import MagicMock, patch

import pytest

from darkos.control.test_synth import SpecTestSynthesizer
from darkos.isolation.cvm import CVMExecutor
from darkos.make import preflight
from darkos.make.preflight import run_preflight


class _Args:
    def __init__(self, **kw: Any) -> None:
        self.__dict__.update(kw)


def _budgeted(**kw: Any) -> _Args:
    return _Args(llm_cli="claude", allow_mock_smt=True, max_tokens=5, max_seconds=5, max_llm_calls=5, **kw)


@pytest.fixture
def _runtime(monkeypatch: pytest.MonkeyPatch) -> Dict[str, Any]:
    """Pretend podman is on PATH and record which image the preflight inspects."""
    seen: Dict[str, Any] = {}
    real_which = preflight.shutil.which
    monkeypatch.setattr(preflight.shutil, "which", lambda n: "/usr/bin/podman" if n == "podman" else
                        (None if n == "docker" else real_which(n)))

    def fake_image_check(rt: str, image: str) -> preflight.Check:
        seen["rt"], seen["image"] = rt, image
        return preflight.Check("sandbox-image", False, f"sandbox image {image} not built")

    monkeypatch.setattr(preflight, "_image_check", fake_image_check)
    return seen


def test_preflight_auto_executor_checks_sandbox_image(_runtime: Dict[str, Any]) -> None:
    checks = run_preflight(_budgeted())  # no --executor: the default is auto
    c = next(c for c in checks if c.name == "sandbox-image")
    assert not c.ok and _runtime == {"rt": "podman", "image": "darkos/cvm:latest"}


def test_preflight_subprocess_and_mock_skip_sandbox_image(_runtime: Dict[str, Any]) -> None:
    assert not any(c.name == "sandbox-image" for c in run_preflight(_budgeted(executor="subprocess")))
    assert not any(c.name == "sandbox-image" for c in run_preflight(_Args(mock=True)))


def test_preflight_auto_without_runtime_adds_no_image_check(monkeypatch: pytest.MonkeyPatch) -> None:
    real_which = preflight.shutil.which
    monkeypatch.setattr(preflight.shutil, "which",
                        lambda n: None if n in ("docker", "podman") else real_which(n))
    assert not any(c.name in ("sandbox-image", "container") for c in run_preflight(_budgeted()))


def test_container_run_never_pulls(tmp_path: Path) -> None:
    proc = MagicMock(returncode=0, pid=1)
    proc.communicate.return_value = ("", "")
    with patch("subprocess.Popen", return_value=proc) as popen:
        CVMExecutor(container_runtime="podman").run_command("true", tmp_path)
    argv = popen.call_args.args[0]
    assert argv[:2] == ["podman", "run"] and "--pull=never" in argv
    assert argv.index("--pull=never") < argv.index("darkos/cvm:latest")


class _MissingImage:
    def run_command(self, cmd: str, cwd: Path, **kw: Any) -> Dict[str, Any]:
        return {"exit_code": 125, "stdout": "", "stderr": "Error: darkos/cvm:latest: image not known"}


def test_red_baseline_missing_image_hints_image_build(tmp_path: Path) -> None:
    test_file = tmp_path / "tests" / "test_x.py"
    test_file.parent.mkdir()
    test_file.write_text("def test_x():\n    assert False\n")
    with pytest.raises(RuntimeError) as exc:
        SpecTestSynthesizer().verify_red_baseline(tmp_path, [test_file], executor=_MissingImage())
    assert "exit_code=125" in str(exc.value) and "darkos image build" in str(exc.value)
