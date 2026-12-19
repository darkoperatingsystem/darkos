"""Skill schema and compliance validator for DarkOS (Standard 01 / Standard 15)."""

from pathlib import Path
import re
from typing import Dict, Tuple

from .models import ValidationResult


class SkillValidator:
    """Validates skill structures, YAML frontmatter, and factory constraints."""

    FRONTMATTER_PATTERN = re.compile(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", re.DOTALL)
    IDENTIFIER_PATTERN = re.compile(r"^[a-zA-Z0-9_\-\.]+$")

    @classmethod
    def parse_frontmatter(cls, content: str) -> Tuple[Dict[str, str], str]:
        """Extracts key-value pairs from YAML frontmatter and returns body."""
        match = cls.FRONTMATTER_PATTERN.match(content)
        if not match:
            return {}, content

        raw_yaml = match.group(1)
        body = content[match.end() :]
        meta: Dict[str, str] = {}

        for line in raw_yaml.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if ":" in line:
                key, val = line.split(":", 1)
                meta[key.strip()] = val.strip().strip("'\"")

        return meta, body

    @classmethod
    def validate_content(cls, content: str, expected_name: str = "") -> ValidationResult:
        """Validates skill markdown text, frontmatter, and link compliance."""
        errors = []
        warnings = []

        if not content.strip():
            return ValidationResult(is_valid=False, errors=["Skill file is empty"])

        match = cls.FRONTMATTER_PATTERN.match(content)
        if not match:
            return ValidationResult(
                is_valid=False,
                errors=["Missing mandatory YAML frontmatter delimiters (---)"],
            )

        meta, body = cls.parse_frontmatter(content)

        name = meta.get("name", "")
        if not name:
            errors.append("Frontmatter missing required 'name' field")
        elif not cls.IDENTIFIER_PATTERN.match(name):
            errors.append(f"Invalid skill name '{name}'; must be alphanumeric, hyphen, or underscore")
        elif expected_name and name != expected_name:
            warnings.append(f"Skill name '{name}' does not match directory '{expected_name}'")

        desc = meta.get("description", "")
        if not desc:
            errors.append("Frontmatter missing required 'description' field")
        elif len(desc.strip()) < 10:
            warnings.append("Description is short; recommend detailed summary of skill capability")

        # Standard 22 check: absolute URLs / file:/// forbidden
        if "file:///" in content:
            errors.append("Standard 22 violation: forbidden absolute 'file:///' URL detected")

        # Standard 01 check: verify skill body contains instruction or documentation
        if len(body.strip()) < 20:
            warnings.append("Skill body contains minimal instructions (< 20 characters)")

        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        )

    @classmethod
    def validate_skill_dir(cls, skill_dir: Path) -> ValidationResult:
        """Validates a single skill directory and its SKILL.md file."""
        if not skill_dir.exists() or not skill_dir.is_dir():
            return ValidationResult(
                is_valid=False, errors=[f"Directory does not exist: {skill_dir}"]
            )

        skill_md = skill_dir / "SKILL.md"
        if not skill_md.exists():
            return ValidationResult(
                is_valid=False, errors=[f"Missing mandatory SKILL.md in {skill_dir}"]
            )

        try:
            content = skill_md.read_text(encoding="utf-8")
        except Exception as exc:
            return ValidationResult(
                is_valid=False, errors=[f"Failed reading SKILL.md: {exc}"]
            )

        return cls.validate_content(content, expected_name=skill_dir.name)

    @classmethod
    def validate_all(cls, root_dir: Path) -> Dict[str, ValidationResult]:
        """Scans a root directory for skills and validates each discovered skill."""
        results: Dict[str, ValidationResult] = {}
        if not root_dir.exists():
            return results

        for skill_md in root_dir.rglob("SKILL.md"):
            skill_dir = skill_md.parent
            results[skill_dir.name] = cls.validate_skill_dir(skill_dir)

        return results
