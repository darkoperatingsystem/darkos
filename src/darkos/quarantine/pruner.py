"""Quarantine candidate eviction and retention pruning engine (Standard 50)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
from typing import Any, Dict, List, Optional, Set, Tuple

from ..state_paths import darkos_paths
from .models import (
    PrunePolicy,
    PruneRecord,
    PruneSummary,
    StorageCategory,
)
from .tracker import _safe_directory_stat


class QuarantinePruner:
    """Evaluates quarantine workspaces against retention policies and executes safe pruning."""

    DEFAULT_QUARANTINE_DIR = darkos_paths().quarantine

    def __init__(self, quarantine_dir: Optional[Path | str] = None) -> None:
        self.quarantine_dir = (
            Path(quarantine_dir).resolve()
            if quarantine_dir
            else self.DEFAULT_QUARANTINE_DIR.resolve()
        )

    def prune(self, policy: Optional[PrunePolicy] = None) -> PruneSummary:
        """Executes pruning pass across quarantine candidates adhering to the given policy."""
        p = policy or PrunePolicy()
        summary = PruneSummary(dry_run=p.dry_run)

        if not self.quarantine_dir.exists() or not self.quarantine_dir.is_dir():
            return summary

        manifest_entries = self._load_manifest_entries()
        candidates: List[Tuple[Path, str, Optional[str], str]] = []  # (path, cat, grade, reason)

        # 1. Inspect raw crawl directories (e.g. bsommers/*)
        for user_entry in sorted(self.quarantine_dir.iterdir(), key=lambda x: x.name):
            if not user_entry.is_dir():
                continue
            name = user_entry.name
            if name in ("admitted", "archives", "remediation_scratch", "scratch") or name.startswith("."):
                continue

            for repo_entry in sorted(user_entry.iterdir(), key=lambda x: x.name):
                if repo_entry.is_dir():
                    summary.total_candidates += 1
                    match = self._evaluate_candidate(repo_entry, StorageCategory.RAW_CRAWLS, p, manifest_entries)
                    if match:
                        candidates.append(match)

        # 2. Inspect scratch directories
        if p.prune_scratch:
            for scratch_name in ("remediation_scratch", "scratch"):
                s_dir = self.quarantine_dir / scratch_name
                if s_dir.exists() and s_dir.is_dir():
                    for item in s_dir.iterdir():
                        if item.is_dir():
                            summary.total_candidates += 1
                            candidates.append((item, StorageCategory.SCRATCH, None, "REMEDIATION_SCRATCH"))

        # 3. Inspect admitted partitions (protected unless force_admitted)
        admitted_dir = self.quarantine_dir / "admitted"
        if admitted_dir.exists() and admitted_dir.is_dir():
            for domain_dir in admitted_dir.iterdir():
                if domain_dir.is_dir():
                    for repo_dir in domain_dir.iterdir():
                        if repo_dir.is_dir():
                            summary.total_candidates += 1
                            if p.force_admitted:
                                match = self._evaluate_candidate(repo_dir, StorageCategory.ADMITTED, p, manifest_entries)
                                if match:
                                    candidates.append(match)

        # 4. Execute pruning with containment assertion (Inv-Relative-Containment-62)
        for path, cat, grade, reason in candidates:
            # Inv-Relative-Containment-62: Must be contained within quarantine_dir
            if not path.resolve().is_relative_to(self.quarantine_dir.resolve()):
                continue

            b_count, f_count = _safe_directory_stat(path)
            was_pruned = False

            if not p.dry_run:
                try:
                    shutil.rmtree(path)
                    was_pruned = True
                    # Clean up empty parent if it became empty
                    parent = path.parent
                    if parent != self.quarantine_dir and not any(parent.iterdir()):
                        parent.rmdir()
                except (OSError, PermissionError):
                    continue
            else:
                was_pruned = False

            summary.total_pruned += 1
            summary.total_bytes_reclaimed += b_count
            summary.total_files_removed += f_count
            summary.records.append(
                PruneRecord(
                    name=path.name,
                    path=path,
                    category=cat,
                    grade=grade,
                    reason=reason,
                    bytes_reclaimed=b_count,
                    files_removed=f_count,
                    pruned=was_pruned,
                )
            )

        return summary

    def _evaluate_candidate(
        self,
        repo_path: Path,
        category: str,
        policy: PrunePolicy,
        manifest_entries: Set[str],
    ) -> Optional[Tuple[Path, str, Optional[str], str]]:
        """Evaluates a repository against pruning policy triggers."""
        grade = self._read_scorecard_grade(repo_path)

        # Trigger 1: Grade eviction
        if policy.evict_grades and grade and grade.upper() in [g.upper() for g in policy.evict_grades]:
            return (repo_path, category, grade, f"REJECTED_GRADE_{grade.upper()}")

        # Trigger 2: TTL age eviction
        if policy.older_than_days is not None:
            try:
                mtime = repo_path.stat().st_mtime
                age_days = (datetime.now(timezone.utc).timestamp() - mtime) / 86400.0
                if age_days > policy.older_than_days:
                    return (repo_path, category, grade, f"EXPIRED_TTL_{int(age_days)}D")
            except OSError:
                pass

        # Trigger 3: Orphan pruning
        if policy.prune_orphans and repo_path.name not in manifest_entries:
            return (repo_path, category, grade, "ORPHAN_WORKSPACE")

        return None

    def _read_scorecard_grade(self, repo_path: Path) -> Optional[str]:
        """Reads grade from .darkos_scorecard.json or scorecard.json."""
        for sc_name in (".darkos_scorecard.json", "scorecard.json"):
            sc_file = repo_path / sc_name
            if sc_file.exists():
                try:
                    data = json.loads(sc_file.read_text(encoding="utf-8"))
                    return data.get("grade")
                except (OSError, json.JSONDecodeError):
                    pass
        return None

    def _load_manifest_entries(self) -> Set[str]:
        """Loads known repository names from quarantine or admission manifests."""
        entries: Set[str] = set()
        for m_name in ("quarantine_manifest.json", "admitted/admitted_fleet.json"):
            m_path = self.quarantine_dir / m_name
            if m_path.exists():
                try:
                    data = json.loads(m_path.read_text(encoding="utf-8"))
                    if isinstance(data, list):
                        for item in data:
                            if isinstance(item, dict) and "name" in item:
                                entries.add(item["name"])
                    elif isinstance(data, dict):
                        for rec in data.get("records", []):
                            if isinstance(rec, dict) and "repo_name" in rec:
                                entries.add(rec["repo_name"])
                except (OSError, json.JSONDecodeError):
                    pass
        return entries
