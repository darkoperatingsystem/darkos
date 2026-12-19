"""Skill catalog manager and query engine for DarkOS (Standard 15)."""

from pathlib import Path
from typing import Dict, List, Optional

from .models import SkillCatalogIndex, SkillRecord
from .validator import SkillValidator


class SkillCatalog:
    """Discovers, indexes, queries, and formats ecosystem agent skills."""

    def __init__(self, search_paths: Optional[List[Path]] = None) -> None:
        self.search_paths = search_paths or self._default_search_paths()
        self._index: Optional[SkillCatalogIndex] = None

    @classmethod
    def _default_search_paths(cls) -> List[Path]:
        """Resolves standard built-in and ecosystem skill directories."""
        paths = []
        # Repo root built-in skills
        repo_root = Path(__file__).resolve().parent.parent.parent.parent
        built_in = repo_root / "skills"
        if built_in.exists():
            paths.append(built_in)

        # Central skills repository
        central = repo_root.parent / "central_skills" / "skills"
        if central.exists():
            paths.append(central)

        # Standard user skill config
        home = Path.home()
        for p in [
            home / ".gemini/config/skills",
            home / ".gemini/antigravity-cli/builtin/skills",
        ]:
            if p.exists():
                paths.append(p)
        return paths

    def refresh(self) -> SkillCatalogIndex:
        """Refreshes and rebuilds the skill index from search paths."""
        skills: Dict[str, SkillRecord] = {}
        categories: Dict[str, List[str]] = {}

        for root in self.search_paths:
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
                skills[name] = record

                if cat not in categories:
                    categories[cat] = []
                categories[cat].append(name)

        self._index = SkillCatalogIndex(
            total_skills=len(skills),
            skills=skills,
            categories=categories,
        )
        return self._index

    @property
    def index(self) -> SkillCatalogIndex:
        """Returns the cached skill catalog index, building if necessary."""
        if self._index is None:
            return self.refresh()
        return self._index

    def get(self, name: str) -> Optional[SkillRecord]:
        """Retrieves a skill by name."""
        return self.index.skills.get(name)

    def list(
        self, category: Optional[str] = None, query: Optional[str] = None
    ) -> List[SkillRecord]:
        """Filters catalog skills by category or keyword search query."""
        results = list(self.index.skills.values())
        if category:
            results = [s for s in results if s.category.lower() == category.lower()]
        if query:
            q = query.lower()
            results = [
                s
                for s in results
                if q in s.name.lower() or q in s.description.lower()
            ]
        return sorted(results, key=lambda s: s.name)

    def render_table(self, skills: Optional[List[SkillRecord]] = None) -> str:
        """Renders an ASCII/Markdown summary table of skills."""
        items = skills if skills is not None else self.list()
        if not items:
            return "No skills found matching query."

        lines = [
            f"{'SKILL NAME':<32} {'CATEGORY':<14} {'VALID':<8} {'DESCRIPTION'}",
            f"{'─' * 32} {'─' * 14} {'─' * 8} {'─' * 40}",
        ]
        for s in items:
            v_str = "YES" if s.is_valid else "NO"
            desc = s.description[:38] + ".." if len(s.description) > 40 else s.description
            lines.append(f"{s.name:<32} {s.category:<14} {v_str:<8} {desc}")
        lines.append(f"{'─' * 98}")
        lines.append(f"Total: {len(items)} skills registered.")
        return "\n".join(lines)

    def render_detail(self, skill: SkillRecord) -> str:
        """Renders a detailed view of a single skill."""
        v_str = "VALID (Passed Schema)" if skill.is_valid else f"INVALID ({skill.error})"
        lines = [
            f"Skill Name   : {skill.name}",
            f"Category     : {skill.category}",
            f"Status       : {v_str}",
            f"Path         : {skill.path}",
            f"Manifest     : {skill.skill_md_path}",
            f"Content Hash : {skill.content_hash[:16]}...",
            f"Origin       : {skill.source_origin}",
            "Description  :",
            f"  {skill.description}",
        ]
        return "\n".join(lines)
