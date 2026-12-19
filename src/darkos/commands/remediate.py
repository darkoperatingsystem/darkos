"""CLI command suite for autonomous quarantine remediation (Standard 50)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Optional

from ..ingest.quarantine import QuarantineWorkspace
from ..remediate import (
    RemediationPlan,
    RemediationPlanner,
    RemediationRunner,
    RemediationScaffolder,
    RemediationTestGen,
)
from .base import BaseCommand


class RemediateCommand(BaseCommand):
    """Autonomous quarantine remediation engine and recipe planner."""

    @property
    def name(self) -> str:
        return "remediate"

    @property
    def help(self) -> str:
        return "Autonomous quarantine remediation engine, deficit analyzer, and recipe planner"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        sub = parser.add_subparsers(dest="remediate_action", required=True)

        # plan
        p_plan = sub.add_parser("plan", help="Diagnose 6-pillar score deficits and generate a remediation plan")
        p_plan.add_argument("target", type=str, help="Quarantine target path or entry ID")
        p_plan.add_argument("--quarantine-dir", "-q", type=Path, default=None, help="Quarantine staging root")
        p_plan.add_argument("--output", "-o", type=Path, default=None, help="Write remediation plan JSON to file")
        p_plan.add_argument("--json", action="store_true", help="Output remediation plan in JSON format")

        # scaffold
        p_scaffold = sub.add_parser("scaffold", help="Synthesize missing packaging manifests and expand documentation")
        p_scaffold.add_argument("target", type=str, help="Quarantine target path or entry ID")
        p_scaffold.add_argument("--quarantine-dir", "-q", type=Path, default=None, help="Quarantine staging root")
        p_scaffold.add_argument("--dry-run", "-n", action="store_true", help="Simulate scaffolding without modifying files")
        p_scaffold.add_argument("--json", action="store_true", help="Output scaffold telemetry in JSON format")

        # testgen
        p_testgen = sub.add_parser("testgen", help="Synthesize hermetic pytest suites based on AST module exports")
        p_testgen.add_argument("target", type=str, help="Quarantine target path or entry ID")
        p_testgen.add_argument("--quarantine-dir", "-q", type=Path, default=None, help="Quarantine staging root")
        p_testgen.add_argument("--output-dir", type=str, default="tests", help="Target test directory (default: tests)")
        p_testgen.add_argument("--dry-run", "-n", action="store_true", help="Simulate test generation without writing files")
        p_testgen.add_argument("--json", action="store_true", help="Output test generation telemetry in JSON format")

        # run
        p_run = sub.add_parser("run", help="Execute closed-loop remediation on a repository")
        p_run.add_argument("target", type=str, help="Quarantine target path or entry ID")
        p_run.add_argument("--quarantine-dir", "-q", type=Path, default=None, help="Quarantine staging root")
        p_run.add_argument("--min-score", type=float, default=70.0, help="Minimum score required for admission")
        p_run.add_argument("--dry-run", "-n", action="store_true", help="Simulate remediation without writing files")
        p_run.add_argument("--json", action="store_true", help="Output remediation record in JSON format")

        # sweep
        p_sweep = sub.add_parser("sweep", help="Execute fleet remediation sweep across quarantined repositories")
        p_sweep.add_argument("--target-root", "-t", type=Path, default=None, help="Target root directory containing candidate repositories")
        p_sweep.add_argument("--quarantine-dir", "-q", type=Path, default=None, help="Quarantine staging root")
        p_sweep.add_argument("--min-grade", "-g", type=str, default="B", help="Target admission grade threshold (A, B, C)")
        p_sweep.add_argument("--limit", "-l", type=int, default=100, help="Maximum number of repositories to remediate")
        p_sweep.add_argument("--report", "-r", type=Path, default=None, help="Write remediation audit dossier Markdown file")
        p_sweep.add_argument("--dry-run", "-n", action="store_true", help="Simulate remediation sweep without writing files")
        p_sweep.add_argument("--json", action="store_true", help="Output sweep report in JSON format")

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "remediate_action", None)
        if action == "plan":
            return self._execute_plan(args)
        if action == "scaffold":
            return self._execute_scaffold(args)
        if action == "testgen":
            return self._execute_testgen(args)
        if action == "run":
            return self._execute_run(args)
        if action == "sweep":
            return self._execute_sweep(args)

        print(f"Unknown remediation action: {action}", file=sys.stderr)
        return 1

    def _execute_run(self, args: argparse.Namespace) -> int:
        quarantine = QuarantineWorkspace(root_dir=args.quarantine_dir)
        runner = RemediationRunner(quarantine=quarantine)
        record = runner.remediate_repo(
            args.target,
            dry_run=getattr(args, "dry_run", False),
            min_admit_score=getattr(args, "min_score", 70.0),
        )
        if getattr(args, "json", False):
            print(record.to_json())
        else:
            print(record.summary())
        return 0 if record.admitted else 1

    def _execute_sweep(self, args: argparse.Namespace) -> int:
        quarantine = QuarantineWorkspace(root_dir=args.quarantine_dir)
        runner = RemediationRunner(quarantine=quarantine)
        report = runner.run_sweep(
            target_root=args.target_root,
            min_grade=getattr(args, "min_grade", "B"),
            dry_run=getattr(args, "dry_run", False),
            max_count=getattr(args, "limit", 100),
        )

        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(report.generate_dossier(), encoding="utf-8")

        if getattr(args, "json", False):
            print(report.to_json())
        else:
            pct = f" ({report.total_elevated / report.total_evaluated * 100:.1f}%)" if report.total_evaluated else ""
            print(f"🧹 Fleet Remediation Sweep Complete: {report.total_elevated}/{report.total_evaluated} elevated{pct}")
            print(f"   Avg Baseline: {report.average_initial_score:.1f} pts -> Avg Final: {report.average_final_score:.1f} pts [+{report.average_score_gain:.1f} pts]")
            if args.report:
                print(f"   📄 Dossier written to: {args.report}")

        return 0

    def _execute_testgen(self, args: argparse.Namespace) -> int:
        quarantine = QuarantineWorkspace(root_dir=args.quarantine_dir)
        testgen = RemediationTestGen(quarantine=quarantine)
        result = testgen.generate(
            args.target,
            dry_run=getattr(args, "dry_run", False),
            output_dir=getattr(args, "output_dir", "tests"),
        )

        if getattr(args, "json", False):
            print(result.to_json())
        else:
            print(result.summary())

        return 0 if result.repo_path.exists() else 1

    def _execute_scaffold(self, args: argparse.Namespace) -> int:
        quarantine = QuarantineWorkspace(root_dir=args.quarantine_dir)
        scaffolder = RemediationScaffolder(quarantine=quarantine)
        result = scaffolder.scaffold(args.target, dry_run=getattr(args, "dry_run", False))

        if getattr(args, "json", False):
            print(result.to_json())
        else:
            print(result.summary())

        return 0 if result.repo_path.exists() else 1

    def _execute_plan(self, args: argparse.Namespace) -> int:
        quarantine = QuarantineWorkspace(root_dir=args.quarantine_dir)
        planner = RemediationPlanner(quarantine=quarantine)
        plan = planner.analyze(args.target)

        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(plan.to_json(), encoding="utf-8")

        if getattr(args, "json", False):
            print(plan.to_json())
        else:
            print(plan.summary())
            if args.output:
                print(f"   📄 Remediation plan written to: {args.output}")

        return 0 if plan.initial_score > 0 else 1
