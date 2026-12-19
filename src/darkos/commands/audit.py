"""Audit repository compliance command."""

import argparse
from pathlib import Path
from typing import Any, Optional

from .base import BaseCommand


class AuditCommand(BaseCommand):
    """Audits repository compliance against Dark Factory standards."""

    @property
    def name(self) -> str:
        return "audit"

    @property
    def help(self) -> str:
        return "Audit repository against Dark Factory compliance"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        p = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        p.add_argument("path", nargs="?", type=Path, default=None, help="Target directory (optional)")
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        if not orch:
            from ..orchestrator import Orchestrator
            orch = Orchestrator(target_dir=args.target_dir)
        return orch.audit(args.path)
