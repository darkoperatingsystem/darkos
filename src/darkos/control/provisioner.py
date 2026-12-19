"""Pristine Workspace Provisioning & Remote Cloning Engine.

Implements Standard 19 (Workspace Topology & Routing), Standard 22 (Strict Relative
Pathing & Portability), Standard 28 (Sovereign Node Independence), and Standard 49
(Universal Fast Python Toolchain & 'uv' Primacy).
"""

from dataclasses import dataclass, field
import os
from pathlib import Path
import subprocess
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from .toolchain import PythonToolchain
from .workspace import ECOSYSTEM_DOMAINS, REPO_ALIASES, WorkspaceTopologyMapper


@dataclass
class ProvisioningConfig:
    """Execution parameters for workspace provisioning and remote cloning."""
    target_root: Path
    github_org: str = "bsommers"
    depth: Optional[int] = None
    branch: Optional[str] = None
    dry_run: bool = False
    source_fallback: Optional[Path] = None
    setup_venv: bool = False
    force: bool = False


@dataclass
class ProvisioningReport:
    """Execution telemetry and outcome metrics for workspace provisioning."""
    total_requested: int = 0
    scaffolded_domains: List[str] = field(default_factory=list)
    cloned_remote: List[str] = field(default_factory=list)
    cloned_fallback: List[str] = field(default_factory=list)
    already_existing: List[str] = field(default_factory=list)
    failed: Dict[str, str] = field(default_factory=dict)
    venvs_created: List[str] = field(default_factory=list)
    duration_seconds: float = 0.0

    @property
    def success_count(self) -> int:
        return len(self.cloned_remote) + len(self.cloned_fallback) + len(self.already_existing)


class PristineWorkspaceProvisioner:
    """Manages non-destructive directory scaffolding, pristine remote cloning, and environment setup."""

    def __init__(self, mapper: Optional[WorkspaceTopologyMapper] = None):
        self.mapper = mapper or WorkspaceTopologyMapper()

    def scaffold(self, target_root: Path) -> List[Path]:
        """Scaffolds the 9 semantic domain directories under target_root."""
        root = target_root.resolve()
        created: List[Path] = []
        for domain in self.mapper.list_domains():
            domain_dir = root / domain
            domain_dir.mkdir(parents=True, exist_ok=True)
            created.append(domain_dir)
        return created

    def find_local_source(self, repo_name: str, source_root: Optional[Path] = None) -> Optional[Path]:
        """Searches local filesystem tree for legacy clone fallback."""
        if not source_root or not source_root.is_dir():
            return None

        canonical = self.mapper.get_canonical_name(repo_name)
        aliases = self.mapper.get_aliases(canonical)
        candidates = [repo_name, canonical] + aliases

        for c in candidates:
            # 1. Direct child
            direct = source_root / c
            if direct.is_dir() and (direct / ".git").exists():
                return direct

            # 2. 1-level deep child (e.g. source_root/grok/..., source_root/meta/...)
            try:
                for child in source_root.iterdir():
                    if child.is_dir() and not child.name.startswith("."):
                        nested = child / c
                        if nested.is_dir() and (nested / ".git").exists():
                            return nested
            except (PermissionError, OSError):
                continue

        return None

    def setup_environment(self, repo_dir: Path) -> bool:
        """Initializes hermetic .venv in provisioned repository using PythonToolchain."""
        venv_path = repo_dir / ".venv"
        if venv_path.exists():
            return True

        res = PythonToolchain.get_venv_command(venv_path)
        try:
            p = subprocess.run(
                res.command,
                cwd=str(repo_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            return p.returncode == 0
        except Exception:
            return False

    def provision_repo(self, repo_name: str, config: ProvisioningConfig) -> Tuple[str, str]:
        """Provisions a single repository into its assigned canonical domain directory.
        
        Returns: (status_code, details)
        Status codes: 'EXISTS', 'CLONED_REMOTE', 'CLONED_FALLBACK', 'DRY_RUN', 'FAILED'
        """
        domain = self.mapper.get_domain_for_repo(repo_name)
        if not domain:
            return "FAILED", f"Repository '{repo_name}' not recognized in 9-domain taxonomy"

        canonical = self.mapper.get_canonical_name(repo_name)
        target_dir = config.target_root.resolve() / domain / canonical

        if target_dir.exists() and (target_dir / ".git").exists():
            if not config.force:
                return "EXISTS", str(target_dir)

        remote_name = REPO_ALIASES.get(canonical, canonical)
        remote_url = f"https://github.com/{config.github_org}/{remote_name}.git"

        if config.dry_run:
            return "DRY_RUN", f"clone {remote_url} -> {target_dir}"

        # 1. Attempt pristine remote clone
        clone_cmd = ["git", "clone"]
        if config.depth:
            clone_cmd.extend(["--depth", str(config.depth)])
        if config.branch:
            clone_cmd.extend(["--branch", config.branch])
        clone_cmd.extend([remote_url, str(target_dir)])

        try:
            res = subprocess.run(
                clone_cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            if res.returncode == 0:
                if config.setup_venv:
                    self.setup_environment(target_dir)
                return "CLONED_REMOTE", remote_url
        except Exception as e:
            res_err = str(e)
        else:
            res_err = res.stderr.strip()

        # 2. Attempt local fallback if remote failed
        local_src = self.find_local_source(canonical, config.source_fallback)
        if local_src:
            fallback_cmd = ["git", "clone", str(local_src), str(target_dir)]
            try:
                res_fb = subprocess.run(
                    fallback_cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    check=False,
                )
                if res_fb.returncode == 0:
                    if config.setup_venv:
                        self.setup_environment(target_dir)
                    return "CLONED_FALLBACK", str(local_src)
            except Exception:
                pass

        return "FAILED", res_err or "Remote clone failed and no local fallback available"

    def provision_all(
        self,
        config: ProvisioningConfig,
        repo_names: Optional[List[str]] = None,
    ) -> ProvisioningReport:
        """Executes domain directory scaffolding and multi-repository pristine provisioning."""
        start_time = time.time()
        report = ProvisioningReport()

        # 1. Scaffold canonical domains
        scaffolded = self.scaffold(config.target_root)
        report.scaffolded_domains = [d.name for d in scaffolded]

        # 2. Determine target repos
        if repo_names:
            targets = repo_names
        else:
            targets = []
            for repos in ECOSYSTEM_DOMAINS.values():
                targets.extend(repos)

        report.total_requested = len(targets)

        # 3. Provision each repo
        for r in targets:
            status, detail = self.provision_repo(r, config)
            canonical = self.mapper.get_canonical_name(r)

            if status == "EXISTS":
                report.already_existing.append(canonical)
            elif status == "CLONED_REMOTE":
                report.cloned_remote.append(canonical)
                if config.setup_venv:
                    report.venvs_created.append(canonical)
            elif status == "CLONED_FALLBACK":
                report.cloned_fallback.append(canonical)
                if config.setup_venv:
                    report.venvs_created.append(canonical)
            elif status == "DRY_RUN":
                report.cloned_remote.append(canonical)
            elif status == "FAILED":
                report.failed[canonical] = detail

        report.duration_seconds = time.time() - start_time
        return report

    def render_report(self, report: ProvisioningReport) -> str:
        """Renders executive summary of provisioning operations."""
        lines = [
            "╔══════════════════════════════════════════════════════════════════════════════════╗",
            "║        ⚡ DARK SOFTWARE FACTORY: PRISTINE WORKSPACE PROVISIONING REPORT ⚡       ║",
            "╚══════════════════════════════════════════════════════════════════════════════════╝",
            f"  ● Domains Scaffolded: {len(report.scaffolded_domains)}/9",
            f"  ● Total Repositories Requested: {report.total_requested}",
            f"  ● Cloned from Remote: {len(report.cloned_remote)}",
            f"  ● Cloned from Local Fallback: {len(report.cloned_fallback)}",
            f"  ● Already Existing in Target: {len(report.already_existing)}",
            f"  ● Failed: {len(report.failed)}",
            f"  ● Environments (.venv) Created: {len(report.venvs_created)}",
            f"  ● Duration: {report.duration_seconds:.2f}s",
            "──────────────────────────────────────────────────────────────────────────────────",
        ]
        if report.failed:
            lines.append("❌ FAILURES:")
            for repo, err in report.failed.items():
                lines.append(f"  • {repo}: {err}")
            lines.append("──────────────────────────────────────────────────────────────────────────────────")
        return "\n".join(lines)
