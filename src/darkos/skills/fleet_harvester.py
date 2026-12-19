"""Fleet skill harvester and deduplication suite for DarkOS (Standard 15)."""

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from .harvester import SkillHarvester
from .models import FleetHarvestRecord, FleetHarvestSummary
from .validator import SkillValidator

logger = logging.getLogger("darkos.skills.fleet")


class FleetSkillHarvester:
    """Discovers, validates, deduplicates, and stages skills from admitted fleet repositories."""

    def __init__(self, vault_dir: Optional[Path | str] = None) -> None:
        self.vault_dir = (
            Path(vault_dir).resolve()
            if vault_dir
            else self._default_vault_dir()
        )

    @classmethod
    def _default_vault_dir(cls) -> Path:
        repo_root = Path(__file__).resolve().parent.parent.parent.parent
        for candidate in [
            repo_root / "central_skills" / "skills",
            repo_root.parent / "central_skills" / "skills",
            repo_root.parent.parent / "central_skills" / "skills",
        ]:
            if candidate.exists():
                return candidate.resolve()
        return (repo_root / "skills").resolve()

    def harvest_from_manifest(
        self,
        manifest_path: Path | str,
        dry_run: bool = False,
    ) -> FleetHarvestSummary:
        """Harvests skills from all repositories cataloged in an admitted fleet manifest."""
        manifest_p = Path(manifest_path).resolve()
        if not manifest_p.exists():
            raise FileNotFoundError(f"Manifest not found: {manifest_p}")

        with open(manifest_p, "r", encoding="utf-8") as f:
            data = json.load(f)

        records_data = data.get("records", [])
        return self._run_harvest_loop(
            records_data=records_data,
            manifest_path_str=str(manifest_p),
            manifest_base_dir=manifest_p.parent,
            dry_run=dry_run,
        )

    def _run_harvest_loop(
        self,
        records_data: List[Dict[str, Any]],
        manifest_path_str: str,
        manifest_base_dir: Path,
        dry_run: bool,
    ) -> FleetHarvestSummary:
        start_time = time.time()
        summary = FleetHarvestSummary(
            manifest_path=manifest_path_str,
            vault_dir=str(self.vault_dir),
            total_repos_scanned=len(records_data),
        )

        known_hashes: Set[str] = set()
        existing_skills: Set[str] = set()
        if self.vault_dir.exists():
            for skill_dir in self.vault_dir.iterdir():
                if skill_dir.is_dir() and (skill_dir / "SKILL.md").exists():
                    existing_skills.add(skill_dir.name)
                    try:
                        content_hash = hashlib.sha256(
                            (skill_dir / "SKILL.md").read_bytes()
                        ).hexdigest()
                        known_hashes.add(content_hash)
                    except Exception:
                        pass

        for item in records_data:
            raw_path = item.get("staged_path") or item.get("source_path") or ""
            repo_path = self._resolve_repo_path(raw_path, manifest_base_dir)
            if not repo_path or not repo_path.is_dir():
                continue

            repo_name = item.get("repo_name") or item.get("name") or repo_path.name
            domain = item.get("taxonomy_domain") or item.get("domain") or "generic"

            discovered_skills = self._scan_repo_for_skills(repo_path)
            for skill_path, skill_content in discovered_skills:
                summary.total_skills_discovered += 1
                skill_hash = hashlib.sha256(skill_content.encode("utf-8")).hexdigest()

                meta, _ = SkillValidator.parse_frontmatter(skill_content)
                raw_name = meta.get("name") or skill_path.parent.name
                skill_name = self._sanitize_name(raw_name)
                category = meta.get("category", domain)

                v_res = SkillValidator.validate_content(skill_content, expected_name=skill_name)
                if not v_res.is_valid:
                    rec = FleetHarvestRecord(
                        skill_name=skill_name,
                        repo_name=repo_name,
                        domain=domain,
                        source_path=str(skill_path),
                        status="INVALID",
                        category=category,
                        content_hash=skill_hash,
                        error=v_res.errors[0] if v_res.errors else "Invalid schema",
                    )
                    summary.invalid_count += 1
                    summary.records.append(rec)
                    continue

                if skill_hash in known_hashes or skill_name in existing_skills:
                    rec = FleetHarvestRecord(
                        skill_name=skill_name,
                        repo_name=repo_name,
                        domain=domain,
                        source_path=str(skill_path),
                        status="DUPLICATE",
                        category=category,
                        content_hash=skill_hash,
                    )
                    summary.duplicate_count += 1
                    summary.records.append(rec)
                    continue

                rec = FleetHarvestRecord(
                    skill_name=skill_name,
                    repo_name=repo_name,
                    domain=domain,
                    source_path=str(skill_path),
                    status="HARMONIZED",
                    category=category,
                    content_hash=skill_hash,
                )

                if not dry_run:
                    dest_dir = self.vault_dir / skill_name
                    self._copy_skill(skill_path.parent, dest_dir)
                    known_hashes.add(skill_hash)
                    existing_skills.add(skill_name)

                summary.harmonized_count += 1
                summary.records.append(rec)

        summary.duration_seconds = time.time() - start_time
        return summary

    def _scan_repo_for_skills(self, repo_path: Path) -> List[tuple[Path, str]]:
        skills = []
        for skill_md in repo_path.rglob("SKILL.md"):
            if any(x in skill_md.parts for x in [".git", "node_modules", ".venv", "venv", "__pycache__"]):
                continue
            try:
                content = skill_md.read_text(encoding="utf-8")
                skills.append((skill_md, content))
            except Exception:
                continue
        return skills

    def _copy_skill(self, src_dir: Path, dest_dir: Path) -> None:
        dest_dir.mkdir(parents=True, exist_ok=True)
        for item in src_dir.iterdir():
            if item.name.startswith("."):
                continue
            dest_item = dest_dir / item.name
            if item.is_dir():
                shutil.copytree(item, dest_item, dirs_exist_ok=True)
            else:
                shutil.copy2(item, dest_item)

    def _sanitize_name(self, name: str) -> str:
        cleaned = name.replace("/", "-").replace("\\", "-").replace("..", "").strip()
        return cleaned or "unnamed-skill"

    def _resolve_repo_path(self, raw_path: str, base_dir: Path) -> Optional[Path]:
        if not raw_path:
            return None
        expanded = Path(raw_path).expanduser()
        if expanded.is_absolute() and expanded.exists():
            return expanded
        rel_from_base = (base_dir / raw_path).resolve()
        if rel_from_base.exists():
            return rel_from_base
        cwd_path = (Path.cwd() / raw_path).resolve()
        if cwd_path.exists():
            return cwd_path
        return None
