"""Characterization tests pinning CVMExecutor.run_command behavior (P2.5c)."""

import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from darkos.isolation.cvm import CVMExecutionError, CVMExecutor


def _proc(rc=0, out="", err=""):
    p = MagicMock()
    p.returncode = rc
    p.pid = 99
    p.communicate.return_value = (out, err)
    return p


def _fb():
    fb = MagicMock()
    fb.run_command.return_value = {"executor": "subprocess", "passed": True}
    return fb


def test_success_result_keys(tmp_path):
    with patch("subprocess.Popen", return_value=_proc(0, "ok", "")):
        r = CVMExecutor(container_runtime="docker").run_command("x", tmp_path)
    assert set(r) == {"command", "exit_code", "stdout", "stderr", "duration_seconds", "passed", "timed_out", "executor"}
    assert r["passed"] and r["executor"] == "cvm" and r["command"] == "x"


def test_nonzero_exit_not_launch_failure(tmp_path):
    fb = _fb()
    with patch.object(CVMExecutor, "_image_present", return_value=True), patch("subprocess.Popen", return_value=_proc(2, "", "tests failed")):
        r = CVMExecutor(container_runtime="docker", fallback_on_error=True, fallback_executor=fb).run_command("x", tmp_path)
    assert r["exit_code"] == 2 and not r["passed"]
    fb.run_command.assert_not_called()


@pytest.mark.parametrize("rc,err", [
    (125, "anything"),
    (1, "docker: Error response from daemon: boom"),
    (1, "podman: unable to find image"),
    (1, "Cannot connect to the Docker daemon"),
])
def test_launch_failure_detection_falls_back(tmp_path, rc, err):
    fb = _fb()
    with patch.object(CVMExecutor, "_image_present", return_value=False), patch("subprocess.Popen", return_value=_proc(rc, "", err)):
        r = CVMExecutor(container_runtime="docker", fallback_on_error=True, fallback_executor=fb).run_command("x", tmp_path, 5.0, {"A": "b"})
    assert r["executor"] == "subprocess"
    fb.run_command.assert_called_once_with(command="x", cwd=tmp_path.resolve(), timeout_seconds=5.0, env_overrides={"A": "b"})


def test_failure_with_image_present_does_not_fall_back(tmp_path):
    fb = _fb()
    with patch.object(CVMExecutor, "_image_present", return_value=True), patch("subprocess.Popen", return_value=_proc(1, "", "no such image in my test output")):
        r = CVMExecutor(container_runtime="docker", fallback_on_error=True, fallback_executor=fb).run_command("x", tmp_path)
    assert r["exit_code"] == 1
    fb.run_command.assert_not_called()


def test_missing_runtime_strict(tmp_path):
    with patch("subprocess.Popen", side_effect=FileNotFoundError):
        r = CVMExecutor(container_runtime="nodocker").run_command("x", tmp_path)
    assert r["exit_code"] == -1 and r["stderr"] == "Container runtime 'nodocker' not found."
    assert not r["passed"] and not r["timed_out"] and "cow_workspace" not in r


def test_missing_runtime_fallback(tmp_path):
    fb = _fb()
    with patch("subprocess.Popen", side_effect=FileNotFoundError):
        r = CVMExecutor(container_runtime="d", fallback_on_error=True, fallback_executor=fb).run_command("x", tmp_path)
    assert r["executor"] == "subprocess"


def test_timeout_kill_paths_and_cow_flags(tmp_path):
    p = _proc()
    p.communicate.side_effect = subprocess.TimeoutExpired("c", 1)
    with patch("subprocess.Popen", return_value=p), patch("subprocess.run") as run, \
         patch("os.getpgid", return_value=1), patch("os.killpg", side_effect=ProcessLookupError):
        r = CVMExecutor(container_runtime="docker", use_cow=True).run_command("x", tmp_path, 3.0)
    assert r["timed_out"] and r["exit_code"] == -1
    assert r["stderr"] == "Container execution timed out and was terminated after 3.0s"
    assert r["cow_workspace"] is True and r["cow_synced"] is False
    assert run.call_args[0][0][:2] == ["docker", "kill"]
    p.kill.assert_called_once()


def test_cow_copy_failure_raises(tmp_path):
    with patch("shutil.copytree", side_effect=OSError("disk")):
        with pytest.raises(CVMExecutionError):
            CVMExecutor(container_runtime="docker", use_cow=True).run_command("x", tmp_path)


def test_cow_sync_back_and_cleanup(tmp_path):
    (tmp_path / "a.txt").write_text("old")
    seen = {}

    def popen(args, **k):
        cow = Path(next(a for a in args if "darkos-cvm-cow-" in a).split(":")[0])
        seen["cow"] = cow
        (cow / "a.txt").write_text("new")
        (cow / "sub").mkdir()
        (cow / "sub" / "b.txt").write_text("b")
        return _proc(0)

    with patch("subprocess.Popen", side_effect=popen):
        r = CVMExecutor(container_runtime="docker", use_cow=True, cow_sync_on_success=True).run_command("x", tmp_path)
    assert r["cow_workspace"] and r["cow_synced"]
    assert (tmp_path / "a.txt").read_text() == "new" and (tmp_path / "sub" / "b.txt").read_text() == "b"
    assert not seen["cow"].exists()


def test_cow_no_sync_on_failure_or_flag_off(tmp_path):
    (tmp_path / "a.txt").write_text("old")

    def popen(args, **k):
        cow = Path(next(a for a in args if "darkos-cvm-cow-" in a).split(":")[0])
        (cow / "a.txt").write_text("new")
        return _proc(1)

    with patch("subprocess.Popen", side_effect=popen):
        r = CVMExecutor(container_runtime="docker", use_cow=True, cow_sync_on_success=True).run_command("x", tmp_path)
    assert r["cow_synced"] is False and (tmp_path / "a.txt").read_text() == "old"
