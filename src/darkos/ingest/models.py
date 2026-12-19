"""Data models for quarantined external repository ingestion (Standard 50)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
import json
from pathlib import Path
from typing import Any, Dict, List, Optional


class QuarantineStatus(str, Enum):
    """Lifecycle status of a quarantined repository."""

    STAGED = "STAGED"
    SCORED = "SCORED"
    ADMITTED = "ADMITTED"
    REMEDIATE = "REMEDIATE"
    REJECTED = "REJECTED"


@dataclass
class RepoMetadata:
    """Metadata describing a candidate external repository."""

    owner: str
    name: str
    clone_url: str
    description: Optional[str] = None
    is_fork: bool = False
    is_archived: bool = False
    primary_language: Optional[str] = None
    pushed_at: Optional[str] = None
    stars: int = 0

    @property
    def full_name(self) -> str:
        """Fully qualified repository coordinates."""
        return f"{self.owner}/{self.name}"

    def to_dict(self) -> Dict[str, Any]:
        """Serializes repository metadata to dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> RepoMetadata:
        """Instantiates RepoMetadata from dictionary."""
        return cls(
            owner=data.get("owner", ""),
            name=data.get("name", ""),
            clone_url=data.get("clone_url", ""),
            description=data.get("description"),
            is_fork=data.get("is_fork", False),
            is_archived=data.get("is_archived", False),
            primary_language=data.get("primary_language"),
            pushed_at=data.get("pushed_at"),
            stars=data.get("stars", 0),
        )


@dataclass
class QuarantineEntry:
    """Record of a repository safely staged inside the quarantine workspace."""

    entry_id: str
    repo_metadata: RepoMetadata
    staged_path: Path
    status: QuarantineStatus = QuarantineStatus.STAGED
    staged_at: str = ""
    commit_hash: Optional[str] = None
    file_count: int = 0
    total_bytes: int = 0
    is_non_executable: bool = True
    hooks_disabled: bool = True
    score: Optional[float] = None
    grade: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serializes entry to JSON-safe dictionary."""
        return {
            "entry_id": self.entry_id,
            "repo_metadata": self.repo_metadata.to_dict(),
            "staged_path": str(self.staged_path),
            "status": self.status.value,
            "staged_at": self.staged_at,
            "commit_hash": self.commit_hash,
            "file_count": self.file_count,
            "total_bytes": self.total_bytes,
            "is_non_executable": self.is_non_executable,
            "hooks_disabled": self.hooks_disabled,
            "score": self.score,
            "grade": self.grade,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> QuarantineEntry:
        """Deserializes entry from dictionary."""
        return cls(
            entry_id=data["entry_id"],
            repo_metadata=RepoMetadata.from_dict(data["repo_metadata"]),
            staged_path=Path(data["staged_path"]),
            status=QuarantineStatus(data.get("status", "STAGED")),
            staged_at=data.get("staged_at", ""),
            commit_hash=data.get("commit_hash"),
            file_count=data.get("file_count", 0),
            total_bytes=data.get("total_bytes", 0),
            is_non_executable=data.get("is_non_executable", True),
            hooks_disabled=data.get("hooks_disabled", True),
            score=data.get("score"),
            grade=data.get("grade"),
        )


@dataclass
class CrawlRequest:
    """Input parameters configuring a repository crawl run."""

    target: str
    quarantine_dir: Optional[Path] = None
    limit: int = 100
    include_forks: bool = False
    include_archived: bool = False
    language: Optional[str] = None
    dry_run: bool = False


@dataclass
class CrawlSummary:
    """Summary metrics of an external crawl and quarantine run."""

    target: str
    total_discovered: int = 0
    total_filtered: int = 0
    total_cloned: int = 0
    total_skipped: int = 0
    total_failed: int = 0
    entries: List[QuarantineEntry] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Serializes summary to JSON-safe dictionary."""
        return {
            "target": self.target,
            "total_discovered": self.total_discovered,
            "total_filtered": self.total_filtered,
            "total_cloned": self.total_cloned,
            "total_skipped": self.total_skipped,
            "total_failed": self.total_failed,
            "entries": [e.to_dict() for e in self.entries],
        }


@dataclass
class PillarScore:
    """Individual pillar score component in the 6-pillar matrix."""

    name: str
    score: float
    max_score: float
    findings: List[str] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Serializes pillar score to dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> PillarScore:
        """Deserializes pillar score from dictionary."""
        return cls(
            name=data["name"],
            score=data["score"],
            max_score=data["max_score"],
            findings=data.get("findings", []),
            details=data.get("details", {}),
        )


@dataclass
class QualityScorecard:
    """100-point 6-pillar quality scorecard for a quarantined repository (Standard 50)."""

    repo_name: str
    repo_path: Path
    total_score: float
    grade: str
    pillars: Dict[str, PillarScore]
    security_verdict: str = "CLEAN"
    admitted: bool = False
    recommended_taxonomy: Optional[str] = None
    scored_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Serializes quality scorecard to JSON-safe dictionary."""
        return {
            "repo_name": self.repo_name,
            "repo_path": str(self.repo_path),
            "total_score": round(self.total_score, 2),
            "grade": self.grade,
            "security_verdict": self.security_verdict,
            "admitted": self.admitted,
            "recommended_taxonomy": self.recommended_taxonomy,
            "scored_at": self.scored_at,
            "pillars": {k: v.to_dict() for k, v in self.pillars.items()},
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> QualityScorecard:
        """Deserializes quality scorecard from dictionary."""
        return cls(
            repo_name=data["repo_name"],
            repo_path=Path(data["repo_path"]),
            total_score=data["total_score"],
            grade=data["grade"],
            security_verdict=data.get("security_verdict", "CLEAN"),
            admitted=data.get("admitted", False),
            recommended_taxonomy=data.get("recommended_taxonomy"),
            scored_at=data.get("scored_at", ""),
            pillars={k: PillarScore.from_dict(v) for k, v in data.get("pillars", {}).items()},
        )


@dataclass
class FleetAdmissionRecord:
    """Record of a qualified and exported repository in the admitted fleet."""

    repo_name: str
    source_path: Path
    staged_path: Path
    score: float
    grade: str
    taxonomy_domain: str
    security_verdict: str = "CLEAN"
    exported_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Serializes record to dictionary."""
        return {
            "repo_name": self.repo_name,
            "source_path": str(self.source_path),
            "staged_path": str(self.staged_path),
            "score": round(self.score, 2),
            "grade": self.grade,
            "taxonomy_domain": self.taxonomy_domain,
            "security_verdict": self.security_verdict,
            "exported_at": self.exported_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> FleetAdmissionRecord:
        """Deserializes record from dictionary."""
        return cls(
            repo_name=data["repo_name"],
            source_path=Path(data["source_path"]),
            staged_path=Path(data["staged_path"]),
            score=data["score"],
            grade=data["grade"],
            taxonomy_domain=data["taxonomy_domain"],
            security_verdict=data.get("security_verdict", "CLEAN"),
            exported_at=data.get("exported_at", ""),
        )


@dataclass
class FleetAdmissionManifest:
    """Machine-readable manifest of all admitted and staged fleet repositories."""

    total_exported: int
    target_dir: Path
    domain_distribution: Dict[str, int]
    records: List[FleetAdmissionRecord]
    generated_at: str

    def to_dict(self) -> Dict[str, Any]:
        """Serializes manifest to dictionary."""
        return {
            "total_exported": self.total_exported,
            "target_dir": str(self.target_dir),
            "domain_distribution": self.domain_distribution,
            "records": [r.to_dict() for r in self.records],
            "generated_at": self.generated_at,
        }

    def to_json(self, indent: int = 2) -> str:
        """Serializes manifest to JSON string."""
        return json.dumps(self.to_dict(), indent=indent)

    def summary(self) -> str:
        """Generates human-readable summary of the admission manifest."""
        domains = ", ".join(f"{k}: {v}" for k, v in sorted(self.domain_distribution.items()))
        return (
            f"Fleet Admission Manifest: {self.total_exported} repositories exported to {self.target_dir}\n"
            f"Domain Distribution: {domains or 'None'}"
        )

