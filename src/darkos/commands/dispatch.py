"""DarkOS Poset Task Dispatcher & Topological Wave CLI Subcommand (Phase 45.3)."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, List, Optional

from ..control.dispatcher import TaskDefinition, WaveExecutionReport, WaveTaskExecutor
from ..control.scheduler import PosetWaveScheduler, WaveSchedulePlan
from ..control.workspace import WorkspaceTopologyMapper
from .base import BaseCommand
from .dispatch_drift import execute_drift_action, register_drift_subparsers


class DispatchCommand(BaseCommand):
    """Dispatches wave-partitioned tasks across the Poset semi-lattice mesh."""

    @property
    def name(self) -> str:
        return "dispatch"

    @property
    def help(self) -> str:
        return "Dispatch wave-partitioned tasks across the Poset semi-lattice mesh"

    @property
    def aliases(self) -> List[str]:
        return ["wave"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        p = subparsers.add_parser(
            self.name,
            parents=[parent_parser],
            help=self.help,
            description=self.help,
            aliases=self.aliases,
        )
        sub = p.add_subparsers(dest="dispatch_action", help="Dispatch actions")

        # plan
        plan_p = sub.add_parser("plan", help="Compute and display topological wave schedule plan", description="Compute and display topological wave schedule plan")
        plan_p.add_argument(
            "--format",
            "-f",
            choices=["ascii", "mermaid", "json"],
            default="ascii",
            help="Output formatting (default: ascii)",
        )
        plan_p.add_argument("--domain", "-d", help="Filter schedule to a specific semantic domain")
        plan_p.add_argument("--repos", "-r", nargs="*", default=None, help="Optional repository filter list")

        # run
        run_p = sub.add_parser("run", help="Execute task command concurrently across Poset waves")
        run_p.add_argument("command_str", nargs="?", default=None, metavar="COMMAND", help="Command string to execute (e.g. 'pytest test/ -q')")
        run_p.add_argument("--lang", "--manifest", dest="manifest_file", default=None, help="Execute tasks from a DarkLang manifest file (.dark)")
        run_p.add_argument("--name", "-n", default="wave_task", help="Descriptive task name (default: wave_task)")
        run_p.add_argument("--concurrency", "-c", type=int, default=4, help="Max concurrency per wave (default: 4)")
        run_p.add_argument("--timeout", type=int, default=60, help="Per-repo timeout in seconds (default: 60)")
        run_p.add_argument("--domain", "-d", help="Filter execution to a specific semantic domain")
        run_p.add_argument("--repos", nargs="*", help="Optional repository filter list")
        run_p.add_argument("--ecosystem-root", type=Path, default=None, help="Ecosystem root directory (defaults to ~/ecosystem)")
        run_p.add_argument("--dry-run", action="store_true", help="Simulate execution without running commands")
        run_p.add_argument("--continue-on-error", action="store_true", help="Continue wave execution if a repo fails")
        run_p.add_argument("--fail-fast", action="store_true", default=True, help="Abort subsequent waves upon failure (default: True)")
        run_p.add_argument("--json", action="store_true", help="Emit structured JSON telemetry report")

        # manifest
        manifest_p = sub.add_parser(
            "manifest",
            help="Dispatch tasks declared in a DarkLang v3 manifest across Poset waves",
            description="Dispatch tasks declared in a DarkLang v3 manifest across Poset waves",
        )
        manifest_p.add_argument("manifest_file", metavar="MANIFEST", help="Path to DarkLang manifest (.dark)")
        manifest_p.add_argument("--dry-run", action="store_true", help="Simulate execution without running commands")
        manifest_p.add_argument("--continue-on-error", action="store_true", help="Continue wave execution if a task fails")
        manifest_p.add_argument("--fail-fast", action="store_true", default=True, help="Abort subsequent waves upon failure (default: True)")
        manifest_p.add_argument("--json", action="store_true", help="Emit structured JSON telemetry report")
        manifest_p.add_argument("--ecosystem-root", type=Path, default=None, help="Ecosystem root directory (defaults to ~/ecosystem)")

        register_drift_subparsers(sub)

        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "dispatch_action", None)
        if not action:
            print("❌ No dispatch action specified. Use 'darkos dispatch --help' for usage.", file=sys.stderr)
            return 1

        mapper = WorkspaceTopologyMapper()
        scheduler = PosetWaveScheduler(mapper=mapper)
        ecosystem_root = getattr(args, "ecosystem_root", None)

        if action in ("drift-plan", "drift-reconcile"):
            return execute_drift_action(args, mapper, scheduler, ecosystem_root)
        elif action == "plan":
            return self._execute_plan(args, scheduler)
        elif action == "manifest":
            executor = WaveTaskExecutor(mapper=mapper, scheduler=scheduler, ecosystem_root=ecosystem_root)
            return self._execute_manifest(args, executor)
        elif action == "run":
            if getattr(args, "manifest_file", None):
                executor = WaveTaskExecutor(mapper=mapper, scheduler=scheduler, ecosystem_root=ecosystem_root)
                return self._execute_manifest(args, executor)
            if not args.command_str:
                print("❌ 'run' requires a COMMAND string or '--lang <manifest.dark>'.", file=sys.stderr)
                return 1
            return self._execute_run(args, mapper, scheduler)

        return 1


    def _execute_plan(self, args: argparse.Namespace, scheduler: PosetWaveScheduler) -> int:
        repos = args.repos if args.repos else None
        plan = scheduler.build_wave_schedule(repo_filter=repos, domain_filter=args.domain)

        fmt = getattr(args, "format", "ascii")
        if fmt == "ascii":
            print(scheduler.render_ascii_schedule(plan))
        elif fmt == "mermaid":
            print(scheduler.render_mermaid_dag(plan))
        elif fmt == "json":
            data = {
                "total_repos": plan.total_repos,
                "total_waves": plan.total_waves,
                "max_parallelism": plan.max_parallelism,
                "dependency_edges_count": plan.dependency_edges_count,
                "waves": [
                    {
                        "wave_index": w.wave_index,
                        "tier_range": list(w.tier_range),
                        "node_count": w.node_count,
                        "domains": w.domains,
                        "repo_names": w.repo_names,
                    }
                    for w in plan.waves
                ],
            }
            print(json.dumps(data, indent=2))
        return 0

    def _execute_run(
        self, args: argparse.Namespace, mapper: WorkspaceTopologyMapper, scheduler: PosetWaveScheduler
    ) -> int:
        task_def = TaskDefinition(
            command=args.command_str,
            name=args.name,
            timeout_seconds=args.timeout,
            continue_on_error=args.continue_on_error,
            max_concurrency=args.concurrency,
        )
        executor = WaveTaskExecutor(
            mapper=mapper,
            scheduler=scheduler,
            ecosystem_root=args.ecosystem_root,
        )
        report = executor.dispatch_wave_task(
            task_def=task_def,
            repo_filter=args.repos if args.repos else None,
            domain_filter=args.domain,
            fail_fast=args.fail_fast and not args.continue_on_error,
            dry_run=args.dry_run,
        )

        if getattr(args, "json", False):
            print(json.dumps(report.to_dict(), indent=2))
        else:
            self._render_report(report)

        return 0 if report.failed_count == 0 and not report.aborted_early else 1

    def _execute_manifest(self, args: argparse.Namespace, executor: WaveTaskExecutor) -> int:
        manifest_path = Path(args.manifest_file)
        if not manifest_path.exists():
            print(f"❌ Manifest file not found: {manifest_path}", file=sys.stderr)
            return 1

        fail_fast = getattr(args, "fail_fast", True) and not getattr(args, "continue_on_error", False)
        report = executor.dispatch_darklang_manifest(
            manifest_path=manifest_path,
            dry_run=getattr(args, "dry_run", False),
            continue_on_error=getattr(args, "continue_on_error", False),
            fail_fast=fail_fast,
        )

        if getattr(args, "json", False):
            print(json.dumps(report.to_dict(), indent=2))
        else:
            self._render_report(report)

        return 0 if report.failed_count == 0 and not report.aborted_early else 1

    def _render_report(self, report: WaveExecutionReport) -> None:
        print("================================================================================")
        print("                    POSET WAVE TASK DISPATCH REPORT                            ")
        print("================================================================================")
        print(f"Task: {report.task_name} | Waves: {report.waves_executed}/{report.total_waves} | Repos: {report.total_repos}")
        print(f"Passed: {report.succeeded_count} | Failed: {report.failed_count} | Skipped: {report.skipped_count} | Duration: {report.duration_seconds:.2f}s")
        if report.aborted_early:
            print(f"⚠️ Execution ABORTED early: {report.abort_reason}")
        print("--------------------------------------------------------------------------------")
        print(f"{'Wave':<6} {'Repository':<30} {'Domain':<20} {'Status':<10} {'Duration'}")
        print("--------------------------------------------------------------------------------")
        for res in report.results:
            status = "SKIPPED" if res.skipped else ("PASSED" if res.success else "FAILED")
            dur = f"{res.duration_seconds:.3f}s"
            print(f"W{res.wave_index:<5} {res.repo_name:<30} {res.domain:<20} {status:<10} {dur}")
            if not res.success and res.error_message and not res.skipped:
                print(f"       ❌ Error: {res.error_message}")
        print("================================================================================")
