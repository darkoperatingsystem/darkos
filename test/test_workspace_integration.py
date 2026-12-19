"""End-to-End Integration Tests for Milestone 44 (CAP-WORKSPACE-RESTRUCTURING).

Validates complete multi-tier workspace lifecycle:
1. Domain Topology Mapping and Poset Ordering (Phase 44.1)
2. Pristine Workspace Provisioning, Cloning, and Virtualenv Bootstrapping (Phase 44.2)
3. Multi-Node Drift Audit, Secret Leak Detection, and Orphan Node Discovery (Phase 44.3)
4. CLI Subcommand Orchestration (`scaffold`, `clone`, `drift`)
"""

import json
from pathlib import Path
import subprocess

import pytest
from darkos.cli import main
from darkos.control.drift import (
    RepoDriftRecord,
    WorkspaceDriftDetector,
    WorkspaceDriftSummary,
)
from darkos.control.provisioner import (
    PristineWorkspaceProvisioner,
    ProvisioningConfig,
    ProvisioningReport,
)
from darkos.control.workspace import WorkspaceTopologyMapper


def _init_git_repo(repo_dir: Path, initial_file: str = "README.md", content: str = "# Repo\n") -> str:
    """Helper to initialize a real git repository with an initial commit."""
    repo_dir.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init"], cwd=str(repo_dir), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    subprocess.run(["git", "config", "user.name", "Test Agent"], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "config", "user.email", "agent@factory.local"], cwd=str(repo_dir), check=True)
    (repo_dir / initial_file).write_text(content, encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "commit", "-m", "initial commit"], cwd=str(repo_dir), check=True, stdout=subprocess.PIPE)
    res = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(repo_dir), check=True, stdout=subprocess.PIPE, text=True)
    return res.stdout.strip()


def test_e2e_workspace_restructuring_pipeline(tmp_path: Path):
    """Test full cycle: Scaffolding -> Provisioning fallback -> Mutating -> Drift Detection."""
    ecosystem_root = tmp_path / "ecosystem"
    legacy_source_root = tmp_path / "src"

    # Step 1: Initialize mock source repositories in legacy root
    _init_git_repo(legacy_source_root / "flowscope", initial_file="main.rs", content="fn main() {}\n")
    _init_git_repo(legacy_source_root / "feed-brain-gh", initial_file="app.py", content="print('feed')\n")

    # Step 2: Scaffolding 9 semantic domains
    prov = PristineWorkspaceProvisioner()
    scaffolded = prov.scaffold(ecosystem_root)
    assert len(scaffolded) == 9
    for domain_dir in scaffolded:
        assert domain_dir.is_dir()

    # Step 3: Provision mock repos via local fallback into target domains
    config = ProvisioningConfig(
        target_root=ecosystem_root,
        github_org="invalid_mock_org_for_test",
        source_fallback=legacy_source_root,
        dry_run=False,
    )
    status_flow, detail_flow = prov.provision_repo("flowscope", config)
    assert status_flow == "CLONED_FALLBACK"
    assert (ecosystem_root / "systems-programming" / "flowscope" / "main.rs").is_file()

    status_feed, detail_feed = prov.provision_repo("feed-brain-gh", config)
    assert status_feed == "CLONED_FALLBACK"
    assert (ecosystem_root / "software-engineering" / "feed-brain-gh" / "app.py").is_file()

    # Step 4: Validate Relative Path Topology & URI resolution
    rel_path = WorkspaceTopologyMapper.resolve_relative_path("flowscope", "feed-brain-gh")
    assert rel_path == "../../software-engineering/feed-brain-gh"
    assert WorkspaceTopologyMapper.resolve_canonical_uri("flowscope") == "darkos://systems-programming/flowscope"

    # Step 5: Drift Detection on pristine cloned workspace
    detector = WorkspaceDriftDetector()
    drift_map, summary = detector.detect_drift(
        target_root=ecosystem_root,
        source_root=legacy_source_root,
        domain_filter="systems-programming",
    )
    assert "flowscope" in drift_map
    assert drift_map["flowscope"].has_drift is False

    # Step 6: Introduce mutations to source repo to test drift flags
    # 6a. Uncommitted file
    mutated_repo = legacy_source_root / "flowscope"
    (mutated_repo / "uncommitted.txt").write_text("drift data", encoding="utf-8")

    # 6b. Secret .env leak
    (mutated_repo / ".env").write_text("SECRET_KEY=12345", encoding="utf-8")

    # 6c. Orphan node in source root (repo in source not in taxonomy)
    orphan_dir = legacy_source_root / "unregistered_orphan_project"
    _init_git_repo(orphan_dir)

    # Step 7: Re-run drift audit and verify all flags captured
    drift_map_mutated, summary_mutated = detector.detect_drift(
        target_root=ecosystem_root,
        source_root=legacy_source_root,
        domain_filter="systems-programming",
    )
    assert summary_mutated.with_uncommitted >= 1
    assert summary_mutated.with_env >= 1
    assert "unregistered_orphan_project" in summary_mutated.orphans

    flowscope_rec = drift_map_mutated["flowscope"]
    assert len(flowscope_rec.uncommitted_changes) > 0
    assert len(flowscope_rec.untracked_env_files) > 0
    assert any(".env" in f for f in flowscope_rec.untracked_env_files)


def test_cli_e2e_scaffold_and_drift_json(tmp_path: Path, capsys):
    """Test CLI commands end-to-end with structured JSON output."""
    eco_root = tmp_path / "eco"
    src_root = tmp_path / "src"
    _init_git_repo(src_root / "flowscope")

    # CLI Scaffold
    assert main(["workspace", "scaffold", str(eco_root)]) == 0
    captured = capsys.readouterr()
    assert "Scaffolded 9 semantic domains" in captured.out

    # CLI Drift JSON format
    assert main(["workspace", "drift", "--target-root", str(eco_root), "--source-root", str(src_root), "--json"]) == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert "summary" in data
    assert "repositories" in data
    assert data["summary"]["missing_target"] >= 1
