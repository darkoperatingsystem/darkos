"""Feed sensory ingestion command utilizing in-process darkos.feed engine."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

from .base import BaseCommand
from ..state_paths import darkos_paths


class FeedCommand(BaseCommand):
    """Indexes repository or entire admitted fleet into sensory knowledge graph."""

    @property
    def name(self) -> str:
        return "feed"

    @property
    def help(self) -> str:
        return "Index repositories with native sensory knowledge graph engine"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        p = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        p.add_argument(
            "path",
            nargs="?",
            type=str,
            default=None,
            help="Target repository path or 'ingest-fleet'",
        )
        p.add_argument("--ingest-fleet", action="store_true", help="Bulk-index admitted fleet")
        p.add_argument("--manifest", "-m", type=Path, help="Admitted fleet manifest path")
        p.add_argument("--output-dir", "-o", type=Path, help="Dossier output directory")
        p.add_argument("--db", type=Path, help="SQLite graph database destination")
        p.add_argument("--dry-run", action="store_true", help="Preview fleet ingestion")
        p.add_argument("--json", action="store_true", help="Output digest or summary as JSON")
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        is_fleet = getattr(args, "ingest_fleet", False) or (getattr(args, "path", None) == "ingest-fleet")
        if is_fleet:
            return self._execute_fleet(args)
        return self._execute_single(args)

    def _execute_single(self, args: argparse.Namespace) -> int:
        raw_path = getattr(args, "path", None)
        target = Path(raw_path or getattr(args, "target_dir", None) or Path.cwd()).resolve()

        from ..feed.engine import SensoryGraphEngine

        try:
            engine = SensoryGraphEngine()
            digest = engine.index_repository(target, output_dir=args.output_dir, db_path=args.db)

            if args.json:
                print(json.dumps(digest.to_dict(), indent=2))
            else:
                caps = ", ".join(c.value for c in digest.capabilities) if digest.capabilities else "None"
                print(f"✅ Indexed repository: {digest.repo_name}")
                print(f"   Primary Language:  {digest.primary_language}")
                print(f"   Capabilities:      {caps}")
                print(f"   Exported Symbols:  {len(digest.exported_symbols)}")
                if args.output_dir:
                    print(f"   Dossier Output:    {args.output_dir.resolve()}")
                if args.db:
                    print(f"   Graph DB:          {args.db.resolve()}")

            return 0
        except Exception as e:
            print(f"❌ Error during sensory indexing: {e}", file=sys.stderr)
            return 1

    def _execute_fleet(self, args: argparse.Namespace) -> int:
        from ..feed.bulk_ingester import BulkSensoryIngester

        default_manifest = darkos_paths().admitted_manifest
        manifest_p = getattr(args, "manifest", None) or default_manifest
        default_db = darkos_paths().feed_db
        db_path = getattr(args, "db", None) or default_db
        dry_run = getattr(args, "dry_run", False)
        output_dir = getattr(args, "output_dir", None)

        try:
            ingester = BulkSensoryIngester(db_path=db_path, output_dossiers_dir=output_dir)
            if not getattr(args, "json", False):
                print(f"🌐 Ingesting admitted fleet into sensory graph...")
                print(f"   Manifest: {manifest_p}")
                print(f"   Database: {db_path} {'(DRY RUN)' if dry_run else ''}")

            summary = ingester.ingest_from_manifest(manifest_path=manifest_p, dry_run=dry_run)

            if getattr(args, "json", False):
                print(summary.to_json(indent=2))
            else:
                print(f"✨ Bulk Ingestion Complete:")
                print(f"   Total Repos:     {summary.total_repos}")
                print(f"   Ingested:        {summary.ingested_repos}")
                print(f"   Failed:          {summary.failed_repos}")
                print(f"   Skipped:         {summary.skipped_repos}")
                print(f"   Total Symbols:   {summary.total_symbols}")
                print(f"   Dependencies:    {summary.total_dependencies}")
                print(f"   Duration:        {summary.duration_seconds:.2f}s")
                if not dry_run and db_path:
                    print(f"   Sensory Graph:   {Path(db_path).resolve()}")

            return 0 if summary.failed_repos == 0 else 1
        except Exception as e:
            print(f"❌ Error during fleet sensory ingestion: {e}", file=sys.stderr)
            return 1
