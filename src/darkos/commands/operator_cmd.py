"""DarkOS CLI: In-Cluster Kubernetes Operator Command Suite.

Standard 01 / Standard 05 / Standard 31 / Standard 49:
Pure Python, manages standalone operator loop, health probing, and status inspection.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from typing import Any, List, Optional

from .base import BaseCommand
from ..daemon.k8s_operator_daemon import DEFAULT_OPERATOR_PROGRAMS, DarkOSOperatorDaemon, OperatorConfig


class OperatorCommand(BaseCommand):
    """Command suite managing darkos-operator execution and health inspection."""

    @property
    def name(self) -> str:
        return "operator"

    @property
    def help(self) -> str:
        return "Manage and inspect in-cluster DarkOS Kubernetes Operator (darkos-operator)"

    @property
    def aliases(self) -> List[str]:
        return ["k8s-operator"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(
            self.name, parents=[parent_parser], help=self.help, aliases=self.aliases
        )
        actions = parser.add_subparsers(dest="operator_action", help="Operator action to execute")

        # 1. run
        run_p = actions.add_parser("run", help="Start darkos-operator reconciliation loop")
        run_p.add_argument("--namespace", "-n", default="darkos-system", help="Kubernetes namespace")
        run_p.add_argument("--health-port", "-p", type=int, default=8080, help="HTTP health probe port")
        run_p.add_argument("--sync-period", type=float, default=1.0, help="Reconciliation period in seconds")
        run_p.add_argument("--once", action="store_true", help="Run a single reconciliation cycle and exit")
        run_p.add_argument("--mock", action="store_true", help="Run with mock client in offline mode")
        run_p.add_argument("--enable-exec", action="store_true", help="Allow running DarkOSWaveTask commands (off by default)")
        run_p.add_argument("--allow-program", action="append", default=None, metavar="NAME",
                           help="Program a wave task may run (repeatable; default: pytest)")

        # 2. status
        status_p = actions.add_parser("status", help="Query operator health probe endpoint")
        status_p.add_argument("--health-url", default="http://127.0.0.1:8080", help="Operator health URL")
        status_p.add_argument("--json", action="store_true", help="Output status report as JSON")

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "operator_action", None)
        if not action:
            print("Error: Specify operator action (run, status).", file=sys.stderr)
            return 1

        if action == "run":
            cfg = OperatorConfig(
                namespace=getattr(args, "namespace", "darkos-system"),
                health_port=getattr(args, "health_port", 8080),
                sync_period_sec=getattr(args, "sync_period", 1.0),
                mock_mode=getattr(args, "mock", False),
                enable_exec=getattr(args, "enable_exec", False),
                allowed_programs=tuple(getattr(args, "allow_program", None) or DEFAULT_OPERATOR_PROGRAMS),
            )
            operator = DarkOSOperatorDaemon(config=cfg)
            print(f"[Operator] Starting darkos-operator (namespace={cfg.namespace}, port={cfg.health_port})...")
            try:
                operator.start(once=getattr(args, "once", False))
                return 0
            except KeyboardInterrupt:
                operator.stop()
                return 0
            except Exception as e:
                print(f"❌ [Operator] Fatal execution error: {e}", file=sys.stderr)
                return 1

        elif action == "status":
            url = getattr(args, "health_url", "http://127.0.0.1:8080").rstrip("/")
            try:
                with urllib.request.urlopen(f"{url}/statusz", timeout=3.0) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    if getattr(args, "json", False):
                        print(json.dumps(data, indent=2))
                    else:
                        print("✅ [Operator] Health & Status:")
                        print(f"  • Running         : {data.get('running')}")
                        print(f"  • Namespace       : {data.get('namespace')}")
                        print(f"  • Reconciliations : {data.get('reconciliation_count')}")
                        print(f"  • Workspaces Ready: {data.get('workspaces_ready')}/{data.get('workspaces_total')}")
                        print(f"  • WaveTasks Done  : {data.get('wavetasks_succeeded')}/{data.get('wavetasks_total')}")
                    return 0
            except Exception as e:
                print(f"❌ [Operator] Failed connecting to operator at {url}: {e}", file=sys.stderr)
                return 1

        return 0
