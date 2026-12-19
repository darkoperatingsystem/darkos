"""``darkos bootstrap``: check (and optionally prepare) this machine for ``darkos make`` / ``darkos build``."""

import argparse
from pathlib import Path
from typing import Any, List, Optional

from .base import BaseCommand
from ..bootstrap import runner, state


def _agent_list(value: str) -> List[str]:
    names = [v.strip() for v in value.split(",") if v.strip()]
    bad = [n for n in names if n not in state.KNOWN_AGENTS]
    if bad or not names:
        raise argparse.ArgumentTypeError(f"unknown agent(s) {bad or value!r}; choose from {', '.join(state.KNOWN_AGENTS)}")
    return names


class BootstrapCommand(BaseCommand):
    """Reports machine readiness; with --apply performs only safe, local, reversible fixes."""

    @property
    def name(self) -> str:
        return "bootstrap"

    @property
    def help(self) -> str:
        return "Check this machine for `darkos make`/`build` (--apply does the safe local fixes)"

    def register_parser(self, subparsers: Any, parent_parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
        p = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        mode = p.add_mutually_exclusive_group()
        mode.add_argument("--check", dest="mode", action="store_const", const="check", help="Report only (default)")
        mode.add_argument("--apply", dest="mode", action="store_const", const="apply", help="Perform the safe local fixes")
        p.set_defaults(mode="check")
        p.add_argument("--json", dest="as_json", action="store_true", help="Machine-readable output")
        p.add_argument("--projects-dir", type=Path, default=None, help="Projects directory (default: $DARKOS_PROJECTS_DIR or ~/darkos-projects)")
        p.add_argument("--agents", type=_agent_list, default=list(runner.DEFAULT_AGENTS),
                       help="Comma-separated agents to check (claude,agy,cursor,codex)")
        p.add_argument("--build-image", action="store_true", help="With --apply: build the sandbox image")
        p.add_argument("--lang", default=None, metavar="LANG",
                       help="With --build-image: language profile image (python|rust)")
        p.add_argument("--build-darklang", action="store_true", help="With --apply: cargo-build the darklang binary")
        p.add_argument("--update-registry", dest="update_registry", action="store_true", default=True,
                       help="With --apply: refresh the tool registry (default)")
        p.add_argument("--no-update-registry", dest="update_registry", action="store_false")
        p.add_argument("--set-default-agent", choices=state.KNOWN_AGENTS, default=None,
                       help="With --apply: record the default agent for `darkos make`")
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        if args.mode != "apply" and (args.build_darklang or args.build_image or args.set_default_agent):
            print("--build-darklang and --set-default-agent need --apply")
            return 2
        report = runner.run(mode=args.mode, agents=args.agents, projects=args.projects_dir,
                            build_darklang_flag=args.build_darklang, build_image_flag=args.build_image,
                            update_registry=args.update_registry,
                            set_default_agent=args.set_default_agent, lang=getattr(args, "lang", None))
        print(runner.to_json(report) if args.as_json else runner.render_table(report))
        return 0 if report.ok else 1
