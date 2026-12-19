"""Isolated quarantine workspace manager enforcing non-executable staging (Standard 50)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import stat
import subprocess
from typing import Dict, List, Optional, Tuple

from ..state_paths import darkos_paths
from .models import QuarantineEntry, QuarantineStatus, RepoMetadata


class QuarantineWorkspace:
    """Manages an isolated filesystem quarantine boundary for untrusted repositories."""

    DEFAULT_QUARANTINE_DIR = darkos_paths().quarantine

    def __init__(self, root_dir: Optional[Path] = None) -> None:
        self.root = (root_dir or self.DEFAULT_QUARANTINE_DIR).resolve()
        self.manifest_file = self.root / "quarantine_manifest.json"
        self._entries: Dict[str, QuarantineEntry] = {}
        self.init_workspace()

    def init_workspace(self) -> None:
        """Initializes the quarantine root directory and loads existing manifests."""
        self.root.mkdir(parents=True, exist_ok=True)
        if not self.manifest_file.is_file():
            self.save_manifest()
        else:
            self.load_manifest()

    def validate_containment(self, target_path: Path) -> Path:
        """Enforces CRMA boundary isolation; escapes raise PermissionError (Inv-CRMA-59.1)."""
        resolved = target_path.resolve()
        try:
            resolved.relative_to(self.root)
        except ValueError as err:
            raise PermissionError(
                f"CRMA boundary isolation violation: path '{target_path}' escapes quarantine jail '{self.root}'"
            ) from err
        return resolved

    def sanitize_permissions(self, repo_dir: Path) -> Tuple[int, int]:
        """Strips executable bits and disables git hooks (Inv-Sandbox-59.1)."""
        self.validate_containment(repo_dir)
        file_count = 0
        total_bytes = 0

        # Neutralize git hooks via core.hooksPath
        git_dir = repo_dir / ".git"
        if git_dir.exists():
            subprocess.run(
                ["git", "-C", str(repo_dir), "config", "core.hooksPath", "/dev/null"],
                capture_output=True,
                check=False,
            )

        for current_root, _dirs, files in os.walk(repo_dir):
            for file_name in files:
                file_path = Path(current_root) / file_name
                try:
                    st = file_path.stat()
                    total_bytes += st.st_size
                    file_count += 1
                    # Remove executable bits from regular files
                    if not file_path.is_symlink():
                        new_mode = st.st_mode & ~0o111
                        os.chmod(file_path, new_mode)
                except OSError:
                    continue

        return file_count, total_bytes

    def record_entry(
        self,
        meta: RepoMetadata,
        repo_dir: Path,
        commit_hash: Optional[str] = None,
    ) -> QuarantineEntry:
        """Sanitizes and registers a quarantined repository."""
        self.validate_containment(repo_dir)
        file_count, total_bytes = self.sanitize_permissions(repo_dir)

        now_str = datetime.now(timezone.utc).isoformat()
        entry = QuarantineEntry(
            entry_id=meta.full_name,
            repo_metadata=meta,
            staged_path=repo_dir,
            status=QuarantineStatus.STAGED,
            staged_at=now_str,
            commit_hash=commit_hash,
            file_count=file_count,
            total_bytes=total_bytes,
            is_non_executable=True,
            hooks_disabled=True,
        )

        self._entries[entry.entry_id] = entry
        self.save_manifest()
        return entry

    def get_entry(self, entry_id: str) -> Optional[QuarantineEntry]:
        """Retrieves a quarantine entry by repository full name."""
        return self._entries.get(entry_id)

    def list_entries(self) -> List[QuarantineEntry]:
        """Returns all registered quarantine entries."""
        return list(self._entries.values())

    def save_manifest(self) -> None:
        """Persists the quarantine catalog manifest to disk."""
        data = {k: v.to_dict() for k, v in self._entries.items()}
        self.manifest_file.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def load_manifest(self) -> Dict[str, QuarantineEntry]:
        """Loads quarantine entries from the manifest file."""
        if not self.manifest_file.is_file():
            self._entries = {}
            return self._entries

        try:
            content = self.manifest_file.read_text(encoding="utf-8")
            data = json.loads(content)
            self._entries = {k: QuarantineEntry.from_dict(v) for k, v in data.items()}
        except (json.JSONDecodeError, OSError):
            self._entries = {}
        return self._entries
