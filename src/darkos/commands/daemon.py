"""DarkOS CLI: Production System Daemon Management & UDS IPC."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, List, Optional

from .base import BaseCommand
from ..daemon.config import DaemonConfig
from ..daemon.ipc_client import DaemonIPCError, DaemonNotRunningError, IPCDaemonClient
from ..daemon.ops import build_config, daemon_status, reload_daemon, stop_daemon
from ..daemon.server import DarkOSDaemon


class DaemonCommand(BaseCommand):
    """Command suite managing darkosd lifecycle and UDS IPC communication."""

    @property
    def name(self) -> str:
        return "daemon"

    @property
    def help(self) -> str:
        return "Manage and interact with DarkOS system daemon (darkosd) via UDS IPC"

    @property
    def aliases(self) -> List[str]:
        return ["darkosd"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(
            self.name, parents=[parent_parser], help=self.help, aliases=self.aliases
        )
        actions = parser.add_subparsers(dest="daemon_action", help="Daemon action to execute")

        # 1. start
        start_p = actions.add_parser("start", help="Start darkosd daemon")
        start_p.add_argument("--foreground", "-f", action="store_true", help="Run in foreground")
        start_p.add_argument("--run-dir", type=str, default=None, help="Runtime state directory")

        # 2. stop
        stop_p = actions.add_parser("stop", help="Stop running darkosd daemon")
        stop_p.add_argument("--run-dir", type=str, default=None, help="Runtime state directory")

        # 3. status
        status_p = actions.add_parser("status", help="Query darkosd status via PID or IPC")
        status_p.add_argument("--run-dir", type=str, default=None, help="Runtime state directory")
        status_p.add_argument("--json", action="store_true", help="Output status as JSON")

        # 4. ping
        ping_p = actions.add_parser("ping", help="Send IPC ping to darkosd over Unix domain socket")
        ping_p.add_argument("--socket", type=str, default=None, help="Explicit socket path")

        # 5. reload
        reload_p = actions.add_parser("reload", help="Reload darkosd configuration")
        reload_p.add_argument("--run-dir", type=str, default=None, help="Runtime state directory")

        # 6. exec
        exec_p = actions.add_parser("exec", help="Dispatch raw IPC command to running daemon")
        exec_p.add_argument("cmd", type=str, help="IPC command name (e.g. health, ping)")
        exec_p.add_argument("--payload", type=str, default="{}", help="JSON payload string")
        exec_p.add_argument("--socket", type=str, default=None, help="Explicit socket path")

        # 7. validate
        val_p = actions.add_parser("validate", help="Validate cluster operator, daemon IPC, and telemetry")
        val_p.add_argument("--run-dir", type=str, default=None, help="Runtime state directory")
        val_p.add_argument("--json", action="store_true", help="Output validation report as JSON")

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "daemon_action", None)
        if not action:
            print("Error: Specify a daemon action (start, stop, status, ping, reload, exec).", file=sys.stderr)
            return 1

        run_dir, config = build_config(getattr(args, "run_dir", None))

        if action == "start":
            config.foreground = getattr(args, "foreground", False)
            daemon = DarkOSDaemon(config=config)
            print(f"[DarkOSD] Starting daemon (foreground={config.foreground})...")
            try:
                daemon.start()
            except (RuntimeError, OSError, ValueError) as e:
                print(f"Error: {e}", file=sys.stderr)
                return 1
            return 0

        elif action == "stop":
            stopped = stop_daemon(config)
            if stopped:
                print("[DarkOSD] Daemon stopped.")
                return 0
            print("[DarkOSD] No active daemon instance found.", file=sys.stderr)
            return 1

        elif action == "status":
            st = daemon_status(config)

            if getattr(args, "json", False):
                print(json.dumps(st, indent=2))
            else:
                state_str = "RUNNING" if st["running"] else "STOPPED"
                ipc_str = " (IPC Responsive)" if st.get("ipc_healthy") else ""
                print(f"[DarkOSD] Status: {state_str}{ipc_str}")
                print(f"  • PID         : {st['pid']}")
                print(f"  • Socket Path : {st['socket_path']}")
                print(f"  • PID File    : {st['pid_file']}")
                if st.get("uptime_sec") is not None:
                    print(f"  • Uptime      : {st['uptime_sec']}s")
            return 0 if st["running"] else 3

        elif action == "ping":
            sock_path = Path(args.socket) if getattr(args, "socket", None) else config.socket_path
            try:
                client = IPCDaemonClient(socket_path=sock_path)
                res = client.ping()
                print(f"✅ [DarkOSD] Pong received over UDS in {res['rtt_ms']} ms")
                return 0
            except (DaemonNotRunningError, DaemonIPCError) as e:
                print(f"❌ [DarkOSD] Ping failed: {e}", file=sys.stderr)
                return 1

        elif action == "reload":
            code, msg, is_err = reload_daemon(config)
            print(msg, file=sys.stderr if is_err else sys.stdout)
            return code

        elif action == "exec":
            sock_path = Path(args.socket) if getattr(args, "socket", None) else config.socket_path
            try:
                payload = json.loads(args.payload)
                client = IPCDaemonClient(socket_path=sock_path)
                resp = client.send_request(args.cmd, payload=payload)
                print(json.dumps(resp.to_dict(), indent=2))
                return 0 if resp.status.value == "OK" else 1
            except Exception as e:
                print(f"❌ [DarkOSD] Exec failed: {e}", file=sys.stderr)
                return 1

        elif action == "validate":
            from ..validation.cluster_validator import ClusterOperatorValidator

            val = ClusterOperatorValidator()
            report = val.validate_all(run_dir=run_dir)
            if getattr(args, "json", False):
                print(json.dumps(report, indent=2))
            else:
                passed = report["all_passed"]
                sym = "✅" if passed else "❌"
                print(f"{sym} [DarkOSD] Cluster Validation: {'PASSED' if passed else 'FAILED'} ({report['duration_ms']} ms)")
                d, k = report["daemon"], report["k8s_operator"]
                t, f = report["telemetry"], report["fault_recovery"]
                print(f"  • Daemon IPC Ping    : {d['status'].upper()} (RTT: {d.get('ping_rtt_ms', 0)} ms)")
                print(f"  • K8s CRD Reconciler : {k['status'].upper()} (Latency: {k.get('latency_ms', 0)} ms)")
                print(f"  • Health & Telemetry : {t['status'].upper()} (Healthz: {t.get('healthz_code')})")
                print(f"  • Fault Recovery     : {f['status'].upper()} (Reconnect RTT: {f.get('reconnect_rtt_ms', 0)} ms)")
            return 0 if report["all_passed"] else 1

        return 0
