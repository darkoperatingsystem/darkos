"""
DarkOS Control Layer: Unified Ecosystem Refresh Engine.
Provides transactional, multi-plane synchronization across fleet, capabilities, skills, and hooks.
"""

from dataclasses import dataclass, field
from pathlib import Path
import subprocess
from typing import Any, Dict, List, Optional

from .fleet import FleetSynchronizer
from .harvest import SkillHarvester
from .paths import find_factory_root


@dataclass
class RefreshReport:
    """Consolidated telemetry for multi-plane ecosystem synchronization."""
    dry_run: bool
    phases_executed: List[str] = field(default_factory=list)
    fleet_result: Dict[str, Any] = field(default_factory=dict)
    capabilities_result: Dict[str, Any] = field(default_factory=dict)
    skills_result: Dict[str, Any] = field(default_factory=dict)
    hookback_result: Dict[str, Any] = field(default_factory=dict)
    success: bool = True
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "dry_run": self.dry_run,
            "success": self.success,
            "phases_executed": self.phases_executed,
            "fleet_result": self.fleet_result,
            "capabilities_result": self.capabilities_result,
            "skills_result": self.skills_result,
            "hookback_result": self.hookback_result,
            "errors": self.errors,
        }


class EcosystemRefresher:
    """Coordinates two-phase, transactional ecosystem synchronization across all factory planes."""

    @classmethod
    def refresh(
        cls,
        roots: Optional[List[Path]] = None,
        dry_run: bool = False,
        skip_dirty: bool = True,
        require_clean: bool = False,
        use_locks: bool = True,
        lock_timeout: float = 5.0,
        plane: Optional[str] = None,
    ) -> RefreshReport:
        """Executes preflight validation and dependent multi-plane refresh."""
        factory_root = find_factory_root()
        report = RefreshReport(dry_run=dry_run)
        target_planes = [plane.lower()] if plane and plane.lower() != "all" else [
            "fleet", "capabilities", "skills", "hookback"
        ]

        # 1. Plane 1: Fleet Synchronization
        if "fleet" in target_planes:
            report.phases_executed.append("fleet")
            try:
                topology = FleetSynchronizer.discover_fleet(roots)
                res = FleetSynchronizer.sync_fleet(
                    fleet_nodes=topology.nodes,
                    source_factory_dir=factory_root,
                    dry_run=dry_run,
                    skip_dirty=skip_dirty,
                    require_clean=require_clean,
                    use_locks=use_locks,
                    lock_timeout=lock_timeout,
                )
                report.fleet_result = res
                if res.get("errors"):
                    report.errors.extend(res["errors"])
            except Exception as e:
                report.errors.append(f"Fleet sync failed: {str(e)}")
                report.success = False

        # 2. Plane 2: Capabilities Manifest Reconciliation
        if "capabilities" in target_planes:
            report.phases_executed.append("capabilities")
            try:
                from .reconcile import RecursiveCapabilityReconciler
                scan_root = roots[0] if roots else factory_root
                reports = RecursiveCapabilityReconciler.reconcile_hierarchy(
                    root_path=scan_root,
                    recursive=True,
                    dry_run=dry_run,
                )
                reconciled = sum(1 for r in reports if r.modified)
                all_errors = [e for r in reports for e in r.errors]
                report.capabilities_result = {
                    "total_repositories": len(reports),
                    "reconciled_count": reconciled,
                    "errors": all_errors,
                }
                if all_errors:
                    report.errors.extend(all_errors)
            except Exception as e:
                report.errors.append(f"Capabilities reconciliation failed: {str(e)}")
                report.success = False

        # 3. Plane 3: Skills Harvesting & Vault Synchronization
        if "skills" in target_planes:
            report.phases_executed.append("skills")
            try:
                home = Path.home()
                central_skills = home / "src" / "grok" / "central_skills" / "skills"
                skill_code = SkillHarvester.harvest(
                    target_dir=central_skills,
                    scan_roots=roots,
                    dry_run=dry_run,
                )
                report.skills_result = {
                    "status_code": skill_code,
                    "target_dir": str(central_skills),
                    "success": skill_code == 0,
                }
                if skill_code != 0:
                    report.errors.append("Skill harvesting exited with non-zero status")
            except Exception as e:
                report.errors.append(f"Skill harvesting failed: {str(e)}")
                report.success = False

        # 4. Plane 4: Closed-Loop Hookback & Principles
        if "hookback" in target_planes:
            report.phases_executed.append("hookback")
            try:
                from ..orchestrator import Orchestrator
                orch = Orchestrator(target_dir=factory_root)
                hook_mode = "--check" if dry_run else "--sync"
                hook_code = orch.hookback(factory_root, mode=hook_mode)
                report.hookback_result = {
                    "mode": hook_mode,
                    "exit_code": hook_code,
                    "success": hook_code == 0,
                }
                if hook_code != 0:
                    report.errors.append(f"Hookback ({hook_mode}) failed with code {hook_code}")
            except Exception as e:
                report.errors.append(f"Hookback failed: {str(e)}")
                report.success = False

        if report.errors and require_clean:
            report.success = False

        return report
