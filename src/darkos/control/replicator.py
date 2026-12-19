"""
DarkOS Control Layer: Fleet Self-Replication & Autonomous Bootstrap Engine.
Provides programmatic cloning, archetype projection, and Poset semi-lattice wiring (Milestone 42).
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import time
from typing import Any, Dict, List, Optional, Set

from .fleet import PosetStratum
from .init import RepositoryScaffolder
from .paths import find_factory_root


@dataclass
class ReplicationConfig:
    """Configuration parameters governing repository replication."""
    target_path: Path
    source_path: Optional[Path] = None
    archetype: str = "node"
    project_name: Optional[str] = None
    stratum_tier: PosetStratum = PosetStratum.DEVELOPER_TOOLING
    force: bool = False
    dry_run: bool = False


@dataclass
class ReplicationResult:
    """Telemetry report produced upon completing fleet node replication."""
    target_path: Path
    project_name: str
    stratum_tier: int
    mode: str
    files_replicated: int
    compliance_passed: bool
    success: bool
    errors: List[str] = field(default_factory=list)
    elapsed_seconds: float = 0.0


class FleetReplicator:
    """Engine for autonomous repository cloning, archetype projection, and Poset lattice wiring."""

    DEFAULT_EXCLUDES: Set[str] = {
        ".git", ".venv", "__pycache__", ".pytest_cache",
        "build", "dist", ".darkos.lock", ".egg-info", ".idea", ".vscode"
    }

    @classmethod
    def validate_destination(cls, target_path: Path, force: bool = False) -> None:
        """Ensures target destination does not destructively collide with existing content."""
        target = Path(target_path).resolve()
        if target.exists() and any(target.iterdir()):
            if not force:
                raise FileExistsError(
                    f"Destination '{target}' exists and is not empty. Specify force=True to overwrite."
                )

    @classmethod
    def check_anti_recursion(cls, source_path: Path, target_path: Path) -> None:
        """Prevents recursive cloning loops when target is nested within source or vice-versa."""
        src = Path(source_path).resolve()
        tgt = Path(target_path).resolve()
        if tgt == src or tgt.is_relative_to(src) or src.is_relative_to(tgt):
            raise RecursionError(
                f"Anti-recursion violation: target '{tgt}' and source '{src}' cannot nest within each other."
            )

    @classmethod
    def clone_node(
        cls, source_path: Path, target_path: Path, dry_run: bool = False
    ) -> List[Path]:
        """Copies live repository files to target destination while filtering ephemeral state."""
        src = Path(source_path).resolve()
        tgt = Path(target_path).resolve()
        cls.check_anti_recursion(src, tgt)
        replicated_files: List[Path] = []

        for dirpath, dirnames, filenames in os.walk(src):
            # In-place filter to avoid traversing excluded subtrees
            dirnames[:] = [
                d for d in dirnames
                if d not in cls.DEFAULT_EXCLUDES and not d.endswith(".egg-info")
            ]
            rel_dir = Path(dirpath).relative_to(src)
            dest_dir = tgt / rel_dir

            for fname in filenames:
                if any(fname.endswith(suf) for suf in (".pyc", ".pyo", ".lock")):
                    continue
                if fname in cls.DEFAULT_EXCLUDES:
                    continue
                src_file = Path(dirpath) / fname
                dest_file = dest_dir / fname
                replicated_files.append(dest_file)
                if not dry_run:
                    dest_dir.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_file, dest_file)

        return replicated_files

    @classmethod
    def project_archetype(
        cls, archetype: str, target_path: Path, params: Dict[str, str], dry_run: bool = False
    ) -> List[Path]:
        """Projects canonical templates into target repository with parameter rendering."""
        root = find_factory_root()
        template_dir = root / "templates" / "archetypes" / archetype
        if not template_dir.is_dir():
            template_dir = root / "templates" / archetype
        if not template_dir.is_dir():
            raise FileNotFoundError(f"Archetype template directory '{archetype}' not found.")

        created_files: List[Path] = []
        tgt = Path(target_path).resolve()

        for dirpath, dirnames, filenames in os.walk(template_dir):
            rel_dir = Path(dirpath).relative_to(template_dir)
            dest_dir = tgt / rel_dir

            for fname in filenames:
                out_name = fname[:-9] if fname.endswith(".template") else fname
                dest_file = dest_dir / out_name
                created_files.append(dest_file)
                if not dry_run:
                    dest_dir.mkdir(parents=True, exist_ok=True)
                    content = (Path(dirpath) / fname).read_text(encoding="utf-8", errors="replace")
                    rendered = RepositoryScaffolder.render_template(content, params)
                    dest_file.write_text(rendered, encoding="utf-8")

        return created_files

    @classmethod
    def configure_poset_lattice(
        cls, target_path: Path, tier: PosetStratum, name: str, dry_run: bool = False
    ) -> Path:
        """Synthesizes planning/factory.config.json linking node into the Poset DAG."""
        tgt = Path(target_path).resolve()
        cfg_path = tgt / "planning" / "factory.config.json"
        config_data = {
            "name": name,
            "version": "1.0.0",
            "stratum_tier": int(tier),
            "classification": tier.display_name,
            "domain": "software_factory",
            "poset_links": {
                "infrastructure": "../factory_instructions",
                "sensory_feed": "../feed-brain-gh",
                "motor_seed": "../seed-brain-gh",
                "skills_vault": "../central_skills"
            },
            "capabilities": [tier.name],
            "compliant": True
        }
        if not dry_run:
            cfg_path.parent.mkdir(parents=True, exist_ok=True)
            cfg_path.write_text(json.dumps(config_data, indent=2) + "\n", encoding="utf-8")
        return cfg_path

    @classmethod
    def generate_genesis_journal(
        cls, target_path: Path, source_desc: str, tier: PosetStratum, dry_run: bool = False
    ) -> Path:
        """Generates genesis journal entry recording replication lineage (Standard 13)."""
        tgt = Path(target_path).resolve()
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        journal_file = tgt / "journal" / f"{today}-genesis.md"
        entry = (
            f"# Factory Genesis Journal: {tgt.name}\n\n"
            f"- **Timestamp:** {datetime.now(timezone.utc).isoformat()}\n"
            f"- **Lineage Source:** {source_desc}\n"
            f"- **Poset Stratum:** Tier {int(tier)} ({tier.display_name})\n"
            f"- **Operator:** DarkOS Fleet Replicator (Standard 14 & 40)\n\n"
            f"## 1. Replication Intent\nAutonomous initialization of sovereign repository node.\n\n"
            f"## 2. Structural Baseline\nScaffolded with standard living context and compliance gates.\n"
        )
        if not dry_run:
            journal_file.parent.mkdir(parents=True, exist_ok=True)
            journal_file.write_text(entry, encoding="utf-8")
        return journal_file

    @classmethod
    def verify_compliance(cls, target_path: Path) -> bool:
        """Audits essential Dark Factory compliance indicators on newly minted node."""
        tgt = Path(target_path).resolve()
        has_planning = (tgt / "planning").is_dir() or (tgt / ".planning").is_dir()
        has_cfg = (tgt / "planning" / "factory.config.json").is_file()
        has_readme = (tgt / "README.md").is_file()
        has_journal = (tgt / "journal").is_dir()
        return bool(has_planning and has_cfg and has_readme and has_journal)

    @classmethod
    def replicate(cls, config: ReplicationConfig) -> ReplicationResult:
        """Orchestrates end-to-end repository replication according to configuration."""
        start_time = time.time()
        tgt = Path(config.target_path).resolve()
        proj_name = config.project_name or tgt.name
        slug = RepositoryScaffolder.compute_slug(proj_name)
        errors: List[str] = []
        files: List[Path] = []
        mode = "clone" if config.source_path else "archetype"

        try:
            if not config.dry_run:
                cls.validate_destination(tgt, force=config.force)

            if config.source_path:
                files = cls.clone_node(config.source_path, tgt, dry_run=config.dry_run)
                source_desc = f"Cloned from existing node '{Path(config.source_path).name}'"
            else:
                params = {
                    "{{PROJECT_NAME}}": proj_name,
                    "{{SLUG}}": slug,
                    "{{STRATUM_TIER}}": str(int(config.stratum_tier)),
                    "{{TIMESTAMP}}": datetime.now(timezone.utc).isoformat(),
                }
                files = cls.project_archetype(config.archetype, tgt, params, dry_run=config.dry_run)
                source_desc = f"Projected from archetype '{config.archetype}'"

            cls.configure_poset_lattice(tgt, config.stratum_tier, proj_name, dry_run=config.dry_run)
            cls.generate_genesis_journal(tgt, source_desc, config.stratum_tier, dry_run=config.dry_run)

            compliance = True if config.dry_run else cls.verify_compliance(tgt)
            return ReplicationResult(
                target_path=tgt, project_name=proj_name, stratum_tier=int(config.stratum_tier),
                mode=mode, files_replicated=len(files), compliance_passed=compliance,
                success=True, elapsed_seconds=round(time.time() - start_time, 4),
            )
        except Exception as ex:
            return ReplicationResult(
                target_path=tgt, project_name=proj_name, stratum_tier=int(config.stratum_tier),
                mode=mode, files_replicated=len(files), compliance_passed=False,
                success=False, errors=[str(ex)], elapsed_seconds=round(time.time() - start_time, 4),
            )

