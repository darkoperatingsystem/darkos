"""Behavior pins for exception handlers narrowed in the silent-except triage (docs/ARCHITECTURE_REVIEW.md P2.1)."""

import logging
import subprocess
from pathlib import Path

from darkos.control import git as git_mod
from darkos.control.cvm import CVMExecutor
from darkos.control.llm import GenericLLMClient
from darkos.crypto.models import ComponentIdentityDocument


def test_unparseable_expiry_is_treated_as_expired():
    doc = ComponentIdentityDocument.__new__(ComponentIdentityDocument)
    doc.expires_at = "not-a-timestamp"
    assert doc.is_expired() is True


def test_runtime_probe_returns_false_when_binary_missing():
    assert CVMExecutor.is_available(runtime="darkos-no-such-runtime-xyz") is False


def test_detect_local_model_returns_none_when_unreachable(monkeypatch):
    monkeypatch.delenv("DARKOS_LOCAL_MODEL", raising=False)
    assert GenericLLMClient.detect_local_model("http://127.0.0.1:9", timeout=0.2) is None


def test_git_add_failure_is_logged(tmp_path: Path, caplog, monkeypatch):
    real_run = subprocess.run

    def fake_run(cmd, *args, **kwargs):
        if list(cmd[:2]) == ["git", "add"]:
            raise subprocess.CalledProcessError(1, cmd)
        return real_run(cmd, *args, **kwargs)

    real_run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "mod.py").write_text("x = 1\n", encoding="utf-8")
    caplog.set_level(logging.WARNING, logger=git_mod.__name__)
    monkeypatch.setattr(subprocess, "run", fake_run)
    git_mod.GitCommitter.commit_on_pass(target_dir=tmp_path, milestone="m", phase="p", test_results={"passed": True})
    assert any("git add failed" in record.getMessage() for record in caplog.records)
