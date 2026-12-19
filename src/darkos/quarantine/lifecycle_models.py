"""Data models for quarantine lifecycle orchestration and maintenance reports (Standard 50)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .archive_models import ArchiveSummary
from .models import (
    PrunePolicy,
    PruneSummary,
    QuarantineBudgetConfig,
    QuarantineQuotaReport,
    QuarantineStorageMetrics,
    format_bytes,
    parse_size,
)


@dataclass
class LifecyclePolicy:
    """Configurable lifecycle maintenance policy for quarantine storage."""

    budget: QuarantineBudgetConfig = field(default_factory=QuarantineBudgetConfig)
    prune: PrunePolicy = field(
        default_factory=lambda: PrunePolicy(
            older_than_days=30,
            evict_grades=["D", "F"],
            prune_orphans=True,
            prune_scratch=True,
        )
    )
    archive_admitted: bool = False
    archive_domain: Optional[str] = None
    keep_archive_source: bool = False
    dry_run: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "budget": self.budget.to_dict(),
            "prune": self.prune.to_dict(),
            "archive_admitted": self.archive_admitted,
            "archive_domain": self.archive_domain,
            "keep_archive_source": self.keep_archive_source,
            "dry_run": self.dry_run,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> LifecyclePolicy:
        budget_d = data.get("budget", {})
        budget = QuarantineBudgetConfig(
            max_bytes=budget_d.get("max_bytes", 10 * 1024**3),
            max_entries=budget_d.get("max_entries", 500),
            warning_ratio=budget_d.get("warning_ratio", 0.8),
        )

        prune_d = data.get("prune", {})
        prune = PrunePolicy(
            older_than_days=prune_d.get("older_than_days"),
            evict_grades=prune_d.get("evict_grades", ["D", "F"]),
            prune_orphans=prune_d.get("prune_orphans", True),
            prune_scratch=prune_d.get("prune_scratch", True),
            force_admitted=prune_d.get("force_admitted", False),
            dry_run=data.get("dry_run", True),
        )

        return cls(
            budget=budget,
            prune=prune,
            archive_admitted=data.get("archive_admitted", False),
            archive_domain=data.get("archive_domain"),
            keep_archive_source=data.get("keep_archive_source", False),
            dry_run=data.get("dry_run", True),
        )

    @classmethod
    def from_file(cls, path: Path | str) -> LifecyclePolicy:
        p = Path(path).resolve()
        data = json.loads(p.read_text(encoding="utf-8"))
        return cls.from_dict(data)


@dataclass
class LifecycleReport:
    """Consolidated telemetry report of quarantine lifecycle execution."""

    pre_metrics: QuarantineStorageMetrics
    post_metrics: QuarantineStorageMetrics
    pre_quota: QuarantineQuotaReport
    post_quota: QuarantineQuotaReport
    prune_summary: Optional[PruneSummary] = None
    archive_summary: Optional[ArchiveSummary] = None
    dry_run: bool = True
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    @property
    def total_bytes_reclaimed(self) -> int:
        prune_bytes = self.prune_summary.total_bytes_reclaimed if self.prune_summary else 0
        archive_saved = self.archive_summary.total_space_saved_bytes if self.archive_summary else 0
        return prune_bytes + archive_saved

    @property
    def human_total_reclaimed(self) -> str:
        return format_bytes(self.total_bytes_reclaimed)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "dry_run": self.dry_run,
            "pre_metrics": self.pre_metrics.to_dict(),
            "post_metrics": self.post_metrics.to_dict(),
            "pre_quota": self.pre_quota.to_dict(),
            "post_quota": self.post_quota.to_dict(),
            "prune_summary": self.prune_summary.to_dict() if self.prune_summary else None,
            "archive_summary": self.archive_summary.to_dict() if self.archive_summary else None,
            "total_bytes_reclaimed": self.total_bytes_reclaimed,
            "human_total_reclaimed": self.human_total_reclaimed,
        }

    def human_summary(self) -> str:
        tag = "[SIMULATION / DRY RUN] " if self.dry_run else ""
        lines = [
            f"🔄 {tag}Quarantine Maintenance Lifecycle Report ({self.timestamp}):",
            f"   Initial Usage:       {self.pre_metrics.human_total_size} ({self.pre_quota.status})",
            f"   Post-Action Usage:   {self.post_metrics.human_total_size} ({self.post_quota.status})",
            f"   Total Space Saved:   {self.human_total_reclaimed}",
        ]
        if self.prune_summary and self.prune_summary.total_pruned > 0:
            lines.append(
                f"   Pruned Workspaces:   {self.prune_summary.total_pruned} "
                f"({self.prune_summary.human_bytes_reclaimed} reclaimed)"
            )
        if self.archive_summary and self.archive_summary.total_archives > 0:
            lines.append(
                f"   Cold Archives:       {self.archive_summary.total_archives} "
                f"({self.archive_summary.human_space_saved} saved, ratio {self.archive_summary.average_compression_ratio:.1%})"
            )
        return "\n".join(lines)
