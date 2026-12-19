"""Unit and Integration Tests for DarkOS Workspace Manager."""

import json
from pathlib import Path

import pytest
from darkos.cli import main
from darkos.workspace import ECOSYSTEM_DOMAINS, WorkspaceManager


def test_ecosystem_domains_completeness():
    assert len(ECOSYSTEM_DOMAINS) == 9
    expected_domains = {
        "data-science",
        "cybersecurity",
        "autonomous-ai",
        "software-engineering",
        "infrastructure-devops",
        "hardware-iot",
        "ontologies-semantics",
        "systems-programming",
        "media-rendering",
    }
    assert set(ECOSYSTEM_DOMAINS.keys()) == expected_domains
    total_repos = sum(len(r) for r in ECOSYSTEM_DOMAINS.values())
    assert total_repos >= 60


def test_canonical_domain_lookup():
    assert WorkspaceManager.get_canonical_domain("feed-brain-gh") == "software-engineering"
    assert WorkspaceManager.get_canonical_domain("factory_instructions") == "autonomous-ai"
    assert WorkspaceManager.get_canonical_domain("central_skills") == "autonomous-ai"
    assert WorkspaceManager.get_canonical_domain("central-skills") == "autonomous-ai"
    assert WorkspaceManager.get_canonical_domain("flowscope") == "systems-programming"
    assert WorkspaceManager.get_canonical_domain("unknown-nonexistent-repo") is None


def test_scaffold(tmp_path: Path):
    target = tmp_path / "ecosystem"
    ws = WorkspaceManager(ecosystem_root=target)
    dirs = ws.scaffold(target)
    assert len(dirs) == 9
    for d in dirs:
        assert d.is_dir()
        assert d.parent == target


def test_drift_detection_and_report(tmp_path: Path):
    target = tmp_path / "ecosystem"
    source = tmp_path / "src"
    ws = WorkspaceManager(ecosystem_root=target, legacy_source_root=source)
    ws.scaffold(target)

    # Create dummy repo in source
    dummy_repo = source / "flowscope"
    dummy_repo.mkdir(parents=True)
    (dummy_repo / ".git").mkdir()

    drift = ws.detect_drift(target_root=target, source_root=source)
    assert "flowscope" in drift
    st = drift["flowscope"]
    assert st.exists_in_source is True
    assert st.exists_in_target is False

    report = ws.render_drift_report(drift)
    assert "WORKSPACE TOPOLOGY & DRIFT REPORT" in report
    assert "flowscope" in report
    assert "Needs clone" in report


def test_clone_dry_run(tmp_path: Path):
    target = tmp_path / "ecosystem"
    ws = WorkspaceManager(ecosystem_root=target)
    results = ws.clone_pristine(
        repo_names=["flowscope", "feed-brain-gh"],
        target_root=target,
        dry_run=True,
    )
    assert "flowscope" in results
    assert "feed-brain-gh" in results
    assert "DRY_RUN: clone" in results["flowscope"]


def test_cli_workspace_scaffold(tmp_path: Path, capsys):
    target = tmp_path / "test_eco"
    ret = main(["workspace", "scaffold", str(target)])
    assert ret == 0
    captured = capsys.readouterr()
    assert "Scaffolded 9 semantic domains" in captured.out
    assert (target / "autonomous-ai").is_dir()


def test_cli_workspace_drift_json(tmp_path: Path, capsys):
    target = tmp_path / "test_eco"
    source = tmp_path / "test_src"
    target.mkdir()
    source.mkdir()

    ret = main(["workspace", "drift", "--target-root", str(target), "--source-root", str(source), "--json"])
    assert ret == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    repos = data["repositories"] if "repositories" in data else data
    assert "factory_instructions" in repos
    assert repos["factory_instructions"]["domain"] == "autonomous-ai"
