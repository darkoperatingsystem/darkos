"""Workspace topology & migration command."""

import argparse
import dataclasses
import json
from pathlib import Path
from typing import Any, Optional

from ..workspace import WorkspaceManager
from .base import BaseCommand


class WorkspaceCommand(BaseCommand):
    """Manages 9-domain workspace topology, cloning, and drift."""

    @property
    def name(self) -> str:
        return "workspace"

    @property
    def help(self) -> str:
        return "Manage 9-domain workspace topology, cloning, and drift"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        ws_parser = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        ws_subparsers = ws_parser.add_subparsers(dest="ws_action", help="Workspace actions")

        # scaffold
        scaffold_parser = ws_subparsers.add_parser("scaffold", help="Scaffold 9 semantic domain directories")
        scaffold_parser.add_argument("target_root", nargs="?", type=Path, default=None, help="Target root directory (defaults to ~/ecosystem)")

        # drift
        drift_parser = ws_subparsers.add_parser("drift", help="Audit drift between legacy source tree and target ecosystem root")
        drift_parser.add_argument("--source-root", "-s", type=Path, default=None, help="Legacy source root (defaults to ~/src)")
        drift_parser.add_argument("--target-root", "-r", type=Path, default=None, help="Target ecosystem root (defaults to ~/ecosystem)")
        drift_parser.add_argument("--domain", "-d", default=None, help="Filter drift detection to a specific semantic domain")
        drift_parser.add_argument("--strict", action="store_true", help="Exit with non-zero code if any drift is detected")
        drift_parser.add_argument("--summary-only", action="store_true", help="Display only executive metrics without per-repo table")
        drift_parser.add_argument("--json", action="store_true", help="Output drift report as JSON")

        # clone
        clone_parser = ws_subparsers.add_parser("clone", help="Clone pristine repositories into canonical domain roots")
        clone_parser.add_argument("repos", nargs="*", help="Optional list of specific repository names to clone")
        clone_parser.add_argument("--target-root", "-r", type=Path, default=None, help="Target ecosystem root (defaults to ~/ecosystem)")
        clone_parser.add_argument("--fallback-root", "-f", type=Path, default=None, help="Local source fallback directory (defaults to ~/src)")
        clone_parser.add_argument("--org", default="bsommers", help="GitHub organization/user (default: bsommers)")
        clone_parser.add_argument("--depth", type=int, default=None, help="Shallow clone depth (e.g. 1)")
        clone_parser.add_argument("--branch", "-b", default=None, help="Branch name to clone")
        clone_parser.add_argument("--setup-venv", action="store_true", help="Initialize hermetic .venv in provisioned repositories")
        clone_parser.add_argument("--force", action="store_true", help="Force re-clone into existing target directories")
        clone_parser.add_argument("--dry-run", action="store_true", help="Simulate clone operations without writing")
        clone_parser.add_argument("--json", action="store_true", help="Output clone telemetry report as JSON")

        # sync
        sync_parser = ws_subparsers.add_parser("sync", help="Scaffold, clone pristine repos, and audit drift")
        sync_parser.add_argument("--target-root", "-r", type=Path, default=None, help="Target ecosystem root (defaults to ~/ecosystem)")
        sync_parser.add_argument("--source-root", "-s", type=Path, default=None, help="Legacy source root (defaults to ~/src)")
        sync_parser.add_argument("--dry-run", action="store_true", help="Simulate sync operations without writing")

        return ws_parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        ws = WorkspaceManager(
            ecosystem_root=getattr(args, "target_root", None),
            legacy_source_root=getattr(args, "source_root", None) or getattr(args, "fallback_root", None),
        )

        if args.ws_action == "scaffold":
            dirs = ws.scaffold(args.target_root)
            print(f"✅ Scaffolded {len(dirs)} semantic domains under {ws.ecosystem_root}:")
            for d in dirs:
                print(f"  📁 {d.name}/")
            return 0

        if args.ws_action == "drift":
            from ..control.drift import WorkspaceDriftDetector
            target = getattr(args, "target_root", None) or ws.ecosystem_root
            source = getattr(args, "source_root", None) or ws.legacy_source_root
            domain = getattr(args, "domain", None)
            detector = WorkspaceDriftDetector()
            drift_map, summary = detector.detect_drift(
                target_root=target,
                source_root=source,
                domain_filter=domain,
            )

            if getattr(args, "json", False):
                out = {
                    "summary": dataclasses.asdict(summary),
                    "repositories": {k: dataclasses.asdict(v) for k, v in drift_map.items()},
                }
                print(json.dumps(out, indent=2, default=str))
            else:
                report_str = detector.render_drift_report(
                    drift_map=drift_map,
                    summary=summary,
                    target_root=target,
                    source_root=source,
                    summary_only=getattr(args, "summary_only", False),
                )
                print(report_str)

            if getattr(args, "strict", False) and summary.drift_detected:
                return 1
            return 0

        if args.ws_action == "clone":
            from ..control.provisioner import PristineWorkspaceProvisioner, ProvisioningConfig
            target = getattr(args, "target_root", None) or ws.ecosystem_root
            prov = PristineWorkspaceProvisioner()
            config = ProvisioningConfig(
                target_root=target,
                github_org=getattr(args, "org", "bsommers"),
                depth=getattr(args, "depth", None),
                branch=getattr(args, "branch", None),
                dry_run=getattr(args, "dry_run", False),
                source_fallback=getattr(args, "fallback_root", None) or ws.legacy_source_root,
                setup_venv=getattr(args, "setup_venv", False),
                force=getattr(args, "force", False),
            )
            report = prov.provision_all(config, repo_names=args.repos if args.repos else None)

            if getattr(args, "json", False):
                print(json.dumps(dataclasses.asdict(report), indent=2, default=str))
            else:
                print(prov.render_report(report))
            return 0

        if args.ws_action == "sync":
            ws.scaffold(args.target_root)
            results = ws.clone_pristine(
                target_root=args.target_root,
                source_fallback=args.source_root,
                dry_run=args.dry_run,
            )
            drift = ws.detect_drift(target_root=args.target_root, source_root=args.source_root)
            print(ws.render_drift_report(drift))
            return 0

        return 0
