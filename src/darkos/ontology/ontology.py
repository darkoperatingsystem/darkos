"""
DarkOS Control Layer: 4-Tier Realist Ontological Framework & Fleet Spidering Engine.
Implements BFO 2020 (ISO/IEC 21838-2), CCO, and DSF Domain Ontology generation,
OntoLogic integration, and component fleet spidering.
"""

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any, Dict, List, Optional, Set, Union

from ..control.fleet import FleetNode, FleetSynchronizer, PosetStratum
from ..state_paths import darkos_paths
from .ontofire_bridge import OntoFireBridge
from .ontology_schemas import (
    generate_component_cql,
    generate_component_logic,
    generate_component_schema_ttl,
)


@dataclass
class SpiderResult:
    """Report from an ontology spidering run across component repositories."""
    nodes_discovered: int = 0
    nodes_spidered: int = 0
    schemas_generated: int = 0
    errors: List[str] = field(default_factory=list)
    spider_records: List[Dict[str, Any]] = field(default_factory=list)
    dry_run: bool = False


def _load_repo_capabilities(repo_path: Path) -> List[Dict[str, Any]]:
    """Ingest capabilities array from docs/capabilities.json or capabilities.json."""
    for cap_candidate in [
        repo_path / "docs" / "capabilities.json",
        repo_path / "capabilities.json",
    ]:
        if cap_candidate.is_file():
            try:
                cap_data = json.loads(cap_candidate.read_text(encoding="utf-8"))
                return cap_data.get("capabilities", [])
            except (ValueError, OSError):
                pass
    return []


def _filter_sovereign_nodes(nodes: List[FleetNode]) -> List[FleetNode]:
    """Filters out nested subdirectories of already discovered repositories."""
    sorted_nodes = sorted(nodes, key=lambda n: len(n.path.parts))
    sovereign: List[FleetNode] = []
    for n in sorted_nodes:
        n_res = n.path.resolve()
        is_nested = any(n_res != sn.path.resolve() and n_res.is_relative_to(sn.path.resolve()) for sn in sovereign)
        if not is_nested:
            sovereign.append(n)
    return sovereign


def _dist_version(binary: Path) -> tuple:
    """(1, 10, 0) for .../ontologic-v1.10.0-linux-x86_64/bin/ontologic, so 1.10 sorts above 1.9."""
    version = binary.parent.parent.name.removeprefix("ontologic-v").split("-")[0]
    return tuple(int(p) if p.isdigit() else -1 for p in version.split("."))


class OntologySpider:
    """Spiders component repositories across the fleet, extracting AST and capability metadata to seed 4-tier ontologies."""

    @classmethod
    def ontologic_bin_candidates(cls) -> List[str]:
        """ONTOLOGIC_BIN, then PATH, then the newest release build in the ecosystem's OntoLogic dist/."""
        dist = darkos_paths().ecosystem_root / "ontologies-semantics" / "OntoLogic" / "dist"
        builds = sorted(dist.glob("ontologic-v*-linux-x86_64/bin/ontologic"), key=_dist_version, reverse=True)
        return [os.environ.get("ONTOLOGIC_BIN") or "", shutil.which("ontologic") or ""] + [str(b) for b in builds]

    @classmethod
    def get_ontologic_binary(cls) -> Optional[Path]:
        """Locates the compiled OntoLogic compiler executable if available."""
        for candidate in cls.ontologic_bin_candidates():
            if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
                return Path(candidate)
        return None

    @classmethod
    def generate_component_schema_ttl(
        cls,
        repo_name: str,
        stratum_tier: PosetStratum,
        capabilities: List[Dict[str, Any]],
        repo_uri: Optional[str] = None,
    ) -> str:
        """Generates W3C RDF/Turtle Tier 4 Component Schema mapping repository into BFO/DSF."""
        return generate_component_schema_ttl(repo_name, stratum_tier, capabilities, repo_uri)

    @classmethod
    def generate_component_logic(
        cls,
        repo_name: str,
        stratum_tier: PosetStratum,
        capabilities: List[Dict[str, Any]],
    ) -> str:
        """Generates OntoLogic native DSL specification for the component repository."""
        return generate_component_logic(repo_name, stratum_tier, capabilities)

    @classmethod
    def generate_component_cql(
        cls,
        repo_name: str,
        stratum_tier: PosetStratum,
        capabilities: List[Dict[str, Any]],
    ) -> str:
        """Generates OpenCypher statements mapping the component node into Neo4j."""
        return generate_component_cql(repo_name, stratum_tier, capabilities)

    @classmethod
    def spider_repository(
        cls,
        repo_path: Union[Path, str],
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Spiders a single repository, extracts metadata, and generates Tier 4 ontology artifacts."""
        repo_path = Path(repo_path).resolve()
        repo_name = repo_path.name
        cfg_file = repo_path / "planning" / "factory.config.json"
        config = None
        if cfg_file.is_file():
            try:
                config = json.loads(cfg_file.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                pass
        stratum_tier = FleetSynchronizer.classify_stratum(repo_path, config=config)
        capabilities = _load_repo_capabilities(repo_path)

        ttl_content = cls.generate_component_schema_ttl(repo_name, stratum_tier, capabilities)
        logic_content = cls.generate_component_logic(repo_name, stratum_tier, capabilities)
        cql_content = cls.generate_component_cql(repo_name, stratum_tier, capabilities)

        ontology_dir = repo_path / "ontology"
        files_written = []

        if not dry_run:
            ontology_dir.mkdir(parents=True, exist_ok=True)
            (ontology_dir / "component_schema.ttl").write_text(ttl_content, encoding="utf-8")
            (ontology_dir / "component.logic").write_text(logic_content, encoding="utf-8")
            if repo_name != "factory_instructions" or not (ontology_dir / "bfo_binding.cql").is_file():
                (ontology_dir / "bfo_binding.cql").write_text(cql_content, encoding="utf-8")
            files_written = [
                str(ontology_dir / "component_schema.ttl"),
                str(ontology_dir / "component.logic"),
                str(ontology_dir / "bfo_binding.cql"),
            ]

        return {
            "repository": repo_name,
            "path": str(repo_path),
            "tier": int(stratum_tier),
            "stratum": stratum_tier.display_name,
            "capabilities_count": len(capabilities),
            "files_written": files_written,
            "dry_run": dry_run,
        }

    @classmethod
    def spider_fleet(
        cls,
        roots: Optional[List[Union[Path, str]]] = None,
        max_depth: int = 3,
        dry_run: bool = False,
    ) -> SpiderResult:
        """Discovers and spiders component repositories across fleet roots."""
        resolved_roots = [Path(r).resolve() for r in roots] if roots else None
        topology = FleetSynchronizer.discover_fleet(roots=resolved_roots, max_depth=max_depth)
        sovereign_nodes = _filter_sovereign_nodes(topology.nodes)

        result = SpiderResult(
            nodes_discovered=len(sovereign_nodes),
            dry_run=dry_run,
        )

        for node in sovereign_nodes:
            try:
                rec = cls.spider_repository(node.path, dry_run=dry_run)
                result.nodes_spidered += 1
                result.schemas_generated += 3
                result.spider_records.append(rec)
            except Exception as e:
                result.errors.append(f"Failed spidering node '{node.name}': {e}")

        return result

    @classmethod
    def lint_with_ontologic(cls, logic_file: Union[Path, str]) -> Dict[str, Any]:
        """Runs the native OntoLogic compiler linter against a target .logic file."""
        p = Path(logic_file).resolve()
        if not p.is_file():
            return {"success": False, "error": f"File not found: {p}"}

        compiler = cls.get_ontologic_binary()
        if not compiler:
            return {
                "success": False,
                "error": "ontologic executable not found; install OntoLogic or put `ontologic` on PATH.",
                "verified": False,
            }

        try:
            res = subprocess.run(
                [str(compiler), "-i", str(p), "-t", "lint"],
                cwd=str(p.parent),
                capture_output=True,
                text=True,
                check=False,
                timeout=15,
            )
            return {
                "success": res.returncode == 0,
                "output": res.stdout.strip(),
                "error": res.stderr.strip() if res.returncode != 0 else None,
                "verified": True,
            }
        except Exception as e:
            return {"success": False, "error": str(e), "verified": False}


__all__ = [
    "SpiderResult",
    "OntologySpider",
    "OntoFireBridge",
]
