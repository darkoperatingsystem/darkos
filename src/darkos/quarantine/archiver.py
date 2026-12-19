"""Quarantine cold archive compression, integrity verification, and restoration engine (Standard 50)."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import tarfile
from typing import Any, Dict, List, Optional

from ..state_paths import darkos_paths
from .archive_models import ArchiveRecord, ArchiveSecurityError, ArchiveSummary
from .tracker import _safe_directory_stat


class QuarantineArchiver:
    """Manages cold compression of repositories into tar.gz archives and on-demand unpacking."""

    DEFAULT_QUARANTINE_DIR = darkos_paths().quarantine

    def __init__(self, quarantine_dir: Optional[Path | str] = None) -> None:
        self.quarantine_dir = (
            Path(quarantine_dir).resolve()
            if quarantine_dir
            else self.DEFAULT_QUARANTINE_DIR.resolve()
        )
        self.archives_dir = self.quarantine_dir / "archives"

    def archive_repo(
        self,
        repo_path: Path | str,
        domain: Optional[str] = None,
        remove_source: bool = True,
        dry_run: bool = False,
    ) -> ArchiveRecord:
        """Compresses a repository into a verified cold tar.gz archive (Inv-Archive-Integrity-62)."""
        src = Path(repo_path).resolve()
        if not src.exists() or not src.is_dir():
            raise FileNotFoundError(f"Source repository does not exist: {src}")

        repo_name = src.name
        dom = domain or self._detect_domain(src)
        target_archive = self.archives_dir / dom / f"{repo_name}.tar.gz"
        now_str = datetime.now(timezone.utc).isoformat()

        u_bytes, u_files = _safe_directory_stat(src)

        if dry_run:
            sim_compressed = int(u_bytes * 0.3)  # Estimate 70% compression
            return ArchiveRecord(
                repo_name=repo_name,
                domain=dom,
                archive_path=target_archive,
                source_path=src,
                uncompressed_bytes=u_bytes,
                compressed_bytes=sim_compressed,
                sha256="SIMULATED_HASH",
                source_removed=False,
                created_at=now_str,
                status="SIMULATED",
            )

        # 1. Create tar.gz archive
        target_archive.parent.mkdir(parents=True, exist_ok=True)
        try:
            with tarfile.open(target_archive, "w:gz") as tar:
                tar.add(src, arcname=repo_name)
        except Exception as e:
            if target_archive.exists():
                target_archive.unlink()
            raise RuntimeError(f"Failed to create archive {target_archive}: {e}")

        # 2. Verify archive readability & calculate SHA-256 (Inv-Archive-Integrity-62)
        try:
            hasher = hashlib.sha256()
            with open(target_archive, "rb") as f:
                while chunk := f.read(65536):
                    hasher.update(chunk)
            sha256_hash = hasher.hexdigest()

            # Verify readability of members
            with tarfile.open(target_archive, "r:gz") as tar:
                members = tar.getmembers()
                if not members:
                    raise ValueError("Archive is empty")
        except Exception as e:
            if target_archive.exists():
                target_archive.unlink()
            raise RuntimeError(f"Archive integrity verification failed for {target_archive}: {e}")

        c_bytes = target_archive.stat().st_size
        source_removed = False

        # 3. Safe deletion of source directory post-verification
        if remove_source:
            shutil.rmtree(src)
            source_removed = True
            # Clean up empty parent directory if applicable
            parent = src.parent
            if parent != self.quarantine_dir and not any(parent.iterdir()):
                parent.rmdir()

        return ArchiveRecord(
            repo_name=repo_name,
            domain=dom,
            archive_path=target_archive,
            source_path=src,
            uncompressed_bytes=u_bytes,
            compressed_bytes=c_bytes,
            sha256=sha256_hash,
            source_removed=source_removed,
            created_at=now_str,
            status="SUCCESS",
        )

    def archive_admitted(
        self,
        domain: Optional[str] = None,
        remove_source: bool = True,
        dry_run: bool = False,
    ) -> ArchiveSummary:
        """Batch-compresses admitted repositories across domain partitions."""
        summary = ArchiveSummary(dry_run=dry_run)
        admitted_root = self.quarantine_dir / "admitted"
        if not admitted_root.exists() or not admitted_root.is_dir():
            return summary

        domain_dirs = (
            [admitted_root / domain]
            if domain and (admitted_root / domain).is_dir()
            else sorted([d for d in admitted_root.iterdir() if d.is_dir()], key=lambda x: x.name)
        )

        for d_dir in domain_dirs:
            dom_name = d_dir.name
            for repo_dir in sorted([r for r in d_dir.iterdir() if r.is_dir()], key=lambda x: x.name):
                record = self.archive_repo(
                    repo_path=repo_dir,
                    domain=dom_name,
                    remove_source=remove_source,
                    dry_run=dry_run,
                )
                summary.total_archives += 1
                summary.total_uncompressed_bytes += record.uncompressed_bytes
                summary.total_compressed_bytes += record.compressed_bytes
                summary.records.append(record)

        return summary

    def unpack_repo(
        self,
        archive_path: Path | str,
        target_dir: Optional[Path | str] = None,
        dry_run: bool = False,
    ) -> Path:
        """Safely unpacks a cold archive, rejecting path traversal attacks (Inv-Archive-Traversal-62)."""
        arc = Path(archive_path).resolve()
        if not arc.exists() or not arc.is_file():
            raise FileNotFoundError(f"Archive file does not exist: {arc}")

        dest = (
            Path(target_dir).resolve()
            if target_dir
            else self.quarantine_dir / "restored"
        )

        if dry_run:
            return dest

        dest.mkdir(parents=True, exist_ok=True)

        with tarfile.open(arc, "r:gz") as tar:
            # Inv-Archive-Traversal-62: Security check against Tar Slip attacks
            for member in tar.getmembers():
                p = Path(member.name)
                if p.is_absolute() or ".." in p.parts:
                    raise ArchiveSecurityError(f"Malicious archive member with path traversal detected: {member.name}")

            if hasattr(tarfile, "data_filter"):
                tar.extractall(dest, filter="data")
            else:
                tar.extractall(dest)

        return dest

    def _detect_domain(self, repo_path: Path) -> str:
        """Infers taxonomy domain from scorecard or parent directory."""
        for sc_name in (".darkos_scorecard.json", "scorecard.json"):
            sc_file = repo_path / sc_name
            if sc_file.exists():
                try:
                    data = json.loads(sc_file.read_text(encoding="utf-8"))
                    dom = data.get("recommended_taxonomy") or data.get("taxonomy_domain")
                    if dom:
                        return dom
                except Exception:
                    pass
        parent = repo_path.parent
        if parent != self.quarantine_dir and parent.name not in ("admitted", "archives"):
            return parent.name
        return "general-engineering"
