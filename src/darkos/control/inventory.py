"""
DarkOS Control Layer: Unified Ecosystem Inventory & Version Checking Engine.
Provides read-only multi-plane inspection across fleet, capabilities, skills, and compliance.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import os
from pathlib import Path
import shutil
from typing import Any, Dict, List, Optional, Set

from .capabilities import CapabilityRegistry
from .fleet import FleetSynchronizer, PosetStratum
from .harvest import SkillHarvester
from .paths import find_factory_root


@dataclass
class PlaneReport:
    """Findings for an individual operational plane."""
    plane_name: str
    status: str  # PASS, DRIFT, WARNING, CORRUPTED
    items_scanned: int = 0
    drift_count: int = 0
    details: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plane_name": self.plane_name,
            "status": self.status,
            "items_scanned": self.items_scanned,
            "drift_count": self.drift_count,
            "details": self.details,
            "errors": self.errors,
        }


@dataclass
class InventoryReport:
    """Consolidated multi-plane inventory and version-check telemetry."""
    scan_timestamp: str
    root_paths: List[str]
    planes: Dict[str, PlaneReport] = field(default_factory=dict)

    @property
    def is_healthy(self) -> bool:
        return all(p.status in ("PASS", "UP-TO-DATE") for p in self.planes.values()) and not self.has_errors

    @property
    def has_drift(self) -> bool:
        return any(p.drift_count > 0 or p.status in ("DRIFT", "MODIFIED") for p in self.planes.values())

    @property
    def has_errors(self) -> bool:
        return any(len(p.errors) > 0 or p.status in ("ERROR", "CORRUPTED") for p in self.planes.values())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scan_timestamp": self.scan_timestamp,
            "root_paths": self.root_paths,
            "is_healthy": self.is_healthy,
            "has_drift": self.has_drift,
            "has_errors": self.has_errors,
            "planes": {k: v.to_dict() for k, v in self.planes.items()},
        }


class InventoryScanner:
    """Orchestrates zero-write, check-only inventory and version audits across 5 factory planes."""

    @classmethod
    def scan(
        cls,
        roots: Optional[List[Path]] = None,
        check_anchors: bool = True,
        plane: Optional[str] = None,
    ) -> InventoryReport:
        """Executes a unified read-only audit across all or filtered operational planes."""
        factory_root = find_factory_root()
        now_utc = datetime.now(timezone.utc).isoformat()
        root_list = [str(r) for r in (roots or [factory_root])]
        report = InventoryReport(scan_timestamp=now_utc, root_paths=root_list)

        planes_to_run = [plane.lower()] if plane and plane.lower() != "all" else [
            "fleet", "capabilities", "skills", "hookback", "ontology"
        ]

        if "fleet" in planes_to_run:
            report.planes["fleet"] = cls._scan_fleet(roots, check_anchors, factory_root)
        if "capabilities" in planes_to_run:
            report.planes["capabilities"] = cls._scan_capabilities(roots, factory_root)
        if "skills" in planes_to_run:
            report.planes["skills"] = cls._scan_skills(roots, factory_root)
        if "hookback" in planes_to_run:
            report.planes["hookback"] = cls._scan_hookback(factory_root)
        if "ontology" in planes_to_run:
            report.planes["ontology"] = cls._scan_ontology(factory_root)

        return report

    @classmethod
    def _scan_fleet(cls, roots: Optional[List[Path]], check_anchors: bool, factory_root: Path) -> PlaneReport:
        topology = FleetSynchronizer.discover_fleet(roots)
        nodes_info = []
        corrupted_anchors = 0
        for node in topology.nodes:
            node_data = {
                "name": node.name,
                "tier": int(node.stratum_tier),
                "classification": node.stratum_tier.display_name,
                "compliant": node.has_compliance_script,
                "path": str(node.path),
            }
            if check_anchors and node.path.exists():
                anchor_res = FleetSynchronizer.verify_anchors(node.path)
                invalid = sum(1 for a in anchor_res if not a.valid)
                node_data["corrupted_anchors"] = invalid
                corrupted_anchors += invalid
            nodes_info.append(node_data)

        status = "CORRUPTED" if corrupted_anchors > 0 else "PASS"
        return PlaneReport(
            plane_name="fleet",
            status=status,
            items_scanned=len(topology.nodes),
            drift_count=corrupted_anchors,
            details={"nodes": nodes_info, "corrupted_anchors": corrupted_anchors},
        )

    @classmethod
    def _scan_capabilities(cls, roots: Optional[List[Path]], factory_root: Path) -> PlaneReport:
        from .reconcile import RecursiveCapabilityReconciler
        scan_root = roots[0] if roots else factory_root
        reports = RecursiveCapabilityReconciler.reconcile_hierarchy(
            root_path=scan_root,
            recursive=True,
            dry_run=True,
        )
        total_repos = len(reports)
        drift_count = sum(1 for r in reports if r.modified)
        all_errors = [e for r in reports for e in r.errors]
        status = "DRIFT" if drift_count > 0 else ("WARNING" if all_errors else "PASS")
        return PlaneReport(
            plane_name="capabilities",
            status=status,
            items_scanned=total_repos,
            drift_count=drift_count,
            details={
                "total_repos": total_repos,
                "drift_repos": drift_count,
                "reports": [
                    {
                        "repository": r.repository,
                        "path": r.path,
                        "modified": r.modified,
                        "sha256": r.manifest_sha256[:16] if r.manifest_sha256 else "",
                        "capabilities_count": r.capabilities_count,
                    }
                    for r in reports
                ],
            },
            errors=all_errors,
        )

    @classmethod
    def _scan_skills(cls, roots: Optional[List[Path]], factory_root: Path) -> PlaneReport:
        discovered = SkillHarvester.discover_skills(search_roots=roots)
        home = Path.home()
        central_skills = home / "src" / "grok" / "central_skills" / "skills"
        central_count = len(list(central_skills.glob("*/SKILL.md"))) if central_skills.exists() else 0

        # Syntax / Frontmatter check
        invalid_skills = []
        for name, skill_obj in discovered.items():
            content = skill_obj.skill_md_path.read_text(encoding="utf-8", errors="replace")
            if not content.startswith("---") or "name:" not in content or "description:" not in content:
                invalid_skills.append(name)

        status = "WARNING" if invalid_skills else "PASS"
        return PlaneReport(
            plane_name="skills",
            status=status,
            items_scanned=len(discovered),
            drift_count=len(invalid_skills),
            details={
                "unique_skills": len(discovered),
                "central_vault_count": central_count,
                "invalid_skills": invalid_skills,
            },
            errors=[f"Invalid frontmatter: {s}" for s in invalid_skills],
        )

    @classmethod
    def _scan_hookback(cls, factory_root: Path) -> PlaneReport:
        from ..discovery import NodeDiscovery
        nodes = NodeDiscovery.discover(factory_root)
        conn = {
            "factory_instructions": nodes.factory_instructions is not None and nodes.factory_instructions.exists(),
            "seed_brain": nodes.seed_brain is not None and nodes.seed_brain.exists(),
            "feed_brain": nodes.feed_brain is not None and nodes.feed_brain.exists(),
            "central_skills": nodes.central_skills is not None and nodes.central_skills.exists(),
        }
        all_connected = all(conn.values())
        status = "PASS" if all_connected else "WARNING"
        missing = [k for k, v in conn.items() if not v]
        return PlaneReport(
            plane_name="hookback",
            status=status,
            items_scanned=len(conn),
            drift_count=len(missing),
            details={"connectivity": conn, "missing_nodes": missing},
            errors=[f"Node missing: {m}" for m in missing],
        )

    @classmethod
    def _scan_ontology(cls, factory_root: Path) -> PlaneReport:
        from ..ontology.ontology import OntologySpider
        onto_dir = factory_root / "ontology"
        tiers = {
            "tier1_bfo": (onto_dir / "tier1_bfo_2020.ttl").is_file() and (onto_dir / "bfo_2020.logic").is_file(),
            "tier2_cco": (onto_dir / "tier2_cco_midlevel.ttl").is_file() and (onto_dir / "cco_core.logic").is_file(),
            "tier3_dsf": (onto_dir / "tier3_factory_domain.ttl").is_file() and (onto_dir / "factory_domain.logic").is_file(),
            "master_schema": (onto_dir / "domain_schema.ttl").is_file(),
            "graph_cql": (onto_dir / "bfo_binding.cql").is_file(),
        }
        compiler_bin = OntologySpider.get_ontologic_binary()
        all_present = all(tiers.values())
        status = "PASS" if all_present else "WARNING"
        missing = [k for k, v in tiers.items() if not v]
        return PlaneReport(
            plane_name="ontology",
            status=status,
            items_scanned=len(tiers),
            drift_count=len(missing),
            details={
                "tiers": tiers,
                "compiler_available": compiler_bin is not None,
                "compiler_path": str(compiler_bin) if compiler_bin else None,
                "missing_tiers": missing,
            },
            errors=[f"Missing ontology tier: {m}" for m in missing],
        )
