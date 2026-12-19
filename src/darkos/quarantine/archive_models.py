"""Data models and schemas for cold archive compression and restoration (Standard 50)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List

from .models import format_bytes


class ArchiveSecurityError(RuntimeError):
    """Raised when an archive member violates containment or exhibits path traversal."""
    pass


@dataclass
class ArchiveRecord:
    """Record of an individual repository cold archive creation and verification."""

    repo_name: str
    domain: str
    archive_path: Path
    source_path: Path
    uncompressed_bytes: int = 0
    compressed_bytes: int = 0
    sha256: str = ""
    source_removed: bool = False
    created_at: str = ""
    status: str = "SUCCESS"  # SUCCESS, FAILED, SIMULATED
    details: Dict[str, Any] = field(default_factory=dict)

    @property
    def space_saved_bytes(self) -> int:
        return max(0, self.uncompressed_bytes - self.compressed_bytes)

    @property
    def compression_ratio(self) -> float:
        if self.uncompressed_bytes > 0:
            return round(self.compressed_bytes / self.uncompressed_bytes, 3)
        return 1.0

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["archive_path"] = str(self.archive_path)
        d["source_path"] = str(self.source_path)
        d["space_saved_bytes"] = self.space_saved_bytes
        d["compression_ratio"] = self.compression_ratio
        d["human_uncompressed"] = format_bytes(self.uncompressed_bytes)
        d["human_compressed"] = format_bytes(self.compressed_bytes)
        d["human_space_saved"] = format_bytes(self.space_saved_bytes)
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ArchiveRecord:
        return cls(
            repo_name=data["repo_name"],
            domain=data.get("domain", "default"),
            archive_path=Path(data["archive_path"]),
            source_path=Path(data["source_path"]),
            uncompressed_bytes=data.get("uncompressed_bytes", 0),
            compressed_bytes=data.get("compressed_bytes", 0),
            sha256=data.get("sha256", ""),
            source_removed=data.get("source_removed", False),
            created_at=data.get("created_at", ""),
            status=data.get("status", "SUCCESS"),
            details=data.get("details", {}),
        )


@dataclass
class ArchiveSummary:
    """Aggregated summary of cold archive compression operations."""

    total_archives: int = 0
    total_uncompressed_bytes: int = 0
    total_compressed_bytes: int = 0
    dry_run: bool = True
    records: List[ArchiveRecord] = field(default_factory=list)

    @property
    def total_space_saved_bytes(self) -> int:
        return max(0, self.total_uncompressed_bytes - self.total_compressed_bytes)

    @property
    def human_space_saved(self) -> str:
        return format_bytes(self.total_space_saved_bytes)

    @property
    def average_compression_ratio(self) -> float:
        if self.total_uncompressed_bytes > 0:
            return round(self.total_compressed_bytes / self.total_uncompressed_bytes, 3)
        return 1.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_archives": self.total_archives,
            "total_uncompressed_bytes": self.total_uncompressed_bytes,
            "human_uncompressed": format_bytes(self.total_uncompressed_bytes),
            "total_compressed_bytes": self.total_compressed_bytes,
            "human_compressed": format_bytes(self.total_compressed_bytes),
            "total_space_saved_bytes": self.total_space_saved_bytes,
            "human_space_saved": format_bytes(self.total_space_saved_bytes),
            "average_compression_ratio": self.average_compression_ratio,
            "dry_run": self.dry_run,
            "records": [r.to_dict() for r in self.records],
        }

    def human_summary(self) -> str:
        tag = "[SIMULATION / DRY RUN] " if self.dry_run else ""
        lines = [
            f"📦 {tag}Quarantine Cold Archiving Complete:",
            f"   Archives Created:     {self.total_archives}",
            f"   Uncompressed Size:    {format_bytes(self.total_uncompressed_bytes)}",
            f"   Compressed Size:      {format_bytes(self.total_compressed_bytes)}",
            f"   Space Reclaimed:      {format_bytes(self.total_space_saved_bytes)}",
            f"   Compression Ratio:    {self.average_compression_ratio:.1%}",
        ]
        if self.records:
            lines.append("   Archived Repositories:")
            for r in self.records[:10]:
                lines.append(
                    f"     • {r.domain}/{r.repo_name}: {format_bytes(r.compressed_bytes)} ({r.compression_ratio:.1%}) [SHA: {r.sha256[:8]}]"
                )
            if len(self.records) > 10:
                lines.append(f"     ... and {len(self.records) - 10} more")
        return "\n".join(lines)
