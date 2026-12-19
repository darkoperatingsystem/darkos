"""Ephemeral Copy-on-Write (COW) sandbox for isolated code repairs (Standard 50 / Standard 29)."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import tempfile
from typing import Any, List, Optional


class COWSandbox:
    """Provides an isolated workspace sandbox preventing unintended host mutations."""

    def __init__(self, source_path: Path | str, prefix: str = "darkos-repair-") -> None:
        self.source_path = Path(source_path).resolve()
        self.prefix = prefix
        self.sandbox_dir: Optional[Path] = None

    def __enter__(self) -> COWSandbox:
        self.create()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.cleanup()

    def create(self) -> Path:
        """Provisions the isolated sandbox and mirrors the source repository."""
        temp_dir = Path(tempfile.mkdtemp(prefix=self.prefix)).resolve()
        self.sandbox_dir = temp_dir

        if self.source_path.exists() and self.source_path.is_dir():
            self._copy_tree(self.source_path, self.sandbox_dir)

        return self.sandbox_dir

    def sync_back(self, files: Optional[List[str]] = None) -> List[str]:
        """Copies repaired files back to the source repository after verification."""
        if not self.sandbox_dir or not self.sandbox_dir.exists():
            raise RuntimeError("Sandbox is not active or has been cleaned up")

        synced: List[str] = []
        if files:
            for rel_file in files:
                src_file = self.sandbox_dir / rel_file
                dest_file = self.source_path / rel_file
                if src_file.exists() and src_file.is_file():
                    dest_file.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_file, dest_file)
                    synced.append(rel_file)
        else:
            # Sync all python files modified in sandbox
            for root, _, s_files in os.walk(self.sandbox_dir):
                for f in s_files:
                    if f.endswith(".py"):
                        sp = Path(root) / f
                        rel = str(sp.relative_to(self.sandbox_dir))
                        dp = self.source_path / rel
                        dp.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(sp, dp)
                        synced.append(rel)

        return synced

    def cleanup(self) -> None:
        """Removes the ephemeral sandbox directory tree."""
        if self.sandbox_dir and self.sandbox_dir.exists():
            shutil.rmtree(self.sandbox_dir, ignore_errors=True)
            self.sandbox_dir = None

    def _copy_tree(self, src: Path, dst: Path) -> None:
        """Mirrors workspace while ignoring heavy or sensitive subtrees."""
        ignore_names = {".git", ".venv", "venv", "__pycache__", "build", "dist", ".pytest_cache"}
        for root, dirs, files in os.walk(src):
            dirs[:] = [d for d in dirs if d not in ignore_names and not d.startswith(".")]
            rel_dir = Path(root).relative_to(src)
            target_dir = dst / rel_dir
            target_dir.mkdir(parents=True, exist_ok=True)
            for f in files:
                if f not in ignore_names:
                    shutil.copy2(Path(root) / f, target_dir / f)
