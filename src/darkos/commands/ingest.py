"""CLI command suite for quarantined external repository ingestion (Standard 50)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, List, Optional

from ..ingest import (
    AdmissionDecision,
    AdmissionExporter,
    AdmissionGate,
    CrawlRequest,
    FleetPipeline,
    FleetReport,
    GitHubCrawler,
    QualityScorecard,
    QualityScorer,
    QuarantineStatus,
    QuarantineWorkspace,
)
from .base import BaseCommand


class IngestCommand(BaseCommand):
    """Quarantine staging, quality scoring, and admission gate for external repositories."""

    @property
    def name(self) -> str:
        return "ingest"

    @property
    def help(self) -> str:
        return "Quarantined external repository crawler, scoring engine, and admission gate"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        sub = parser.add_subparsers(dest="ingest_action", required=True)

        # crawl
        p_crawl = sub.add_parser("crawl", help="Discover and shallow-clone repositories into quarantine")
        p_crawl.add_argument("target", type=str, help="GitHub user or org name (e.g. bsommers)")
        p_crawl.add_argument("--quarantine-dir", "-q", type=Path, default=None, help="Quarantine staging root")
        p_crawl.add_argument("--limit", "-l", type=int, default=100, help="Maximum repositories to crawl")
        p_crawl.add_argument("--include-forks", action="store_true", help="Include forked repositories")
        p_crawl.add_argument("--include-archived", action="store_true", help="Include archived repositories")
        p_crawl.add_argument("--language", type=str, default=None, help="Filter by primary language")
        p_crawl.add_argument("--dry-run", action="store_true", help="Preview crawl without cloning")
        p_crawl.add_argument("--json", action="store_true", help="Output summary in JSON format")

        # status
        p_status = sub.add_parser("status", help="List staged repositories in quarantine workspace")
        p_status.add_argument("--quarantine-dir", "-q", type=Path, default=None, help="Quarantine staging root")
        p_status.add_argument("--json", action="store_true", help="Output status in JSON format")

        # score
        p_score = sub.add_parser("score", help="Evaluate 6-pillar quality and security score of a repository")
        p_score.add_argument("target", nargs="?", type=str, default=None, help="Path or entry ID in quarantine")
        p_score.add_argument("--quarantine-dir", "-q", type=Path, default=None, help="Quarantine staging root")
        p_score.add_argument("--output", "-o", type=Path, default=None, help="Write scorecard JSON to file")
        p_score.add_argument("--json", action="store_true", help="Output scorecards in JSON format")

        # admit
        p_admit = sub.add_parser("admit", help="Evaluate admission threshold gate, taxonomy domain, and harvest skills")
        p_admit.add_argument("target", nargs="?", type=str, default=None, help="Path or entry ID in quarantine")
        p_admit.add_argument("--quarantine-dir", "-q", type=Path, default=None, help="Quarantine staging root")
        p_admit.add_argument("--admit-dir", "-a", type=Path, default=None, help="Ecosystem admission root directory")
        p_admit.add_argument("--min-grade", type=str, default="B", help="Minimum required quality grade (default: B)")
        p_admit.add_argument("--min-score", type=float, default=None, help="Minimum numerical score threshold")
        p_admit.add_argument("--harvest-skills", action="store_true", help="Harvest valid agent skills from admitted code")
        p_admit.add_argument("--index-feed", action="store_true", help="Index sensory knowledge graph into darkos.feed")
        p_admit.add_argument("--dry-run", action="store_true", help="Simulate admission without copying or harvesting")
        p_admit.add_argument("--json", action="store_true", help="Output admission decisions in JSON format")

        # sweep
        p_sweep = sub.add_parser("sweep", help="End-to-end fleet crawl, score, admit, and report sweep")
        p_sweep.add_argument("target", type=str, help="GitHub user/org name or directory to sweep")
        p_sweep.add_argument("--quarantine-dir", "-q", type=Path, default=None, help="Quarantine staging root")
        p_sweep.add_argument("--admit-dir", "-a", type=Path, default=None, help="Ecosystem admission root directory")
        p_sweep.add_argument("--limit", "-l", type=int, default=100, help="Maximum repositories to sweep")
        p_sweep.add_argument("--include-forks", action="store_true", help="Include forked repositories")
        p_sweep.add_argument("--include-archived", action="store_true", help="Include archived repositories")
        p_sweep.add_argument("--language", type=str, default=None, help="Filter by primary language")
        p_sweep.add_argument("--min-grade", type=str, default="B", help="Minimum required quality grade (default: B)")
        p_sweep.add_argument("--min-score", type=float, default=None, help="Minimum numerical score threshold")
        p_sweep.add_argument("--harvest-skills", action="store_true", help="Harvest valid agent skills from admitted code")
        p_sweep.add_argument("--index-feed", action="store_true", help="Index sensory knowledge graph into darkos.feed")
        p_sweep.add_argument("--report", "-r", type=Path, default=None, help="Path to write Markdown audit dossier")
        p_sweep.add_argument("--dry-run", action="store_true", help="Preview sweep without cloning or moving files")
        p_sweep.add_argument("--json", action="store_true", help="Output sweep report in JSON format")

        # export
        p_export = sub.add_parser("export", help="Export qualified admitted repositories into fleet manifest and domain partitions")
        p_export.add_argument("--source", "-s", type=Path, default=None, help="Source directory containing candidate repositories")
        p_export.add_argument("--target-dir", "-t", type=Path, default=None, help="Destination directory for domain partitions")
        p_export.add_argument("--min-grade", type=str, default="B", help="Minimum required quality grade (default: B)")
        p_export.add_argument("--min-score", type=float, default=None, help="Minimum numerical score threshold (default: 70.0)")
        p_export.add_argument("--manifest", "-m", type=Path, default=None, help="Custom output path for admitted_fleet.json")
        p_export.add_argument("--dry-run", action="store_true", help="Simulate export without copying files or writing manifest")
        p_export.add_argument("--json", action="store_true", help="Output export manifest in JSON format")
        # quota
        p_quota = sub.add_parser("quota", help="Measure quarantine storage and check quota limits")
        p_quota.add_argument("--quarantine-dir", "-q", type=Path, default=None, help="Quarantine staging root directory")
        p_quota.add_argument("--max-size", type=str, default="10GB", help="Maximum storage budget (default: 10GB)")
        p_quota.add_argument("--max-entries", type=int, default=500, help="Maximum entries (default: 500)")
        p_quota.add_argument("--warning-ratio", type=float, default=0.8, help="Warning ratio (default: 0.8)")
        p_quota.add_argument("--json", action="store_true", help="Output quota report in JSON format")

        # prune
        p_prune = sub.add_parser("prune", help="Evict expired crawls, rejected candidates, and orphan workspaces")
        p_prune.add_argument("--quarantine-dir", "-q", type=Path, default=None, help="Quarantine staging root directory")
        p_prune.add_argument("--older-than", type=int, default=None, help="Evict workspaces older than N days")
        p_prune.add_argument("--evict-grades", type=str, default="", help="Comma-separated quality grades to evict")
        p_prune.add_argument("--orphans", action="store_true", help="Evict orphan workspaces")
        p_prune.add_argument("--scratch", action="store_true", help="Clean up scratch directories")
        p_prune.add_argument("--apply", action="store_true", help="Actually delete files (default: dry-run)")
        p_prune.add_argument("--force-admitted", action="store_true", help="Allow pruning of admitted workspaces")
        p_prune.add_argument("--json", action="store_true", help="Output prune summary in JSON format")

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "ingest_action", None)
        if action == "quota":
            from .quarantine import QuarantineCommand
            return QuarantineCommand()._execute_quota(args)
        if action == "prune":
            from .quarantine import QuarantineCommand
            return QuarantineCommand()._execute_prune(args)
        if action == "crawl":
            return self._execute_crawl(args)
        if action == "status":
            return self._execute_status(args)
        if action == "score":
            return self._execute_score(args)
        if action == "admit":
            return self._execute_admit(args)
        if action == "sweep":
            return self._execute_sweep(args)
        if action == "export":
            return self._execute_export(args)

        print(f"Unknown ingest action: {action}", file=sys.stderr)
        return 1

    def _execute_crawl(self, args: argparse.Namespace) -> int:
        quarantine = QuarantineWorkspace(root_dir=args.quarantine_dir)
        crawler = GitHubCrawler(quarantine=quarantine)
        req = CrawlRequest(
            target=args.target,
            quarantine_dir=args.quarantine_dir,
            limit=args.limit,
            include_forks=args.include_forks,
            include_archived=args.include_archived,
            language=args.language,
            dry_run=args.dry_run,
        )
        summary = crawler.crawl(req)
        if getattr(args, "json", False):
            print(json.dumps(summary.to_dict(), indent=2))
        else:
            mode_tag = "[DRY RUN] " if args.dry_run else ""
            print(f"🔍 {mode_tag}Quarantine Crawl: {args.target}")
            print(f"   Discovered: {summary.total_discovered} repos | Staged: {summary.total_cloned} repos")
            for entry in summary.entries:
                print(f"   - {entry.entry_id} -> {entry.staged_path}")
        return 0 if summary.total_failed == 0 else 1

    def _execute_status(self, args: argparse.Namespace) -> int:
        quarantine = QuarantineWorkspace(root_dir=args.quarantine_dir)
        entries = quarantine.list_entries()
        if getattr(args, "json", False):
            print(json.dumps([e.to_dict() for e in entries], indent=2))
        else:
            print(f"🛡️  Quarantine Workspace Status ({quarantine.root}): {len(entries)} repos staged")
            for e in entries:
                grade_info = f"Grade {e.grade} ({e.score} pts)" if e.grade else "UNSCORED"
                print(f"   • {e.entry_id:<30} [{e.status.value}] {grade_info} ({e.file_count} files)")
        return 0

    def _execute_score(self, args: argparse.Namespace) -> int:
        quarantine = QuarantineWorkspace(root_dir=args.quarantine_dir)
        scorecards: List[QualityScorecard] = []
        if args.target:
            target_path = Path(args.target)
            if not target_path.exists():
                entry = quarantine.get_entry(args.target)
                target_path = entry.staged_path if entry and entry.staged_path.exists() else target_path
            scorecard = QualityScorer.score_repository(target_path)
            scorecards.append(scorecard)
        else:
            for entry in quarantine.list_entries():
                if entry.staged_path.exists():
                    scorecards.append(QualityScorer.score_repository(entry.staged_path))

        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps([s.to_dict() for s in scorecards], indent=2), encoding="utf-8")

        if getattr(args, "json", False):
            print(json.dumps([s.to_dict() for s in scorecards], indent=2))
        else:
            print(f"📊 6-Pillar Quality & Security Scorecards ({len(scorecards)} evaluated):")
            for sc in scorecards:
                print(f"   • {sc.repo_name:<25} Grade {sc.grade} ({sc.total_score}/100 pts) [{sc.security_verdict}]")
        return 0

    def _execute_admit(self, args: argparse.Namespace) -> int:
        quarantine = QuarantineWorkspace(root_dir=args.quarantine_dir)
        gate = AdmissionGate(
            quarantine=quarantine,
            min_grade=args.min_grade,
            min_score=args.min_score,
            admit_dir=args.admit_dir,
        )
        decisions = [
            gate.admit_repository(args.target, harvest_skills=args.harvest_skills, index_feed=args.index_feed, dry_run=args.dry_run)
        ] if args.target else gate.admit_all(harvest_skills=args.harvest_skills, index_feed=args.index_feed, dry_run=args.dry_run)

        if getattr(args, "json", False):
            print(json.dumps([d.to_dict() for d in decisions], indent=2))
        else:
            tag = "[DRY RUN] " if args.dry_run else ""
            print(f"🚪 {tag}Admission Gate Decisions ({len(decisions)} processed):")
            for d in decisions:
                badge = "✅ ADMITTED" if d.status == QuarantineStatus.ADMITTED else f"⚠️  {d.status.value}"
                print(f"   • {d.repo_name:<25} [{badge}] Grade {d.grade} ({d.score:.1f} pts) -> Domain: {d.taxonomy_domain}")
                if d.admitted_path:
                    print(f"     Staged: {d.admitted_path}")
                if d.harvested_skills_count > 0:
                    print(f"     Skills Harvested: {d.harvested_skills_count}")
        return 0

    def _execute_sweep(self, args: argparse.Namespace) -> int:
        quarantine = QuarantineWorkspace(root_dir=args.quarantine_dir)
        pipeline = FleetPipeline(quarantine=quarantine, admit_dir=args.admit_dir)
        report = pipeline.run_sweep(
            target=args.target,
            limit=args.limit,
            include_forks=args.include_forks,
            include_archived=args.include_archived,
            language=args.language,
            min_grade=args.min_grade,
            min_score=args.min_score,
            harvest_skills=args.harvest_skills,
            index_feed=args.index_feed,
            dry_run=args.dry_run,
        )
        if args.report:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(report.generate_dossier(), encoding="utf-8")

        if getattr(args, "json", False):
            print(json.dumps(report.to_dict(), indent=2))
        else:
            tag = "[DRY RUN] " if args.dry_run else ""
            print(f"🚀 {tag}Fleet Qualification Sweep Complete: {args.target}")
            print(f"   Evaluated: {report.total_evaluated}/{report.total_discovered} | Avg Score: {report.average_score:.1f}")
            print(f"   Admitted: {report.admitted_count} | Remediate: {report.remediate_count} | Rejected: {report.rejected_count}")
            print(f"   Grades: A={report.grade_distribution.get('A', 0)}, B={report.grade_distribution.get('B', 0)}, C={report.grade_distribution.get('C', 0)}, D/F={report.grade_distribution.get('D/F', 0)}")
            if args.report:
                print(f"   📄 Audit Dossier written to: {args.report}")
        return 0

    def _execute_export(self, args: argparse.Namespace) -> int:
        quarantine = QuarantineWorkspace()
        source = args.source or (quarantine.root / "bsommers")
        exporter = AdmissionExporter(
            quarantine=quarantine,
            min_grade=args.min_grade,
            min_score=args.min_score,
            admit_dir=args.target_dir,
        )
        manifest = exporter.export_fleet(
            source_root=source,
            target_dir=args.target_dir,
            dry_run=args.dry_run,
            manifest_path=args.manifest,
        )
        if getattr(args, "json", False):
            print(manifest.to_json())
        else:
            tag = "[DRY RUN] " if args.dry_run else ""
            print(f"📦 {tag}Fleet Admission Export Complete:")
            print(f"   Exported: {manifest.total_exported} repositories to {manifest.target_dir}")
            for domain, count in sorted(manifest.domain_distribution.items()):
                print(f"   • {domain}: {count} repos")
            if not args.dry_run:
                manifest_file = args.manifest or (manifest.target_dir / "admitted_fleet.json")
                print(f"   📄 Manifest written to: {manifest_file}")
        return 0
