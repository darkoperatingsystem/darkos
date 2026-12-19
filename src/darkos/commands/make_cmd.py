"""`darkos make` and `darkos build`: prose spec (or existing INTENT.md) -> reviewed, sealed, sandboxed build."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Optional

from .base import BaseCommand


def _add_if_missing(p: argparse.ArgumentParser, *flags: str, **kw: Any) -> None:
    if not any(f in p._option_string_actions for f in flags):
        p.add_argument(*flags, **kw)


def _parse_budget_time(s: str) -> float:
    from ..control.run_budget import parse_budget_time
    try:
        return parse_budget_time(s)
    except (ValueError, IndexError) as exc:
        raise argparse.ArgumentTypeError(f"invalid time budget {s!r}: use e.g. 90s, 5m, 1.5h") from exc


def _parse_budget_tokens(s: str) -> int:
    from ..control.run_budget import parse_budget_tokens
    try:
        return parse_budget_tokens(s)
    except (ValueError, IndexError) as exc:
        raise argparse.ArgumentTypeError(f"invalid token budget {s!r}: use e.g. 3M, 500k, 100000") from exc


def add_run_arguments(p: argparse.ArgumentParser) -> None:
    """LLM, budget and pipeline flags: shared agents helper when present, plus a guarded fallback subset."""
    try:
        from ..agents import add_llm_arguments
        add_llm_arguments(p)
    except ImportError:
        pass
    _add_if_missing(p, "--lang", default=None, metavar="LANG",
                    help="Source language profile (default: project marker / detect / python; "
                         "known: python, typescript, go, rust)")
    _add_if_missing(p, "--mock", action="store_true", help="Offline deterministic run (no LLM, no network)")
    _add_if_missing(p, "--llm-cli", choices=["claude", "agy"], default=None, help="Use a logged-in coding CLI as the LLM")
    _add_if_missing(p, "--max-tokens", type=int, default=None, help="Token budget (default 2000000; 0 = unlimited)")
    _add_if_missing(p, "--max-seconds", type=float, default=None, help="Wall-clock budget in seconds (default 3600; 0 = unlimited)")
    _add_if_missing(p, "--max-llm-calls", type=int, default=None, help="LLM call budget (default 200; 0 = unlimited)")
    _add_if_missing(p, "--budget-time", type=_parse_budget_time, default=None, dest="budget_time",
                    metavar="DURATION", help="Wall-clock budget with units (90s, 5m, 1.5h); alias for --max-seconds")
    _add_if_missing(p, "--budget-tokens", type=_parse_budget_tokens, default=None, dest="budget_tokens",
                    metavar="AMOUNT", help="Token budget with units (3M, 500k); alias for --max-tokens")
    _add_if_missing(p, "--executor", choices=["docker", "cvm", "subprocess", "auto"], default="auto", help="Verification executor")
    _add_if_missing(p, "--test-cmd", default="", help="Override verification test command")
    _add_if_missing(p, "--test-timeout", type=float, default=None, help="Verification timeout in seconds")
    _add_if_missing(p, "--max-tasks", type=int, default=None, metavar="N",
                    help="Collapse the plan into at most N tasks (default: keep the planned DAG)")
    _add_if_missing(p, "--ambiguity-threshold", type=float, default=0.25, help="Max spec ambiguity (default 0.25)")
    _add_if_missing(p, "--allow-mock-smt", action="store_true", help="Allow mock SMT verification when darklang is absent")
    _add_if_missing(p, "--yes", "-y", action="store_true", help="Confirm the review without prompting")
    _add_if_missing(p, "--yes-unbounded", action="store_true", help="Allow a non-mock run with no budget limit")
    _add_if_missing(p, "--plan-only", action="store_true", help="Stop after the review (exit 0)")
    _add_if_missing(p, "--check", action="store_true", help="Run preflight checks only")
    _add_if_missing(p, "--run-log", action="store_true", help="Mirror console output to <run>/console.log")


class MakeCommand(BaseCommand):
    @property
    def name(self) -> str:
        return "make"

    @property
    def help(self) -> str:
        return "Build a project from a prose spec: draft INTENT.md, review, seal, run spec-to-ship"

    def register_parser(self, subparsers: Any, parent_parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
        p = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        p.add_argument("prose", nargs="?", default=None, help="The detailed spec, as prose")
        p.add_argument("--from", dest="from_file", default=None, metavar="FILE|-", help="Read the spec from FILE or stdin (-)")
        p.add_argument("--into", type=Path, default=None, help="Project directory (default ~/darkos-projects/<slug>)")
        p.add_argument("--name", default="", help="Project slug")
        p.add_argument("--resume", action="store_true", help="Continue a previous darkos make project")
        add_run_arguments(p)
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        from ..make.flow import run_make
        return run_make(args)


class BuildCommand(BaseCommand):
    @property
    def name(self) -> str:
        return "build"

    @property
    def help(self) -> str:
        return "Run the reviewed spec-to-ship pipeline on a project that already has planning/INTENT.md"

    def register_parser(self, subparsers: Any, parent_parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
        p = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        p.add_argument("path", nargs="?", type=Path, default=None, help="Project directory (default: cwd)")
        add_run_arguments(p)
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        from ..make.flow import run_build
        return run_build(args)
