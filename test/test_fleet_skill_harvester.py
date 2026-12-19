"""Tests for FleetSkillHarvester and darkos skills harvest-fleet."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from darkos.commands.skill_cmd import SkillCommand
from darkos.skills.fleet_harvester import FleetSkillHarvester
from darkos.skills.models import FleetHarvestRecord, FleetHarvestSummary


def test_fleet_harvest_models_serialization():
    """Asserts FleetHarvestRecord and FleetHarvestSummary serialize correctly."""
    rec = FleetHarvestRecord(
        skill_name="code-audit",
        repo_name="tool-audit",
        domain="software-engineering",
        source_path="/tmp/skill/SKILL.md",
        status="HARMONIZED",
        category="security",
        content_hash="abc1234",
    )
    summary = FleetHarvestSummary(
        manifest_path="/tmp/manifest.json",
        vault_dir="/tmp/vault",
        total_repos_scanned=5,
        total_skills_discovered=2,
        harmonized_count=1,
        duplicate_count=1,
        invalid_count=0,
        skipped_count=0,
        records=[rec],
        duration_seconds=0.45,
    )

    data = summary.to_dict()
    assert data["total_repos_scanned"] == 5
    assert data["harmonized_count"] == 1
    assert data["records"][0]["skill_name"] == "code-audit"

    json_str = summary.to_json()
    roundtrip = json.loads(json_str)
    assert roundtrip["total_repos_scanned"] == 5
    assert roundtrip["records"][0]["status"] == "HARMONIZED"


def _create_skill(skill_dir: Path, name: str, description: str, category: str = "general") -> Path:
    skill_dir.mkdir(parents=True, exist_ok=True)
    skill_md = skill_dir / "SKILL.md"
    content = (
        f"---\n"
        f"name: {name}\n"
        f"description: {description}\n"
        f"category: {category}\n"
        f"---\n\n"
        f"# {name.title()}\n\n"
        f"Comprehensive documentation for {name}.\n"
    )
    skill_md.write_text(content, encoding="utf-8")
    return skill_md


def test_fleet_skill_harvester_basic(tmp_path: Path):
    """Asserts discovery, validation, and staging of fleet skills into canonical vault."""
    repo1 = tmp_path / "repo1"
    repo2 = tmp_path / "repo2"
    _create_skill(repo1 / "skills" / "data-munger", "data-munger", "Cleans and transforms raw datasets.")
    _create_skill(repo2 / ".agents" / "skills" / "cloud-deployer", "cloud-deployer", "Deploys to cloud clusters.")

    manifest_path = tmp_path / "admitted_fleet.json"
    manifest_data = {
        "records": [
            {
                "repo_name": "repo1",
                "domain": "data-science",
                "staged_path": str(repo1),
            },
            {
                "repo_name": "repo2",
                "domain": "infrastructure-devops",
                "staged_path": str(repo2),
            },
        ]
    }
    manifest_path.write_text(json.dumps(manifest_data), encoding="utf-8")

    vault_dir = tmp_path / "vault"
    harvester = FleetSkillHarvester(vault_dir=vault_dir)
    summary = harvester.harvest_from_manifest(manifest_path)

    assert summary.total_repos_scanned == 2
    assert summary.total_skills_discovered == 2
    assert summary.harmonized_count == 2
    assert summary.duplicate_count == 0

    assert (vault_dir / "data-munger" / "SKILL.md").exists()
    assert (vault_dir / "cloud-deployer" / "SKILL.md").exists()


def test_fleet_skill_harvester_deduplication(tmp_path: Path):
    """Asserts skills with duplicate names or hashes are skipped."""
    vault_dir = tmp_path / "vault"
    _create_skill(vault_dir / "existing-tool", "existing-tool", "Existing tool description.")

    repo = tmp_path / "repo_dup"
    _create_skill(repo / "skills" / "existing-tool", "existing-tool", "Existing tool description.")

    manifest_path = tmp_path / "admitted_fleet.json"
    manifest_data = {
        "records": [
            {
                "repo_name": "repo_dup",
                "domain": "software-engineering",
                "staged_path": str(repo),
            }
        ]
    }
    manifest_path.write_text(json.dumps(manifest_data), encoding="utf-8")

    harvester = FleetSkillHarvester(vault_dir=vault_dir)
    summary = harvester.harvest_from_manifest(manifest_path)

    assert summary.total_skills_discovered == 1
    assert summary.duplicate_count == 1
    assert summary.harmonized_count == 0
    assert summary.records[0].status == "DUPLICATE"


def test_fleet_skill_harvester_invalid_schema(tmp_path: Path):
    """Asserts invalid skills without required frontmatter are flagged and skipped."""
    repo = tmp_path / "broken_repo"
    bad_dir = repo / "skills" / "bad-skill"
    bad_dir.mkdir(parents=True, exist_ok=True)
    # Missing description in frontmatter
    (bad_dir / "SKILL.md").write_text("---\nname: bad-skill\n---\n# Bad Skill\n", encoding="utf-8")

    manifest_path = tmp_path / "admitted_fleet.json"
    manifest_data = {
        "records": [
            {
                "repo_name": "broken_repo",
                "domain": "software-engineering",
                "staged_path": str(repo),
            }
        ]
    }
    manifest_path.write_text(json.dumps(manifest_data), encoding="utf-8")

    vault_dir = tmp_path / "vault"
    harvester = FleetSkillHarvester(vault_dir=vault_dir)
    summary = harvester.harvest_from_manifest(manifest_path)

    assert summary.total_skills_discovered == 1
    assert summary.invalid_count == 1
    assert summary.harmonized_count == 0
    assert summary.records[0].status == "INVALID"
    assert not (vault_dir / "bad-skill").exists()


def test_fleet_skill_harvester_dry_run(tmp_path: Path):
    """Asserts dry-run mode does not modify vault directory."""
    repo = tmp_path / "dry_repo"
    _create_skill(repo / "skills" / "dry-skill", "dry-skill", "Testing dry run execution mode.")

    manifest_path = tmp_path / "admitted_fleet.json"
    manifest_data = {
        "records": [
            {
                "repo_name": "dry_repo",
                "domain": "software-engineering",
                "staged_path": str(repo),
            }
        ]
    }
    manifest_path.write_text(json.dumps(manifest_data), encoding="utf-8")

    vault_dir = tmp_path / "vault"
    harvester = FleetSkillHarvester(vault_dir=vault_dir)
    summary = harvester.harvest_from_manifest(manifest_path, dry_run=True)

    assert summary.total_skills_discovered == 1
    assert summary.harmonized_count == 1
    assert not (vault_dir / "dry-skill").exists()


def test_cli_skill_harvest_fleet_dispatch(tmp_path: Path, capsys):
    """Asserts SkillCommand executes harvest-fleet action with JSON output."""
    repo = tmp_path / "cli_repo"
    _create_skill(repo / "skills" / "cli-skill", "cli-skill", "CLI tool skill.")

    manifest_path = tmp_path / "admitted_fleet.json"
    manifest_data = {
        "records": [
            {
                "repo_name": "cli_repo",
                "domain": "software-engineering",
                "staged_path": str(repo),
            }
        ]
    }
    manifest_path.write_text(json.dumps(manifest_data), encoding="utf-8")

    vault_dir = tmp_path / "cli_vault"
    cmd = SkillCommand()
    args = argparse.Namespace(
        skill_action="harvest-fleet",
        manifest=manifest_path,
        vault_dir=vault_dir,
        dry_run=False,
        json=True,
    )

    ret = cmd.execute(args)
    assert ret == 0

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["total_repos_scanned"] == 1
    assert payload["harmonized_count"] == 1
    assert (vault_dir / "cli-skill" / "SKILL.md").exists()
