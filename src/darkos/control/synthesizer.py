"""
DarkOS Control Layer: Active LLM Code Synthesizer & Patch Applier
Synthesizes file patches from test tracebacks and applies them directly to workspace.
"""

from dataclasses import dataclass, field
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any, Dict, List, Optional, Set, Union

from .budget import BudgetExceededError
from .context_collector import collect_source_context as _collect_source_context
from .llm import GenericLLMClient, strip_secrets, extract_balanced_json
from .safety import SafetyOfficer


# D1: synthesized patches must never alter the tests that verify them.
# Directory names (any path component) and filename patterns (fnmatch, case-insensitive).
# Values are authoritative on LanguageProfile; Python defaults kept for backward compatibility.
from ..langs.python_profile import PythonProfile as _PythonProfile
_py = _PythonProfile()
PROTECTED_TEST_DIRS = _py.test_dirs
PROTECTED_TEST_FILE_PATTERNS = _py.test_globs


def is_protected_test_path(path: Union[Path, str], profile: Any = None) -> bool:
    """True if a (relative) path points at a test directory or test file. Case-insensitive."""
    dirs = frozenset(d.lower() for d in (profile.test_dirs if profile is not None else PROTECTED_TEST_DIRS))
    globs = tuple(profile.test_globs if profile is not None else PROTECTED_TEST_FILE_PATTERNS)
    parts = [p.lower() for p in Path(path).parts if p not in ("", ".")]
    if any(p in dirs for p in parts[:-1]):
        return True
    if parts and parts[-1] in dirs:
        return True
    return bool(parts) and any(fnmatch.fnmatch(parts[-1], pat.lower() if isinstance(pat, str) else pat) for pat in globs)


class TestLockViolationError(RuntimeError):
    """Raised when a locked acceptance test file is modified or missing."""

    __test__ = False


def verify_lock_hashes(repo_path: Union[Path, str], lock_hashes: Dict[str, str]) -> List[str]:
    """Return sorted relative paths from ``lock_hashes`` that are missing or hash-mismatched."""
    root = Path(repo_path).resolve()
    mismatches: List[str] = []
    for rel_str, expected in sorted(lock_hashes.items()):
        target = root / rel_str
        if not target.is_file():
            mismatches.append(rel_str)
            continue
        h = hashlib.sha256()
        with target.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        if h.hexdigest() != expected:
            mismatches.append(rel_str)
    return mismatches


@dataclass
class FilePatch:
    """Represents a proposed file modification or creation."""

    file_path: str
    content: str
    action: str = "write"  # "write", "patch"


@dataclass
class SnapshotEntry:
    """In-memory baseline snapshot of a file prior to synthesis mutation."""

    path: Path
    existed: bool
    content: Optional[str] = None
    bytes_content: Optional[bytes] = None


class SynthesisTransaction:
    """
    Manages transactional pre-mutation snapshots and atomic rollback of workspace code.
    Ensures non-convergent or halted synthesis attempts restore the repository to its baseline.
    """

    def __init__(self, target_dir: Union[Path, str]):
        self.target_dir = Path(target_dir).resolve()
        self.snapshots: Dict[str, SnapshotEntry] = {}
        self.applied_patches: List[FilePatch] = []
        self.committed: bool = False
        self.rolled_back: bool = False
        self.git_stash_sha: Optional[str] = None

        # Capture ephemeral git stash snapshot if git repo exists
        git_dir = self.target_dir / ".git"
        if git_dir.exists():
            try:
                res = subprocess.run(
                    ["git", "stash", "create", "darkos-pre-synthesis-snapshot"],
                    cwd=str(self.target_dir),
                    capture_output=True,
                    text=True,
                    timeout=5,
                )
                if res.returncode == 0 and res.stdout.strip():
                    self.git_stash_sha = res.stdout.strip()
            except Exception:
                pass

    def snapshot_file(self, rel_path: Union[Path, str]) -> None:
        """Captures in-memory snapshot of file prior to mutation if not already snapshotted."""
        rel_str = str(rel_path).strip()
        rel_norm = os.path.normpath(rel_str)
        if rel_norm in self.snapshots:
            return  # Retain original baseline from first mutation in transaction

        abs_path = (self.target_dir / rel_norm).resolve()
        if abs_path.is_file():
            try:
                content = abs_path.read_text(encoding="utf-8")
                self.snapshots[rel_norm] = SnapshotEntry(
                    path=abs_path,
                    existed=True,
                    content=content,
                )
            except UnicodeDecodeError:
                bytes_content = abs_path.read_bytes()
                self.snapshots[rel_norm] = SnapshotEntry(
                    path=abs_path,
                    existed=True,
                    bytes_content=bytes_content,
                )
        else:
            self.snapshots[rel_norm] = SnapshotEntry(
                path=abs_path,
                existed=False,
            )

    def rollback(self) -> Dict[str, Any]:
        """Restores all snapshotted files to exact pre-synthesis state."""
        if self.committed:
            raise RuntimeError("Cannot roll back a committed synthesis transaction.")
        if self.rolled_back:
            return {
                "rolled_back": True,
                "restored_count": 0,
                "restored_files": [],
            }

        restored_files: List[str] = []
        for rel_norm, entry in self.snapshots.items():
            try:
                if not entry.existed:
                    if entry.path.exists():
                        entry.path.unlink()
                        restored_files.append(f"{rel_norm} (deleted)")
                else:
                    entry.path.parent.mkdir(parents=True, exist_ok=True)
                    if entry.content is not None:
                        entry.path.write_text(entry.content, encoding="utf-8")
                    elif entry.bytes_content is not None:
                        entry.path.write_bytes(entry.bytes_content)
                    restored_files.append(f"{rel_norm} (restored)")
            except OSError:
                pass

        self.rolled_back = True
        return {
            "rolled_back": True,
            "restored_count": len(restored_files),
            "restored_files": restored_files,
            "git_stash_sha": self.git_stash_sha,
        }

    def commit(self, test_lock_hashes: Optional[Dict[str, str]] = None) -> None:
        """Commits changes permanently after optional test-lock hash verification."""
        if test_lock_hashes:
            mismatches = verify_lock_hashes(self.target_dir, test_lock_hashes)
            if mismatches:
                raise TestLockViolationError(
                    f"Test lock violation: modified or missing files: {', '.join(mismatches)}"
                )
        self.committed = True
        self.snapshots.clear()

    def __enter__(self) -> "SynthesisTransaction":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if exc_type is not None and not self.committed and not self.rolled_back:
            self.rollback()


@dataclass
class SynthesisResult:
    """Telemetry report from code synthesis cycle."""

    success: bool
    patches: List[FilePatch] = field(default_factory=list)
    proposed_command: str = "pytest -v"
    thought: str = ""
    error: Optional[str] = None
    transaction: Optional[SynthesisTransaction] = None
    rolled_back: bool = False


class CodeSynthesizer:
    """Synthesizes code repairs from test failure output and applies them to workspace."""

    SYSTEM_PROMPT = """You are the Lead Engineer for the Dark Software Factory.
Your goal is to inspect failing test tracebacks and source code files, identify root causes, and provide the exact Python code fixes required to make the tests pass.

Respond with a JSON object strictly following this schema:
{
  "thought": "Brief explanation of root cause and proposed fix",
  "files": [
    {
      "path": "relative/path/to/file.py",
      "content": "Full replacement code for the file"
    }
  ],
  "test_command": "pytest -v"
}
"""

    @classmethod
    def collect_source_context(
        cls,
        target_dir: Union[Path, str],
        max_files: int = 15,
        traceback_text: str = "",
        token_budget_chars: int = 32000,
        instruction: str = "",
    ) -> Dict[str, str]:
        """
        Collects source context with token window budgeting (~8,000 tokens / 32k chars).
        Prioritizes files identified in task instructions and failing test tracebacks.
        """
        return _collect_source_context(
            target_dir=target_dir,
            max_files=max_files,
            traceback_text=traceback_text,
            token_budget_chars=token_budget_chars,
            instruction=instruction,
        )

    _active_transactions: Dict[Path, SynthesisTransaction] = {}

    @classmethod
    def begin_transaction(cls, target_dir: Union[Path, str]) -> SynthesisTransaction:
        """Initiates an in-memory snapshot transaction for the specified workspace."""
        td = Path(target_dir).resolve()
        tx = SynthesisTransaction(td)
        cls._active_transactions[td] = tx
        return tx

    @classmethod
    def get_active_transaction(cls, target_dir: Union[Path, str]) -> Optional[SynthesisTransaction]:
        """Retrieves currently active transaction for workspace if one exists."""
        return cls._active_transactions.get(Path(target_dir).resolve())

    @classmethod
    def rollback_active(cls, target_dir: Union[Path, str]) -> Optional[Dict[str, Any]]:
        """Rolls back and pops active transaction for target workspace."""
        td = Path(target_dir).resolve()
        tx = cls._active_transactions.pop(td, None)
        if tx:
            return tx.rollback()
        return None

    @classmethod
    def commit_active(
        cls,
        target_dir: Union[Path, str],
        test_lock_hashes: Optional[Dict[str, str]] = None,
    ) -> Optional[List[str]]:
        """Commits and pops active transaction; returns the patched relative paths (None if no transaction)."""
        td = Path(target_dir).resolve()
        tx = cls._active_transactions.get(td)
        if tx is None:
            return None
        patched = list(tx.snapshots)
        tx.commit(test_lock_hashes=test_lock_hashes)
        cls._active_transactions.pop(td, None)
        return patched

    @classmethod
    def synthesize_and_apply(
        cls,
        target_dir: Union[Path, str],
        instruction: str,
        test_results: Dict[str, Any],
        llm_client: Optional[GenericLLMClient] = None,
        transaction: Optional[SynthesisTransaction] = None,
    ) -> SynthesisResult:
        """Prompts LLM with test failure diagnostics, audits safety, and applies patches to disk."""
        target_dir = Path(target_dir).resolve()
        client = llm_client or GenericLLMClient()
        tx = transaction or cls.get_active_transaction(target_dir) or cls.begin_transaction(target_dir)

        raw_stdout = str(test_results.get("stdout", "") or "")
        raw_stderr = str(test_results.get("stderr", "") or "")
        # Diagnostic Token Budget: 4,000 tokens ~ 16,000 chars (8k stdout + 8k stderr)
        stdout = strip_secrets(raw_stdout[-8000:])
        stderr = strip_secrets(raw_stderr[-8000:])
        exit_code = test_results.get("exit_code", -1)

        source_context = cls.collect_source_context(
            target_dir,
            traceback_text=stderr + "\n" + stdout,
            token_budget_chars=32000,
            instruction=instruction,
        )

        user_prompt = f"""Task Instruction: {instruction}

Test Verification Failed with Exit Code: {exit_code}

--- Test Traceback & Output ---
STDOUT:
{stdout}

STDERR:
{stderr}

--- Workspace Source Files ---
"""
        for fpath, code in source_context.items():
            user_prompt += f"\nFile: `{fpath}`\n```python\n{code}\n```\n"

        user_prompt += "\nPlease synthesize the exact code changes required to make the tests pass."
        user_prompt = strip_secrets(user_prompt)

        try:
            resp = client.complete(
                system_prompt=cls.SYSTEM_PROMPT,
                user_prompt=user_prompt,
                json_output=True,
            )
        except BudgetExceededError as err:
            return SynthesisResult(success=False, error=str(err), transaction=tx)
        except Exception as err:
            return SynthesisResult(success=False, error=f"LLM call failed: {err}", transaction=tx)

        thought = resp.get("thought", "")
        files_data = resp.get("files", [])
        test_command = resp.get("test_command", "pytest -v")

        # Check for offline deterministic fallback
        if resp.get("provider") == "deterministic-offline" and not files_data:
            return SynthesisResult(
                success=False,
                thought=thought,
                error="Offline deterministic fallback active (no remote cloud key or local inference daemon available)",
                transaction=tx,
            )

        if not isinstance(files_data, list) or not files_data:
            return SynthesisResult(
                success=False,
                thought=thought,
                error="No file patches in LLM response",
                transaction=tx,
            )

        patches: List[FilePatch] = []
        for item in files_data:
            if not isinstance(item, dict):
                continue
            rel_p = str(item.get("path", "")).strip()
            content = str(item.get("content", ""))
            if rel_p and content:
                patches.append(FilePatch(file_path=rel_p, content=content))

        if not patches:
            return SynthesisResult(
                success=False,
                thought=thought,
                error="No valid file patches extracted from LLM response",
                transaction=tx,
            )

        # 1. Validation & Safety Audit Pass (Zero writes until all patches pass)
        for patch in patches:
            dest_file = (target_dir / patch.file_path).resolve()

            # Bound path strictly inside target_dir (Anti-traversal / Standard 29 CRMA)
            try:
                is_contained = dest_file.is_relative_to(target_dir)
            except AttributeError:
                # Python < 3.9 compatibility fallback
                try:
                    dest_file.relative_to(target_dir)
                    is_contained = True
                except ValueError:
                    is_contained = False

            if not is_contained:
                return SynthesisResult(
                    success=False,
                    thought=thought,
                    error=f"Security violation: path traversal outside workspace '{patch.file_path}'",
                    transaction=tx,
                )

            # Prevent writing to .git internals, .github workflows, .env, or virtual environments
            rel_parts = Path(patch.file_path).parts
            if any(p.startswith((".git", ".env")) or p in (".github", ".venv", "__pycache__") for p in rel_parts):
                return SynthesisResult(
                    success=False,
                    thought=thought,
                    error=f"Security violation: synthesized patch targets protected path '{patch.file_path}'",
                    transaction=tx,
                )

            # Test-tamper guard (D1): check the literal path (normalized) AND the
            # symlink-resolved path inside the workspace; fail closed.
            lexical = Path(os.path.normpath(patch.file_path))
            resolved_rel = dest_file.relative_to(target_dir)
            if is_protected_test_path(lexical) or is_protected_test_path(resolved_rel):
                return SynthesisResult(
                    success=False,
                    thought=thought,
                    error=f"Security violation: synthesized patch targets protected test file '{patch.file_path}'",
                    transaction=tx,
                )

            # Safety Officer Gate Audit
            diff_preview = f"+ [REPLACEMENT for {patch.file_path}]\n{patch.content}\n"
            is_approved, score, violations = SafetyOfficer.audit(
                command=test_command, code_diff=diff_preview
            )
            if not is_approved:
                return SynthesisResult(
                    success=False,
                    thought=thought,
                    error=f"Safety Officer rejected patch for '{patch.file_path}' (Score: {score}): {violations}",
                    transaction=tx,
                )

        # 1b. Real security scanner over all patches (G5); zero writes if it objects
        from .code_scanner import scan_patches

        scan = scan_patches([(p.file_path, p.content) for p in patches])
        if not scan.ok:
            detail = scan.error or "; ".join(scan.findings)
            return SynthesisResult(
                success=False,
                thought=thought,
                error=f"Security violation: scanner {scan.scanner} {scan.version} rejected patch: {detail}",
                transaction=tx,
            )

        # 2. Write approved patches to disk (snapshotted before mutation)
        for patch in patches:
            tx.snapshot_file(patch.file_path)
            dest_file = (target_dir / patch.file_path).resolve()
            dest_file.parent.mkdir(parents=True, exist_ok=True)
            dest_file.write_text(patch.content, encoding="utf-8")
            tx.applied_patches.append(patch)

        return SynthesisResult(
            success=True,
            patches=patches,
            proposed_command=test_command,
            thought=thought,
            transaction=tx,
        )
