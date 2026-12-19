"""Phase 68.4: Self-Modification Guard for DarkOS Meta-Evolution."""

from __future__ import annotations

from pathlib import Path
import posixpath
import re
import subprocess
from typing import Any, List, Optional, Set, Tuple, Union

from darkos.evolve.gate_lock import is_immutable_gate_path, is_within_root, normalize_relative_path
from darkos.evolve.models import SelfModAuditResult

_PYPROJECT_DARKOS_RE = re.compile(r'(?m)^\s*name\s*=\s*["\']darkos["\']\s*$')
_HEX_SHA_RE = re.compile(r"^[0-9a-fA-F]{4,64}$")
_GIT_TIMEOUT_SECONDS = 30


def _is_valid_git_ref(ref: str) -> bool:
    """Reject empty refs, whitespace, NUL bytes, range syntax, or option flags."""
    if "\x00" in ref:
        return False
    stripped = ref.strip()
    if not stripped or stripped.startswith("-") or ".." in stripped:
        return False
    return not any(ch.isspace() for ch in stripped)


def _parse_raw_z_diff(raw_bytes: bytes) -> Tuple[List[Tuple[str, str, str]], Optional[str]]:
    """Parse ``git diff --no-renames --raw -z`` bytes into ``(new_mode, new_sha, path)``."""
    if not raw_bytes:
        return [], None
    tokens = raw_bytes.split(b"\x00")
    entries: List[Tuple[str, str, str]] = []
    idx = 0
    while idx < len(tokens):
        header = tokens[idx]
        if not header:
            idx += 1
            continue
        if not header.startswith(b":") or idx + 1 >= len(tokens):
            return [], "Malformed git diff --raw -z output."
        meta = header[1:].decode("ascii", errors="replace").split()
        if len(meta) < 5:
            return [], "Incomplete metadata in git diff --raw -z output."
        new_mode, new_sha, status = meta[1], meta[3], meta[4]
        path = tokens[idx + 1].decode("utf-8", errors="surrogateescape")
        entries.append((new_mode, new_sha, path))
        idx += 2
        if status[:1] in ("R", "C") and idx < len(tokens):
            entries.append((new_mode, new_sha, tokens[idx].decode("utf-8", errors="surrogateescape")))
            idx += 1
    return entries, None


def _audit_committed_symlink(root: Path, rel: str, norm: str, new_sha: str) -> Optional[str]:
    """Inspect a mode-120000 symlink blob in git and return a violation reason if unsafe."""
    if not _HEX_SHA_RE.fullmatch(new_sha):
        return f"Branch introduces symlink '{rel}' with invalid git object id '{new_sha}'."
    try:
        proc = subprocess.run(
            ["git", "cat-file", "blob", new_sha],
            cwd=str(root), shell=False, capture_output=True, timeout=_GIT_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return f"Failed to read committed symlink target for '{rel}': {exc}"
    if proc.returncode != 0:
        return f"Failed to read committed symlink target for '{rel}' (git cat-file rc={proc.returncode})."
    link_target = proc.stdout.decode("utf-8", errors="surrogateescape")
    if "\x00" in link_target or not link_target.strip():
        return f"Branch introduces symlink '{rel}' with invalid empty/NUL target."
    target_posix = link_target.replace("\\", "/")
    has_drive = len(target_posix) >= 2 and target_posix[1] == ":"
    if target_posix.startswith("/") or has_drive:
        return f"Branch introduces symlink escaping repository root: '{rel}' -> '{link_target}'."
    parent = posixpath.dirname(norm)
    resolved_target = posixpath.normpath(posixpath.join(parent, target_posix) if parent else target_posix)
    if resolved_target in ("", ".", "..") or resolved_target.startswith("../") or resolved_target.startswith("/"):
        return f"Branch introduces symlink escaping repository root: '{rel}' -> '{link_target}'."
    if is_immutable_gate_path(resolved_target):
        return f"Branch introduces symlink to immutable gate path: '{rel}' -> '{resolved_target}'."
    return None


def _fail_audit(self_target: bool, base_ref: str, target_ref: str, reason: str) -> SelfModAuditResult:
    return SelfModAuditResult(
        is_self_target=self_target, allowed=False,
        base_ref=base_ref, target_ref=target_ref, reasons=[reason],
    )


class SelfModificationGuard:
    """Fail-closed guard protecting immutable verification gates during self-mod."""

    @staticmethod
    def is_self_target(repo_path: Union[Path, str]) -> bool:
        """Return True if ``repo_path`` is the DarkOS repository itself."""
        root = Path(repo_path).resolve()
        if (root / "src" / "darkos" / "evolve" / "gate_lock.py").is_file():
            return True
        if (root / "scripts" / "verify_factory_compliance.sh").is_file() and (root / "src" / "darkos").is_dir():
            return True
        pyproject = root / "pyproject.toml"
        if pyproject.is_file():
            try:
                content = pyproject.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                return False
            if _PYPROJECT_DARKOS_RE.search(content):
                return True
        return False

    @staticmethod
    def validate_dag_for_self_mod(dag: Any) -> List[str]:
        """Inspect ``dag.nodes.values()`` and reject invalid or immutable gate ownership."""
        nodes = getattr(dag, "nodes", None)
        if not isinstance(nodes, dict):
            return ["Invalid DAG: expected dict attribute 'nodes'."]
        errors: List[str] = []
        for task_key in sorted(nodes.keys(), key=str):
            task = nodes[task_key]
            task_id = getattr(task, "task_id", str(task_key))
            owned_files = getattr(task, "owned_files", ()) or ()
            for raw_path in sorted(str(p) for p in owned_files):
                norm, is_unsafe = normalize_relative_path(raw_path)
                if is_unsafe or not norm:
                    errors.append(f"Task '{task_id}' owns invalid or unsafe path '{raw_path}'.")
                elif is_immutable_gate_path(norm):
                    errors.append(f"Task '{task_id}' owns immutable gate path '{raw_path}'.")
        return errors

    @staticmethod
    def validate_proposed_writes(
        repo_path: Union[Path, str],
        proposed_paths: List[str],
        extra_locked: Optional[Set[str]] = None,
    ) -> List[str]:
        """Validate lexical and symlink-resolved write targets inside ``repo_path``."""
        root = Path(repo_path).resolve()
        locked_extra: Set[str] = set()
        for raw_locked in extra_locked or set():
            norm_locked, unsafe_locked = normalize_relative_path(raw_locked)
            if not unsafe_locked and norm_locked:
                locked_extra.add(norm_locked.lower())
        errors: List[str] = []
        for raw in proposed_paths:
            norm, is_unsafe = normalize_relative_path(raw)
            if is_unsafe or not norm:
                errors.append(f"Proposed write '{raw}' uses unsafe, empty, or traversal path.")
                continue
            if is_immutable_gate_path(norm) or norm.lower() in locked_extra:
                errors.append(f"Proposed write '{raw}' targets immutable gate path '{norm}'.")
                continue
            resolved = (root / norm).resolve(strict=False)
            if not is_within_root(resolved, root):
                errors.append(f"Proposed write '{raw}' escapes repository root via symlink.")
                continue
            resolved_rel = resolved.relative_to(root).as_posix()
            if is_immutable_gate_path(resolved_rel) or resolved_rel.lower() in locked_extra:
                errors.append(f"Proposed write '{raw}' resolves to immutable gate path '{resolved_rel}'.")
        return errors

    @classmethod
    def audit_branch_diff(
        cls,
        repo_path: Union[Path, str],
        base_ref: str,
        target_ref: str = "HEAD",
        merge_base: bool = False,
    ) -> SelfModAuditResult:
        """Audit ``git diff --no-renames --raw -z`` fail-closed, including symlinks."""
        root = Path(repo_path).resolve()
        self_target = cls.is_self_target(root)
        if not _is_valid_git_ref(base_ref) or not _is_valid_git_ref(target_ref):
            return _fail_audit(self_target, base_ref, target_ref, "Invalid or unsafe git ref specification.")
        sep = "..." if merge_base else ".."
        diff_spec = f"{base_ref.strip()}{sep}{target_ref.strip()}"
        try:
            proc = subprocess.run(
                ["git", "diff", "--no-renames", "--raw", "-z", diff_spec, "--"],
                cwd=str(root), shell=False, capture_output=True, timeout=_GIT_TIMEOUT_SECONDS,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return _fail_audit(self_target, base_ref, target_ref, f"git diff execution failed: {exc}")
        if proc.returncode != 0:
            stderr = proc.stderr.decode("utf-8", errors="replace").strip() or f"exit code {proc.returncode}"
            return _fail_audit(self_target, base_ref, target_ref, f"git diff failed: {stderr}")
        entries, parse_err = _parse_raw_z_diff(proc.stdout)
        if parse_err is not None:
            return _fail_audit(self_target, base_ref, target_ref, parse_err)

        changed_files: List[str] = []
        violating_paths: List[str] = []
        reasons: List[str] = []
        for new_mode, new_sha, rel in entries:
            changed_files.append(rel)
            norm, is_unsafe = normalize_relative_path(rel)
            if is_unsafe or not norm:
                violating_paths.append(rel)
                reasons.append(f"Branch modifies unsafe or invalid path '{rel}'.")
                continue
            if is_immutable_gate_path(norm):
                violating_paths.append(rel)
                reasons.append(f"Branch modifies immutable gate path '{rel}'.")
                continue
            if new_mode == "120000":
                sym_err = _audit_committed_symlink(root, rel, norm, new_sha)
                if sym_err is not None:
                    violating_paths.append(rel)
                    reasons.append(sym_err)

        return SelfModAuditResult(
            is_self_target=self_target,
            allowed=len(violating_paths) == 0,
            base_ref=base_ref,
            target_ref=target_ref,
            changed_files=changed_files,
            violating_paths=violating_paths,
            reasons=reasons,
        )
