"""Command-line interface for DarkOS production daemon (darkosd).

Standard 31 / Standard 49 compliance.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from darkos.daemon.config import DaemonConfig
from darkos.daemon.server import DarkOSDaemon


def build_parser() -> argparse.ArgumentParser:
    """Construct argument parser for darkosd CLI."""
    parser = argparse.ArgumentParser(
        prog="darkosd",
        description="DarkOS Production System Daemon Supervisor",
    )
    subparsers = parser.add_subparsers(dest="action", help="Daemon action")

    start_p = subparsers.add_parser("start", help="Start darkosd daemon")
    start_p.add_argument("--foreground", "-f", action="store_true", help="Run in foreground")
    start_p.add_argument("--run-dir", type=str, default=None, help="Runtime state directory")

    stop_p = subparsers.add_parser("stop", help="Stop running darkosd daemon")
    stop_p.add_argument("--run-dir", type=str, default=None, help="Runtime state directory")

    status_p = subparsers.add_parser("status", help="Query darkosd status")
    status_p.add_argument("--run-dir", type=str, default=None, help="Runtime state directory")
    status_p.add_argument("--json", action="store_true", help="Output status as JSON")

    subparsers.add_parser("restart", help="Restart darkosd daemon")
    subparsers.add_parser("reload", help="Reload darkosd configuration")

    return parser


def main(argv: list[str] | None = None) -> int:
    """Execute daemon command from command-line arguments."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.action:
        parser.print_help()
        return 1

    run_dir = Path(args.run_dir) if getattr(args, "run_dir", None) else None
    config = DaemonConfig(run_dir=run_dir) if run_dir else DaemonConfig()

    if args.action == "start":
        foreground = getattr(args, "foreground", False)
        config.foreground = foreground
        daemon = DarkOSDaemon(config=config)
        try:
            print(f"[DarkOSD] Starting daemon (foreground={foreground})...")
            daemon.start()
            return 0
        except (RuntimeError, OSError, ValueError) as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1

    elif args.action == "stop":
        stopped = DarkOSDaemon.stop_running_instance(config)
        if stopped:
            print("[DarkOSD] Stopped running daemon instance.")
            return 0
        else:
            print("[DarkOSD] No active daemon instance found to stop.", file=sys.stderr)
            return 1

    elif args.action == "status":
        st = DarkOSDaemon.get_status(config)
        if getattr(args, "json", False):
            print(json.dumps(st, indent=2))
        else:
            state_str = "RUNNING" if st["running"] else "STOPPED"
            pid_str = f"(PID {st['pid']})" if st["running"] else ""
            print(f"[DarkOSD] Status: {state_str} {pid_str}")
            print(f"  • PID File    : {st['pid_file']}")
            print(f"  • Socket Path : {st['socket_path']}")
            print(f"  • Log File    : {st['log_file']}")
        return 0 if st["running"] else 3

    elif args.action == "restart":
        DarkOSDaemon.stop_running_instance(config)
        daemon = DarkOSDaemon(config=config)
        daemon.start()
        return 0

    elif args.action == "reload":
        st = DarkOSDaemon.get_status(config)
        if not st["running"] or not st["pid"]:
            print("Error: Cannot reload, daemon is not running.", file=sys.stderr)
            return 1
        import os
        import signal
        try:
            os.kill(st["pid"], signal.SIGHUP)
        except OSError as e:
            print(f"Error: Cannot signal PID {st['pid']}: {e}", file=sys.stderr)
            return 1
        print(f"[DarkOSD] Sent SIGHUP to PID {st['pid']}")
        return 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
