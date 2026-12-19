"""Standalone in-cluster Kubernetes Operator Daemon (darkos-operator).

Standard 01 / Standard 05 / Standard 08 / Standard 29 / Standard 31 / Standard 49:
Pure Python out-of-process operator loop, reconciles DarkOSWorkspace and DarkOSWaveTask,
anti-spinning guards, embedded health server, and graceful drain.
"""

from __future__ import annotations

import argparse
import os
import signal
import sys
import threading
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

from darkos.control.command_policy import CommandPolicyError, parse_command, run_argv
from darkos.daemon.health import DaemonHealthServer
from darkos.daemon.k8s_client import K8sApiClient, K8sClientConfig, K8sWatchEvent
from darkos.daemon.k8s_controller import DarkOSOperatorReconciler
from darkos.daemon.k8s_models import DarkOSWaveTask, DarkOSWorkspace


# Exit code recorded on a DarkOSWaveTask whose command was not run (POSIX "cannot execute").
EXEC_REFUSED_EXIT_CODE = 126
DEFAULT_OPERATOR_PROGRAMS: Tuple[str, ...] = ("pytest",)


@dataclass
class OperatorConfig:
    """Runtime configuration for DarkOS Operator Daemon."""

    namespace: str = "darkos-system"
    health_host: str = "0.0.0.0"
    health_port: int = 8080
    sync_period_sec: float = 1.0
    mock_mode: bool = False
    enable_exec: bool = False
    allowed_programs: Tuple[str, ...] = DEFAULT_OPERATOR_PROGRAMS


class DarkOSOperatorDaemon:
    """Out-of-process Kubernetes operator daemon supervising DarkOS CRDs."""

    def __init__(
        self,
        config: Optional[OperatorConfig] = None,
        client: Optional[K8sApiClient] = None,
        reconciler: Optional[DarkOSOperatorReconciler] = None,
    ) -> None:
        self.config = config or OperatorConfig()
        k8s_cfg = K8sClientConfig.detect()
        k8s_cfg.namespace = self.config.namespace
        self.client = client or K8sApiClient(config=k8s_cfg, mock_mode=self.config.mock_mode)
        self.reconciler = reconciler or DarkOSOperatorReconciler()
        self._running = False
        self._stop_event = threading.Event()
        self.health_server = DaemonHealthServer(
            host=self.config.health_host,
            port=self.config.health_port,
            ready_fn=lambda: self._running,
            status_fn=self.get_status,
        )

    def _execute_task_command(self, command: str) -> int:
        """Run a wave task command as an argv list (never through a shell).

        Returns EXEC_REFUSED_EXIT_CODE when execution is disabled or the command
        violates the program allowlist, so the task is recorded as FAILED.
        """
        if not self.config.enable_exec:
            sys.stderr.write("[darkos-operator] Command execution is disabled (start with --enable-exec); task not run.\n")
            return EXEC_REFUSED_EXIT_CODE
        try:
            argv = parse_command(command, self.config.allowed_programs)
        except CommandPolicyError as exc:
            sys.stderr.write(f"[darkos-operator] Rejected wave task command: {exc}\n")
            return EXEC_REFUSED_EXIT_CODE
        exit_code, _stdout, stderr = run_argv(argv, timeout=300.0)
        if exit_code != 0:
            sys.stderr.write(f"[darkos-operator] Wave task command exited {exit_code}: {stderr[:500]}\n")
        return exit_code

    def reconcile_event(self, event: K8sWatchEvent) -> None:
        """Process a single Kubernetes resource watch event."""
        kind = event.raw_object.get("kind") or event.resource_kind
        if "workspace" in kind.lower():
            try:
                ws = DarkOSWorkspace.from_dict(event.raw_object)
                reconciled = self.reconciler.reconcile_workspace(ws)
                self.client.patch_status(
                    "darkosworkspaces",
                    reconciled.metadata.name,
                    reconciled.status.to_dict(),
                    namespace=reconciled.metadata.namespace,
                )
            except Exception as e:
                sys.stderr.write(f"[darkos-operator] Workspace reconciliation error: {e}\n")
        elif "wavetask" in kind.lower():
            try:
                task = DarkOSWaveTask.from_dict(event.raw_object)
                reconciled = self.reconciler.reconcile_wavetask(
                    task, executor_fn=self._execute_task_command
                )
                self.client.patch_status(
                    "darkoswavetasks",
                    reconciled.metadata.name,
                    reconciled.status.to_dict(),
                    namespace=reconciled.metadata.namespace,
                )
            except Exception as e:
                sys.stderr.write(f"[darkos-operator] WaveTask reconciliation error: {e}\n")

    def reconcile_all_once(self) -> int:
        """Drain queued watch events and perform single reconciliation pass."""
        events_processed = 0
        for ev in self.client.watch_events("darkosworkspaces", self.config.namespace):
            self.reconcile_event(ev)
            events_processed += 1
        for ev in self.client.watch_events("darkoswavetasks", self.config.namespace):
            self.reconcile_event(ev)
            events_processed += 1
        return events_processed

    def start(self, once: bool = False, max_ticks: Optional[int] = None) -> None:
        """Start operator loop, health server, and process incoming events."""
        self._running = True
        self._stop_event.clear()
        if self.config.health_port >= 0:
            try:
                self.health_server.start()
            except OSError as e:
                if once:
                    sys.stderr.write(f"[darkos-operator] Health server skipped in one-off mode: {e}\n")
                else:
                    raise
        self._setup_signals()

        ticks = 0
        try:
            if once:
                self.reconcile_all_once()
                return

            while not self._stop_event.is_set():
                self.reconcile_all_once()
                ticks += 1
                if max_ticks and ticks >= max_ticks:
                    break
                self._stop_event.wait(timeout=self.config.sync_period_sec)
        finally:
            self.stop()

    def stop(self) -> None:
        """Gracefully terminate operator loop and health server."""
        self._running = False
        self._stop_event.set()
        try:
            self.health_server.stop()
        except Exception:
            pass

    @property
    def actual_health_port(self) -> int:
        """Return bound health port."""
        if self.health_server and self.health_server._httpd:
            return int(self.health_server._httpd.server_address[1])
        return self.config.health_port

    def get_status(self) -> Dict[str, Any]:
        """Return diagnostic health and reconciliation status."""
        summary = self.reconciler.get_summary()
        summary["running"] = self._running
        summary["namespace"] = self.config.namespace
        summary["health_port"] = self.actual_health_port
        return summary

    def _setup_signals(self) -> None:
        def _handle_term(signum: int, _frame: Any) -> None:
            self._stop_event.set()

        if threading.current_thread() is threading.main_thread():
            try:
                signal.signal(signal.SIGTERM, _handle_term)
                signal.signal(signal.SIGINT, _handle_term)
            except (ValueError, OSError):
                pass


def main() -> int:
    """CLI entrypoint for standalone darkos-operator process."""
    parser = argparse.ArgumentParser(description="DarkOS In-Cluster Kubernetes Operator Daemon")
    parser.add_argument("--namespace", "-n", default=os.environ.get("K8S_NAMESPACE", "darkos-system"))
    parser.add_argument("--health-port", "-p", type=int, default=8080)
    parser.add_argument("--sync-period", type=float, default=1.0)
    parser.add_argument("--once", action="store_true", help="Execute single reconciliation pass")
    parser.add_argument("--mock", action="store_true", help="Run with mock client in offline mode")
    parser.add_argument("--enable-exec", action="store_true", help="Allow running DarkOSWaveTask commands (off by default)")
    parser.add_argument("--allow-program", action="append", default=None, metavar="NAME",
                        help="Program a wave task may run (repeatable; default: pytest)")
    args = parser.parse_args()

    cfg = OperatorConfig(
        namespace=args.namespace,
        health_port=args.health_port,
        sync_period_sec=args.sync_period,
        mock_mode=args.mock,
        enable_exec=args.enable_exec,
        allowed_programs=tuple(args.allow_program) if args.allow_program else DEFAULT_OPERATOR_PROGRAMS,
    )
    operator = DarkOSOperatorDaemon(config=cfg)
    try:
        operator.start(once=args.once)
        return 0
    except KeyboardInterrupt:
        operator.stop()
        return 0
    except Exception as e:
        sys.stderr.write(f"Fatal operator error: {e}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
