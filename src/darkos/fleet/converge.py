"""Fleet convergence orchestrator coordinating export, sensory feed, and skills (Milestone 61)."""

from __future__ import annotations

import logging
import sqlite3
import time
from pathlib import Path
from typing import Optional

from ..feed.bulk_ingester import BulkSensoryIngester
from ..ingest.exporter import AdmissionExporter
from ..skills.fleet_harvester import FleetSkillHarvester
from .models import FleetConvergenceConfig, FleetConvergenceReport

logger = logging.getLogger("darkos.fleet.converge")


class FleetConvergenceRunner:
    """Orchestrates end-to-end admitted fleet ingestion and ecosystem knowledge convergence."""

    def __init__(self, config: FleetConvergenceConfig) -> None:
        self.config = config

    def run(self) -> FleetConvergenceReport:
        """Executes the 4-stage convergence lifecycle."""
        start_time = time.time()
        logger.info("Initiating fleet convergence pipeline")

        # Stage 1: Fleet Admission Export & Domain Partitioning
        exporter = AdmissionExporter(min_grade="B")
        export_manifest = exporter.export_fleet(
            source_root=self.config.source_dir,
            target_dir=self.config.admitted_dir,
            dry_run=self.config.dry_run,
            manifest_path=self.config.manifest_path,
        )

        # Stage 2: Sensory Graph Bulk Ingestion
        ingester = BulkSensoryIngester(db_path=self.config.db_path)
        if self.config.manifest_path.exists():
            ingest_summary = ingester.ingest_from_manifest(
                manifest_path=self.config.manifest_path,
                dry_run=self.config.dry_run,
            )
        else:
            ingest_summary = ingester._run_ingestion_loop(
                records_data=[r.to_dict() for r in export_manifest.records],
                manifest_path_str=str(self.config.manifest_path),
                manifest_base_dir=self.config.admitted_dir,
                dry_run=self.config.dry_run,
            )

        nodes_count = 0
        edges_count = 0
        if not self.config.dry_run and self.config.db_path.exists():
            try:
                conn = sqlite3.connect(str(self.config.db_path))
                cur = conn.cursor()
                cur.execute("SELECT COUNT(*) FROM nodes")
                nodes_count = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM edges")
                edges_count = cur.fetchone()[0]
                conn.close()
            except Exception as e:
                logger.warning(f"Error querying graph statistics: {e}")

        # Stage 3: Canonical Skill Harvesting & Deduplication
        harvester = FleetSkillHarvester(vault_dir=self.config.vault_dir)
        if self.config.manifest_path.exists():
            skill_summary = harvester.harvest_from_manifest(
                manifest_path=self.config.manifest_path,
                dry_run=self.config.dry_run,
            )
        else:
            skill_summary = harvester._run_harvest_loop(
                records_data=[r.to_dict() for r in export_manifest.records],
                manifest_path_str=str(self.config.manifest_path),
                manifest_base_dir=self.config.admitted_dir,
                dry_run=self.config.dry_run,
            )

        # Stage 4: Telemetry Aggregation & Dossier Synthesis
        duration = time.time() - start_time
        report = FleetConvergenceReport(
            total_evaluated=len(export_manifest.records),
            total_admitted=export_manifest.total_exported,
            total_excluded=0,
            domain_distribution=export_manifest.domain_distribution,
            total_symbols_indexed=ingest_summary.total_symbols,
            graph_nodes_count=nodes_count,
            graph_edges_count=edges_count,
            skills_discovered=skill_summary.total_skills_discovered,
            skills_harmonized=skill_summary.harmonized_count,
            skills_duplicate=skill_summary.duplicate_count,
            duration_seconds=duration,
        )

        if self.config.report_path and not self.config.dry_run:
            self.config.report_path.parent.mkdir(parents=True, exist_ok=True)
            self.config.report_path.write_text(report.generate_dossier(), encoding="utf-8")
            logger.info(f"Convergence dossier written to {self.config.report_path}")

        return report
