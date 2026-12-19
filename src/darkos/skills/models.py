"""Skill domain models and dataclasses for DarkOS (Standard 15)."""

from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class ValidationResult:
    """Represents the outcome of validating a skill's structure and schema."""

    is_valid: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class SkillRecord:
    """Represents a discovered, verified, or canonical agent skill."""

    name: str
    description: str
    path: Path
    skill_md_path: Path
    content_hash: str = ""
    category: str = "general"
    tags: List[str] = field(default_factory=list)
    is_valid: bool = True
    error: Optional[str] = None
    source_origin: str = "local"

    def __post_init__(self) -> None:
        if not self.content_hash and self.skill_md_path.exists():
            try:
                self.content_hash = hashlib.sha256(
                    self.skill_md_path.read_bytes()
                ).hexdigest()
            except Exception:
                self.content_hash = ""


@dataclass
class HarvestReport:
    """Telemetry report produced by skill harvesting operations."""

    discovered_count: int = 0
    harmonized_count: int = 0
    skipped_count: int = 0
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class SkillCatalogIndex:
    """In-memory catalog index of all registered and available skills."""

    total_skills: int = 0
    skills: Dict[str, SkillRecord] = field(default_factory=dict)
    categories: Dict[str, List[str]] = field(default_factory=dict)


@dataclass
class FleetHarvestRecord:
    """Record of a discovered skill during fleet harvesting."""

    skill_name: str
    repo_name: str
    domain: str
    source_path: str
    status: str  # "HARMONIZED", "DUPLICATE", "INVALID", "SKIPPED"
    category: str = "general"
    content_hash: str = ""
    error: Optional[str] = None


@dataclass
class FleetHarvestSummary:
    """Consolidated summary of skill harvesting across an admitted fleet."""

    manifest_path: str
    vault_dir: str
    total_repos_scanned: int = 0
    total_skills_discovered: int = 0
    harmonized_count: int = 0
    duplicate_count: int = 0
    invalid_count: int = 0
    skipped_count: int = 0
    records: List[FleetHarvestRecord] = field(default_factory=list)
    duration_seconds: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "manifest_path": self.manifest_path,
            "vault_dir": self.vault_dir,
            "total_repos_scanned": self.total_repos_scanned,
            "total_skills_discovered": self.total_skills_discovered,
            "harmonized_count": self.harmonized_count,
            "duplicate_count": self.duplicate_count,
            "invalid_count": self.invalid_count,
            "skipped_count": self.skipped_count,
            "duration_seconds": round(self.duration_seconds, 2),
            "records": [
                {
                    "skill_name": r.skill_name,
                    "repo_name": r.repo_name,
                    "domain": r.domain,
                    "source_path": r.source_path,
                    "status": r.status,
                    "category": r.category,
                    "content_hash": r.content_hash,
                    "error": r.error,
                }
                for r in self.records
            ],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

