"""Unit and Integration Tests for DarkOS System Discovery & Assimilation Planner."""

import json
import subprocess
from pathlib import Path

import pytest
from darkos.cli import main
from darkos.discover import (
    AssimilationAction,
    DiscoveredItem,
    DiscoveryReport,
    DiscoveryReporter,
    ItemType,
    RepoHealth,
    StratumTier,
    SystemScanner,
)


@pytest.fixture
def mock_filesystem(tmp_path: Path) -> Path:
    """Create a realistic directory tree with git and non-git projects."""
    root = tmp_path / "workstation"
    root.mkdir()

    # 1. Rust Git Repo
    rust_repo = root / "core-engine"
    rust_repo.mkdir()
    (rust_repo / ".git").mkdir()
    (rust_repo / ".git" / "HEAD").write_text("ref: refs/heads/main\n")
    (rust_repo / ".git" / "config").write_text('[remote "origin"]\n  url = https://github.com/bsommers/core-engine.git\n')
    (rust_repo / "Cargo.toml").write_text('[package]\nname = "core-engine"\n[dependencies]\ntokio = "1.0"\n')
    (rust_repo / "README.md").write_text("# Core Engine\n")

    # 2. Python Git Repo with Dark Factory context
    py_repo = root / "data-brain"
    py_repo.mkdir()
    (py_repo / ".git").mkdir()
    (py_repo / ".git" / "HEAD").write_text("ref: refs/heads/develop\n")
    (py_repo / ".git" / "config").write_text('[remote "origin"]\n  url = https://github.com/bsommers/data-brain.git\n')
    (py_repo / "pyproject.toml").write_text('[project]\nname = "data-brain"\ndependencies = ["networkx", "fastapi"]\n')
    (py_repo / ".planning").mkdir()
    (py_repo / ".planning" / "INTENT.md").write_text("# Intent\n")
    (py_repo / "README.md").write_text("# Data Brain\n")

    # 3. Frontend Non-Git Project
    fe_project = root / "dashboard-ui"
    fe_project.mkdir()
    (fe_project / "package.json").write_text('{"name": "dashboard-ui", "dependencies": {"react": "^18.0.0"}}\n')
    (fe_project / "tsconfig.json").write_text('{"compilerOptions": {}}\n')
    (fe_project / "README.md").write_text("# Dashboard UI\n")

    # 4. Ignored Cache Directory
    cache_dir = root / ".cache" / "unwanted-repo"
    cache_dir.mkdir(parents=True)
    (cache_dir / ".git").mkdir()

    return root


def test_models_serialization():
    item = DiscoveredItem(
        path="/tmp/test",
        name="test-repo",
        item_type=ItemType.GIT_REPO,
        primary_language="Rust",
        recommended_tier=StratumTier.TIER_20,
        assimilation_action=AssimilationAction.DIRECT_INGEST,
        git_health=RepoHealth.CLEAN,
    )
    d = item.to_dict()
    assert d["name"] == "test-repo"
    assert d["item_type"] == "git_repo"
    assert d["git_health"] == "clean"
    assert d["recommended_tier"] == StratumTier.TIER_20.value
    assert d["assimilation_action"] == "direct_ingest"

    report = DiscoveryReport(
        scanned_root="/tmp",
        timestamp="2026-09-14T00:00:00Z",
        hostname="mac-book",
        platform="Darwin",
        items=[item],
    )
    rd = report.to_dict()
    assert len(rd["items"]) == 1
    assert rd["hostname"] == "mac-book"


def test_system_scanner(mock_filesystem: Path):
    scanner = SystemScanner(max_depth=4, include_non_git=True)
    report = scanner.scan(mock_filesystem)

    assert report.total_items == 3  # core-engine, data-brain, dashboard-ui (.cache is ignored)
    assert report.git_repos_count == 2
    assert report.non_git_projects_count == 1
    assert report.dark_factory_aware_count == 1

    item_names = {i.name: i for i in report.items}
    assert "core-engine" in item_names
    assert "data-brain" in item_names
    assert "dashboard-ui" in item_names

    # Verify Rust repo
    rust_item = item_names["core-engine"]
    assert rust_item.has_git is True
    assert rust_item.primary_language == "Rust"
    assert rust_item.git_branch == "main"
    assert "https://github.com/bsommers/core-engine.git" in rust_item.git_remote_url
    assert "Tokio" in rust_item.frameworks
    assert rust_item.has_readme is True

    # Verify Python repo with Dark Factory
    py_item = item_names["data-brain"]
    assert py_item.has_git is True
    assert py_item.primary_language == "Python"
    assert py_item.git_branch == "develop"
    assert py_item.is_dark_factory_aware is True
    assert py_item.recommended_domain == "meta"  # 'brain' triggers meta domain

    # Verify Frontend non-git project
    fe_item = item_names["dashboard-ui"]
    assert fe_item.has_git is False
    assert fe_item.primary_language == "TypeScript"
    assert "React" in fe_item.frameworks
    assert fe_item.recommended_tier == StratumTier.TIER_70
    assert fe_item.recommended_domain == "ui"
    assert fe_item.assimilation_action == AssimilationAction.GIT_INIT_REQUIRED


def test_discovery_reporter(mock_filesystem: Path):
    scanner = SystemScanner(max_depth=4)
    report = scanner.scan(mock_filesystem)

    # JSON Catalog
    json_catalog = DiscoveryReporter.to_json(report)
    parsed = json.loads(json_catalog)
    assert parsed["version"] == "1.0.0"
    assert parsed["metadata"]["summary"]["total_items"] == 3
    assert len(parsed["nodes"]) == 3
    assert "assimilation_plan" in parsed
    assert "dashboard-ui" in parsed["assimilation_plan"]["requires_git_init"]

    # Markdown Report
    md_report = DiscoveryReporter.to_markdown(report)
    assert "# 🧭 DarkOS System Discovery & Assimilation Pre-Flight Report" in md_report
    assert "core-engine" in md_report
    assert "data-brain" in md_report
    assert "dashboard-ui" in md_report
    assert "Capability Poset Lattice Breakdown" in md_report


def test_cli_discover_command(mock_filesystem: Path, tmp_path: Path, capsys):
    out_json = tmp_path / "out_catalog.json"
    out_report = tmp_path / "out_report.md"

    ret = main([
        "discover",
        str(mock_filesystem),
        "--output",
        str(out_json),
        "--report",
        str(out_report),
        "--json",
    ])
    assert ret == 0

    assert out_json.is_file()
    assert out_report.is_file()

    catalog_data = json.loads(out_json.read_text())
    assert catalog_data["metadata"]["summary"]["total_items"] == 3

    report_text = out_report.read_text()
    assert "Executive Inventory Summary" in report_text

    captured = capsys.readouterr()
    assert '"version": "1.0.0"' in captured.out
