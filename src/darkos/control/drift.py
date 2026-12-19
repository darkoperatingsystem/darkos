"""Workspace Drift Detection & Multi-Node Audit Engine.

Implements Standard 19 (Workspace Topology & Routing), Standard 22 (Strict Relative
Pathing & Portability), Standard 28 (Sovereign Node Independence), Standard 31
(Cross-Repository Boundary Isolation & Tiered Mutation Authority), and Standard 38
(Continuous Introspection & Entropy Mitigation).
"""

from dataclasses import dataclass, field
import os
from pathlib import Path
import subprocess
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from .workspace import (
    ECOSYSTEM_DOMAINS,
    REPO_ALIASES,
    REPO_POSET_TIERS,
    WorkspaceTopologyMapper,
)


@dataclass
class RepoDriftRecord:
    """Status snapshot and drift telemetry for an individual repository."""
    repo_name: str
    domain: str
    target_path: Path
    exists_in_target: bool = False
    source_path: Optional[Path] = None
    exists_in_source: bool = False
    uncommitted_changes: List[str] = field(default_factory=list)
    untracked_env_files: List[str] = field(default_factory=list)
    unpushed_commits: int = 0
    head_match: Optional[bool] = None
    target_head: Optional[str] = None
    source_head: Optional[str] = None
    poset_tier: int = 50

    @property
    def has_drift(self) -> bool:
        """Returns True if any divergence, dirty state, or unpushed work is present."""
        if not self.exists_in_target and self.exists_in_source:
            return True
        if self.uncommitted_changes:
            return True
        if self.unpushed_commits > 0:
            return True
        if self.untracked_env_files:
            return True
        if self.head_match is False:
            return True
        return False


@dataclass
class WorkspaceDriftSummary:
    """Aggregated drift metrics and orphan repository telemetry across ecosystem."""
    total_taxonomy: int = 0
    in_target: int = 0
    in_source: int = 0
    missing_target: int = 0
    with_uncommitted: int = 0
    with_unpushed: int = 0
    with_env: int = 0
    head_mismatches: int = 0
    orphan_count: int = 0
    orphans: List[str] = field(default_factory=list)
    clean_count: int = 0
    duration_seconds: float = 0.0

    @property
    def drift_detected(self) -> bool:
        return (
            self.missing_target > 0
            or self.with_uncommitted > 0
            or self.with_unpushed > 0
            or self.with_env > 0
            or self.head_mismatches > 0
            or self.orphan_count > 0
        )


class WorkspaceDriftDetector:
    """Audits drift, uncommitted files, unpushed commits, secrets, and orphan repos."""

    def __init__(self, mapper: Optional[WorkspaceTopologyMapper] = None):
        self.mapper = mapper or WorkspaceTopologyMapper()

    @staticmethod
    def _run_git(cmd: List[str], cwd: Path) -> Tuple[int, str]:
        """Safely executes git command and returns exit code and output."""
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

    def find_repo_in_source(self, repo_name: str, source_root: Optional[Path]) -> Optional[Path]:
        """Locates repository within legacy directory tree (shallow search)."""
        if not source_root or not source_root.is_dir():
            return None

        canonical = self.mapper.get_canonical_name(repo_name)
        aliases = self.mapper.get_aliases(canonical)
        candidates = [repo_name, canonical] + aliases

        for c in candidates:
            # 1. Direct match: source_root/<candidate>
            direct = source_root / c
            if direct.is_dir() and (direct / ".git").exists():
                return direct

            # 2. Sub-folder search (1 level down, e.g. source_root/grok/..., source_root/meta/...)
            try:
                for child in source_root.iterdir():
                    if child.is_dir() and not child.name.startswith("."):
                        nested = child / c
                        if nested.is_dir() and (nested / ".git").exists():
                            return nested
            except (PermissionError, OSError):
                continue

        return None

    def audit_repo_state(
        self,
        repo_name: str,
        domain: str,
        target_root: Path,
        source_root: Optional[Path],
    ) -> RepoDriftRecord:
        """Audits drift and git status for a specific repository."""
        canonical = self.mapper.get_canonical_name(repo_name)
        target_path = target_root.resolve() / domain / canonical
        source_path = self.find_repo_in_source(canonical, source_root)

        record = RepoDriftRecord(
            repo_name=canonical,
            domain=domain,
            target_path=target_path,
            exists_in_target=target_path.is_dir() and (target_path / ".git").exists(),
            source_path=source_path,
            exists_in_source=source_path is not None,
            poset_tier=self.mapper.get_poset_tier(canonical),
        )

        # Inspect target HEAD if present
        if record.exists_in_target:
            code, out = self._run_git(["rev-parse", "HEAD"], target_path)
            if code == 0:
                record.target_head = out

        # Inspect source repository if present
        if record.exists_in_source and record.source_path:
            # 1. Uncommitted local modifications
            code, out = self._run_git(["status", "--porcelain"], record.source_path)
            if code == 0 and out:
                record.uncommitted_changes = [line for line in out.splitlines() if line]

            # 2. Unpushed commits
            code, out = self._run_git(["log", "@{u}..HEAD", "--oneline"], record.source_path)
            if code == 0 and out:
                record.unpushed_commits = len(out.splitlines())

            # 3. Untracked .env files
            try:
                for p in record.source_path.glob(".env*"):
                    if p.is_file():
                        record.untracked_env_files.append(p.name)
            except Exception:
                pass

            # 4. Source HEAD
            code, out = self._run_git(["rev-parse", "HEAD"], record.source_path)
            if code == 0:
                record.source_head = out

            # 5. HEAD match evaluation
            if record.target_head and record.source_head:
                record.head_match = (record.target_head == record.source_head)

        return record

    def discover_orphans(self, source_root: Optional[Path]) -> List[str]:
        """Finds repositories in source_root that are not registered in the 9-domain taxonomy."""
        if not source_root or not source_root.is_dir():
            return []

        orphans: List[str] = []
        # Check direct and 1-level nested directories
        candidates: List[Path] = []
        try:
            for child in source_root.iterdir():
                if child.is_dir() and not child.name.startswith("."):
                    if (child / ".git").exists():
                        candidates.append(child)
                    else:
                        for sub in child.iterdir():
                            if sub.is_dir() and not sub.name.startswith(".") and (sub / ".git").exists():
                                candidates.append(sub)
        except (PermissionError, OSError):
            pass

        for p in candidates:
            if not self.mapper.get_domain_for_repo(p.name):
                orphans.append(p.name)

        return sorted(list(set(orphans)))

    def detect_drift(
        self,
        target_root: Path,
        source_root: Optional[Path] = None,
        domain_filter: Optional[str] = None,
    ) -> Tuple[Dict[str, RepoDriftRecord], WorkspaceDriftSummary]:
        """Audits drift across all taxonomy repositories and discovers orphan nodes."""
        start_time = time.time()
        drift_map: Dict[str, RepoDriftRecord] = {}

        domains_to_scan = (
            {domain_filter: ECOSYSTEM_DOMAINS[domain_filter]}
            if domain_filter and domain_filter in ECOSYSTEM_DOMAINS
            else ECOSYSTEM_DOMAINS
        )

        for domain, repos in domains_to_scan.items():
            for r in repos:
                record = self.audit_repo_state(
                    repo_name=r,
                    domain=domain,
                    target_root=target_root,
                    source_root=source_root,
                )
                drift_map[record.repo_name] = record

        orphans = self.discover_orphans(source_root)
        duration = time.time() - start_time

        # Calculate summary metrics
        total = len(drift_map)
        in_target = sum(1 for s in drift_map.values() if s.exists_in_target)
        in_source = sum(1 for s in drift_map.values() if s.exists_in_source)
        missing_target = sum(1 for s in drift_map.values() if not s.exists_in_target and s.exists_in_source)
        with_uncommitted = sum(1 for s in drift_map.values() if s.uncommitted_changes)
        with_unpushed = sum(1 for s in drift_map.values() if s.unpushed_commits > 0)
        with_env = sum(1 for s in drift_map.values() if s.untracked_env_files)
        head_mismatches = sum(1 for s in drift_map.values() if s.head_match is False)
        clean = sum(1 for s in drift_map.values() if not s.has_drift)

        summary = WorkspaceDriftSummary(
            total_taxonomy=total,
            in_target=in_target,
            in_source=in_source,
            missing_target=missing_target,
            with_uncommitted=with_uncommitted,
            with_unpushed=with_unpushed,
            with_env=with_env,
            head_mismatches=head_mismatches,
            orphan_count=len(orphans),
            orphans=orphans,
            clean_count=clean,
            duration_seconds=duration,
        )

        return drift_map, summary

    def render_drift_report(
        self,
        drift_map: Dict[str, RepoDriftRecord],
        summary: WorkspaceDriftSummary,
        target_root: Path,
        source_root: Optional[Path],
        summary_only: bool = False,
    ) -> str:
        """Renders executive summary and ANSI formatted tabular report."""
        lines = [
            "╔══════════════════════════════════════════════════════════════════════════════════╗",
            "║        ⚡ DARK SOFTWARE FACTORY: WORKSPACE TOPOLOGY & DRIFT REPORT ⚡           ║",
            "╚══════════════════════════════════════════════════════════════════════════════════╝",
            f"Target Root: {target_root.resolve()}",
            f"Source Root: {source_root.resolve() if source_root else 'None'}",
            "",
            "📊 SUMMARY METRICS:",
            f"  ● Total Taxonomy Repositories: {summary.total_taxonomy}",
            f"  ● Provisioned in Target Root: {summary.in_target}/{summary.total_taxonomy}",
            f"  ● Missing in Target (Exist in Source): {summary.missing_target}",
            f"  ● Clean Repositories: {summary.clean_count}/{summary.total_taxonomy}",
            f"  ● Repos with Uncommitted Changes: {summary.with_uncommitted}",
            f"  ● Repos with Unpushed Commits: {summary.with_unpushed}",
            f"  ● Repos with Untracked .env Files: {summary.with_env}",
            f"  ● Repos with HEAD SHA Mismatches: {summary.head_mismatches}",
            f"  ● Unmanaged Orphan Repositories in Source: {summary.orphan_count}",
            f"  ● Audit Duration: {summary.duration_seconds:.2f}s",
        ]

        if summary.orphans:
            lines.append(f"  ● Orphan Nodes: {', '.join(summary.orphans)}")

        if summary_only:
            lines.append("──────────────────────────────────────────────────────────────────────────────────")
            return "\n".join(lines)

        lines.extend([
            "",
            "──────────────────────────────────────────────────────────────────────────────────",
            f"{'DOMAIN / REPOSITORY':<40} | {'TARGET':<8} | {'SOURCE':<8} | {'DRIFT FLAGS'}",
            "──────────────────────────────────────────────────────────────────────────────────",
        ])

        for domain, repos in ECOSYSTEM_DOMAINS.items():
            domain_records = [drift_map[r] for r in repos if r in drift_map]
            if not domain_records:
                continue

            lines.append(f"📁 {domain}/")
            for st in domain_records:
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
                lines.append(f"  {st.repo_name:<38} | {t_flag:<8} | {s_flag:<8} | {flag_str}")

        lines.append("──────────────────────────────────────────────────────────────────────────────────")
        return "\n".join(lines)
