"""CLI tests for `darkos assimilate` / `darkos borg`."""

import json
import subprocess
from pathlib import Path

import pytest

from darkos.assimilate.ledger import AssimilationLedger, LedgerEntry
from darkos.cli import main
from darkos.commands import AssimilateCommand, CommandRegistry


def _make_tmp_repo(root: Path, name: str = "demo-tool") -> Path:
    repo = root / name
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(repo), check=True)
    subprocess.run(["git", "config", "user.name", "Tester"], cwd=str(repo), check=True)
    (repo / "README.md").write_text("# Demo Tool\nA CLI verifier for ontology.\n", encoding="utf-8")
    (repo / "LICENSE").write_text(
        "Permission is hereby granted, free of charge, to any person obtaining a copy...",
        encoding="utf-8",
    )
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "demo-tool"\nversion = "0.1.0"\n\n[project.scripts]\ndemo = "demo:main"\n',
        encoding="utf-8",
    )
    tests_dir = repo / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_demo.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(repo), check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=str(repo), check=True)
    return repo


def test_assimilate_registered_with_borg_alias() -> None:
    registry = CommandRegistry()
    cmd = registry.get_command("assimilate")
    alias_cmd = registry.get_command("borg")
    assert isinstance(cmd, AssimilateCommand)
    assert alias_cmd is cmd


@pytest.mark.parametrize("cmd_name", ["assimilate", "borg"])
def test_assimilate_and_borg_help(cmd_name: str, capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        main([cmd_name, "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    for sub in ("scan", "triage", "run", "ledger"):
        assert sub in out


def test_assimilate_ledger_json(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setenv("DARKOS_CACHE_DIR", str(tmp_path / "cache"))
    ledger = AssimilationLedger(tmp_path / "planning" / "assimilation_ledger.json")
    ledger.upsert(LedgerEntry(repo="bsommers/demo-tool", status="assimilated", distinctiveness_score=0.9))
    ledger.save()

    rc = main(["--target-dir", str(tmp_path), "assimilate", "ledger", "--json"])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["count"] == 1
    assert data["entries"][0]["repo"] == "bsommers/demo-tool"
    assert data["entries"][0]["status"] == "assimilated"


def test_assimilate_scan_local_root_json(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setenv("DARKOS_CACHE_DIR", str(tmp_path / "cache"))
    workspace = tmp_path / "workspace"
    _make_tmp_repo(workspace, "demo-tool")

    rc = main([
        "--target-dir", str(tmp_path),
        "assimilate", "scan", "--local-root", str(workspace), "--json",
    ])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["count"] == 1
    assert data["repos"][0]["full_name"] == "demo-tool"


def test_assimilate_run_dry_run_json(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setenv("DARKOS_CACHE_DIR", str(tmp_path / "cache"))
    repo = _make_tmp_repo(tmp_path / "workspace", "demo-tool")

    rc = main([
        "--target-dir", str(tmp_path),
        "assimilate", "run", str(repo), "--dry-run", "--json",
    ])
    assert rc == 0
    data = json.loads(capsys.readouterr().out)
    assert data["dry_run"] is True
    assert data["executor"] == "subprocess"
    assert data["triage"]["repo"] == "demo-tool"
    assert data["triage"]["distinctiveness_score"] >= 0.65
    assert not (tmp_path / "planning" / "assimilation_ledger.json").exists()
