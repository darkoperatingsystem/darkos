"""Master Orchestrator Engine for DarkOS."""

import os
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .control.fleet import AnchorVerificationResult, FleetNode, FleetSynchronizer, FleetTopology
from .discovery import EcosystemNodes, NodeDiscovery


class Orchestrator:
    """Executes high-level Dark Software Factory operational commands."""

    def __init__(self, target_dir: Optional[Path] = None):
        self.nodes = NodeDiscovery.discover(target_dir)
        self.target_dir = self.nodes.target_repo or Path.cwd()

    def bootstrap(self, target_path: Path, name: Optional[str] = None, desc: Optional[str] = None) -> int:
        """Bootstraps an operational Dark Software Factory node."""
        target_path = target_path.resolve()
        project_name = name or target_path.name
        project_desc = desc or f"Autonomous Dark Software Factory Node: {project_name}"

        # Locate bootstrap_repo.sh
        script = None
        if self.nodes.factory_instructions:
            s = self.nodes.factory_instructions / "scripts" / "bootstrap_repo.sh"
            if s.is_file():
                script = s

        if not script:
            # Fallback to local package directory
            script = Path(__file__).resolve().parent.parent.parent / "scripts" / "bootstrap_repo.sh"

        if not script.is_file():
            print(f"❌ Error: bootstrap_repo.sh not found at {script}", file=sys.stderr)
            return 1

        print(f"🚀 [DarkOS] Bootstrapping operational node at {target_path}...")
        cmd = [str(script), str(target_path), project_name, project_desc]
        res = subprocess.run(cmd)
        return res.returncode

    def audit(self, target_path: Optional[Path] = None) -> int:
        """Audits target repository against Dark Factory compliance rules."""
        target = (target_path or self.target_dir).resolve()

        script = target / "scripts" / "verify_factory_compliance.sh"
        if not script.is_file() and self.nodes.factory_instructions:
            script = self.nodes.factory_instructions / "scripts" / "verify_factory_compliance.sh"

        if not script or not script.is_file():
            print("❌ Error: verify_factory_compliance.sh not found", file=sys.stderr)
            return 1

        res = subprocess.run([str(script), str(target)])
        return res.returncode

    def hookback(self, target_path: Optional[Path] = None, mode: str = "--sync") -> int:
        """Executes closed-loop ecosystem hookback."""
        target = (target_path or self.target_dir).resolve()

        script = target / "scripts" / "hookback.sh"
        if not script.is_file() and self.nodes.factory_instructions:
            script = self.nodes.factory_instructions / "scripts" / "hookback.sh"

        if not script or not script.is_file():
            print("❌ Error: hookback.sh not found", file=sys.stderr)
            return 1

        res = subprocess.run([str(script), mode], cwd=str(target))
        return res.returncode

    def seed(self, target_path: Optional[Path] = None, block_id: Optional[str] = None) -> int:
        """Injects collective synergy anchors using native darkos.seed engine."""
        target = (target_path or self.target_dir).resolve()
        try:
            from .seed.synchronizer import CollectiveSyncEngine
            engine = CollectiveSyncEngine()
            results = engine.inject_repository(target, block_id=block_id or "ecosystem-synergy")
            for res in results:
                print(f"✅ [{res.action.value}] {res.block_id} -> {res.target_file}")
            return 0 if all(r.success for r in results) else 1
        except Exception as e:
            print(f"❌ Error during seed injection: {e}", file=sys.stderr)
            return 1


    def feed(self, target_path: Optional[Path] = None, output_dir: Optional[Path] = None) -> int:
        """Indexes target repository into sensory knowledge graph using native darkos.feed engine."""
        target = (target_path or self.target_dir).resolve()
        try:
            from .feed.engine import SensoryGraphEngine
            engine = SensoryGraphEngine()
            digest = engine.index_repository(target, output_dir=output_dir)
            print(f"✅ Indexed {digest.repo_name} ({digest.primary_language}) into sensory graph.")
            if output_dir:
                print(f"📄 Dossier written to: {output_dir}")
            return 0
        except Exception as e:
            print(f"❌ Error indexing repository with darkos.feed: {e}", file=sys.stderr)
            return 1


    def harvest(self) -> int:
        """Harvests distributed agent skills into central_skills."""
        from .skills.harvester import SkillHarvester

        target_dir = None
        if self.nodes.central_skills:
            target_dir = self.nodes.central_skills / "skills"

        return SkillHarvester.harvest(target_dir=target_dir)

    def discover_fleet(self, roots: Optional[List[Path]] = None, max_depth: int = 3) -> FleetTopology:
        """Discovers all workspace fleet nodes and returns the FleetTopology."""
        return FleetSynchronizer.discover_fleet(roots=roots, max_depth=max_depth)

    def sync_fleet(
        self,
        target_nodes: Optional[List[FleetNode]] = None,
        dry_run: bool = False,
        inject_anchors: bool = True,
    ) -> Dict[str, Any]:
        """Synchronizes fleet nodes with central standards, compliance scripts, and synergy anchors."""
        factory_dir = self.nodes.factory_instructions or Path(__file__).resolve().parent.parent.parent
        if target_nodes is None:
            topology = self.discover_fleet()
            target_nodes = topology.nodes
        return FleetSynchronizer.sync_fleet(
            fleet_nodes=target_nodes,
            source_factory_dir=factory_dir,
            inject_synergy_anchors=inject_anchors,
            dry_run=dry_run,
        )

    def verify_anchors(self, target_path: Optional[Path] = None) -> List[AnchorVerificationResult]:
        """Audits markdown files for anchor marker integrity."""
        target = (target_path or self.target_dir).resolve()
        return FleetSynchronizer.verify_anchors(target)

    def inject_anchor(
        self,
        file_path: Path,
        block_id: str,
        content: str,
        default_header: Optional[str] = None,
    ) -> bool:
        """Injects or updates an anchored block non-destructively."""
        return FleetSynchronizer.inject_anchor(
            file_path=file_path,
            block_id=block_id,
            content=content,
            default_header=default_header,
        )
