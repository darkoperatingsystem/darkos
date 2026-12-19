"""Fleet Drift Wave Reconciliation Engine (Phase 56.1).

Orchestrates multi-domain drift detection, Poset semi-lattice wave decomposition,
barrier-synchronized reconciliation, and strict CRMA boundary enforcement (Standard 29).
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
import os
from pathlib import Path
import shutil
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from ..state_paths import darkos_paths
from .dispatcher import RepoTaskResult, WaveExecutionReport
from .drift import RepoDriftRecord, WorkspaceDriftDetector
from .scheduler import PosetWave, PosetWaveScheduler, WaveSchedulePlan
from .workspace import ECOSYSTEM_DOMAINS, WorkspaceTopologyMapper


class CRMAIsolationError(Exception):
    """Raised when an operation attempts to mutate files outside a repository boundary."""


class FleetDriftReconciler:
    """Audits drift and executes barrier-synchronized reconciliation across Poset waves."""

    CANONICAL_SCRIPTS = [
        "verify_factory_compliance.sh",
        "factory_status.sh",
        "hookback.sh",
    ]

    def __init__(
        self,
        mapper: Optional[WorkspaceTopologyMapper] = None,
        scheduler: Optional[PosetWaveScheduler] = None,
        ecosystem_root: Optional[Path] = None,
        source_factory_dir: Optional[Path] = None,
    ) -> None:
        self.mapper = mapper or WorkspaceTopologyMapper()
        self.scheduler = scheduler or PosetWaveScheduler(self.mapper)
        self.ecosystem_root = (ecosystem_root or darkos_paths().ecosystem_root).resolve()
        self.source_factory_dir = (
            source_factory_dir or Path(__file__).resolve().parents[3]
        ).resolve()
        self.detector = WorkspaceDriftDetector(self.mapper)

    def resolve_repo_path(self, repo_name: str, domain: Optional[str] = None) -> Path:
        """Resolves target repository path within the 9-domain ecosystem layout."""
        canonical = self.mapper.get_canonical_name(repo_name)
        dom = domain or self.mapper.get_domain_for_repo(canonical)
        if dom:
            cand = self.ecosystem_root / dom / canonical
            if cand.exists():
                return cand.resolve()
        flat = self.ecosystem_root / canonical
        if flat.exists():
            return flat.resolve()
        return (self.ecosystem_root / (dom or "unclassified") / canonical).resolve()

    @staticmethod
    def assert_crma_boundary(target_file: Path, repo_root: Path) -> Path:
        """Verifies target_file is strictly contained within repo_root jail (Standard 29)."""
        resolved_file = target_file.resolve()
        resolved_root = repo_root.resolve()
        try:
            resolved_file.relative_to(resolved_root)
        except ValueError:
            raise CRMAIsolationError(
                f"CRMA Boundary Violation: Path '{resolved_file}' escapes repository root '{resolved_root}'"
            )
        return resolved_file

    def audit_fleet_drift(
        self,
        provisioned_only: bool = True,
        domain_filter: Optional[str] = None,
    ) -> Tuple[Dict[str, RepoDriftRecord], List[str]]:
        """Audits drift across ecosystem repositories and returns drift map and drifted repos."""
        drift_map, _ = self.detector.detect_drift(
            target_root=self.ecosystem_root,
            source_root=None,
            domain_filter=domain_filter,
        )
        filtered_map: Dict[str, RepoDriftRecord] = {}
        drifted: List[str] = []

        for name, record in drift_map.items():
            if provisioned_only and not record.exists_in_target:
                continue
            filtered_map[name] = record
            if record.has_drift or self._has_script_drift(record.target_path):
                drifted.append(name)

        return filtered_map, sorted(drifted)

    def _has_script_drift(self, repo_path: Path) -> bool:
        """Checks if standard scripts are missing or empty in target repo."""
        if not repo_path.is_dir():
            return False
        scripts_dir = repo_path / "scripts"
        if not scripts_dir.is_dir():
            return True
        for s in self.CANONICAL_SCRIPTS:
            sp = scripts_dir / s
            if not sp.exists() or sp.stat().st_size == 0:
                return True
        return False

    def plan_drift_waves(
        self,
        repo_names: List[str],
        domain_filter: Optional[str] = None,
    ) -> WaveSchedulePlan:
        """Calculates topological Poset waves for given drifted repository nodes."""
        return self.scheduler.build_wave_schedule(
            repo_filter=repo_names,
            domain_filter=domain_filter,
        )

    def reconcile_repo(
        self,
        repo_name: str,
        domain: str,
        wave_index: int,
        dry_run: bool = False,
        skip_dirty: bool = True,
    ) -> RepoTaskResult:
        """Reconciles drift for a single repository under CRMA isolation."""
        t0 = time.time()
        repo_path = self.resolve_repo_path(repo_name, domain)

        if not repo_path.is_dir():
            return RepoTaskResult(
                repo_name, domain, wave_index, False, -1,
                error_message=f"Repository not found at {repo_path}",
                duration_seconds=round(time.time() - t0, 4),
            )

        # Check git cleanliness if requested
        if skip_dirty and (repo_path / ".git").exists():
            code, out = self.detector._run_git(["status", "--porcelain"], repo_path)
            if code == 0 and out.strip():
                return RepoTaskResult(
                    repo_name, domain, wave_index, True, 0,
                    stdout=f"Skipped reconcile for dirty repository ({len(out.splitlines())} modified files)",
                    skipped=True,
                    duration_seconds=round(time.time() - t0, 4),
                )

        target_scripts = repo_path / "scripts"
        src_scripts = self.source_factory_dir / "scripts"
        updated_count = 0

        for script_name in self.CANONICAL_SCRIPTS:
            src_file = src_scripts / script_name
            if not src_file.exists():
                continue
            dst_file = target_scripts / script_name
            self.assert_crma_boundary(dst_file, repo_path)

            if dry_run:
                updated_count += 1
                continue

            target_scripts.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_file, dst_file)
            try:
                dst_file.chmod(dst_file.stat().st_mode | 0o755)
            except OSError:
                pass
            updated_count += 1

        action_desc = "Would reconcile" if dry_run else "Reconciled"
        return RepoTaskResult(
            repo_name=repo_name,
            domain=domain,
            wave_index=wave_index,
            success=True,
            return_code=0,
            stdout=f"{action_desc} {updated_count} canonical scripts in {repo_path.name}",
            duration_seconds=round(time.time() - t0, 4),
        )

    def reconcile_all_waves(
        self,
        plan: WaveSchedulePlan,
        dry_run: bool = False,
        fail_fast: bool = True,
        skip_dirty: bool = True,
        max_concurrency: int = 4,
    ) -> WaveExecutionReport:
        """Executes barrier-synchronized wave reconciliation across all plan waves."""
        t_start = time.time()
        report = WaveExecutionReport(
            task_name="drift_wave_reconciliation",
            total_waves=plan.total_waves,
            waves_executed=0,
            total_repos=plan.total_repos,
            succeeded_count=0,
            failed_count=0,
            skipped_count=0,
        )

        for wave in plan.waves:
            wave_results: List[RepoTaskResult] = []
            with ThreadPoolExecutor(max_workers=min(max_concurrency, max(1, len(wave.repo_names)))) as pool:
                futures = {
                    pool.submit(
                        self.reconcile_repo,
                        repo_name=repo,
                        domain=self.mapper.get_domain_for_repo(repo) or "unclassified",
                        wave_index=wave.wave_index,
                        dry_run=dry_run,
                        skip_dirty=skip_dirty,
                    ): repo
                    for repo in wave.repo_names
                }
                for fut in as_completed(futures):
                    res = fut.result()
                    wave_results.append(res)
                    if res.skipped:
                        report.skipped_count += 1
                    elif res.success:
                        report.succeeded_count += 1
                    else:
                        report.failed_count += 1

            report.results.extend(wave_results)
            report.waves_executed += 1

            # Inter-Wave Barrier Gating: Check fail-fast condition
            failed_in_wave = [r for r in wave_results if not r.success and not r.skipped]
            if failed_in_wave and fail_fast:
                report.aborted_early = True
                failed_names = ", ".join(r.repo_name for r in failed_in_wave)
                report.abort_reason = (
                    f"Wave {wave.wave_index} barrier violation: failure on [{failed_names}]. "
                    f"Aborting subsequent waves."
                )
                break

        report.duration_seconds = round(time.time() - t_start, 4)
        return report
