"""Phase 68.4: Cryptographic Immutable Gate Lock for Safe Self-Modification."""

from __future__ import annotations

from datetime import datetime, timezone
import fnmatch
import hashlib
import hmac
import json
import os
from pathlib import Path
import posixpath
from typing import Dict, FrozenSet, List, Optional, Set, Tuple, Union

from darkos.evolve.models import GateLockManifest, GateLockViolation

MANIFEST_VERSION = "1.0"
SKIP_DIRS: FrozenSet[str] = frozenset({".git", ".venv", "__pycache__", "node_modules"})
PROTECTED_TEST_DIRS: FrozenSet[str] = frozenset({"test", "tests"})
PROTECTED_TEST_PATTERNS: Tuple[str, ...] = ("test_*.py", "*_test.py", "conftest.py")

class GateLockViolationError(RuntimeError):
    """Raised when one or more immutable gate files or seals fail verification."""


GATE_SET_PATH = Path(__file__).resolve().parents[3] / "ontology" / "normative" / "gate_set.json"


def load_gate_set(path: Path) -> FrozenSet[str]:
    """Read the gate set; raise rather than run with a missing or empty one."""
    try:
        files = json.loads(path.read_text(encoding="utf-8"))["files"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise GateLockViolationError(f"Cannot load the gate set {path}: {exc}") from exc
    if not isinstance(files, list) or not files or not all(isinstance(f, str) and f for f in files):
        raise GateLockViolationError(f"Gate set {path} must list at least one file")
    return frozenset(files)


IMMUTABLE_GATE_FILES: FrozenSet[str] = load_gate_set(GATE_SET_PATH)
IMMUTABLE_GATE_FILES_LOWER: FrozenSet[str] = frozenset(p.lower() for p in IMMUTABLE_GATE_FILES)


def _is_protected_test_rel(norm: str) -> bool:
    """Return True if normalized POSIX relative path targets protected test paths."""
    parts = [p.lower() for p in norm.split("/") if p and p != "."]
    if not parts:
        return False
    if any(p in PROTECTED_TEST_DIRS for p in parts):
        return True
    return any(fnmatch.fnmatch(parts[-1], pat) for pat in PROTECTED_TEST_PATTERNS)


def normalize_relative_path(path: Union[Path, str]) -> Tuple[str, bool]:
    """Normalize a repo-relative path to POSIX separators; flag unsafe paths."""
    raw = str(path)
    if "\x00" in raw:
        return "", True
    raw = raw.strip().replace("\\", "/")
    while raw.startswith("./"):
        raw = raw[2:]
    if not raw or raw == ".":
        return "", True
    has_drive = len(raw) >= 2 and raw[1] == ":"
    if raw.startswith("/") or has_drive or ".." in raw.split("/"):
        return posixpath.normpath(raw), True
    norm = posixpath.normpath(raw)
    if norm in ("", ".") or norm.startswith("/") or norm == ".." or norm.startswith("../"):
        return "", True
    return norm, False


def is_within_root(candidate: Path, root: Path) -> bool:
    """Return True iff ``candidate`` resolves inside ``root``."""
    try:
        candidate.relative_to(root)
        return True
    except ValueError:
        return False


def _has_symlink_component(root: Path, norm: str) -> bool:
    """Return True if any path component under ``root`` for ``norm`` is a symlink."""
    cur = root
    for part in norm.split("/"):
        cur = cur / part
        if cur.is_symlink():
            return True
    return False


def is_immutable_gate_path(path: Union[Path, str]) -> bool:
    """Return True if ``path`` targets an immutable gate or is unsafe (fail-closed)."""
    try:
        norm, is_unsafe = normalize_relative_path(path)
    except (TypeError, ValueError):
        return True
    if is_unsafe or not norm:
        return True
    low = norm.lower()
    return (
        low in IMMUTABLE_GATE_FILES_LOWER
        or low == "ontology/shapes"
        or low.startswith("ontology/shapes/")
        or low.endswith(".shacl.ttl")
        or _is_protected_test_rel(norm)
    )


def _sha256_file(path: Path) -> str:
    """Compute lowercase SHA-256 hex digest of ``path`` in streaming chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _compute_manifest_digest(hashes: Dict[str, str], version: str, repo_root: str) -> str:
    """Compute canonical SHA-256 binding ``version``, ``repo_root``, and ``hashes``."""
    payload = {"version": version, "repo_root": repo_root, "hashes": hashes}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _compute_hmac_sha256(hmac_key: bytes, manifest_sha256: str) -> str:
    """Compute HMAC-SHA256 seal over the canonical manifest digest."""
    return hmac.new(hmac_key, manifest_sha256.encode("utf-8"), hashlib.sha256).hexdigest()


class ImmutableGateLock:
    """Captures, persists, and verifies cryptographic locks over verification gates."""

    @classmethod
    def discover_gate_files(
        cls, repo_path: Union[Path, str], extra_paths: Optional[List[str]] = None
    ) -> List[str]:
        """Find all existing immutable gate files in ``repo_path`` (sorted POSIX)."""
        root = Path(repo_path).resolve()
        discovered: Set[str] = set()
        for raw in list(IMMUTABLE_GATE_FILES) + list(extra_paths or []):
            norm, is_unsafe = normalize_relative_path(raw)
            if is_unsafe or not norm or _has_symlink_component(root, norm):
                continue
            resolved = (root / norm).resolve(strict=False)
            if is_within_root(resolved, root) and resolved.is_file():
                discovered.add(norm)
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            base = Path(dirpath)
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not (base / d).is_symlink())
            for filename in filenames:
                file_path = base / filename
                rel_posix = file_path.relative_to(root).as_posix()
                low = rel_posix.lower()
                if not (low.startswith("ontology/shapes/") or low.endswith(".shacl.ttl") or _is_protected_test_rel(rel_posix)):
                    continue
                if file_path.is_symlink():
                    continue
                resolved = file_path.resolve(strict=False)
                if is_within_root(resolved, root) and resolved.is_file():
                    discovered.add(rel_posix)
        return sorted(discovered)

    @classmethod
    def capture(
        cls, repo_path: Union[Path, str], extra_paths: Optional[List[str]] = None, hmac_key: Optional[bytes] = None
    ) -> GateLockManifest:
        """Snapshot SHA-256 digests of discovered gate files and seal manifest."""
        root = Path(repo_path).resolve()
        hashes = {rel: _sha256_file(root / rel) for rel in cls.discover_gate_files(root, extra_paths)}
        manifest_sha = _compute_manifest_digest(hashes, MANIFEST_VERSION, str(root))
        hmac_sig = _compute_hmac_sha256(hmac_key, manifest_sha) if hmac_key is not None else None
        return GateLockManifest(
            version=MANIFEST_VERSION, repo_root=str(root),
            captured_at=datetime.now(timezone.utc).isoformat(),
            hashes=hashes, manifest_sha256=manifest_sha, hmac_sha256=hmac_sig,
        )

    @classmethod
    def verify(
        cls, repo_path: Union[Path, str], manifest: GateLockManifest, hmac_key: Optional[bytes] = None
    ) -> List[GateLockViolation]:
        """Verify manifest seal, optional HMAC, locked files, and unexpected gate files."""
        root = Path(repo_path).resolve()
        violations: List[GateLockViolation] = []
        if not manifest.hashes:
            violations.append(GateLockViolation("<manifest>", "empty_gate_manifest"))
        if manifest.repo_root != str(root):
            violations.append(GateLockViolation("<manifest>", "repo_root_mismatch", str(root), manifest.repo_root))
        recomputed_sha = _compute_manifest_digest(manifest.hashes, manifest.version, manifest.repo_root)
        if not hmac.compare_digest(manifest.manifest_sha256, recomputed_sha):
            violations.append(GateLockViolation("<manifest>", "manifest_sha256_mismatch", recomputed_sha, manifest.manifest_sha256))
        if hmac_key is None and manifest.hmac_sha256 is not None:
            violations.append(GateLockViolation("<manifest>", "hmac_key_required"))
        elif hmac_key is not None:
            if manifest.hmac_sha256 is None:
                violations.append(GateLockViolation("<manifest>", "missing_hmac_seal"))
            else:
                expected_hmac = _compute_hmac_sha256(hmac_key, recomputed_sha)
                if not hmac.compare_digest(str(manifest.hmac_sha256), expected_hmac):
                    violations.append(GateLockViolation("<manifest>", "hmac_mismatch", expected_hmac, str(manifest.hmac_sha256)))
        locked_norms: Set[str] = set()
        for rel, expected_hash in sorted(manifest.hashes.items()):
            norm, is_unsafe = normalize_relative_path(rel)
            if is_unsafe or not norm:
                violations.append(GateLockViolation(rel, "invalid_manifest_path", expected_hash))
                continue
            locked_norms.add(norm)
            resolved = (root / norm).resolve(strict=False)
            if not is_within_root(resolved, root) or _has_symlink_component(root, norm):
                violations.append(GateLockViolation(rel, "symlink_escape", expected_hash))
                continue
            if not resolved.is_file():
                violations.append(GateLockViolation(rel, "missing_file", expected_hash))
                continue
            try:
                actual_hash = _sha256_file(resolved)
            except OSError:
                violations.append(GateLockViolation(rel, "unreadable_file", expected_hash))
                continue
            if not hmac.compare_digest(actual_hash, expected_hash):
                violations.append(GateLockViolation(rel, "sha256_mismatch", expected_hash, actual_hash))
        for rel in cls.discover_gate_files(root):
            if rel not in locked_norms:
                violations.append(GateLockViolation(rel, "unexpected_gate_file"))
        return violations

    @classmethod
    def assert_intact(
        cls, repo_path: Union[Path, str], manifest: GateLockManifest, hmac_key: Optional[bytes] = None
    ) -> None:
        """Raise ``GateLockViolationError`` if any gate lock check fails."""
        violations = cls.verify(repo_path, manifest, hmac_key=hmac_key)
        if violations:
            details = "; ".join(f"{v.path}: {v.reason}" for v in violations)
            raise GateLockViolationError(f"Immutable gate lock violated ({len(violations)}): {details}")

    @staticmethod
    def save(manifest: GateLockManifest, output_path: Union[Path, str]) -> Path:
        """Persist a ``GateLockManifest`` as canonical indented JSON."""
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(manifest.to_dict(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return out

    @staticmethod
    def load(manifest_path: Union[Path, str]) -> GateLockManifest:
        """Load a ``GateLockManifest`` from JSON on disk."""
        raw = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("GateLockManifest JSON root must be an object.")
        return GateLockManifest.from_dict(raw)
