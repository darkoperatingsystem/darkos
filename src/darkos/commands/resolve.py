"""URI resolution command."""

import argparse
import sys
from typing import Any, Optional

from ..uri import URIResolver
from .base import BaseCommand


class ResolveCommand(BaseCommand):
    """Resolves DarkOS URIs and URNs to filesystem paths or GitHub URLs."""

    @property
    def name(self) -> str:
        return "resolve"

    @property
    def help(self) -> str:
        return "Resolve DarkOS URI to filesystem path or GitHub URL"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        p = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        p.add_argument("uri", help="DarkOS URI or URN (e.g. darkos://meta/feed-brain-gh)")
        p.add_argument("--github", action="store_true", help="Resolve to GitHub web URL")
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        if args.github:
            print(URIResolver.to_github_url(args.uri))
            return 0

        target_base = args.target_dir or (orch.nodes.target_repo if orch else None)
        path = URIResolver.resolve_path(args.uri, base_dir=target_base)
        if path:
            print(str(path))
            return 0
        else:
            print(f"❌ Error: Could not resolve URI to local path: {args.uri}", file=sys.stderr)
            return 1
