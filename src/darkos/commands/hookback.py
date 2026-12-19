"""Hookback synchronization command."""

import argparse
from pathlib import Path
from typing import Any, Optional

from .base import BaseCommand


class HookbackCommand(BaseCommand):
    """Synchronizes repository with collective ecosystem principles and hooks."""

    @property
    def name(self) -> str:
        return "hookback"

    @property
    def help(self) -> str:
        return "Synchronize repository with collective ecosystem"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        p = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        p.add_argument(
            "--mode",
            "-m",
            choices=["sync", "check", "pre-commit"],
            default="sync",
            help="Hookback execution mode (sync, check, pre-commit)",
        )
        p.add_argument("path", nargs="?", type=Path, default=None, help="Target directory (optional)")
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        if not orch:
            from ..orchestrator import Orchestrator
            orch = Orchestrator(target_dir=args.target_dir)
        mode_flag = f"--{args.mode.lstrip('-')}"
        return orch.hookback(args.path, mode=mode_flag)
