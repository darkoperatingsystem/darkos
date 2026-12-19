"""Ecosystem skill harvester and harmonizer for DarkOS (Standard 15)."""

import hashlib
from pathlib import Path
import shutil
import sys
from typing import Dict, List, Optional

from .models import HarvestReport, SkillRecord
from .validator import SkillValidator


class SkillHarvester:
    """Discovers, deduplicates, validates, and harmonizes distributed skills."""

    @classmethod
    def default_scan_roots(cls) -> List[Path]:
        """Resolves standard ecosystem root directories to search for skills."""
        home = Path.home()
        repo_root = Path(__file__).resolve().parent.parent.parent.parent
        roots = [
            repo_root / "skills",
            repo_root.parent / "central_skills" / "skills",
            home / ".gemini/config/skills",
            home / ".gemini/config/plugins",
            home / ".gemini/antigravity-cli/builtin/skills",
        ]
        return [r for r in roots if r.exists()]

    @classmethod
    def discover_skills(
        cls, scan_roots: Optional[List[Path]] = None
    ) -> Dict[str, SkillRecord]:
        """Scans directories for SKILL.md manifests and validates each."""
        roots = scan_roots if scan_roots is not None else cls.default_scan_roots()
        discovered: Dict[str, SkillRecord] = {}

        for root in roots:
            if not root.exists():
                continue
            for skill_md in root.rglob("SKILL.md"):
                if any(x in skill_md.parts for x in [".git", "node_modules", ".venv", "venv", "__pycache__"]):
                    continue
                try:
                    content = skill_md.read_text(encoding="utf-8")
                except Exception:
                    continue

                meta, _ = SkillValidator.parse_frontmatter(content)
                name = meta.get("name") or skill_md.parent.name
                desc = meta.get("description") or "Dark Factory Agent Skill"
                cat = meta.get("category", "general")

                v_res = SkillValidator.validate_content(content, expected_name=name)

                record = SkillRecord(
                    name=name,
                    description=desc,
                    path=skill_md.parent,
                    skill_md_path=skill_md,
                    category=cat,
                    is_valid=v_res.is_valid,
                    error=v_res.errors[0] if v_res.errors else None,
                    source_origin=str(root),
                )

                if name in discovered:
                    existing = discovered[name]
                    if existing.content_hash == record.content_hash:
                        continue
                    # Prefer central_skills or factory_instructions as authoritative
                    if "central_skills" in str(existing.path) or "factory_instructions" in str(existing.path):
                        continue
                discovered[name] = record

        return discovered

    @classmethod
    def generate_index_markdown(cls, skills: Dict[str, SkillRecord]) -> str:
        """Generates a relative-link markdown index for central_skills (Standard 22 compliant)."""
        lines = [
            "# Central Skills Directory & Catalog 🧰",
            "",
            "> Master registry of all harvested and verified Dark Software Factory agent skills.",
            "> Synchronized automatically via `darkos skill harvest` (Standard 15).",
            "",
            f"**Total Registered Skills:** {len(skills)}  ",
            "**Tier:** Tier 10 (Infimum / Foundational Infrastructure)  ",
            "",
            "---",
            "",
            "## 📋 Master Capability Matrix",
            "",
            "| Skill Name | Description | Category | Source Origin |",
            "| :--- | :--- | :--- | :--- |",
        ]

        for name in sorted(skills.keys()):
            s = skills[name]
            clean_desc = s.description.replace("|", "\\|")
            lines.append(f"| **[`{name}`](./{name}/SKILL.md)** | {clean_desc} | `{s.category}` | `{s.path}` |")

        lines.extend([
            "",
            "---",
            "",
            "## 🚀 Usage & Invocations",
            "All skills are available across ecosystem swarms and can be invoked directly or via `/skill-name`.",
            "",
        ])
        return "\n".join(lines)

    @classmethod
    def harmonize_skills(
        cls,
        skills: Dict[str, SkillRecord],
        target_dir: Path,
        dry_run: bool = False,
    ) -> HarvestReport:
        """Harmonizes discovered skills into the destination vault."""
        target_dir.mkdir(parents=True, exist_ok=True)
        report = HarvestReport(discovered_count=len(skills))

        for name, skill in sorted(skills.items()):
            if not skill.is_valid:
                report.skipped_count += 1
                report.warnings.append(f"Skipped invalid skill '{name}': {skill.error}")
                continue

            dest_dir = target_dir / name
            if dest_dir.resolve() == skill.path.resolve():
                report.skipped_count += 1
                continue

            if not dry_run:
                try:
                    dest_dir.mkdir(parents=True, exist_ok=True)
                    for item in skill.path.iterdir():
                        if item.name.startswith("."):
                            continue
                        dest_item = dest_dir / item.name
                        if item.is_dir():
                            shutil.copytree(item, dest_item, dirs_exist_ok=True)
                        else:
                            shutil.copy2(item, dest_item)
                    report.harmonized_count += 1
                except Exception as exc:
                    report.errors.append(f"Error copying '{name}': {exc}")
            else:
                report.harmonized_count += 1

        if not dry_run:
            index_content = cls.generate_index_markdown(skills)
            (target_dir / "INDEX.md").write_text(index_content, encoding="utf-8")

        return report

    @classmethod
    def harvest(
        cls,
        target_dir: Optional[Path] = None,
        scan_roots: Optional[List[Path]] = None,
        dry_run: bool = False,
        verify: bool = False,
    ) -> int:
        """Entrypoint executing the complete harvesting pipeline."""
        if target_dir is None:
            repo_root = Path(__file__).resolve().parent.parent.parent.parent
            target_dir = repo_root.parent / "central_skills" / "skills"

        print("🌐 Scanning Dark Software Factory Ecosystem for Agent Skills...")
        skills = cls.discover_skills(scan_roots)
        print(f"  🔍 Discovered {len(skills)} unique skills across scan roots.")

        if verify:
            invalid = [s for s in skills.values() if not s.is_valid]
            if invalid:
                print(f"  ❌ Verification failed: {len(invalid)} invalid skills detected:")
                for inv in invalid:
                    print(f"    - {inv.name}: {inv.error}")
                return 1
            print("  ✅ Verification complete: all discovered skills have valid schemas.")
            return 0

        report = cls.harmonize_skills(skills, target_dir, dry_run=dry_run)
        action_verb = "Would harmonize" if dry_run else "Successfully harmonized"
        print(f"🎉 {action_verb} {report.harmonized_count} skills into {target_dir}")
        if report.skipped_count:
            print(f"  ℹ️ Skipped {report.skipped_count} skills (identical or invalid).")
        if not dry_run:
            print(f"📄 Master index updated: {target_dir / 'INDEX.md'}")
        return 0 if not report.errors else 1
