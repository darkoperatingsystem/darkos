"""CLI command for DarkOS skills subsystem (Standard 15)."""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Optional

from ..skills import SkillCatalog, SkillHarvester, SkillValidator
from .base import BaseCommand
from ..state_paths import darkos_paths


class SkillCommand(BaseCommand):
    """Inspect, validate, search, and harvest Dark Factory agent skills."""

    @property
    def name(self) -> str:
        return "skill"

    @property
    def aliases(self) -> list[str]:
        return ["skills"]

    @property
    def help(self) -> str:
        return "Manage, validate, inspect, and harvest agent skills"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(
            self.name, parents=[parent_parser], help=self.help, aliases=self.aliases
        )
        sub = parser.add_subparsers(dest="skill_action", required=True)

        # list
        p_list = sub.add_parser("list", help="List registered skills in the catalog")
        p_list.add_argument("--category", "-c", type=str, default=None, help="Filter by skill category")
        p_list.add_argument("--query", "-q", type=str, default=None, help="Filter by keyword in name/description")
        p_list.add_argument("--json", action="store_true", help="Output catalog in JSON format")

        # show
        p_show = sub.add_parser("show", help="Display details for a specific skill")
        p_show.add_argument("skill_name", type=str, help="Name of skill to inspect")
        p_show.add_argument("--json", action="store_true", help="Output skill details in JSON format")

        # validate
        p_val = sub.add_parser("validate", help="Validate skill schemas and frontmatter")
        p_val.add_argument(
            "target",
            type=Path,
            nargs="?",
            default=None,
            help="Path to a skill directory, SKILL.md file, or root skills directory",
        )
        p_val.add_argument("--strict", action="store_true", help="Fail on warnings as well as errors")

        # harvest
        p_harv = sub.add_parser("harvest", help="Harvest and harmonize skills across ecosystem")
        p_harv.add_argument(
            "--target-dir",
            "-t",
            type=Path,
            default=None,
            help="Destination directory (defaults to central_skills/skills)",
        )
        p_harv.add_argument(
            "--scan-roots",
            "-s",
            type=Path,
            nargs="*",
            default=None,
            help="Root directories to scan for skills",
        )
        p_harv.add_argument("--dry-run", action="store_true", help="Simulate harvesting without writing files")
        p_harv.add_argument("--verify", action="store_true", help="Validate discovered skills without copying")

        # harvest-fleet
        p_h_fleet = sub.add_parser("harvest-fleet", help="Harvest and deduplicate skills across admitted fleet")
        p_h_fleet.add_argument(
            "--manifest",
            "-m",
            type=Path,
            default=None,
            help="Path to admitted_fleet.json manifest",
        )
        p_h_fleet.add_argument(
            "--vault-dir",
            "-v",
            type=Path,
            default=None,
            help="Destination canonical skills vault directory",
        )
        p_h_fleet.add_argument("--dry-run", action="store_true", help="Simulate harvesting without writing files")
        p_h_fleet.add_argument("--json", action="store_true", help="Output summary in JSON format")

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "skill_action", None)

        if action == "list":
            return self._execute_list(args)
        if action == "show":
            return self._execute_show(args)
        if action == "validate":
            return self._execute_validate(args)
        if action == "harvest":
            return self._execute_harvest(args, orch)
        if action == "harvest-fleet":
            return self._execute_harvest_fleet(args)

        print(f"Unknown skill action: {action}", file=sys.stderr)
        return 1

    def _execute_list(self, args: argparse.Namespace) -> int:
        catalog = SkillCatalog()
        skills = catalog.list(category=args.category, query=args.query)

        if getattr(args, "json", False):
            data = [
                {
                    "name": s.name,
                    "description": s.description,
                    "category": s.category,
                    "path": str(s.path),
                    "valid": s.is_valid,
                    "content_hash": s.content_hash,
                }
                for s in skills
            ]
            print(json.dumps(data, indent=2))
        else:
            print(catalog.render_table(skills))
        return 0

    def _execute_show(self, args: argparse.Namespace) -> int:
        catalog = SkillCatalog()
        skill = catalog.get(args.skill_name)
        if not skill:
            print(f"Error: Skill '{args.skill_name}' not found in catalog.", file=sys.stderr)
            return 1

        if getattr(args, "json", False):
            data = {
                "name": skill.name,
                "description": skill.description,
                "category": skill.category,
                "path": str(skill.path),
                "skill_md": str(skill.skill_md_path),
                "valid": skill.is_valid,
                "content_hash": skill.content_hash,
                "error": skill.error,
            }
            print(json.dumps(data, indent=2))
        else:
            print(catalog.render_detail(skill))
        return 0

    def _execute_validate(self, args: argparse.Namespace) -> int:
        target = args.target
        strict = getattr(args, "strict", False)

        if target is None:
            # Validate all catalog skills
            catalog = SkillCatalog()
            skills = catalog.list()
            has_error = False
            for s in skills:
                res = SkillValidator.validate_skill_dir(s.path)
                if not res.is_valid or (strict and res.warnings):
                    has_error = True
                    status_lbl = "FAIL" if not res.is_valid else "WARN"
                    print(f"  ❌ [{status_lbl}] {s.name}:")
                    for err in res.errors:
                        print(f"       - Error: {err}")
                    for warn in res.warnings:
                        print(f"       - Warning: {warn}")
            if not has_error:
                print(f"✅ All {len(skills)} catalog skills validated successfully.")
            return 1 if has_error else 0

        target = Path(target)
        if target.is_file():
            content = target.read_text(encoding="utf-8")
            res = SkillValidator.validate_content(content, expected_name=target.parent.name)
        elif target.is_dir():
            if (target / "SKILL.md").exists():
                res = SkillValidator.validate_skill_dir(target)
            else:
                results = SkillValidator.validate_all(target)
                failed = [k for k, v in results.items() if not v.is_valid or (strict and v.warnings)]
                if failed:
                    print(f"❌ Validation failed for {len(failed)} skills in {target}")
                    return 1
                print(f"✅ All {len(results)} skills in {target} validated successfully.")
                return 0
        else:
            print(f"Error: Target path does not exist: {target}", file=sys.stderr)
            return 1

        if not res.is_valid or (strict and res.warnings):
            print(f"❌ Validation failed for {target}:")
            for err in res.errors:
                print(f"  - Error: {err}")
            for warn in res.warnings:
                print(f"  - Warning: {warn}")
            return 1

        print(f"✅ Skill {target} validated successfully.")
        return 0

    def _execute_harvest(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        target_dir = args.target_dir
        if target_dir is None and orch and orch.nodes.central_skills:
            target_dir = orch.nodes.central_skills / "skills"

        return SkillHarvester.harvest(
            target_dir=target_dir,
            scan_roots=args.scan_roots,
            dry_run=args.dry_run,
            verify=args.verify,
        )

    def _execute_harvest_fleet(self, args: argparse.Namespace) -> int:
        from ..skills.fleet_harvester import FleetSkillHarvester

        default_manifest = darkos_paths().admitted_manifest
        manifest_p = getattr(args, "manifest", None) or default_manifest
        vault_dir = getattr(args, "vault_dir", None)
        dry_run = getattr(args, "dry_run", False)

        try:
            harvester = FleetSkillHarvester(vault_dir=vault_dir)
            if not getattr(args, "json", False):
                print("📦 Harvesting agent skills from admitted fleet...")
                print(f"   Manifest: {manifest_p}")
                print(f"   Vault:    {harvester.vault_dir} {'(DRY RUN)' if dry_run else ''}")

            summary = harvester.harvest_from_manifest(manifest_path=manifest_p, dry_run=dry_run)

            if getattr(args, "json", False):
                print(summary.to_json(indent=2))
            else:
                print("✨ Fleet Skill Harvest Complete:")
                print(f"   Repos Scanned:    {summary.total_repos_scanned}")
                print(f"   Skills Found:     {summary.total_skills_discovered}")
                print(f"   Harmonized:       {summary.harmonized_count}")
                print(f"   Duplicates:       {summary.duplicate_count}")
                print(f"   Invalid:          {summary.invalid_count}")
                print(f"   Duration:         {summary.duration_seconds:.2f}s")
                if not dry_run:
                    print(f"   Vault Staged:     {summary.vault_dir}")

            return 0
        except Exception as e:
            print(f"❌ Error during fleet skill harvesting: {e}", file=sys.stderr)
            return 1
