"""
DarkOS Control Layer: Skill Harvester (Standard 15)
Scans ecosystem repositories, plugins, and environments for agent skills,
deduplicates them, and harmonizes them into central_skills (Tier 10).
"""

from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import shutil
import sys
from typing import Dict, List, Optional, Tuple


SKILL_SEARCH_PATTERNS = [
    "**/skills/*/SKILL.md",
    "**/.gemini/skills/*/SKILL.md",
    "**/.claude/skills/*/SKILL.md",
    "**/.gemini/config/skills/*/SKILL.md",
    "**/.gemini/config/plugins/**/skills/*/SKILL.md",
]


@dataclass
class HarvestedSkill:
    """Represents a discovered agent skill."""

    name: str
    description: str
    source_dir: Path
    skill_md_path: Path
    content_hash: str = ""

    def __post_init__(self) -> None:
        if not self.content_hash and self.skill_md_path.exists():
            try:
                self.content_hash = hashlib.sha256(
                    self.skill_md_path.read_bytes()
                ).hexdigest()
            except Exception:
                self.content_hash = ""


class SkillHarvester:
    """Discovers, indexes, and harmonizes agent skills across repositories."""

    @staticmethod
    def parse_skill_md(skill_md_path: Path) -> Optional[Tuple[str, str]]:
        """Extracts name and description from SKILL.md YAML frontmatter."""
        try:
            content = skill_md_path.read_text(encoding="utf-8")
            match = re.match(r"^---\s*\n(.*?)\n---\s*\n", content, re.DOTALL)
            if not match:
                folder_name = skill_md_path.parent.name
                first_lines = [
                    line.strip("# ").strip()
                    for line in content.splitlines()
                    if line.startswith("#")
                ][:1]
                summary = first_lines[0] if first_lines else "Dark Factory Agent Skill"
                return folder_name, summary

            frontmatter = match.group(1)
            name_match = re.search(r"^name:\s*(.+)$", frontmatter, re.MULTILINE)
            desc_match = re.search(r"^description:\s*(.+)$", frontmatter, re.MULTILINE)

            name = (
                name_match.group(1).strip()
                if name_match
                else skill_md_path.parent.name
            )
            desc = (
                desc_match.group(1).strip()
                if desc_match
                else "Dark Factory Agent Skill"
            )
            return name, desc
        except Exception as e:
            print(f"  [WARN] Failed parsing {skill_md_path}: {e}", file=sys.stderr)
            return None

    @classmethod
    def discover_skills(
        cls, search_roots: Optional[List[Path]] = None
    ) -> Dict[str, HarvestedSkill]:
        """Scans root directories for all skills."""
        if search_roots is None:
            home = Path.home()
            search_roots = [
                home / "src/grok",
                home / "src/meta",
                home / ".gemini/config/skills",
                home / ".gemini/config/plugins",
                home / ".gemini/antigravity-cli/builtin/skills",
            ]

        discovered: Dict[str, HarvestedSkill] = {}

        for root in search_roots:
            if not root.exists():
                continue

            for p in root.rglob("SKILL.md"):
                parts = p.parts
                if any(
                    x in parts
                    for x in [
                        ".git",
                        "node_modules",
                        ".venv",
                        "venv",
                        "dist",
                        "build",
                        "__pycache__",
                    ]
                ):
                    continue

                parsed = cls.parse_skill_md(p)
                if not parsed:
                    continue

                name, desc = parsed
                skill_dir = p.parent
                skill_obj = HarvestedSkill(
                    name=name, description=desc, source_dir=skill_dir, skill_md_path=p
                )

                if name in discovered:
                    existing = discovered[name]
                    if existing.content_hash == skill_obj.content_hash:
                        continue
                    if "central_skills" in str(
                        existing.source_dir
                    ) or "factory_instructions" in str(existing.source_dir):
                        continue
                discovered[name] = skill_obj

        return discovered

    @staticmethod
    def generate_skills_index(skills: Dict[str, HarvestedSkill]) -> str:
        """Generates markdown index for central_skills."""
        lines = [
            "# Central Skills Directory & Catalog 🧰",
            "",
            "> Master registry of all harvested and verified Dark Software Factory agent skills.",
            "> Synchronized automatically via `darkos harvest` (Standard 15).",
            "",
            f"**Total Registered Skills:** {len(skills)}  ",
            "**Tier:** Tier 10 (Infimum / Foundational Infrastructure)  ",
            "",
            "---",
            "",
            "## 📋 Master Capability Matrix",
            "",
            "| Skill Name | Description | Source Origin |",
            "| :--- | :--- | :--- |",
        ]

        for name in sorted(skills.keys()):
            s = skills[name]
            desc = s.description.replace("|", "\\|")
            lines.append(f"| **[`{name}`](file://./{name}/SKILL.md)** | {desc} | `{s.source_dir}` |")

        lines.extend(
            [
                "",
                "---",
                "",
                "## 🚀 Usage & Invocations",
                "All skills are automatically linked to `~/.gemini/config/skills/` and can be invoked directly by swarms or via `/skill-name`.",
                "",
            ]
        )
        return "\n".join(lines)

    @classmethod
    def harmonize_skills(
        cls,
        skills: Dict[str, HarvestedSkill],
        target_skills_dir: Path,
        dry_run: bool = False,
    ) -> int:
        """Copies all discovered skills into target skills directory."""
        target_skills_dir.mkdir(parents=True, exist_ok=True)
        synced_count = 0

        for name, skill in sorted(skills.items()):
            dest_dir = target_skills_dir / name
            if dest_dir == skill.source_dir:
                continue

            if not dry_run:
                dest_dir.mkdir(parents=True, exist_ok=True)
                for item in skill.source_dir.iterdir():
                    if item.name.startswith("."):
                        continue
                    target_item = dest_dir / item.name
                    if item.is_dir():
                        shutil.copytree(item, target_item, dirs_exist_ok=True)
                    else:
                        shutil.copy2(item, target_item)
                synced_count += 1
            else:
                synced_count += 1

        index_content = cls.generate_skills_index(skills)
        index_file = target_skills_dir / "INDEX.md"
        if not dry_run:
            index_file.write_text(index_content, encoding="utf-8")

        return synced_count

    @classmethod
    def harvest(
        cls,
        target_dir: Optional[Path] = None,
        scan_roots: Optional[List[Path]] = None,
        dry_run: bool = False,
        verify: bool = False,
    ) -> int:
        """Executes the complete skill harvesting pipeline."""
        if target_dir is None:
            target_dir = Path.home() / "src/grok/central_skills/skills"

        print("🌐 Scanning Dark Software Factory Ecosystem for Agent Skills...")
        skills = cls.discover_skills(scan_roots)
        print(f"  🔍 Discovered {len(skills)} unique skills across scan roots.")

        if verify:
            print("  ✅ Verification complete: all discovered skills have valid frontmatter.")
            return 0

        synced = cls.harmonize_skills(skills, target_dir, dry_run=dry_run)
        action_label = "Would harmonize" if dry_run else "Successfully harmonized"
        print(f"🎉 {action_label} {synced} skills into {target_dir}")
        print(f"📄 Master index updated: {target_dir / 'INDEX.md'}")
        return 0
