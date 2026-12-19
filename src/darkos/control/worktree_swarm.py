"""
DarkOS Control Layer: Phase 4 Multi-Worker Git Worktree Swarm Runner.

Executes topological DAG waves in isolated ephemeral git worktrees with
per-worker BudgetTracker ceilings, owned-file / test-lock write filtering,
targeted verification, and guaranteed worktree cleanup.
"""

import asyncio
from dataclasses import dataclass, field
import hashlib
import logging
from pathlib import Path
import posixpath
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, Union

from ..langs.registry import get_default_profile
from .budget import BudgetTracker
from .command_policy import parse_command
from .plan_amend import DependencyDiscovered
from .planner_dag import MAX_MODULE_LOC
from .plan_slices import commit_message, test_slice_for
from .synthesizer import is_protected_test_path
from ..evolve.gate_lock import GateLockViolationError, is_immutable_gate_path

logger = logging.getLogger(__name__)


@dataclass
class WorkerResult:
    """Telemetry and outcome for a single isolated worktree task execution."""

    task_id: str
    worker_id: str
    worktree_path: Path
    branch_name: str
    modified_files: List[str]
    tests_passed: bool
    tokens_used: int
    duration_seconds: float
    error: Optional[str] = None
    committed_files: List[str] = field(default_factory=list)  # files the worker committed on the task branch
    req_ids: Tuple[str, ...] = ()
    test_slice: Optional[Tuple[str, ...]] = None  # selectors the worker verified against; None => whole suite
    discovery: Optional[DependencyDiscovered] = None  # set when the task failed for want of another task's file


def _norm_rel(path: str) -> str:
    norm = posixpath.normpath(path.strip().replace("\\", "/"))
    while norm.startswith("./"):
        norm = norm[2:]
    return "" if norm == "." else norm


def _has_symlink(root: Path, rel: Path) -> bool:
    cur = root
    for part in rel.parts:
        cur = cur / part
        if cur.is_symlink():
            return True
    return False


def _run_git(repo_path: Path, args: List[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo_path), *args], capture_output=True, text=True, timeout=60)


def _child_budget(template: Optional[BudgetTracker]) -> Any:
    """Return per-worker budget.  RunBudget templates are returned directly (shared accounting).
    Plain BudgetTracker templates are copied as before (legacy path).
    """
    if template is None:
        return BudgetTracker()
    try:
        from .run_budget import RunBudget as _RB
        if isinstance(template, _RB):
            return template  # all workers share the same RunBudget root counters
    except ImportError:
        pass
    return BudgetTracker(max_tokens=template.max_tokens, max_seconds=template.max_seconds, max_calls=template.max_calls)


def _extract_files(response: Any) -> List[Dict[str, str]]:
    if not isinstance(response, dict):
        return []
    return [
        {"path": str(item["path"]), "content": str(item["content"])}
        for item in (response.get("files") or [])
        if isinstance(item, dict) and "path" in item and "content" in item
    ]


def _declared_discovery(response: Any, task_id: str) -> Optional[DependencyDiscovered]:
    """A worker LLM may answer ``{"dependency_discovered": {"need_paths": [...], "evidence": ..., "suggested_req": ...}}``."""
    raw = response.get("dependency_discovered") if isinstance(response, dict) else None
    if not isinstance(raw, dict):
        return None
    paths = raw.get("need_paths") or ([raw["need_path"]] if raw.get("need_path") else [])
    norm = tuple(p for p in (_norm_rel(str(x)) for x in paths if isinstance(x, str)) if p and not p.startswith("/") and ".." not in p.split("/"))
    if not norm:
        return None
    req = raw.get("suggested_req")
    return DependencyDiscovered(task_id, norm, str(raw.get("evidence", ""))[:500], str(req) if req else None)


def _estimate_tokens(response: Any, sys_prompt: str, user_prompt: str) -> int:
    if isinstance(response, dict):
        if "tokens_used" in response:
            return max(0, int(response["tokens_used"]))
        usage = response.get("usage")
        if isinstance(usage, dict) and "total_tokens" in usage:
            return max(0, int(usage["total_tokens"]))
    return (len(sys_prompt) + len(user_prompt) + len(str(response))) // 4


class WorktreeSwarmRunner:
    """Runs DAG task waves concurrently inside isolated git worktrees."""

    SYSTEM_PROMPT = (
        "You are an implementation worker in a DarkOS swarm. "
        "Modify ONLY your assigned owned_files. Never touch locked test files. "
        'Return JSON: {"files": [{"path": "...", "content": "..."}]}. '
        "If the task cannot work without a file you do not own, do not write it: return "
        '{"dependency_discovered": {"need_paths": ["..."], "evidence": "...", "suggested_req": "REQ-n"}} instead.'
    )

    def __init__(
        self, repo_path: Union[Path, str], executor: Any = None, llm_client: Any = None,
        per_worker_budget: Optional[BudgetTracker] = None, max_concurrency: int = 4,
        test_cmd: str = "", test_timeout: Optional[float] = None, keep_worktrees: bool = False,
        profile: Any = None, plan_rev: int = 1, trailer_ctx: Any = None,
    ) -> None:
        self.repo_path, self.executor, self.llm_client = Path(repo_path).resolve(), executor, llm_client
        self.per_worker_budget, self.max_concurrency = per_worker_budget, max(1, int(max_concurrency))
        self.profile = profile or get_default_profile()
        self.test_cmd = test_cmd or self.profile.test_cmd()
        self.test_timeout = test_timeout
        self.keep_worktrees = keep_worktrees  # opt-in: caller must call cleanup_worktrees(results)
        self.plan_rev, self.trailer_ctx = int(plan_rev), trailer_ctx

    async def execute_wave(
        self, wave: List[Any], spec: Any, lock: Any = None, gate_lock: Any = None
    ) -> List[WorkerResult]:
        """Execute all tasks in a wave concurrently with bounded semaphore concurrency."""
        sem = asyncio.Semaphore(self.max_concurrency)

        async def _guarded(idx: int, task: Any) -> WorkerResult:
            worker_id = f"worker-{idx:02d}-{task.task_id}"
            async with sem:
                return await asyncio.to_thread(self._run_task_sync, task, worker_id, spec, lock, gate_lock)

        return list(await asyncio.gather(*(_guarded(i, t) for i, t in enumerate(wave))))

    def _run_task_sync(
        self, task: Any, worker_id: str, spec: Any, lock: Any, gate_lock: Any = None
    ) -> WorkerResult:
        start = time.monotonic()
        safe_id = "".join(c if c.isalnum() or c in ("-", "_") else "-" for c in str(task.task_id))
        branch_name = f"darkos/task-{safe_id}"
        wt_path = Path(tempfile.mkdtemp(prefix=f"darkos-wt-{safe_id}-"))
        budget = _child_budget(self.per_worker_budget)
        modified: List[str] = []
        added = False
        req_ids = tuple(getattr(task, "req_ids", ()) or ())
        test_slice = self.slice_for(task, lock)

        def _result(passed: bool, error: Optional[str] = None, discovery: Optional[DependencyDiscovered] = None) -> WorkerResult:
            # Use per-worker local_tokens when available (RunBudget); fall back to tokens_used
            worker_tokens = getattr(budget, "local_tokens", None)
            if worker_tokens is None:
                worker_tokens = budget.tokens_used
            return WorkerResult(
                task.task_id, worker_id, wt_path, branch_name, modified,
                passed, worker_tokens, time.monotonic() - start, error, list(modified),
                req_ids, test_slice, discovery,
            )

        try:
            _run_git(self.repo_path, ["branch", "-D", branch_name])
            add_proc = _run_git(self.repo_path, ["worktree", "add", "-b", branch_name, str(wt_path), "HEAD"])
            if add_proc.returncode != 0:
                return _result(False, f"git worktree add failed: {add_proc.stderr.strip()}")
            added = True
            self._sync_locked_tests(wt_path, lock)

            response = self._invoke_llm(task, wt_path, spec, budget, lock=lock)
            declared = _declared_discovery(response, task.task_id)
            if declared is not None:
                return _result(False, f"dependency_discovered: {', '.join(declared.need_paths)}", declared)
            modified = self._apply_filtered_writes(
                wt_path, task, lock, _extract_files(response), gate_lock=gate_lock
            )
            loc = sum(len((wt_path / m).read_text(encoding="utf-8").splitlines()) for m in modified if (wt_path / m).is_file())
            if loc > MAX_MODULE_LOC:
                if len(getattr(task, "owned_files", ()) or ()) > 1:
                    return _result(False, f"loc_cap: wrote {loc} lines (> {MAX_MODULE_LOC}); task needs splitting")
                logger.warning("Task %s wrote %d lines (> %d) in one file; Standard 31", task.task_id, loc, MAX_MODULE_LOC)
            if modified:
                _run_git(wt_path, ["add", "--", *modified])
                commit_proc = _run_git(
                    wt_path,
                    ["-c", "user.name=DarkOS", "-c", "user.email=darkos@local", "commit", "-m",
                     commit_message(f"darkos: task {task.task_id}", req_ids, self.plan_rev, self.trailer_ctx)],
                )
                if commit_proc.returncode != 0:
                    return _result(False, f"git commit failed: {commit_proc.stderr.strip()}")

            output: List[str] = []
            tests_passed, test_err = self._run_verification(wt_path, test_slice, output_sink=output)
            found = None if tests_passed else self._discover(task, "\n".join(output))
            if found is not None:
                return _result(False, f"dependency_discovered: {', '.join(found.need_paths)}", found)
            return _result(tests_passed, test_err)
        except Exception as exc:  # noqa: BLE001
            return _result(False, str(exc))
        finally:
            if not (self.keep_worktrees and added):
                self._remove_worktree(wt_path)

    def _remove_worktree(self, wt_path: Path) -> None:
        _run_git(self.repo_path, ["worktree", "remove", "--force", str(wt_path)])
        shutil.rmtree(wt_path, ignore_errors=True)

    def cleanup_worktrees(self, results: Sequence[Any]) -> None:
        """Remove kept worker worktrees (idempotent). Only touches ``darkos-wt-*`` dirs, never the main repo."""
        for r in results:
            wt = getattr(r, "worktree_path", None)
            if wt and Path(wt).name.startswith("darkos-wt-") and Path(wt).resolve() != self.repo_path:
                self._remove_worktree(Path(wt))

    def commit_repairs(self, results: Sequence[Any]) -> List[str]:
        """Commit repaired files (committed but no longer in ``modified_files``) on each kept task branch.

        Uses scoped ``git add -- <exact files>`` + commit inside the task's own worktree only. Returns files committed.
        """
        done: List[str] = []
        for r in results:
            wt = Path(getattr(r, "worktree_path", None) or "")
            if not wt.name.startswith("darkos-wt-") or not wt.is_dir() or wt.resolve() == self.repo_path:
                continue
            kept = {_norm_rel(m) for m in (getattr(r, "modified_files", None) or [])}
            fixed = [f for f in (_norm_rel(c) for c in (getattr(r, "committed_files", None) or [])) if f and f not in kept]
            if not fixed or any(Path(f).is_absolute() or ".." in Path(f).parts for f in fixed):
                continue
            _run_git(wt, ["add", "--", *fixed])
            if _run_git(wt, ["diff", "--cached", "--quiet"]).returncode == 0:
                continue
            msg = f"darkos: alignment repair {r.task_id}"
            if _run_git(wt, ["-c", "user.name=DarkOS", "-c", "user.email=darkos@local", "commit", "-m", msg]).returncode == 0:
                done.extend(fixed)
        return done

    def _sync_locked_tests(self, wt_path: Path, lock: Any) -> None:
        wt_root = wt_path.resolve()
        for raw_rel, expected_hash in (getattr(lock, "hashes", {}) or {}).items():
            norm = _norm_rel(str(raw_rel))
            rel = Path(norm)
            if not norm or norm.startswith("/") or rel.is_absolute() or ".." in rel.parts:
                continue
            if _has_symlink(self.repo_path, rel) or _has_symlink(wt_root, rel):
                continue
            src, dst = self.repo_path / rel, wt_root / rel
            try:
                src.resolve().relative_to(self.repo_path)
                dst.resolve().relative_to(wt_root)
            except ValueError:
                continue
            if src.is_file() and (not dst.exists() or (dst.is_file() and hashlib.sha256(dst.read_bytes()).hexdigest() != expected_hash)):
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)

    def _invoke_llm(self, task: Any, wt_path: Path, spec: Any, budget: BudgetTracker, lock: Any = None) -> Any:
        if self.llm_client is None:
            return {"files": []}
        budget.before_call()
        from .context_collector import build_worker_prompt

        user_prompt = build_worker_prompt(wt_path, task, spec, lock=lock, profile=self.profile)
        if hasattr(self.llm_client, "complete"):
            resp = self.llm_client.complete(system_prompt=self.SYSTEM_PROMPT, user_prompt=user_prompt, json_output=True)
        elif callable(self.llm_client):
            resp = self.llm_client(task, wt_path, spec)
        else:
            raise TypeError("llm_client must implement .complete() or be callable")
        budget.record_tokens(_estimate_tokens(resp, self.SYSTEM_PROMPT, user_prompt))
        return resp

    def _apply_filtered_writes(
        self, wt_path: Path, task: Any, lock: Any, proposed_files: List[Dict[str, str]], gate_lock: Any = None
    ) -> List[str]:
        owned: Set[str] = {_norm_rel(p) for p in getattr(task, "owned_files", set())}
        locked: Set[str] = {_norm_rel(p) for p in (getattr(lock, "hashes", {}) or {}).keys()}
        gate_hashes: Set[str] = {_norm_rel(p) for p in (getattr(gate_lock, "hashes", {}) or {}).keys()}
        written: List[str] = []

        for entry in proposed_files:
            raw_rel = entry["path"]
            rel_obj = Path(raw_rel)
            if rel_obj.is_absolute() or ".." in rel_obj.parts:
                logger.warning("Rejected unsafe path %r in task %s", raw_rel, task.task_id)
                continue
            norm = _norm_rel(raw_rel)
            if norm in locked or is_protected_test_path(norm, profile=self.profile):
                logger.warning("Rejected protected test path %r in task %s", norm, task.task_id)
                continue
            if is_immutable_gate_path(norm) or norm in gate_hashes:
                msg = f"Rejected immutable gate path '{norm}' in task {task.task_id}"
                logger.error(msg)
                raise GateLockViolationError(msg)
            if norm not in owned:
                logger.warning("Rejected unowned path %r in task %s", norm, task.task_id)
                continue
            target = (wt_path / norm).resolve()
            resolved_rel = target.relative_to(wt_path.resolve()).as_posix()
            if is_immutable_gate_path(resolved_rel) or resolved_rel in gate_hashes:
                msg = f"Rejected symlink write '{norm}' -> immutable gate path '{resolved_rel}' in task {task.task_id}"
                logger.error(msg)
                raise GateLockViolationError(msg)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(entry["content"], encoding="utf-8")
            written.append(norm)
        return written

    def slice_for(self, task: Any, lock: Any) -> Optional[Tuple[str, ...]]:
        """The task's REQ slice, or None when verification must run the whole suite.

        An operator-supplied test command always runs as given.
        """
        if self.test_cmd != self.profile.test_cmd():
            return None
        return test_slice_for(task, lock, self.profile)

    def _discover(self, task: Any, output: str) -> Optional[DependencyDiscovered]:
        parse = getattr(self.profile, "missing_dependency_paths", None)
        owned = {_norm_rel(p) for p in getattr(task, "owned_files", set())}
        paths = tuple(p for p in (parse(output) if callable(parse) else ()) if _norm_rel(p) not in owned)
        if not paths:
            return None
        line = next((ln.strip() for ln in output.splitlines() if "rror" in ln and any(Path(p).stem in ln for p in paths)), "")
        return DependencyDiscovered(task.task_id, paths, line[:500])

    def _run_verification(
        self, wt_path: Path, test_slice: Optional[Tuple[str, ...]] = None, output_sink: Optional[List[str]] = None,
    ) -> tuple[bool, Optional[str]]:
        from .budget import BudgetExceededError as _BudgetExceededError
        cmd = self.profile.test_cmd(test_slice) if test_slice else (self.test_cmd or self.profile.test_cmd())
        budget = self.per_worker_budget
        base_timeout = float(self.profile.timeouts.get("test", 60.0)) if self.test_timeout is None else float(self.test_timeout)
        # B1.2: clamp subprocess timeout to budget remaining time
        if budget is not None and hasattr(budget, "subprocess_timeout"):
            timeout = budget.subprocess_timeout(base_timeout)
        else:
            timeout = base_timeout
        if self.executor is not None:
            kw: dict = {}
            if timeout is not None:
                kw["timeout_seconds"] = timeout
            try:
                res = self.executor.run_command(cmd, cwd=wt_path, **kw)
            except Exception as exc:  # noqa: BLE001
                if budget is not None and budget.remaining_seconds() <= 1.0:
                    raise _BudgetExceededError(
                        "max_seconds",
                        getattr(budget, "max_seconds", 0) or 0,
                        getattr(budget, "elapsed", 0.0),
                    ) from exc
                raise
            code = res.returncode if hasattr(res, "returncode") else int(res.get("exit_code", -1))
            if output_sink is not None:
                get = (lambda k: getattr(res, k, "")) if not isinstance(res, dict) else (lambda k: res.get(k, ""))
                output_sink.append(f"{get('stdout') or ''}\n{get('stderr') or ''}")
            return code == 0, None if code == 0 else f"Verification failed (exit_code={code})"
        allowed = getattr(self.profile, "allowed_programs", None)
        argv = parse_command(cmd, allowed_programs=allowed or frozenset(), allow_any_program=True)
        try:
            proc = subprocess.run(argv, cwd=str(wt_path), capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as _te:
            if budget is not None and budget.remaining_seconds() <= 1.0:
                raise _BudgetExceededError(
                    "max_seconds",
                    getattr(budget, "max_seconds", 0) or 0,
                    getattr(budget, "elapsed", 0.0),
                ) from _te
            return False, f"Verification timed out after {timeout:.0f}s"
        if output_sink is not None:
            output_sink.append(f"{proc.stdout}\n{proc.stderr}")
        return proc.returncode == 0, None if proc.returncode == 0 else f"Verification failed (exit_code={proc.returncode})"
