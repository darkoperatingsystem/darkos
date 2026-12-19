"""Regression test: CVMExecutor must refuse workspaces inside ~/.<dotdir> (docs/ARCHITECTURE_REVIEW.md P0.4)."""

from pathlib import Path

import pytest

from darkos.control.cvm import CVMExecutor, UpstreamPoisoningProtectionError


@pytest.fixture
def fake_home(tmp_path: Path, monkeypatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    return home


def _executor() -> CVMExecutor:
    return CVMExecutor(container_runtime="docker", fallback_on_error=False)


@pytest.mark.parametrize("dotdir", [".ssh", ".config", ".gnupg", ".aws"])
def test_workspace_inside_home_dotdir_is_refused(fake_home: Path, dotdir: str):
    target = fake_home / dotdir / "project"
    target.mkdir(parents=True)
    with pytest.raises(UpstreamPoisoningProtectionError, match="protected user configuration directory"):
        _executor()._build_container_args("true", target, "darkos-test")


def test_regular_workspace_inside_home_is_allowed(fake_home: Path):
    target = fake_home / "projects" / "repo"
    target.mkdir(parents=True)
    args = _executor()._build_container_args("true", target, "darkos-test")
    assert isinstance(args, list) and args


def test_protection_can_be_disabled(fake_home: Path):
    target = fake_home / ".config" / "project"
    target.mkdir(parents=True)
    executor = CVMExecutor(container_runtime="docker", fallback_on_error=False, upstream_protection=False)
    assert executor._build_container_args("true", target, "darkos-test")
