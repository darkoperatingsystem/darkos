"""Filesystem extractor for multi-language repositories and build systems."""

from __future__ import annotations

import datetime
import json
import re
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Set, Tuple

from .ast_parser import PythonASTParser
from .models import (
    ArchitectureDigest,
    BuildSystemType,
    CapabilityType,
    DependencyInfo,
    PlanningArtifacts,
    RepoMetadata,
    SymbolInfo,
)

EXTENSION_TO_LANGUAGE = {
    ".py": "Python",
    ".ts": "TypeScript",
    ".tsx": "TypeScript (React)",
    ".js": "JavaScript",
    ".jsx": "JavaScript (React)",
    ".rs": "Rust",
    ".go": "Go",
    ".hs": "Haskell",
    ".java": "Java",
    ".c": "C",
    ".cpp": "C++",
    ".sh": "Shell",
    ".bash": "Shell",
    ".cql": "OpenCypher",
    ".cypher": "OpenCypher",
    ".sql": "SQL",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".json": "JSON",
    ".toml": "TOML",
    ".md": "Markdown",
}

IGNORE_DIRS = {
    ".git", ".venv", "venv", "node_modules", "target", "dist",
    "build", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache"
}


class RepoExtractor:
    """Extracts architectural metadata, symbols, and dependencies from a repository."""

    def __init__(self, repo_path: Path, metadata: Optional[RepoMetadata] = None) -> None:
        self.repo_path = repo_path.resolve()
        self.metadata = metadata
        self.repo_name = metadata.name if metadata else repo_path.name
        self.owner = metadata.owner if metadata else "bsommers"

    def extract(self) -> ArchitectureDigest:
        """Executes full multi-stage extraction and returns ArchitectureDigest."""
        languages = self._detect_languages()
        primary_lang = self._get_primary_language(languages)
        build_systems = self._detect_build_systems()
        dependencies = self._extract_dependencies()
        planning = self._extract_planning()
        symbols, schemas, data_stores = self._extract_symbols()
        key_dirs, key_files = self._detect_structure()
        capabilities = self._classify_capabilities(build_systems, symbols, data_stores, planning)

        tagline = (
            self.metadata.description
            if self.metadata and self.metadata.description
            else planning.summary_text or f"{self.repo_name} codebase ({primary_lang})"
        )

        return ArchitectureDigest(
            repo_name=self.repo_name,
            owner=self.owner,
            tagline=tagline,
            capabilities=capabilities,
            languages=languages,
            primary_language=primary_lang,
            build_systems=build_systems,
            dependencies=dependencies,
            entry_points=self._detect_entry_points(),
            exported_symbols=symbols[:150],
            schemas_or_models=schemas,
            data_stores=sorted(list(data_stores)),
            planning=planning,
            key_directories=key_dirs,
            key_files=key_files,
            extracted_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
        )

    def _walk_files(self) -> Iterator[Path]:
        """Walks repository files skipping ignored build and cache directories."""
        for p in self.repo_path.rglob("*"):
            if p.is_file() and not any(part in IGNORE_DIRS for part in p.parts):
                yield p

    def _detect_languages(self) -> Dict[str, int]:
        """Counts files by detected language."""
        counts: Dict[str, int] = {}
        for path in self._walk_files():
            lang = EXTENSION_TO_LANGUAGE.get(path.suffix.lower())
            if lang:
                counts[lang] = counts.get(lang, 0) + 1
        return counts

    def _get_primary_language(self, languages: Dict[str, int]) -> str:
        """Determines primary programming language."""
        code_langs = {k: v for k, v in languages.items() if k not in ("Markdown", "YAML", "JSON", "TOML", "Shell")}
        if not code_langs:
            return next(iter(languages.keys())) if languages else "Unknown"
        return max(code_langs.items(), key=lambda x: x[1])[0]

    def _detect_build_systems(self) -> List[BuildSystemType]:
        """Detects build tools and package specifications."""
        systems: Set[BuildSystemType] = set()
        if (self.repo_path / "pyproject.toml").exists():
            systems.add(BuildSystemType.PYTHON_PYPROJECT)
        if (self.repo_path / "setup.py").exists():
            systems.add(BuildSystemType.PYTHON_SETUPTOOLS)
        if (self.repo_path / "requirements.txt").exists():
            systems.add(BuildSystemType.PYTHON_REQUIREMENTS)
        if (self.repo_path / "package.json").exists():
            systems.add(BuildSystemType.NPM_PACKAGE_JSON)
        if (self.repo_path / "Cargo.toml").exists():
            systems.add(BuildSystemType.CARGO_RUST)
        if (self.repo_path / "go.mod").exists():
            systems.add(BuildSystemType.GO_MOD)
        if (self.repo_path / "Makefile").exists() or (self.repo_path / "makefile").exists():
            systems.add(BuildSystemType.MAKEFILE)
        if (self.repo_path / "Dockerfile").exists() or (self.repo_path / "docker-compose.yml").exists():
            systems.add(BuildSystemType.DOCKER)
        return sorted(list(systems), key=lambda x: x.value)

    def _extract_dependencies(self) -> List[DependencyInfo]:
        """Extracts library dependencies from package configuration files."""
        deps: List[DependencyInfo] = []
        req_file = self.repo_path / "requirements.txt"
        if req_file.exists():
            try:
                for line in req_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                    line = line.strip()
                    if line and not line.startswith("#"):
                        parts = re.split(r"[><=~!]", line, maxsplit=1)
                        if parts[0].strip():
                            deps.append(DependencyInfo(name=parts[0].strip(), ecosystem="pypi"))
            except Exception:
                pass
        return deps

    def _extract_planning(self) -> PlanningArtifacts:
        """Discovers .planning context documents."""
        planning = PlanningArtifacts()
        p_dir = self.repo_path / ".planning"
        planning.has_planning_dir = p_dir.is_dir()
        planning.has_project_md = (p_dir / "PROJECT.md").exists() or (self.repo_path / "PROJECT.md").exists()
        planning.has_roadmap_md = (p_dir / "ROADMAP.md").exists() or (self.repo_path / "ROADMAP.md").exists()
        planning.has_state_md = (p_dir / "STATE.md").exists() or (self.repo_path / "STATE.md").exists()
        planning.has_intent_md = (p_dir / "INTENT.md").exists() or (self.repo_path / "INTENT.md").exists()
        planning.has_readme = (self.repo_path / "README.md").exists()
        return planning

    def _extract_symbols(self) -> Tuple[List[SymbolInfo], List[str], Set[str]]:
        """Parses Python files to extract symbols, schemas, and datastores."""
        symbols: List[SymbolInfo] = []
        schemas: List[str] = []
        datastores: Set[str] = set()

        for path in self._walk_files():
            if path.suffix == ".py":
                syms, scs, dss = PythonASTParser.parse_file(path, self.repo_path)
                symbols.extend(syms)
                schemas.extend(scs)
                datastores.update(dss)

        return symbols, schemas, datastores

    def _detect_structure(self) -> Tuple[List[str], List[str]]:
        """Finds key directories and top-level files."""
        dirs = [p.name for p in self.repo_path.iterdir() if p.is_dir() and p.name not in IGNORE_DIRS]
        files = [p.name for p in self.repo_path.iterdir() if p.is_file() and not p.name.startswith(".")]
        return sorted(dirs), sorted(files)

    def _detect_entry_points(self) -> List[str]:
        """Detects CLI entry points or executable scripts."""
        eps: List[str] = []
        scripts_dir = self.repo_path / "scripts"
        if scripts_dir.is_dir():
            for p in scripts_dir.iterdir():
                if p.is_file() and not p.name.startswith("."):
                    eps.append(f"scripts/{p.name}")
        return sorted(eps)

    def _classify_capabilities(
        self,
        build_systems: List[BuildSystemType],
        symbols: List[SymbolInfo],
        datastores: Set[str],
        planning: PlanningArtifacts,
    ) -> List[CapabilityType]:
        """Infers repository capabilities from structure, symbols, and dependencies."""
        caps: Set[CapabilityType] = set()
        sym_names = {s.name.lower() for s in symbols}

        if any(d in datastores for d in ("neo4j", "sqlite", "duckdb")):
            caps.add(CapabilityType.KNOWLEDGE_GRAPH)
        if any("agent" in s or "swarm" in s or "engine" in s for s in sym_names):
            caps.add(CapabilityType.AI_AGENT_ORCHESTRATION)
        if any("security" in s or "vuln" in s or "audit" in s for s in sym_names):
            caps.add(CapabilityType.SECURITY_SCANNING)
        if any("compiler" in s or "parser" in s or "ast" in s for s in sym_names):
            caps.add(CapabilityType.COMPILER_IR)
        if not caps:
            caps.add(CapabilityType.DEVELOPER_TOOLING)

        return sorted(list(caps), key=lambda x: x.value)


# Backward-compatibility alias
CodebaseExtractor = RepoExtractor

