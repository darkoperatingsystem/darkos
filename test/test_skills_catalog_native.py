"""Tests for DarkOS in-process skill catalog, validator, and harvester (Phase 58.3)."""

from pathlib import Path
import tempfile
import pytest

from darkos.cli import main
from darkos.skills.catalog import SkillCatalog
from darkos.skills.harvester import SkillHarvester
from darkos.skills.models import HarvestReport, SkillCatalogIndex, SkillRecord, ValidationResult
from darkos.skills.validator import SkillValidator


@pytest.fixture
def mock_skills_environment():
    """Creates a temporary workspace containing valid and invalid skill directories."""
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        source_dir = root / "source_skills"
        dest_dir = root / "target_skills"
        source_dir.mkdir()
        dest_dir.mkdir()

        # Valid skill 1
        skill1 = source_dir / "valid-skill"
        skill1.mkdir()
        (skill1 / "SKILL.md").write_text(
            "---\nname: valid-skill\ndescription: A valid agent skill for testing\ncategory: testing\n---\n"
            "# Valid Skill\nInstructions on how to execute this skill successfully.\n",
            encoding="utf-8",
        )

        # Valid skill 2
        skill2 = source_dir / "sec-audit"
        skill2.mkdir()
        (skill2 / "SKILL.md").write_text(
            "---\nname: sec-audit\ndescription: Security auditing agent skill\ncategory: security\n---\n"
            "# Security Audit\nProvides thorough security review capabilities.\n",
            encoding="utf-8",
        )

        # Invalid skill (missing name in frontmatter)
        skill3 = source_dir / "broken-skill"
        skill3.mkdir()
        (skill3 / "SKILL.md").write_text(
            "---\ndescription: Broken skill without name\n---\n# Broken Skill\nNo name.\n",
            encoding="utf-8",
        )

        # Invalid skill (forbidden file:/// absolute URL per Standard 22)
        skill4 = source_dir / "bad-url-skill"
        skill4.mkdir()
        (skill4 / "SKILL.md").write_text(
            "---\nname: bad-url-skill\ndescription: Skill containing forbidden absolute file link\n---\n"
            "# Bad URL\nSee [doc](file:///etc/hosts) for details.\n",
            encoding="utf-8",
        )

        yield root, source_dir, dest_dir


def test_skill_models(mock_skills_environment):
    root, source, _ = mock_skills_environment
    skill_path = source / "valid-skill"
    record = SkillRecord(
        name="valid-skill",
        description="Test description",
        path=skill_path,
        skill_md_path=skill_path / "SKILL.md",
    )
    assert record.name == "valid-skill"
    assert record.content_hash != ""
    assert record.is_valid is True

    report = HarvestReport(discovered_count=2, harmonized_count=2)
    assert report.discovered_count == 2
    assert report.skipped_count == 0

    idx = SkillCatalogIndex(total_skills=1, skills={"valid-skill": record})
    assert idx.total_skills == 1


def test_skill_validator(mock_skills_environment):
    _, source, _ = mock_skills_environment

    # Valid skill
    res1 = SkillValidator.validate_skill_dir(source / "valid-skill")
    assert res1.is_valid is True
    assert len(res1.errors) == 0

    # Missing frontmatter
    no_fm = SkillValidator.validate_content("# Plain Markdown\nNo frontmatter.")
    assert no_fm.is_valid is False
    assert any("Missing mandatory YAML frontmatter" in e for e in no_fm.errors)

    # Missing name
    res3 = SkillValidator.validate_skill_dir(source / "broken-skill")
    assert res3.is_valid is False
    assert any("missing required 'name'" in e for e in res3.errors)

    # Standard 22 violation
    res4 = SkillValidator.validate_skill_dir(source / "bad-url-skill")
    assert res4.is_valid is False
    assert any("Standard 22 violation" in e for e in res4.errors)


def test_skill_catalog(mock_skills_environment):
    _, source, _ = mock_skills_environment
    catalog = SkillCatalog(search_paths=[source])
    index = catalog.refresh()

    assert index.total_skills >= 2
    assert "valid-skill" in index.skills
    assert "sec-audit" in index.skills

    # Query filtering
    filtered = catalog.list(query="security")
    assert len(filtered) == 1
    assert filtered[0].name == "sec-audit"

    # Category filtering
    cat_filtered = catalog.list(category="testing")
    assert len(cat_filtered) == 1
    assert cat_filtered[0].name == "valid-skill"

    # Detail rendering
    detail = catalog.render_detail(catalog.get("valid-skill"))
    assert "Skill Name   : valid-skill" in detail
    assert "VALID (Passed Schema)" in detail

    # Table rendering
    table = catalog.render_table()
    assert "SKILL NAME" in table
    assert "valid-skill" in table


def test_skill_harvester(mock_skills_environment):
    _, source, dest = mock_skills_environment
    skills = SkillHarvester.discover_skills(scan_roots=[source])

    assert "valid-skill" in skills
    assert "sec-audit" in skills
    assert skills["valid-skill"].is_valid is True
    assert skills["broken-skill"].is_valid is False

    # Dry-run harmonization
    dry_report = SkillHarvester.harmonize_skills(skills, dest, dry_run=True)
    assert dry_report.harmonized_count == 2
    assert dry_report.skipped_count >= 1
    assert not (dest / "valid-skill").exists()

    # Real harmonization
    real_report = SkillHarvester.harmonize_skills(skills, dest, dry_run=False)
    assert real_report.harmonized_count == 2
    assert (dest / "valid-skill" / "SKILL.md").exists()
    assert (dest / "sec-audit" / "SKILL.md").exists()
    assert (dest / "INDEX.md").exists()

    index_text = (dest / "INDEX.md").read_text()
    assert "file://" not in index_text
    assert "[`valid-skill`](./valid-skill/SKILL.md)" in index_text


def test_skill_cli_list(capsys):
    ret = main(["skill", "list"])
    assert ret == 0
    captured = capsys.readouterr()
    assert "SKILL NAME" in captured.out
    assert "Total:" in captured.out


def test_skill_cli_show(capsys):
    ret = main(["skill", "show", "release"])
    assert ret == 0
    captured = capsys.readouterr()
    assert "Skill Name   : release" in captured.out
    assert "VALID" in captured.out


def test_skill_cli_validate(mock_skills_environment, capsys):
    _, source, _ = mock_skills_environment
    ret = main(["skill", "validate", str(source / "valid-skill")])
    assert ret == 0
    captured = capsys.readouterr()
    assert "validated successfully" in captured.out

    ret_bad = main(["skill", "validate", str(source / "broken-skill")])
    assert ret_bad == 1
