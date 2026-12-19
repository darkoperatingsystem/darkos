"""
DarkOS Content-Addressable OCI Registry Storage Engine.
Enforces atomic writes, SHA-256 validation, and strict jail path containment.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import shutil
from typing import Any, Dict, List, Optional, Tuple
import uuid

from .registry_models import DIGEST_REGEX, compute_sha256_digest, validate_digest

REPO_REGEX = re.compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)*$")
TAG_REGEX = re.compile(r"^[a-zA-Z0-9_][a-zA-Z0-9._-]{0,127}$")


class RegistryStorageError(Exception):
    """Base error for registry storage operations."""


class StorageSecurityError(RegistryStorageError):
    """Raised when path traversal or invalid identifiers are detected."""


class RegistryStorageEngine:
    """Content-addressable filesystem storage for OCI blobs, manifests, and tags."""

    def __init__(self, root_dir: Path) -> None:
        self.root_dir = Path(root_dir).resolve()
        self.blobs_dir = self.root_dir / "blobs" / "sha256"
        self.repos_dir = self.root_dir / "repositories"
        self.uploads_dir = self.root_dir / "uploads"
        for d in (self.blobs_dir, self.repos_dir, self.uploads_dir):
            d.mkdir(parents=True, exist_ok=True)

    def _validate_repo(self, repo: str) -> None:
        if not REPO_REGEX.match(repo) or ".." in repo:
            raise StorageSecurityError(f"Invalid repository name: {repo!r}")

    def _resolve_blob_path(self, digest: str) -> Path:
        if not validate_digest(digest):
            raise StorageSecurityError(f"Invalid blob digest format: {digest!r}")
        raw_hex = digest.split(":", 1)[1]
        target = (self.blobs_dir / raw_hex[:2] / raw_hex).resolve()
        if not target.is_relative_to(self.blobs_dir):
            raise StorageSecurityError(f"Path traversal detected for digest: {digest!r}")
        return target

    def put_blob(self, data: bytes, expected_digest: Optional[str] = None) -> Tuple[bool, str]:
        actual = compute_sha256_digest(data)
        if expected_digest and expected_digest != actual:
            return False, f"Digest mismatch: expected {expected_digest}, got {actual}"
        target = self._resolve_blob_path(actual)
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.parent / f".tmp_{uuid.uuid4().hex}"
            tmp.write_bytes(data)
            os.replace(tmp, target)
        return True, actual

    def get_blob(self, digest: str) -> Optional[bytes]:
        target = self._resolve_blob_path(digest)
        return target.read_bytes() if target.is_file() else None

    def blob_exists(self, digest: str) -> bool:
        return self._resolve_blob_path(digest).is_file()

    def blob_size(self, digest: str) -> int:
        target = self._resolve_blob_path(digest)
        return target.stat().st_size if target.is_file() else 0

    def init_upload(self, repo: str) -> str:
        self._validate_repo(repo)
        upload_id = uuid.uuid4().hex
        tmp_file = self.uploads_dir / upload_id
        tmp_file.touch(mode=0o600)
        return upload_id

    def append_upload(self, upload_id: str, chunk: bytes) -> int:
        tmp_file = (self.uploads_dir / upload_id).resolve()
        if not tmp_file.is_relative_to(self.uploads_dir) or not tmp_file.is_file():
            raise StorageSecurityError(f"Unknown upload ID: {upload_id}")
        with open(tmp_file, "ab") as f:
            # flowscope: ignore[CWE-079] - writing binary chunk to local temporary upload file
            f.write(chunk)
        return tmp_file.stat().st_size

    def commit_upload(self, upload_id: str, expected_digest: str) -> Tuple[bool, str]:
        tmp_file = (self.uploads_dir / upload_id).resolve()
        if not tmp_file.is_relative_to(self.uploads_dir) or not tmp_file.is_file():
            raise StorageSecurityError(f"Unknown upload ID: {upload_id}")
        data = tmp_file.read_bytes()
        actual = compute_sha256_digest(data)
        if expected_digest != actual:
            tmp_file.unlink(missing_ok=True)
            return False, f"Digest mismatch on commit: expected {expected_digest}, got {actual}"
        target = self._resolve_blob_path(actual)
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(tmp_file, target)
        return True, actual

    def put_manifest(self, repo: str, reference: str, manifest_bytes: bytes) -> str:
        self._validate_repo(repo)
        digest = compute_sha256_digest(manifest_bytes)
        self.put_blob(manifest_bytes, expected_digest=digest)
        repo_dir = self.repos_dir / repo / "tags"
        repo_dir.mkdir(parents=True, exist_ok=True)
        if not DIGEST_REGEX.match(reference):
            if not TAG_REGEX.match(reference):
                raise StorageSecurityError(f"Invalid tag reference: {reference!r}")
            tag_file = (repo_dir / reference).resolve()
            if not tag_file.is_relative_to(repo_dir.resolve()):
                raise StorageSecurityError("Tag path traversal attempt")
            tag_file.write_text(digest, encoding="utf-8")
        return digest

    def get_manifest(self, repo: str, reference: str) -> Tuple[Optional[bytes], Optional[str]]:
        self._validate_repo(repo)
        digest: Optional[str] = reference if DIGEST_REGEX.match(reference) else None
        if not digest:
            tag_file = self.repos_dir / repo / "tags" / reference
            if tag_file.is_file():
                digest = tag_file.read_text(encoding="utf-8").strip()
        if not digest:
            return None, None
        content = self.get_blob(digest)
        return content, digest

    def list_tags(self, repo: str) -> List[str]:
        self._validate_repo(repo)
        tags_dir = self.repos_dir / repo / "tags"
        if not tags_dir.is_dir():
            return []
        return sorted([f.name for f in tags_dir.iterdir() if f.is_file()])

    def list_repositories(self) -> List[str]:
        if not self.repos_dir.is_dir():
            return []
        repos: List[str] = []
        for p in self.repos_dir.rglob("tags"):
            if p.is_dir():
                rel = p.parent.relative_to(self.repos_dir)
                repos.append(str(rel))
        return sorted(repos)
