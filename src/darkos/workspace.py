"""Workspace Topology & Drift Reconciliation Engine for DarkOS.

Implements Standard 18 (Workspace Topology & Routing) and the 9-Domain Semantic
Ecosystem Migration plan. Provides non-destructive scaffolding, pristine remote
cloning, drift detection between legacy and ecosystem roots, and periodic sync.
"""

import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .state_paths import darkos_paths
from .control.drift import (
    RepoDriftRecord,
    WorkspaceDriftDetector,
    WorkspaceDriftSummary,
)
from .control.provisioner import (
    PristineWorkspaceProvisioner,
    ProvisioningConfig,
    ProvisioningReport,
)
from .control.workspace import (
    DOMAIN_DESCRIPTIONS,
    ECOSYSTEM_DOMAINS,
    REPO_ALIASES,
    REPO_POSET_TIERS,
    DomainMapping,
    RepoNodeCoordinate,
    WorkspaceTopologyMapper,
)

# Backward-compatibility alias
RepoDriftStatus = RepoDriftRecord


class WorkspaceManager:
    """Manages workspace scaffolding, remote cloning, and periodic drift detection."""

    def __init__(
        self,
        ecosystem_root: Optional[Path] = None,
        legacy_source_root: Optional[Path] = None,
        github_org: str = "bsommers",
    ):
        self.ecosystem_root = (ecosystem_root or darkos_paths().ecosystem_root).resolve()
        self.legacy_source_root = (legacy_source_root or Path.home() / "src").resolve()
        self.github_org = github_org
        self.mapper = WorkspaceTopologyMapper()

    @staticmethod
    def get_canonical_domain(repo_name: str) -> Optional[str]:
        """Returns the semantic domain name for a given repository."""
        return WorkspaceTopologyMapper.get_domain_for_repo(repo_name)

    def scaffold(self, target_root: Optional[Path] = None) -> List[Path]:
        """Scaffolds the 9 semantic domain directories under target_root."""
        root = (target_root or self.ecosystem_root).resolve()
        created: List[Path] = []
        for domain in ECOSYSTEM_DOMAINS.keys():
            domain_dir = root / domain
            domain_dir.mkdir(parents=True, exist_ok=True)
            created.append(domain_dir)
        return created

    def find_repo_in_source(self, repo_name: str, source_root: Optional[Path] = None) -> Optional[Path]:
        """Locates repository within legacy directory tree (shallow search)."""
        root = (source_root or self.legacy_source_root).resolve()
        if not root.is_dir():
            return None

        candidates = [repo_name]
        if repo_name in REPO_ALIASES:
            candidates.append(REPO_ALIASES[repo_name])

        for c in candidates:
            # 1. Direct match: root/<candidate>
            direct = root / c
            if direct.is_dir() and (direct / ".git").exists():
                return direct

            # 2. Sub-folder search (1 level down, e.g. root/grok/<candidate>, root/meta/<candidate>)
            for child in root.iterdir():
                if child.is_dir() and not child.name.startswith("."):
                    nested = child / c
                    if nested.is_dir() and (nested / ".git").exists():
                        return nested

        return None

    @staticmethod
    def _run_git(cmd: List[str], cwd: Path) -> Tuple[int, str]:
        """Executes a git command safely and returns code and output."""
        try:
            res = subprocess.run(
                ["git"] + cmd,
                cwd=str(cwd),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            return res.returncode, res.stdout.strip()
        except Exception as e:
            return -1, str(e)

    def audit_repo_state(
        self,
        repo_name: str,
        domain: str,
        target_root: Optional[Path] = None,
        source_root: Optional[Path] = None,
    ) -> RepoDriftStatus:
        """Audits drift and git status for a specific repository."""
        t_root = (target_root or self.ecosystem_root).resolve()
        target_path = t_root / domain / repo_name
        source_path = self.find_repo_in_source(repo_name, source_root)

        status = RepoDriftStatus(
            repo_name=repo_name,
            domain=domain,
            target_path=target_path,
            exists_in_target=target_path.is_dir() and (target_path / ".git").exists(),
            source_path=source_path,
            exists_in_source=source_path is not None,
        )

        # Inspect target HEAD if present
        if status.exists_in_target:
            code, out = self._run_git(["rev-parse", "HEAD"], target_path)
            if code == 0:
                status.target_head = out

        # Inspect legacy source if present
        if status.exists_in_source and status.source_path:
            # Check uncommitted changes
            code, out = self._run_git(["status", "--porcelain"], status.source_path)
            if code == 0 and out:
                status.uncommitted_changes = [line for line in out.splitlines() if line]

            # Check unpushed commits
            code, out = self._run_git(["log", "@{u}..HEAD", "--oneline"], status.source_path)
            if code == 0 and out:
                status.unpushed_commits = len(out.splitlines())

            # Check untracked .env files
            try:
                for p in status.source_path.glob(".env*"):
                    if p.is_file():
                        status.untracked_env_files.append(p.name)
            except Exception:
                pass

            # Check source HEAD
            code, out = self._run_git(["rev-parse", "HEAD"], status.source_path)
            if code == 0:
                status.source_head = out

            if status.target_head and status.source_head:
                status.head_match = (status.target_head == status.source_head)

        return status

    def detect_drift(
        self,
        target_root: Optional[Path] = None,
        source_root: Optional[Path] = None,
    ) -> Dict[str, RepoDriftStatus]:
        """Audits drift across all 65 repositories in the 9-domain taxonomy."""
        drift_map: Dict[str, RepoDriftStatus] = {}
        for domain, repos in ECOSYSTEM_DOMAINS.items():
            for r in repos:
                drift_map[r] = self.audit_repo_state(
                    repo_name=r,
                    domain=domain,
                    target_root=target_root,
                    source_root=source_root,
                )
        return drift_map

    def clone_pristine(
        self,
        repo_names: Optional[List[str]] = None,
        target_root: Optional[Path] = None,
        source_fallback: Optional[Path] = None,
        dry_run: bool = False,
    ) -> Dict[str, str]:
        """Clones pristine repositories from GitHub remotes into canonical domain roots."""
        root = (target_root or self.ecosystem_root).resolve()
        self.scaffold(root)

        results: Dict[str, str] = {}
        repos_to_process: List[Tuple[str, str]] = []

        if repo_names:
            for name in repo_names:
                domain = self.get_canonical_domain(name)
                if domain:
                    repos_to_process.append((name, domain))
        else:
            for domain, r_list in ECOSYSTEM_DOMAINS.items():
                for r in r_list:
                    repos_to_process.append((r, domain))

        for repo_name, domain in repos_to_process:
            target_dir = root / domain / repo_name
            if target_dir.exists() and (target_dir / ".git").exists():
                results[repo_name] = "EXISTS"
                continue

            remote_name = REPO_ALIASES.get(repo_name, repo_name)
            remote_url = f"https://github.com/{self.github_org}/{remote_name}.git"

            if dry_run:
                results[repo_name] = f"DRY_RUN: clone {remote_url} -> {target_dir}"
                continue

            # 1. Attempt remote clone
            res = subprocess.run(
                ["git", "clone", remote_url, str(target_dir)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=False,
            )
            if res.returncode == 0:
                results[repo_name] = "CLONED_REMOTE"
                continue

            # 2. Fallback to local source clone if remote failed
            local_src = self.find_repo_in_source(repo_name, source_fallback)
            if local_src:
                res_local = subprocess.run(
                    ["git", "clone", str(local_src), str(target_dir)],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    check=False,
                )
                if res_local.returncode == 0:
                    results[repo_name] = f"CLONED_LOCAL_FALLBACK ({local_src.name})"
                    continue

            results[repo_name] = f"FAILED: {res.stderr.strip()}"

        return results

    def render_drift_report(self, drift_map: Dict[str, RepoDriftStatus]) -> str:
        """Renders an executive summary and tabular drift report."""
        total = len(drift_map)
        in_target = sum(1 for s in drift_map.values() if s.exists_in_target)
        missing_target = sum(1 for s in drift_map.values() if not s.exists_in_target and s.exists_in_source)
        with_uncommitted = sum(1 for s in drift_map.values() if s.uncommitted_changes)
        with_unpushed = sum(1 for s in drift_map.values() if s.unpushed_commits > 0)
        with_env = sum(1 for s in drift_map.values() if s.untracked_env_files)

        lines = [
            "╔══════════════════════════════════════════════════════════════════════════════════╗",
            "║        ⚡ DARK SOFTWARE FACTORY: WORKSPACE TOPOLOGY & DRIFT REPORT ⚡           ║",
            "╚══════════════════════════════════════════════════════════════════════════════════╝",
            f"Target Root: {self.ecosystem_root}",
            f"Source Root: {self.legacy_source_root}",
            "",
            "📊 SUMMARY METRICS:",
            f"  ● Total Taxonomy Repositories: {total}",
            f"  ● Provisioned in Target Root: {in_target}/{total}",
            f"  ● Missing in Target (Exist in Source): {missing_target}",
            f"  ● Source Repos with Uncommitted Changes: {with_uncommitted}",
            f"  ● Source Repos with Unpushed Commits: {with_unpushed}",
            f"  ● Source Repos with Untracked .env Files: {with_env}",
            "",
            "──────────────────────────────────────────────────────────────────────────────────",
            f"{'DOMAIN / REPOSITORY':<40} | {'TARGET':<8} | {'SOURCE':<8} | {'DRIFT FLAGS'}",
            "──────────────────────────────────────────────────────────────────────────────────",
        ]

        for domain, repos in ECOSYSTEM_DOMAINS.items():
            lines.append(f"📁 {domain}/")
            for r in repos:
                st = drift_map.get(r)
                if not st:
                    continue

                t_flag = "✅ YES" if st.exists_in_target else "❌ NO"
                s_flag = "YES" if st.exists_in_source else "NO"

                flags = []
                if st.uncommitted_changes:
                    flags.append(f"⚠️ {len(st.uncommitted_changes)} dirty files")
                if st.unpushed_commits > 0:
                    flags.append(f"⬆️ {st.unpushed_commits} unpushed")
                if st.untracked_env_files:
                    flags.append(f"🔑 env: {','.join(st.untracked_env_files)}")
                if st.head_match is False:
                    flags.append("🔄 HEAD mismatch")
                if not st.exists_in_target and st.exists_in_source:
                    flags.append("📥 Needs clone")

                flag_str = " | ".join(flags) if flags else "✅ Clean"
                lines.append(f"  {r:<38} | {t_flag:<8} | {s_flag:<8} | {flag_str}")

        lines.append("──────────────────────────────────────────────────────────────────────────────────")
        return "\n".join(lines)
