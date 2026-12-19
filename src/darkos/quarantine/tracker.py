"""Quarantine storage measurement and quota evaluation engine (Standard 50)."""

from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
from typing import Dict, Optional, Tuple

from ..state_paths import darkos_paths
from .models import (
    QuarantineBudgetConfig,
    QuarantineQuotaReport,
    QuarantineStorageMetrics,
    StorageCategory,
    StorageCategoryMetrics,
)


def _safe_directory_stat(path: Path) -> Tuple[int, int]:
    """Safely calculates total bytes and file count for a directory without following external symlinks."""
    total_bytes = 0
    total_files = 0
    if not path.exists():
        return total_bytes, total_files

    for root, _, files in os.walk(path, followlinks=False):
        for f in files:
            fp = Path(root) / f
            try:
                if not fp.is_symlink():
                    st = fp.stat()
                    total_bytes += st.st_size
                    total_files += 1
                else:
                    # Count symlink size itself, do not follow
                    total_bytes += fp.lstat().st_size
                    total_files += 1
            except (OSError, PermissionError):
                continue
    return total_bytes, total_files


class QuarantineStorageTracker:
    """Measures storage utilization across quarantine staging and enforces quota constraints."""

    DEFAULT_QUARANTINE_DIR = darkos_paths().quarantine

    def __init__(self, quarantine_dir: Optional[Path | str] = None) -> None:
        self.quarantine_dir = (
            Path(quarantine_dir).resolve()
            if quarantine_dir
            else self.DEFAULT_QUARANTINE_DIR.resolve()
        )

    def measure(self, target_dir: Optional[Path | str] = None) -> QuarantineStorageMetrics:
        """Inspects and aggregates storage metrics across categories within the quarantine cache."""
        root = Path(target_dir).resolve() if target_dir else self.quarantine_dir
        now_str = datetime.now(timezone.utc).isoformat()

        cat_metrics: Dict[str, StorageCategoryMetrics] = {
            StorageCategory.RAW_CRAWLS: StorageCategoryMetrics(StorageCategory.RAW_CRAWLS),
            StorageCategory.ADMITTED: StorageCategoryMetrics(StorageCategory.ADMITTED),
            StorageCategory.ARCHIVES: StorageCategoryMetrics(StorageCategory.ARCHIVES),
            StorageCategory.SCRATCH: StorageCategoryMetrics(StorageCategory.SCRATCH),
            StorageCategory.OTHER: StorageCategoryMetrics(StorageCategory.OTHER),
        }

        if not root.exists() or not root.is_dir():
            return QuarantineStorageMetrics(root_path=root, scanned_at=now_str, category_metrics=cat_metrics)

        # Inspect top-level directory entries
        try:
            entries = sorted(list(root.iterdir()), key=lambda p: p.name)
        except (OSError, PermissionError):
            return QuarantineStorageMetrics(root_path=root, scanned_at=now_str, category_metrics=cat_metrics)

        for entry in entries:
            name = entry.name
            if entry.is_file():
                try:
                    f_bytes = entry.lstat().st_size
                    cat_metrics[StorageCategory.OTHER].total_bytes += f_bytes
                    cat_metrics[StorageCategory.OTHER].total_files += 1
                    cat_metrics[StorageCategory.OTHER].entry_count += 1
                except (OSError, PermissionError):
                    pass
            elif entry.is_dir():
                if name == "admitted":
                    self._measure_partitioned(entry, cat_metrics[StorageCategory.ADMITTED])
                elif name == "archives":
                    self._measure_archives(entry, cat_metrics[StorageCategory.ARCHIVES])
                elif name in ("remediation_scratch", "scratch") or name.startswith(".scratch"):
                    b, f = _safe_directory_stat(entry)
                    cat_metrics[StorageCategory.SCRATCH].total_bytes += b
                    cat_metrics[StorageCategory.SCRATCH].total_files += f
                    sub_count = len([p for p in entry.iterdir() if p.is_dir()]) if entry.exists() else 1
                    cat_metrics[StorageCategory.SCRATCH].entry_count += max(1, sub_count)
                else:
                    # Raw user/org crawl workspaces (e.g. bsommers/*)
                    self._measure_raw_crawl(entry, cat_metrics[StorageCategory.RAW_CRAWLS])

        total_bytes = sum(c.total_bytes for c in cat_metrics.values())
        total_files = sum(c.total_files for c in cat_metrics.values())
        total_entries = sum(c.entry_count for c in cat_metrics.values())

        return QuarantineStorageMetrics(
            root_path=root,
            total_bytes=total_bytes,
            total_files=total_files,
            total_entries=total_entries,
            category_metrics=cat_metrics,
            scanned_at=now_str,
        )

    def _measure_partitioned(self, admitted_root: Path, metric: StorageCategoryMetrics) -> None:
        """Measures domain-partitioned repositories under admitted/<domain>/<repo>."""
        try:
            for domain_dir in admitted_root.iterdir():
                if domain_dir.is_dir():
                    for repo_dir in domain_dir.iterdir():
                        if repo_dir.is_dir():
                            b, f = _safe_directory_stat(repo_dir)
                            metric.total_bytes += b
                            metric.total_files += f
                            metric.entry_count += 1
                elif domain_dir.is_file():
                    metric.total_bytes += domain_dir.lstat().st_size
                    metric.total_files += 1
        except (OSError, PermissionError):
            pass

    def _measure_archives(self, archives_root: Path, metric: StorageCategoryMetrics) -> None:
        """Measures compressed archive files under archives/."""
        try:
            for root_dir, _, files in os.walk(archives_root, followlinks=False):
                for f in files:
                    fp = Path(root_dir) / f
                    if not fp.is_symlink():
                        metric.total_bytes += fp.stat().st_size
                        metric.total_files += 1
                        metric.entry_count += 1
        except (OSError, PermissionError):
            pass

    def _measure_raw_crawl(self, user_root: Path, metric: StorageCategoryMetrics) -> None:
        """Measures repositories under raw user/org directory e.g. bsommers/<repo>."""
        try:
            for repo_dir in user_root.iterdir():
                if repo_dir.is_dir():
                    b, f = _safe_directory_stat(repo_dir)
                    metric.total_bytes += b
                    metric.total_files += f
                    metric.entry_count += 1
                elif repo_dir.is_file():
                    metric.total_bytes += repo_dir.lstat().st_size
                    metric.total_files += 1
        except (OSError, PermissionError):
            pass

    def evaluate_quota(
        self,
        metrics: QuarantineStorageMetrics,
        config: Optional[QuarantineBudgetConfig] = None,
    ) -> QuarantineQuotaReport:
        """Evaluates storage measurements against defined budget thresholds."""
        cfg = config or QuarantineBudgetConfig()

        usage_b_pct = (metrics.total_bytes / cfg.max_bytes * 100.0) if cfg.max_bytes > 0 else 0.0
        usage_e_pct = (metrics.total_entries / cfg.max_entries * 100.0) if cfg.max_entries > 0 else 0.0
        max_usage = max(usage_b_pct, usage_e_pct)

        if max_usage >= 100.0:
            status = "BREACH"
        elif max_usage >= (cfg.warning_ratio * 100.0):
            status = "WARNING"
        else:
            status = "OK"

        return QuarantineQuotaReport(
            metrics=metrics,
            config=cfg,
            status=status,
            usage_bytes_percent=usage_b_pct,
            usage_entries_percent=usage_e_pct,
            details={
                "max_usage_percent": round(max_usage, 2),
                "bytes_breached": usage_b_pct >= 100.0,
                "entries_breached": usage_e_pct >= 100.0,
            },
        )
