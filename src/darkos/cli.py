"""Command-Line Interface for the Dark Software Factory Operating System (DarkOS)."""

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .commands import CommandRegistry
from .orchestrator import Orchestrator


def build_parser(registry: Optional[CommandRegistry] = None) -> argparse.ArgumentParser:
    """Construct top-level argument parser and register all modular subcommands."""
    parent_parser = argparse.ArgumentParser(add_help=False)
    parent_parser.add_argument(
        "--target-dir",
        "-t",
        type=Path,
        default=None,
        help="Target repository directory (defaults to current directory)",
    )

    parser = argparse.ArgumentParser(
        prog="darkos",
        description="⚡ Dark Software Factory Operating System (DarkOS) Unified Orchestrator ⚡",
        parents=[parent_parser],
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    subparsers = parser.add_subparsers(dest="command", help="Available DarkOS commands")

    reg = registry or CommandRegistry()
    reg.register_parsers(subparsers, parent_parser)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main entrypoint for DarkOS CLI."""
    registry = CommandRegistry()
    parser = build_parser(registry)
    args = parser.parse_args(argv)

    # Preserve --target-dir if passed before subcommand
    if getattr(args, "target_dir", None) is None:
        effective_argv = sys.argv[1:] if argv is None else argv
        for idx, token in enumerate(effective_argv):
            if token in ("--target-dir", "-t") and idx + 1 < len(effective_argv):
                args.target_dir = Path(effective_argv[idx + 1])
                break
            elif token.startswith("--target-dir="):
                args.target_dir = Path(token.split("=", 1)[1])
                break

    orch = Orchestrator(target_dir=args.target_dir) if getattr(args, "target_dir", None) else None
    return registry.dispatch(args, orch)


if __name__ == "__main__":
    sys.exit(main())
