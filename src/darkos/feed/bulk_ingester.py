"""Bulk sensory ingestion engine coordinating fleet-wide knowledge graph indexing."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .engine import SensoryGraphEngine
from .graph_db import SQLiteGraphStore
from .models import BulkIngestRecord, BulkIngestSummary, GraphEdge, GraphNode, RepoMetadata

logger = logging.getLogger("darkos.feed.bulk")


class BulkSensoryIngester:
    """Coordinates batch indexing of repositories into the unified sensory knowledge graph."""

    def __init__(
        self,
        db_path: Optional[Path | str] = None,
        output_dossiers_dir: Optional[Path] = None,
    ) -> None:
        self.db_path = Path(db_path).resolve() if db_path and str(db_path) != ":memory:" else db_path
        self.output_dossiers_dir = Path(output_dossiers_dir).resolve() if output_dossiers_dir else None
        self.engine = SensoryGraphEngine(default_db_path=self.db_path)

    def ingest_from_manifest(
        self,
        manifest_path: Path | str,
        dry_run: bool = False,
    ) -> BulkIngestSummary:
        """Indexes all admitted repositories specified in an admitted_fleet.json manifest."""
        manifest_p = Path(manifest_path).resolve()
        if not manifest_p.exists():
            raise FileNotFoundError(f"Manifest not found: {manifest_p}")

        with open(manifest_p, "r", encoding="utf-8") as f:
            data = json.load(f)

        records_data = data.get("records", [])
        return self._run_ingestion_loop(
            records_data=records_data,
            manifest_path_str=str(manifest_p),
            manifest_base_dir=manifest_p.parent,
            dry_run=dry_run,
        )

    def ingest_repositories(
        self,
        repo_paths: List[Path | str],
        domain: str = "generic",
        dry_run: bool = False,
    ) -> BulkIngestSummary:
        """Indexes a list of repository directory paths directly."""
        records_data = [
            {"name": Path(p).name, "staged_path": str(Path(p).resolve()), "domain": domain}
            for p in repo_paths
        ]
        return self._run_ingestion_loop(
            records_data=records_data,
            manifest_path_str="adhoc_list",
            manifest_base_dir=Path.cwd(),
            dry_run=dry_run,
        )

    def _run_ingestion_loop(
        self,
        records_data: List[Dict[str, Any]],
        manifest_path_str: str,
        manifest_base_dir: Path,
        dry_run: bool,
    ) -> BulkIngestSummary:
        start_time = time.time()
        summary = BulkIngestSummary(
            manifest_path=manifest_path_str,
            db_path=str(self.db_path) if self.db_path else ":memory:",
            total_repos=len(records_data),
        )

        target_db = None if dry_run else (self.db_path or ":memory:")
        store: Optional[SQLiteGraphStore] = None
        if target_db:
            if isinstance(target_db, Path):
                target_db.parent.mkdir(parents=True, exist_ok=True)
            store = SQLiteGraphStore(target_db)

        try:
            for item in records_data:
                raw_path = item.get("staged_path") or item.get("source_path") or ""
                repo_path = self._resolve_repo_path(raw_path, manifest_base_dir)

                name = item.get("repo_name") or item.get("name") or (repo_path.name if repo_path else "unknown")
                domain = item.get("taxonomy_domain") or item.get("domain") or "generic"

                rec = BulkIngestRecord(repo_name=name, domain=domain, source_path=raw_path)

                if not repo_path or not repo_path.is_dir():
                    rec.status = "FAILED"
                    rec.error = f"Repository path not found: {raw_path}"
                    summary.failed_repos += 1
                    summary.records.append(rec)
                    continue

                if dry_run:
                    rec.status = "SKIPPED"
                    summary.skipped_repos += 1
                    summary.records.append(rec)
                    continue

                try:
                    meta = RepoMetadata(name=name, full_name=f"bsommers/{name}")
                    digest = self.engine.index_repository(
                        repo_path=repo_path,
                        output_dir=self.output_dossiers_dir,
                        db_path=target_db,
                        metadata=meta,
                    )

                    # Augment knowledge graph with domain taxonomy node & edge
                    if store and domain:
                        repo_id = f"repo:{digest.owner}/{digest.repo_name}"
                        domain_id = f"domain:{domain.lower()}"
                        store.upsert_node(GraphNode(id=domain_id, label="TaxonomyDomain", properties={"name": domain}))
                        store.upsert_edge(
                            GraphEdge(
                                source_id=repo_id,
                                target_id=domain_id,
                                relationship_type="BELONGS_TO_DOMAIN",
                            )
                        )

                    rec.status = "INGESTED"
                    rec.symbols_count = len(digest.exported_symbols)
                    rec.dependencies_count = len(digest.dependencies)
                    rec.languages = digest.languages
                    rec.build_systems = [b.value for b in digest.build_systems]
                    rec.capabilities = [c.value for c in digest.capabilities]

                    summary.ingested_repos += 1
                    summary.total_symbols += rec.symbols_count
                    summary.total_dependencies += rec.dependencies_count

                except Exception as exc:
                    logger.warning(f"Failed indexing repo {name}: {exc}")
                    rec.status = "FAILED"
                    rec.error = str(exc)
                    summary.failed_repos += 1

                summary.records.append(rec)

        finally:
            if store and str(target_db) == ":memory:":
                store.close()

        summary.duration_seconds = time.time() - start_time
        return summary

    def _resolve_repo_path(self, raw_path: str, base_dir: Path) -> Optional[Path]:
        """Resolves repo path whether absolute, relative, or home-expanded."""
        if not raw_path:
            return None
        expanded = Path(raw_path).expanduser()
        if expanded.is_absolute() and expanded.exists():
            return expanded
        rel_from_base = (base_dir / raw_path).resolve()
        if rel_from_base.exists():
            return rel_from_base
        cwd_path = (Path.cwd() / raw_path).resolve()
        if cwd_path.exists():
            return cwd_path
        return None
