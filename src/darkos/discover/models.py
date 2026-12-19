"""Data Models for DarkOS System Discovery & Assimilation Planning."""

import dataclasses
from enum import Enum
from typing import Any, Dict, List, Optional


class ItemType(str, Enum):
    """Type of discovered software entity."""

    GIT_REPO = "git_repo"
    NON_GIT_CODE = "non_git_code"
    WORKSPACE = "workspace"
    DOC_ARCHIVE = "doc_archive"
    UNKNOWN = "unknown"


class RepoHealth(str, Enum):
    """Health classification for a repository."""

    CLEAN = "clean"
    DIRTY = "dirty"
    UNCOMMITTED = "uncommitted"
    DETACHED_HEAD = "detached_head"
    NO_REMOTES = "no_remotes"
    UNKNOWN = "unknown"


class StratumTier(str, Enum):
    """7-stratum capability semi-lattice poset tier."""

    TIER_10 = "Tier 10 (Foundational Infrastructure & Base Utility)"
    TIER_20 = "Tier 20 (Compilers, Formal Logic & Domain Types)"
    TIER_30 = "Tier 30 (Knowledge Graphs & Data Architecture)"
    TIER_40 = "Tier 40 (Governance, Security & Audit)"
    TIER_50 = "Tier 50 (Autonomous Swarms & Agent Skills)"
    TIER_60 = "Tier 60 (Developer Tooling & CLI Utilities)"
    TIER_70 = "Tier 70 (User Interfaces & Frontend Presentation)"
    UNCLASSIFIED = "Unclassified"


class AssimilationAction(str, Enum):
    """Recommended action for assimilation into DarkOS."""

    DIRECT_INGEST = "direct_ingest"
    CLEANUP_FIRST = "cleanup_first"
    GIT_INIT_REQUIRED = "git_init_required"
    ARCHIVE_CANDIDATE = "archive_candidate"
    NEEDS_STRUCTURE = "needs_structure"


@dataclasses.dataclass
class DiscoveredItem:
    """Catalog record for a single discovered repository or project."""

    path: str
    name: str
    item_type: ItemType
    primary_language: str = "Unknown"
    detected_languages: List[str] = dataclasses.field(default_factory=list)
    frameworks: List[str] = dataclasses.field(default_factory=list)
    has_git: bool = False
    git_branch: Optional[str] = None
    git_remote_url: Optional[str] = None
    git_health: RepoHealth = RepoHealth.UNKNOWN
    git_uncommitted_count: int = 0
    git_untracked_count: int = 0
    git_last_commit_date: Optional[str] = None
    git_last_commit_msg: Optional[str] = None
    git_stash_count: int = 0
    is_dark_factory_aware: bool = False
    has_readme: bool = False
    has_tests: bool = False
    approx_size_bytes: int = 0
    bloat_dirs: List[str] = dataclasses.field(default_factory=list)
    bloat_size_bytes: int = 0
    recommended_tier: StratumTier = StratumTier.UNCLASSIFIED
    recommended_domain: str = "apps"
    assimilation_action: AssimilationAction = AssimilationAction.DIRECT_INGEST
    tags: List[str] = dataclasses.field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize record to dictionary."""
        d = dataclasses.asdict(self)
        d["item_type"] = self.item_type.value
        d["git_health"] = self.git_health.value
        d["recommended_tier"] = self.recommended_tier.value
        d["assimilation_action"] = self.assimilation_action.value
        return d


@dataclasses.dataclass
class DiscoveryReport:
    """Consolidated report of a system scan across all targets."""

    scanned_root: str
    timestamp: str
    hostname: str
    platform: str
    total_items: int = 0
    git_repos_count: int = 0
    clean_repos_count: int = 0
    dirty_repos_count: int = 0
    non_git_projects_count: int = 0
    dark_factory_aware_count: int = 0
    total_disk_bytes: int = 0
    total_bloat_bytes: int = 0
    language_counts: Dict[str, int] = dataclasses.field(default_factory=dict)
    tier_counts: Dict[str, int] = dataclasses.field(default_factory=dict)
    domain_counts: Dict[str, int] = dataclasses.field(default_factory=dict)
    items: List[DiscoveredItem] = dataclasses.field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize full report to dictionary."""
        d = dataclasses.asdict(self)
        d["items"] = [item.to_dict() for item in self.items]
        return d
