"""P0-3: dispatcher must never execute commands through a shell."""

import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from darkos.control.dispatcher import TaskDefinition, WaveTaskExecutor


@pytest.fixture
def executor(tmp_path: Path) -> WaveTaskExecutor:
    return WaveTaskExecutor(ecosystem_root=tmp_path)


def _run(executor, tmp_path, command):
    return executor.execute_repo_task("local", "d", 0, TaskDefinition(command=command))


@pytest.mark.parametrize("sep", [";", "&&", "||", "|", "&"])
def test_metachar_injection_does_not_execute(executor, tmp_path, monkeypatch, sep):
    monkeypatch.chdir(tmp_path)
    marker = tmp_path / "marker"
    res = _run(executor, tmp_path, f"echo hi {sep} touch {marker}")
    assert not marker.exists()
    assert res.success is False
    assert "shell" in (res.error_message or "").lower()


def test_redirection_does_not_write_file(executor, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "out.txt"
    res = _run(executor, tmp_path, f"echo hi > {out}")
    assert not out.exists()
    assert res.success is False


def test_subprocess_never_called_with_shell_true(executor, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    import subprocess
    real = subprocess.run
    seen = []

    def spy(*a, **kw):
        seen.append(kw.get("shell"))
        return real(*a, **kw)

    with patch("darkos.control.dispatcher.subprocess.run", spy):
        _run(executor, tmp_path, "echo a; echo b")
        _run(executor, tmp_path, "echo ok")
    assert not any(seen)


def test_quoted_metachars_are_literal_and_work(executor, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    res = _run(executor, tmp_path, f"{sys.executable} -c 'print(\"a;b|c\")'")
    assert res.success and res.stdout.strip() == "a;b|c"
