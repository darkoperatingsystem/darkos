"""Domain models and intermediate representations for darkos.feed."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class CapabilityType(str, Enum):
    """Functional classification capability of a repository."""

    KNOWLEDGE_GRAPH = "KNOWLEDGE_GRAPH"
    ONTOLOGY_LOGIC = "ONTOLOGY_LOGIC"
    AI_AGENT_ORCHESTRATION = "AI_AGENT_ORCHESTRATION"
    SECURITY_SCANNING = "SECURITY_SCANNING"
    FINOPS_TOKEN_TRACKING = "FINOPS_TOKEN_TRACKING"
    UI_FRONTEND = "UI_FRONTEND"
    INFRASTRUCTURE_K8S = "INFRASTRUCTURE_K8S"
    WORKFLOW_ORCHESTRATION = "WORKFLOW_ORCHESTRATION"
    DATA_ARCHITECT = "DATA_ARCHITECT"
    METRICS_MONITORING = "METRICS_MONITORING"
    COMPILER_IR = "COMPILER_IR"
    EVALUATION_FRAMEWORK = "EVALUATION_FRAMEWORK"
    SKILLS_SIDEWAYS = "SKILLS_SIDEWAYS"
    DEVELOPER_TOOLING = "DEVELOPER_TOOLING"
    UTILITY_BACKUP = "UTILITY_BACKUP"
    OTHER = "OTHER"


class BuildSystemType(str, Enum):
    """Detected build or packaging tool."""

    PYTHON_PYPROJECT = "PYTHON_PYPROJECT"
    PYTHON_SETUPTOOLS = "PYTHON_SETUPTOOLS"
    PYTHON_REQUIREMENTS = "PYTHON_REQUIREMENTS"
    NPM_PACKAGE_JSON = "NPM_PACKAGE_JSON"
    PNPM = "PNPM"
    YARN = "YARN"
    CARGO_RUST = "CARGO_RUST"
    GO_MOD = "GO_MOD"
    HASKELL_CABAL = "HASKELL_CABAL"
    HASKELL_STACK = "HASKELL_STACK"
    GRADLE_JAVA = "GRADLE_JAVA"
    MAVEN_JAVA = "MAVEN_JAVA"
    MAKEFILE = "MAKEFILE"
    DOCKER = "DOCKER"
    UNKNOWN = "UNKNOWN"


@dataclass
class SymbolInfo:
    """Extracted exported symbol, class, function, or CLI entry point."""

    name: str
    symbol_type: str  # "class", "function", "interface", "cli_command", "type"
    file_path: str
    line_number: Optional[int] = None
    docstring: Optional[str] = None
    signature: Optional[str] = None


@dataclass
class DependencyInfo:
    """Detected library or external framework dependency."""

    name: str
    version_spec: Optional[str] = None
    category: str = "runtime"  # "runtime", "dev", "peer", "transitive"
    ecosystem: str = "generic"  # "pypi", "npm", "crates.io", "hackage", "go"


@dataclass
class PlanningArtifacts:
    """Discovered persistent context and planning files."""

    has_planning_dir: bool = False
    has_project_md: bool = False
    has_roadmap_md: bool = False
    has_state_md: bool = False
    has_intent_md: bool = False
    has_architecture_md: bool = False
    has_how_to_use_md: bool = False
    has_readme: bool = False
    discovered_files: List[str] = field(default_factory=list)
    active_milestone: Optional[str] = None
    summary_text: Optional[str] = None


@dataclass
class RepoMetadata:
    """Raw metadata for a repository."""

    name: str
    full_name: str
    owner: str = "bsommers"
    description: Optional[str] = None
    visibility: str = "private"
    default_branch: str = "main"
    clone_url: Optional[str] = None
    ssh_url: Optional[str] = None
    disk_path: Optional[str] = None
    updated_at: Optional[str] = None


@dataclass
class ArchitectureDigest:
    """Extracted architectural and structural digest of a repository."""

    repo_name: str
    owner: str = "bsommers"
    tagline: str = ""
    capabilities: List[CapabilityType] = field(default_factory=list)
    languages: Dict[str, int] = field(default_factory=dict)
    primary_language: str = "Unknown"
    build_systems: List[BuildSystemType] = field(default_factory=list)
    dependencies: List[DependencyInfo] = field(default_factory=list)
    entry_points: List[str] = field(default_factory=list)
    exported_symbols: List[SymbolInfo] = field(default_factory=list)
    schemas_or_models: List[str] = field(default_factory=list)
    data_stores: List[str] = field(default_factory=list)
    planning: PlanningArtifacts = field(default_factory=PlanningArtifacts)
    key_directories: List[str] = field(default_factory=list)
    key_files: List[str] = field(default_factory=list)
    summary_markdown: str = ""
    agent_instructions: str = ""
    extracted_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Convert digest to serializable dictionary."""
        return {
            "repo_name": self.repo_name,
            "owner": self.owner,
            "tagline": self.tagline,
            "capabilities": [c.value for c in self.capabilities],
            "languages": self.languages,
            "primary_language": self.primary_language,
            "build_systems": [b.value for b in self.build_systems],
            "dependencies": [
                {"name": d.name, "version_spec": d.version_spec, "category": d.category, "ecosystem": d.ecosystem}
                for d in self.dependencies
            ],
            "entry_points": self.entry_points,
            "exported_symbols": [
                {"name": s.name, "symbol_type": s.symbol_type, "file_path": s.file_path, "line_number": s.line_number}
                for s in self.exported_symbols
            ],
            "schemas_or_models": self.schemas_or_models,
            "data_stores": self.data_stores,
            "planning": {
                "has_planning_dir": self.planning.has_planning_dir,
                "has_project_md": self.planning.has_project_md,
                "has_roadmap_md": self.planning.has_roadmap_md,
                "has_state_md": self.planning.has_state_md,
                "has_intent_md": self.planning.has_intent_md,
                "active_milestone": self.planning.active_milestone,
            },
            "key_directories": self.key_directories,
            "key_files": self.key_files,
            "extracted_at": self.extracted_at,
        }


@dataclass
class GraphNode:
    """Node in the knowledge graph."""

    id: str
    label: str
    properties: Dict[str, Any] = field(default_factory=dict)


@dataclass
class GraphEdge:
    """Directed edge in the knowledge graph."""

    source_id: str
    target_id: str
    relationship_type: str
    properties: Dict[str, Any] = field(default_factory=dict)


@dataclass
class BulkIngestRecord:
    """Record of a single repository ingestion within a bulk run."""

    repo_name: str
    domain: str
    source_path: str
    status: str = "PENDING"
    symbols_count: int = 0
    dependencies_count: int = 0
    languages: Dict[str, int] = field(default_factory=dict)
    build_systems: List[str] = field(default_factory=list)
    capabilities: List[str] = field(default_factory=list)
    error: Optional[str] = None


@dataclass
class BulkIngestSummary:
    """Summary of bulk sensory graph ingestion across a fleet of repositories."""

    manifest_path: str
    db_path: str
    total_repos: int = 0
    ingested_repos: int = 0
    failed_repos: int = 0
    skipped_repos: int = 0
    total_symbols: int = 0
    total_dependencies: int = 0
    records: List[BulkIngestRecord] = field(default_factory=list)
    duration_seconds: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "manifest_path": self.manifest_path,
            "db_path": self.db_path,
            "total_repos": self.total_repos,
            "ingested_repos": self.ingested_repos,
            "failed_repos": self.failed_repos,
            "skipped_repos": self.skipped_repos,
            "total_symbols": self.total_symbols,
            "total_dependencies": self.total_dependencies,
            "duration_seconds": round(self.duration_seconds, 2),
            "records": [
                {
                    "repo_name": r.repo_name,
                    "domain": r.domain,
                    "source_path": r.source_path,
                    "status": r.status,
                    "symbols_count": r.symbols_count,
                    "dependencies_count": r.dependencies_count,
                    "languages": r.languages,
                    "build_systems": r.build_systems,
                    "capabilities": r.capabilities,
                    "error": r.error,
                }
                for r in self.records
            ],
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

