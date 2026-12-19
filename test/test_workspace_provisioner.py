"""Unit and Integration Tests for PristineWorkspaceProvisioner (Phase 44.2)."""

import json
from pathlib import Path
import subprocess

import pytest
from darkos.cli import main
from darkos.control.provisioner import (
    PristineWorkspaceProvisioner,
    ProvisioningConfig,
    ProvisioningReport,
)
from darkos.control.workspace import WorkspaceTopologyMapper


def test_scaffold_domains(tmp_path: Path):
    target = tmp_path / "ecosystem"
    prov = PristineWorkspaceProvisioner()
    created = prov.scaffold(target)
    assert len(created) == 9
    for d in created:
        assert d.is_dir()
        assert d.parent == target


def test_provision_dry_run(tmp_path: Path):
    target = tmp_path / "ecosystem"
    prov = PristineWorkspaceProvisioner()
    config = ProvisioningConfig(
        target_root=target,
        dry_run=True,
    )
    report = prov.provision_all(config, repo_names=["factory_instructions", "feed-brain-gh"])
    assert report.total_requested == 2
    assert len(report.cloned_remote) == 2
    assert "factory_instructions" in report.cloned_remote
    assert "feed-brain-gh" in report.cloned_remote
    assert len(report.failed) == 0

    # Ensure no repository directories were actually created (dry-run guarantee)
    assert not (target / "autonomous-ai" / "factory_instructions").exists()
    assert not (target / "software-engineering" / "feed-brain-gh").exists()


def test_provision_already_existing_safeguard(tmp_path: Path):
    target = tmp_path / "ecosystem"
    prov = PristineWorkspaceProvisioner()

    # Pre-create target repository directory with .git
    repo_dir = target / "autonomous-ai" / "factory_instructions"
    repo_dir.mkdir(parents=True)
    (repo_dir / ".git").mkdir()

    config = ProvisioningConfig(target_root=target)
    status, detail = prov.provision_repo("factory_instructions", config)
    assert status == "EXISTS"
    assert str(repo_dir) in detail


def test_find_local_source(tmp_path: Path):
    source_root = tmp_path / "src"
    source_root.mkdir()

    # Direct child repo
    r1 = source_root / "flowscope"
    r1.mkdir()
    (r1 / ".git").mkdir()

    # Nested child repo
    nested_dir = source_root / "meta"
    nested_dir.mkdir()
    r2 = nested_dir / "seed-brain-gh"
    r2.mkdir()
    (r2 / ".git").mkdir()

    prov = PristineWorkspaceProvisioner()
    assert prov.find_local_source("flowscope", source_root) == r1
    assert prov.find_local_source("seed-brain-gh", source_root) == r2
    assert prov.find_local_source("nonexistent-repo", source_root) is None


def test_provision_local_fallback(tmp_path: Path):
    source_root = tmp_path / "src"
    target_root = tmp_path / "ecosystem"

    # Create dummy git repo in source
    source_repo = source_root / "climah"
    source_repo.mkdir(parents=True)
    subprocess.run(["git", "init"], cwd=str(source_repo), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(source_repo), check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(source_repo), check=True)
    (source_repo / "README.md").write_text("Test Climah")
    subprocess.run(["git", "add", "README.md"], cwd=str(source_repo), check=True)
    subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=str(source_repo), check=True, stdout=subprocess.PIPE)

    prov = PristineWorkspaceProvisioner()
    config = ProvisioningConfig(
        target_root=target_root,
        github_org="invalid-org-nonexistent-xyz-987",
        source_fallback=source_root,
    )

    status, detail = prov.provision_repo("climah", config)
    assert status == "CLONED_FALLBACK"
    assert (target_root / "autonomous-ai" / "climah" / ".git").exists()
    assert (target_root / "autonomous-ai" / "climah" / "README.md").read_text() == "Test Climah"


def test_render_report():
    prov = PristineWorkspaceProvisioner()
    report = ProvisioningReport(
        total_requested=10,
        scaffolded_domains=["autonomous-ai", "cybersecurity"],
        cloned_remote=["factory_instructions"],
        cloned_fallback=["climah"],
        already_existing=["feed-brain-gh"],
        failed={"error_repo": "Network timeout"},
        venvs_created=["factory_instructions"],
        duration_seconds=1.23,
    )
    rendered = prov.render_report(report)
    assert "PRISTINE WORKSPACE PROVISIONING REPORT" in rendered
    assert "Total Repositories Requested: 10" in rendered
    assert "error_repo: Network timeout" in rendered


def test_cli_workspace_clone_dry_run_json(tmp_path: Path, capsys):
    target = tmp_path / "test_eco"
    ret = main([
        "workspace",
        "clone",
        "factory_instructions",
        "feed-brain-gh",
        "--target-root",
        str(target),
        "--dry-run",
        "--json",
    ])
    assert ret == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["total_requested"] == 2
    assert "factory_instructions" in data["cloned_remote"]
    assert "feed-brain-gh" in data["cloned_remote"]
