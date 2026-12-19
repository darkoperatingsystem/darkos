"""Status telemetry cockpit command."""

import argparse
from typing import Any, Optional

from ..cockpit import CockpitRenderer
from ..discovery import NodeDiscovery
from .base import BaseCommand


class StatusCommand(BaseCommand):
    """Renders the real-time ecosystem & repository telemetry cockpit."""

    @property
    def name(self) -> str:
        return "status"

    @property
    def help(self) -> str:
        return "Display real-time ecosystem & repository telemetry cockpit"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        return subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        nodes = orch.nodes if orch else NodeDiscovery.discover(args.target_dir)
        print(CockpitRenderer.render(nodes))
        return 0
