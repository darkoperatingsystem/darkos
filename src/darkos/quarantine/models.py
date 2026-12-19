"""Data models and schemas for quarantine storage metrics and quotas (Standard 50)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
import re
from typing import Any, Dict, List, Optional


def format_bytes(num_bytes: int) -> str:
    """Formats an integer byte count into a human-readable string."""
    if num_bytes < 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB"]
    val = float(num_bytes)
    for unit in units:
        if val < 1024.0 or unit == "TB":
            if unit in ("B", "KB"):
                return f"{int(val)} {unit}"
            return f"{val:.2f} {unit}"
        val /= 1024.0
    return f"{num_bytes} B"


def parse_size(size_val: str | int) -> int:
    """Parses a size string like '10GB', '500MB', '100KB' or integer bytes into bytes."""
    if isinstance(size_val, int):
        return max(0, size_val)
    s = str(size_val).strip().upper()
    if not s:
        return 0
    match = re.match(r"^(\d+(?:\.\d+)?)\s*([KMGT]?B?)$", s)
    if not match:
        raise ValueError(f"Invalid size specification: {size_val}")
    num = float(match.group(1))
    unit = match.group(2)
    multipliers = {
        "": 1,
        "B": 1,
        "K": 1024,
        "KB": 1024,
        "M": 1024**2,
        "MB": 1024**2,
        "G": 1024**3,
        "GB": 1024**3,
        "T": 1024**4,
        "TB": 1024**4,
    }
    return int(num * multipliers.get(unit, 1))


class StorageCategory:
    """Standardized quarantine storage category classifications."""

    RAW_CRAWLS = "raw_crawls"
    ADMITTED = "admitted"
    ARCHIVES = "archives"
    SCRATCH = "scratch"
    OTHER = "other"


@dataclass
class StorageCategoryMetrics:
    """Storage metrics for a specific category within quarantine."""

    category: str
    total_bytes: int = 0
    total_files: int = 0
    entry_count: int = 0
    details: Dict[str, Any] = field(default_factory=dict)

    @property
    def human_size(self) -> str:
        return format_bytes(self.total_bytes)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "category": self.category,
            "total_bytes": self.total_bytes,
            "human_size": self.human_size,
            "total_files": self.total_files,
            "entry_count": self.entry_count,
            "details": self.details,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> StorageCategoryMetrics:
        return cls(
            category=data["category"],
            total_bytes=data.get("total_bytes", 0),
            total_files=data.get("total_files", 0),
            entry_count=data.get("entry_count", 0),
            details=data.get("details", {}),
        )


@dataclass
class QuarantineBudgetConfig:
    """Configurable storage budget and quota thresholds."""

    max_bytes: int = 10 * 1024 * 1024 * 1024  # 10 GiB
    max_entries: int = 500
    warning_ratio: float = 0.8  # 80%

    @property
    def human_max_bytes(self) -> str:
        return format_bytes(self.max_bytes)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "max_bytes": self.max_bytes,
            "human_max_bytes": self.human_max_bytes,
            "max_entries": self.max_entries,
            "warning_ratio": self.warning_ratio,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> QuarantineBudgetConfig:
        return cls(
            max_bytes=data.get("max_bytes", 10 * 1024 * 1024 * 1024),
            max_entries=data.get("max_entries", 500),
            warning_ratio=data.get("warning_ratio", 0.8),
        )


@dataclass
class QuarantineStorageMetrics:
    """Aggregated filesystem storage measurements across quarantine staging."""

    root_path: Path
    total_bytes: int = 0
    total_files: int = 0
    total_entries: int = 0
    category_metrics: Dict[str, StorageCategoryMetrics] = field(default_factory=dict)
    scanned_at: str = ""

    @property
    def human_total_size(self) -> str:
        return format_bytes(self.total_bytes)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "root_path": str(self.root_path),
            "total_bytes": self.total_bytes,
            "human_total_size": self.human_total_size,
            "total_files": self.total_files,
            "total_entries": self.total_entries,
            "scanned_at": self.scanned_at,
            "categories": {k: v.to_dict() for k, v in self.category_metrics.items()},
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> QuarantineStorageMetrics:
        categories = {
            k: StorageCategoryMetrics.from_dict(v)
            for k, v in data.get("categories", {}).items()
        }
        return cls(
            root_path=Path(data["root_path"]),
            total_bytes=data.get("total_bytes", 0),
            total_files=data.get("total_files", 0),
            total_entries=data.get("total_entries", 0),
            category_metrics=categories,
            scanned_at=data.get("scanned_at", ""),
        )


@dataclass
class QuarantineQuotaReport:
    """Evaluation of storage measurements against budget thresholds."""

    metrics: QuarantineStorageMetrics
    config: QuarantineBudgetConfig
    status: str = "OK"  # OK, WARNING, BREACH
    usage_bytes_percent: float = 0.0
    usage_entries_percent: float = 0.0
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "usage_bytes_percent": round(self.usage_bytes_percent, 2),
            "usage_entries_percent": round(self.usage_entries_percent, 2),
            "metrics": self.metrics.to_dict(),
            "config": self.config.to_dict(),
            "details": self.details,
        }

    def human_summary(self) -> str:
        status_symbols = {"OK": "✅", "WARNING": "⚠️", "BREACH": "🚨"}
        sym = status_symbols.get(self.status, "ℹ️")
        lines = [
            f"{sym} Quarantine Storage Quota Status: {self.status}",
            f"   Root:       {self.metrics.root_path}",
            f"   Disk Usage: {self.metrics.human_total_size} / {self.config.human_max_bytes} ({self.usage_bytes_percent:.1f}%)",
            f"   Entries:    {self.metrics.total_entries} / {self.config.max_entries} ({self.usage_entries_percent:.1f}%)",
            f"   Total Files:{self.metrics.total_files}",
            "   Categories:",
        ]
        for cat, c_metrics in sorted(self.metrics.category_metrics.items()):
            lines.append(
                f"     • {cat:12}: {c_metrics.human_size:>10} ({c_metrics.entry_count} entries, {c_metrics.total_files} files)"
            )
        return "\n".join(lines)


@dataclass
class PrunePolicy:
    """Configurable eviction and retention policies for quarantine cache pruning."""

    older_than_days: Optional[int] = None
    evict_grades: List[str] = field(default_factory=list)
    prune_orphans: bool = False
    prune_scratch: bool = False
    force_admitted: bool = False
    dry_run: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> PrunePolicy:
        fields = cls.__dataclass_fields__
        return cls(**{k: v for k, v in data.items() if k in fields})


@dataclass
class PruneRecord:
    """Record of an individual workspace candidate evaluation and pruning action."""

    name: str
    path: Path
    category: str
    grade: Optional[str] = None
    reason: str = ""
    bytes_reclaimed: int = 0
    files_removed: int = 0
    pruned: bool = False

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["path"] = str(self.path)
        d["human_bytes_reclaimed"] = format_bytes(self.bytes_reclaimed)
        return d


@dataclass
class PruneSummary:
    """Aggregated summary of quarantine candidate pruning execution."""

    total_candidates: int = 0
    total_pruned: int = 0
    total_bytes_reclaimed: int = 0
    total_files_removed: int = 0
    dry_run: bool = True
    records: List[PruneRecord] = field(default_factory=list)

    @property
    def human_bytes_reclaimed(self) -> str:
        return format_bytes(self.total_bytes_reclaimed)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_candidates": self.total_candidates,
            "total_pruned": self.total_pruned,
            "total_bytes_reclaimed": self.total_bytes_reclaimed,
            "human_bytes_reclaimed": self.human_bytes_reclaimed,
            "total_files_removed": self.total_files_removed,
            "dry_run": self.dry_run,
            "records": [r.to_dict() for r in self.records],
        }

    def human_summary(self) -> str:
        tag = "[SIMULATION / DRY RUN] " if self.dry_run else ""
        lines = [
            f"🧹 {tag}Quarantine Pruning Complete:",
            f"   Candidates Evaluated: {self.total_candidates}",
            f"   Workspaces Pruned:    {self.total_pruned}",
            f"   Space Reclaimed:      {self.human_bytes_reclaimed}",
            f"   Files Removed:        {self.total_files_removed}",
        ]
        if self.records:
            lines.append("   Pruned Workspaces:")
            for r in self.records[:10]:
                lines.append(f"     • {r.name:20} ({r.reason}): {format_bytes(r.bytes_reclaimed)}")
            if len(self.records) > 10:
                lines.append(f"     ... and {len(self.records) - 10} more")
        return "\n".join(lines)

