"""DarkOS Poset Task Dispatcher: Fleet Drift Wave Subcommand Handler (Phase 56.1)."""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Optional

from ..control.drift_waves import FleetDriftReconciler
from ..control.scheduler import PosetWaveScheduler
from ..control.workspace import WorkspaceTopologyMapper


def register_drift_subparsers(sub: Any) -> None:
    """Registers drift-plan and drift-reconcile subparsers."""
    # drift-plan
    p_plan = sub.add_parser(
        "drift-plan",
        help="Compute topological wave schedule plan for drifted ecosystem repositories",
        description="Compute topological wave schedule plan for drifted ecosystem repositories",
    )
    p_plan.add_argument(
        "--format", "-f",
        choices=["ascii", "mermaid", "json"],
        default="ascii",
        help="Output formatting (default: ascii)",
    )
    p_plan.add_argument("--domain", "-d", help="Filter schedule to a specific semantic domain")
    p_plan.add_argument("--repos", "-r", nargs="*", default=None, help="Explicit repository list to schedule")
    p_plan.add_argument("--all", action="store_true", help="Include unprovisioned taxonomy repositories")
    p_plan.add_argument("--ecosystem-root", type=Path, default=None, help="Ecosystem root directory")

    # drift-reconcile
    p_rec = sub.add_parser(
        "drift-reconcile",
        help="Execute barrier-synchronized drift reconciliation across Poset waves",
        description="Execute barrier-synchronized drift reconciliation across Poset waves",
    )
    p_rec.add_argument("--domain", "-d", help="Filter reconciliation to a specific semantic domain")
    p_rec.add_argument("--repos", "-r", nargs="*", default=None, help="Explicit repository list to reconcile")
    p_rec.add_argument("--dry-run", action="store_true", help="Simulate reconciliation without modifying files")
    p_rec.add_argument("--strict", action="store_true", help="Exit with non-zero status if any errors or abortions occur")
    p_rec.add_argument("--allow-dirty", action="store_true", help="Attempt reconciliation even if working tree has dirty files")
    p_rec.add_argument("--no-fail-fast", dest="fail_fast", action="store_false", default=True, help="Continue to subsequent waves on error")
    p_rec.add_argument("--concurrency", "-c", type=int, default=4, help="Max parallel concurrency per wave (default: 4)")
    p_rec.add_argument("--json", action="store_true", help="Emit structured JSON telemetry report")
    p_rec.add_argument("--all", action="store_true", help="Include unprovisioned taxonomy repositories")
    p_rec.add_argument("--ecosystem-root", type=Path, default=None, help="Ecosystem root directory")


def execute_drift_action(
    args: argparse.Namespace,
    mapper: WorkspaceTopologyMapper,
    scheduler: PosetWaveScheduler,
    ecosystem_root: Optional[Path],
) -> int:
    """Executes drift-plan or drift-reconcile actions."""
    action = getattr(args, "dispatch_action", "")
    reconciler = FleetDriftReconciler(
        mapper=mapper,
        scheduler=scheduler,
        ecosystem_root=ecosystem_root,
    )
    provisioned_only = not getattr(args, "all", False)
    domain_filter = getattr(args, "domain", None)
    explicit_repos = getattr(args, "repos", None)

    if explicit_repos:
        target_repos = explicit_repos
    else:
        _, target_repos = reconciler.audit_fleet_drift(
            provisioned_only=provisioned_only,
            domain_filter=domain_filter,
        )

    plan = reconciler.plan_drift_waves(target_repos, domain_filter=domain_filter)

    if action == "drift-plan":
        fmt = getattr(args, "format", "ascii")
        if fmt == "ascii":
            print(scheduler.render_ascii_schedule(plan))
        elif fmt == "mermaid":
            print(scheduler.render_mermaid_dag(plan))
        elif fmt == "json":
            data = {
                "total_repos": plan.total_repos,
                "total_waves": plan.total_waves,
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

    if action == "drift-reconcile":
        dry_run = getattr(args, "dry_run", False)
        fail_fast = getattr(args, "fail_fast", True)
        skip_dirty = not getattr(args, "allow_dirty", False)
        concurrency = getattr(args, "concurrency", 4)
        strict = getattr(args, "strict", False)

        report = reconciler.reconcile_all_waves(
            plan=plan,
            dry_run=dry_run,
            fail_fast=fail_fast,
            skip_dirty=skip_dirty,
            max_concurrency=concurrency,
        )

        if getattr(args, "json", False):
            print(json.dumps(report.to_dict(), indent=2))
        else:
            print("=" * 80)
            print("      ⚡ DARK SOFTWARE FACTORY: FLEET DRIFT WAVE RECONCILIATION ⚡")
            print("=" * 80)
            print(f"Total Waves: {report.total_waves} | Executed: {report.waves_executed} | Repositories: {report.total_repos}")
            print(f"Succeeded: {report.succeeded_count} | Skipped: {report.skipped_count} | Failed: {report.failed_count}")
            print(f"Duration: {report.duration_seconds:.4f}s | Dry Run: {dry_run}")
            if report.aborted_early:
                print(f"⚠️ EARLY ABORT: {report.abort_reason}")
            print("-" * 80)
            for res in report.results:
                icon = "⏭️" if res.skipped else ("✅" if res.success else "❌")
                msg = res.stdout if res.success else res.error_message
                print(f" {icon} [W{res.wave_index}] {res.repo_name:<30} ({res.domain}) -> {msg}")
            print("=" * 80)

        if strict and (report.failed_count > 0 or report.aborted_early):
            return 1
        return 0

    return 1
