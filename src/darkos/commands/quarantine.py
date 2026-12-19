"""CLI command router for quarantine storage lifecycle and disk quotas (Standard 50)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Optional

from ..quarantine import QuarantineBudgetConfig, QuarantineStorageTracker, parse_size
from .base import BaseCommand


class QuarantineCommand(BaseCommand):
    """Quarantine storage lifecycle, disk quotas, and retention management."""

    @property
    def name(self) -> str:
        return "quarantine"

    @property
    def help(self) -> str:
        return "Quarantine storage lifecycle, disk quotas, and retention management"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        sub = parser.add_subparsers(dest="quarantine_action", required=True)

        # quota
        p_quota = sub.add_parser("quota", help="Measure quarantine storage and check quota limits")
        p_quota.add_argument("--quarantine-dir", "-q", type=Path, default=None, help="Quarantine staging root directory")
        p_quota.add_argument("--max-size", type=str, default="10GB", help="Maximum storage budget (e.g. 10GB, 500MB)")
        p_quota.add_argument("--max-entries", type=int, default=500, help="Maximum entry count (default: 500)")
        p_quota.add_argument("--warning-ratio", type=float, default=0.8, help="Warning threshold ratio (default: 0.8)")
        p_quota.add_argument("--json", action="store_true", help="Output quota report in JSON format")

        # prune
        p_prune = sub.add_parser("prune", help="Evict expired crawls, rejected candidates, and orphan workspaces")
        p_prune.add_argument("--quarantine-dir", "-q", type=Path, default=None, help="Quarantine staging root directory")
        p_prune.add_argument("--older-than", type=int, default=None, help="Evict workspaces older than N days")
        p_prune.add_argument("--evict-grades", type=str, default="", help="Comma-separated quality grades to evict (e.g. 'D,F')")
        p_prune.add_argument("--orphans", action="store_true", help="Evict orphan workspaces not listed in manifests")
        p_prune.add_argument("--scratch", action="store_true", help="Clean up temporary remediation scratch directories")
        p_prune.add_argument("--apply", action="store_true", help="Actually delete files (default is dry-run simulation)")
        p_prune.add_argument("--force-admitted", action="store_true", help="Allow pruning of admitted workspaces if matched")
        p_prune.add_argument("--json", action="store_true", help="Output prune summary in JSON format")

        # archive
        p_archive = sub.add_parser("archive", help="Compress repositories into cold archives with integrity verification")
        p_archive.add_argument("--quarantine-dir", "-q", type=Path, default=None, help="Quarantine staging root directory")
        p_archive.add_argument("--repo", type=str, default=None, help="Specific repository name or directory to archive")
        p_archive.add_argument("--all-admitted", action="store_true", help="Archive all admitted repositories across partitions")
        p_archive.add_argument("--domain", type=str, default=None, help="Filter admitted repositories by domain taxonomy")
        p_archive.add_argument("--keep-source", action="store_true", help="Retain uncompressed source directory after archiving")
        p_archive.add_argument("--apply", action="store_true", help="Perform actual archiving and deletion (default is dry-run)")
        p_archive.add_argument("--json", action="store_true", help="Output archive result in JSON format")

        # unpack
        p_unpack = sub.add_parser("unpack", help="Restore repository from cold archive with path traversal protection")
        p_unpack.add_argument("archive_path", type=Path, help="Path to .tar.gz archive file to restore")
        p_unpack.add_argument("--target-dir", type=Path, default=None, help="Target restoration directory")
        p_unpack.add_argument("--json", action="store_true", help="Output restoration result in JSON format")

        # clean
        p_clean = sub.add_parser("clean", help="Execute unified retention lifecycle (measure -> prune -> archive -> report)")
        p_clean.add_argument("--quarantine-dir", "-q", type=Path, default=None, help="Quarantine staging root directory")
        p_clean.add_argument("--policy", type=Path, default=None, help="Path to JSON lifecycle policy manifest")
        p_clean.add_argument("--older-than", type=int, default=None, help="Evict workspaces older than N days")
        p_clean.add_argument("--evict-grades", type=str, default="D,F", help="Comma-separated quality grades to evict")
        p_clean.add_argument("--orphans", action="store_true", help="Evict orphan workspaces not listed in manifests")
        p_clean.add_argument("--scratch", action="store_true", help="Clean up temporary remediation scratch directories")
        p_clean.add_argument("--archive-admitted", action="store_true", help="Compress admitted repositories into cold archives")
        p_clean.add_argument("--archive-domain", type=str, default=None, help="Filter admitted archiving by domain")
        p_clean.add_argument("--max-size", type=str, default="10GB", help="Maximum storage budget (default: 10GB)")
        p_clean.add_argument("--max-entries", type=int, default=500, help="Maximum entry count (default: 500)")
        p_clean.add_argument("--apply", action="store_true", help="Actually execute maintenance (default is dry-run)")
        p_clean.add_argument("--json", action="store_true", help="Output lifecycle report in JSON format")

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "quarantine_action", None)
        dispatch = {
            "quota": self._execute_quota,
            "prune": self._execute_prune,
            "archive": self._execute_archive,
            "unpack": self._execute_unpack,
            "clean": self._execute_clean,
        }
        handler = dispatch.get(action)
        if handler:
            return handler(args)
        sys.stderr.write(f"Unknown quarantine action: {action}\n")
        return 1

    def _execute_quota(self, args: argparse.Namespace) -> int:
        try:
            max_bytes = parse_size(args.max_size)
        except ValueError as e:
            sys.stderr.write(f"Error parsing --max-size: {e}\n")
            return 1

        config = QuarantineBudgetConfig(
            max_bytes=max_bytes,
            max_entries=args.max_entries,
            warning_ratio=args.warning_ratio,
        )
        tracker = QuarantineStorageTracker(quarantine_dir=args.quarantine_dir)
        metrics = tracker.measure()
        report = tracker.evaluate_quota(metrics, config=config)

        if getattr(args, "json", False):
            sys.stdout.write(json.dumps(report.to_dict(), indent=2) + "\n")
        else:
            sys.stdout.write(report.human_summary() + "\n")

        if report.status == "BREACH":
            return 2
        elif report.status == "WARNING":
            return 1
        return 0

    def _execute_prune(self, args: argparse.Namespace) -> int:
        grades = [g.strip().upper() for g in args.evict_grades.split(",") if g.strip()]
        from ..quarantine import PrunePolicy, QuarantinePruner
        policy = PrunePolicy(
            older_than_days=args.older_than,
            evict_grades=grades,
            prune_orphans=args.orphans,
            prune_scratch=args.scratch,
            force_admitted=args.force_admitted,
            dry_run=not args.apply,
        )
        pruner = QuarantinePruner(quarantine_dir=args.quarantine_dir)
        summary = pruner.prune(policy)
        if getattr(args, "json", False):
            sys.stdout.write(json.dumps(summary.to_dict(), indent=2) + "\n")
        else:
            sys.stdout.write(summary.human_summary() + "\n")
        return 0

    def _execute_archive(self, args: argparse.Namespace) -> int:
        from ..quarantine import QuarantineArchiver
        archiver = QuarantineArchiver(quarantine_dir=args.quarantine_dir)
        remove_source = not args.keep_source
        dry_run = not args.apply

        if args.repo:
            repo_path = Path(args.repo)
            if not repo_path.is_absolute() and args.quarantine_dir:
                cand = args.quarantine_dir / "admitted" / (args.domain or "") / args.repo
                if cand.exists():
                    repo_path = cand
            record = archiver.archive_repo(
                repo_path=repo_path, domain=args.domain, remove_source=remove_source, dry_run=dry_run
            )
            if getattr(args, "json", False):
                sys.stdout.write(json.dumps(record.to_dict(), indent=2) + "\n")
            else:
                tag = "[SIMULATION / DRY RUN] " if dry_run else ""
                sys.stdout.write(
                    f"📦 {tag}Archived {record.domain}/{record.repo_name} -> {record.archive_path.name} "
                    f"({record.human_compressed}, saved {record.human_space_saved})\n"
                )
            return 0
        elif args.all_admitted or args.domain:
            summary = archiver.archive_admitted(
                domain=args.domain, remove_source=remove_source, dry_run=dry_run
            )
            if getattr(args, "json", False):
                sys.stdout.write(json.dumps(summary.to_dict(), indent=2) + "\n")
            else:
                sys.stdout.write(summary.human_summary() + "\n")
            return 0
        sys.stderr.write("Error: Must specify --repo or --all-admitted for archive action\n")
        return 1

    def _execute_unpack(self, args: argparse.Namespace) -> int:
        from ..quarantine import QuarantineArchiver
        archiver = QuarantineArchiver()
        try:
            dest = archiver.unpack_repo(args.archive_path, target_dir=args.target_dir)
            if getattr(args, "json", False):
                sys.stdout.write(json.dumps({"archive": str(args.archive_path), "restored_to": str(dest)}, indent=2) + "\n")
            else:
                sys.stdout.write(f"📦 Restored archive to: {dest}\n")
            return 0
        except Exception as e:
            sys.stderr.write(f"Error unpacking archive: {e}\n")
            return 1

    def _execute_clean(self, args: argparse.Namespace) -> int:
        from ..quarantine import (
            LifecyclePolicy,
            PrunePolicy,
            QuarantineBudgetConfig,
            QuarantineLifecycleManager,
            parse_size,
        )
        manager = QuarantineLifecycleManager(quarantine_dir=args.quarantine_dir)
        dry_run = not args.apply

        if args.policy:
            report = manager.run_from_policy_file(args.policy, dry_run_override=dry_run)
        else:
            try:
                max_bytes = parse_size(args.max_size)
            except ValueError as e:
                sys.stderr.write(f"Error parsing --max-size: {e}\n")
                return 1

            budget = QuarantineBudgetConfig(max_bytes=max_bytes, max_entries=args.max_entries)
            grades = [g.strip().upper() for g in args.evict_grades.split(",") if g.strip()]
            prune = PrunePolicy(
                older_than_days=args.older_than,
                evict_grades=grades,
                prune_orphans=args.orphans,
                prune_scratch=args.scratch,
                dry_run=dry_run,
            )
            policy = LifecyclePolicy(
                budget=budget,
                prune=prune,
                archive_admitted=args.archive_admitted,
                archive_domain=args.archive_domain,
                dry_run=dry_run,
            )
            report = manager.run(policy)

        if getattr(args, "json", False):
            sys.stdout.write(json.dumps(report.to_dict(), indent=2) + "\n")
        else:
            sys.stdout.write(report.human_summary() + "\n")
        return 0
