"""Retro DOS ANSI Splash Logo Command."""

import argparse
from pathlib import Path
from typing import Any, List, Optional

from ..control.paths import find_factory_root
from .base import BaseCommand


class LogoCommand(BaseCommand):
    """Renders the authentic 1990s retro DOS ANSI 16-color splash screen."""

    @property
    def name(self) -> str:
        return "logo"

    @property
    def aliases(self) -> List[str]:
        return ["splash", "dos-logo"]

    @property
    def help(self) -> str:
        return "Display the authentic 1990s retro DOS ANSI 16-color splash screen"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        sub = subparsers.add_parser(
            self.name,
            aliases=self.aliases,
            parents=[parent_parser],
            help=self.help,
        )
        sub.add_argument(
            "--plain",
            "-p",
            action="store_true",
            help="Render plain text ASCII without ANSI escape codes",
        )
        return sub

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        root = find_factory_root(getattr(args, "target_dir", None))
        if getattr(args, "plain", False):
            asset_file = root / "assets" / "logo_dos.txt"
        else:
            asset_file = root / "assets" / "logo.ascii"

        if asset_file.is_file():
            print(asset_file.read_text(encoding="utf-8"))
            return 0
        else:
            print(f"⚠️  Logo asset not found at: {asset_file}")
            return 1
