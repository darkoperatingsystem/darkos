"""Quarantine storage lifecycle orchestrator and automated maintenance manager (Standard 50)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..state_paths import darkos_paths
from .archiver import QuarantineArchiver
from .lifecycle_models import LifecyclePolicy, LifecycleReport
from .pruner import QuarantinePruner
from .tracker import QuarantineStorageTracker


class QuarantineLifecycleManager:
    """Coordinates storage measurement, policy-driven pruning, and cold archival."""

    DEFAULT_QUARANTINE_DIR = darkos_paths().quarantine

    def __init__(self, quarantine_dir: Optional[Path | str] = None) -> None:
        self.quarantine_dir = (
            Path(quarantine_dir).resolve()
            if quarantine_dir
            else self.DEFAULT_QUARANTINE_DIR.resolve()
        )
        self.tracker = QuarantineStorageTracker(self.quarantine_dir)
        self.pruner = QuarantinePruner(self.quarantine_dir)
        self.archiver = QuarantineArchiver(self.quarantine_dir)

    def run(self, policy: Optional[LifecyclePolicy] = None) -> LifecycleReport:
        """Executes a full lifecycle maintenance cycle: measure -> prune -> archive -> post-measure -> report."""
        pol = policy or LifecyclePolicy()

        # Synchronize dry_run between top-level policy and subordinate policies
        pol.prune.dry_run = pol.dry_run

        # 1. Pre-maintenance storage measurement & quota evaluation
        pre_metrics = self.tracker.measure()
        pre_quota = self.tracker.evaluate_quota(pre_metrics, config=pol.budget)

        # 2. Candidate & orphan pruning
        prune_summary = self.pruner.prune(pol.prune)

        # 3. Cold archive compression (if configured)
        archive_summary = None
        if pol.archive_admitted:
            archive_summary = self.archiver.archive_admitted(
                domain=pol.archive_domain,
                remove_source=not pol.keep_archive_source,
                dry_run=pol.dry_run,
            )

        # 4. Post-maintenance storage measurement & quota evaluation
        post_metrics = self.tracker.measure()
        post_quota = self.tracker.evaluate_quota(post_metrics, config=pol.budget)

        # 5. Synthesize unified report
        return LifecycleReport(
            pre_metrics=pre_metrics,
            post_metrics=post_metrics,
            pre_quota=pre_quota,
            post_quota=post_quota,
            prune_summary=prune_summary,
            archive_summary=archive_summary,
            dry_run=pol.dry_run,
        )

    def run_from_policy_file(
        self,
        policy_file: Path | str,
        dry_run_override: Optional[bool] = None,
    ) -> LifecycleReport:
        """Loads a JSON policy manifest and executes the lifecycle maintenance cycle."""
        pol = LifecyclePolicy.from_file(policy_file)
        if dry_run_override is not None:
            pol.dry_run = dry_run_override
            pol.prune.dry_run = dry_run_override
        return self.run(pol)
