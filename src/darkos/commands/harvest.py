import argparse
from pathlib import Path
from typing import Any, Optional

from ..skills.harvester import SkillHarvester
from .base import BaseCommand


class HarvestCommand(BaseCommand):
    """Harvests distributed agent skills into central_skills."""

    @property
    def name(self) -> str:
        return "harvest"

    @property
    def help(self) -> str:
        return "Harvest ecosystem agent skills into central_skills"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        harvest_parser = subparsers.add_parser(
            self.name, parents=[parent_parser], help=self.help
        )
        harvest_parser.add_argument(
            "--skills-dir",
            type=Path,
            default=None,
            help="Target directory for harmonized skills (defaults to central_skills/skills)",
        )
        harvest_parser.add_argument(
            "--scan-roots",
            "-s",
            type=Path,
            nargs="*",
            default=None,
            help="Root directories to scan for skills",
        )
        harvest_parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Scan and list without copying files",
        )
        harvest_parser.add_argument(
            "--verify",
            action="store_true",
            help="Verify skill syntax and index health without writing",
        )
        return harvest_parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        target_dir = getattr(args, "skills_dir", None) or args.target_dir
        if target_dir is None and orch and orch.nodes.central_skills:
            target_dir = orch.nodes.central_skills / "skills"

        return SkillHarvester.harvest(
            target_dir=target_dir,
            scan_roots=args.scan_roots,
            dry_run=args.dry_run,
            verify=args.verify,
        )
