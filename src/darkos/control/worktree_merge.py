"""
DarkOS Control Layer: Phase 4 Deterministic Worktree Merger.

Merges passed worker branches sequentially into ``factory/<milestone>-<phase>``
with ``--no-ff``, verifies test-lock SHA-256 integrity, runs full-suite
verification, and cleans up merged task branches.
"""

from dataclasses import dataclass, field
from pathlib import Path
import subprocess
import sys
from typing import Any, List, Optional, Sequence, Union

from ..langs.registry import get_default_profile
from .command_policy import parse_command
from .plan_slices import commit_message
from .test_synth import SpecTestSynthesizer, TestLockManifest
from .worktree_swarm import WorkerResult
from ..evolve.gate_lock import ImmutableGateLock


@dataclass
class MergeReport:
    """Outcome of merging a completed wave into the target factory branch."""

    target_branch: str
    merged_branches: List[str] = field(default_factory=list)
    conflicts: List[str] = field(default_factory=list)
    lock_intact: bool = True
    tests_passed: bool = False
    error: Optional[str] = None

    @property
    def success(self) -> bool:
        """True iff merge had no errors, no conflicts, intact locks, and passing tests."""
        return self.error is None and self.lock_intact and not self.conflicts and self.tests_passed


def _git(repo_root: Path, args: List[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo_root), *args],
        capture_output=True,
        text=True,
        timeout=60,
    )


def _ensure_target_branch(repo_root: Path, target_branch: str) -> Optional[str]:
    exists = _git(repo_root, ["rev-parse", "--verify", f"refs/heads/{target_branch}"])
    if exists.returncode == 0:
        proc = _git(repo_root, ["checkout", target_branch])
    else:
        proc = _git(repo_root, ["checkout", "-b", target_branch])
    if proc.returncode != 0:
        return f"Failed to checkout {target_branch}: {proc.stderr.strip()}"
    return None


def _run_suite(
    repo_root: Path, executor: Any = None, test_cmd: str = "", test_timeout: Optional[float] = None,
    budget: Any = None, profile: Any = None, test_selectors: Optional[Sequence[str]] = None,
) -> tuple[bool, Optional[str]]:
    prof = profile or get_default_profile()
    # An operator test command runs as given; selectors only narrow the profile's default command.
    cmd = test_cmd or prof.test_cmd(tuple(test_selectors or ()))
    label = "Test slice" if test_selectors and not test_cmd else "Full suite"
    base_timeout = float(prof.timeouts.get("test", 120.0)) if test_timeout is None else test_timeout
    # B1.2: cap to budget remaining time
    if budget is not None and hasattr(budget, "subprocess_timeout"):
        timeout = budget.subprocess_timeout(base_timeout)
    else:
        timeout = base_timeout
    if executor is not None:
        res = executor.run_command(cmd, cwd=repo_root, timeout_seconds=timeout)
        code = res.returncode if hasattr(res, "returncode") else int(res.get("exit_code", -1))
        return code == 0, None if code == 0 else f"{label} failed (exit_code={code})"
    argv = parse_command(cmd, allowed_programs=getattr(prof, "allowed_programs", None) or frozenset(),
                         allow_any_program=True)
    proc = subprocess.run(argv, cwd=str(repo_root), capture_output=True, text=True, timeout=timeout)
    return proc.returncode == 0, None if proc.returncode == 0 else f"{label} failed (exit_code={proc.returncode})"


class WorktreeMerger:
    """Deterministically merges passed worker branches and enforces test-lock integrity."""

    @staticmethod
    def merge_wave(
        repo_path: Union[Path, str],
        target_branch: str,
        results: List[WorkerResult],
        lock: Optional[TestLockManifest] = None,
        executor: Any = None,
        gate_lock: Any = None,
        gate_hmac_key: Optional[bytes] = None,
        test_cmd: str = "",
        test_timeout: Optional[float] = None,
        budget: Any = None,
        profile: Any = None,
        test_selectors: Optional[Sequence[str]] = None,
        plan_rev: int = 1,
        trailer_ctx: Any = None,
    ) -> MergeReport:
        """Checkout/create target_branch, merge passed branches with --no-ff, verify lock & tests.

        ``test_selectors`` narrows the post-merge suite to the tests of the tasks merged so far
        (later waves' tests are still red); ``None`` runs the whole suite, as on the final wave.
        """
        repo_root = Path(repo_path).resolve()
        merged: List[str] = []
        conflicts: List[str] = []

        branch_err = _ensure_target_branch(repo_root, target_branch)
        if branch_err is not None:
            return MergeReport(
                target_branch=target_branch,
                merged_branches=[],
                conflicts=[],
                lock_intact=False,
                tests_passed=False,
                error=branch_err,
            )

        head_proc = _git(repo_root, ["rev-parse", "HEAD"])
        pre_wave_sha = head_proc.stdout.strip() if head_proc.returncode == 0 else None

        # Tracked edits only: a failed wave resets --hard and would destroy them. Untracked
        # files survive that, and git merge itself refuses to overwrite them.
        dirty = _git(repo_root, ["status", "--porcelain", "--untracked-files=no"])
        if dirty.returncode == 0 and dirty.stdout.strip():
            return MergeReport(
                target_branch=target_branch,
                merged_branches=[],
                conflicts=[],
                lock_intact=False,
                tests_passed=False,
                error=(
                    "Dirty working tree blocks wave merge; commit or reset local changes first: "
                    + " ".join(line[3:] for line in dirty.stdout.splitlines() if line.strip())[:200]
                ),
            )

        for res in results:
            if res.error is not None or not res.tests_passed:
                continue
            merge_proc = _git(
                repo_root,
                [
                    "-c", "user.name=DarkOS",
                    "-c", "user.email=darkos@local",
                    "merge", "--no-ff", "--no-edit",
                    "-m", commit_message(
                        f"Merge {res.branch_name}", tuple(getattr(res, "req_ids", ()) or ()), plan_rev, trailer_ctx,
                    ),
                    res.branch_name,
                ],
            )
            if merge_proc.returncode != 0:
                diff_proc = _git(repo_root, ["diff", "--name-only", "--diff-filter=U"])
                conflict_files = [line.strip() for line in diff_proc.stdout.splitlines() if line.strip()]
                # Prefer real conflict paths; otherwise surface git's reason (often dirty tree).
                reason = conflict_files or [
                    (merge_proc.stderr or merge_proc.stdout or res.branch_name).strip().splitlines()[-1]
                    if (merge_proc.stderr or merge_proc.stdout)
                    else res.branch_name
                ]
                conflicts.extend(reason)
                _git(repo_root, ["merge", "--abort"])
                continue
            merged.append(res.branch_name)

        for branch in merged:
            _git(repo_root, ["branch", "-d", branch])

        lock_intact = True
        error: Optional[str] = None
        if gate_lock is not None:
            gate_violations = ImmutableGateLock.verify(repo_root, gate_lock, hmac_key=gate_hmac_key)
            if gate_violations:
                if pre_wave_sha:
                    _git(repo_root, ["reset", "--hard", pre_wave_sha])
                details = "; ".join(f"{v.path}: {v.reason}" for v in gate_violations)
                return MergeReport(
                    target_branch=target_branch,
                    merged_branches=[],
                    conflicts=conflicts,
                    lock_intact=False,
                    tests_passed=False,
                    error=f"Immutable gate lock violation after merge ({len(gate_violations)}): {details}",
                )

        if lock is not None:
            mismatches = SpecTestSynthesizer.verify_lock_intact(repo_root, lock)
            lock_intact = len(mismatches) == 0
            if not lock_intact:
                if pre_wave_sha:
                    _git(repo_root, ["reset", "--hard", pre_wave_sha])
                merged = []
                error = f"Test lock violation after merge: {', '.join(mismatches)}"

        if conflicts and error is None:
            error = f"Merge conflicts detected: {', '.join(conflicts)}"

        tests_passed = False
        if not conflicts and lock_intact:
            tests_passed, suite_err = _run_suite(
                repo_root, executor=executor, test_cmd=test_cmd, test_timeout=test_timeout, budget=budget,
                profile=profile, test_selectors=test_selectors,
            )
            if suite_err is not None:
                error = suite_err

        return MergeReport(
            target_branch=target_branch,
            merged_branches=merged,
            conflicts=conflicts,
            lock_intact=lock_intact,
            tests_passed=tests_passed,
            error=error,
        )
