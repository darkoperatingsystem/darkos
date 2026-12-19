"""Tests for SkillHarvester and script consolidation deprecation wrappers."""

from pathlib import Path
import subprocess
import sys
import tempfile
import pytest

from darkos.cli import main
from darkos.control.harvest import HarvestedSkill, SkillHarvester

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_parse_skill_md():
    with tempfile.TemporaryDirectory() as tmpdir:
        skill_dir = Path(tmpdir) / "test-skill"
        skill_dir.mkdir()
        skill_md = skill_dir / "SKILL.md"
        skill_md.write_text(
            "---\nname: test-skill\ndescription: A test skill for harvesting\n---\n# Test Skill\n",
            encoding="utf-8",
        )

        parsed = SkillHarvester.parse_skill_md(skill_md)
        assert parsed is not None
        name, desc = parsed
        assert name == "test-skill"
        assert desc == "A test skill for harvesting"


def test_discover_skills():
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        skill1 = root / "skills" / "skill-a"
        skill1.mkdir(parents=True)
        (skill1 / "SKILL.md").write_text(
            "---\nname: skill-a\ndescription: Skill Alpha\n---\n", encoding="utf-8"
        )

        skill2 = root / "skills" / "skill-b"
        skill2.mkdir(parents=True)
        (skill2 / "SKILL.md").write_text(
            "---\nname: skill-b\ndescription: Skill Beta\n---\n", encoding="utf-8"
        )

        discovered = SkillHarvester.discover_skills([root])
        assert len(discovered) == 2
        assert "skill-a" in discovered
        assert "skill-b" in discovered
        assert discovered["skill-a"].description == "Skill Alpha"


def test_harmonize_skills():
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        source_root = tmp_path / "source"
        target_root = tmp_path / "target"

        skill_dir = source_root / "sample-skill"
        skill_dir.mkdir(parents=True)
        skill_md = skill_dir / "SKILL.md"
        skill_md.write_text(
            "---\nname: sample-skill\ndescription: Sample description\n---\n",
            encoding="utf-8",
        )
        (skill_dir / "helper.py").write_text("# helper", encoding="utf-8")

        skills = SkillHarvester.discover_skills([source_root])
        count = SkillHarvester.harmonize_skills(skills, target_root, dry_run=False)

        assert count == 1
        assert (target_root / "sample-skill" / "SKILL.md").is_file()
        assert (target_root / "sample-skill" / "helper.py").is_file()
        assert (target_root / "INDEX.md").is_file()

        index_text = (target_root / "INDEX.md").read_text(encoding="utf-8")
        assert "sample-skill" in index_text
        assert "Sample description" in index_text


def test_cli_harvest_verify():
    ret = main(["harvest", "--verify", "--scan-roots", str(REPO_ROOT / "skills")])
    assert ret == 0


def test_scripts_deprecation_wrappers():
    # Test scripts/darkos_discover.py
    cmd_discover = [sys.executable, str(REPO_ROOT / "scripts" / "darkos_discover.py"), "--help"]
    res_discover = subprocess.run(
        cmd_discover,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        env={"PYTHONPATH": str(REPO_ROOT / "src")},
    )
    assert res_discover.returncode == 0
    assert "DEPRECATION NOTICE" in res_discover.stderr

    # Test scripts/harvest_collective_skills.py
    cmd_harvest = [sys.executable, str(REPO_ROOT / "scripts" / "harvest_collective_skills.py"), "--help"]
    res_harvest = subprocess.run(
        cmd_harvest,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        env={"PYTHONPATH": str(REPO_ROOT / "src")},
    )
    assert res_harvest.returncode == 0
    assert "DEPRECATION NOTICE" in res_harvest.stderr

    # Test scripts/migrate_workspace.py
    cmd_migrate = [sys.executable, str(REPO_ROOT / "scripts" / "migrate_workspace.py"), "--help"]
    res_migrate = subprocess.run(
        cmd_migrate,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        env={"PYTHONPATH": str(REPO_ROOT / "src")},
    )
    assert res_migrate.returncode == 0
    assert "DEPRECATION NOTICE" in res_migrate.stderr
