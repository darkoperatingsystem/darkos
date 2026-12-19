"""DarkOS Control Layer: scoped in-process repair for reconcilable non_goal_breach vetoes (Phase 69.4 T4/T6).

Restores ONLY exact non-goal breach files inside a worker worktree to their pre-wave (repo HEAD) content, or deletes them when the wave
created them. Never invokes git reset/checkout/clean/stash (read-only ``git ls-tree``/``cat-file`` only); refuses symlinks and out-of-repo paths.
Anything it cannot repair safely yields the no-op result so the reconciler escalates.
"""

from pathlib import Path
import subprocess
from typing import Any, Callable, List, Optional, Sequence, Tuple

from .intent_anchor import IntentAnchor
from .poset_reconciler import AlignmentStratum
from .trajectory import TrajectorySentinel, TrajectorySnapshot, _under

RepairResult = Tuple[int, str, Callable[[], None]]
# (worktree_root, rel_path, pre_wave_bytes_or_None_if_new, current_bytes_or_None, owning_result)
_Plan = Tuple[Path, str, Optional[bytes], Optional[bytes], Any]


def noop_repair(_stratum: AlignmentStratum, _snap: TrajectorySnapshot) -> RepairResult:
    return 0, "no_auto_repair_configured", lambda: None


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, timeout=30, check=False)


def _pre_wave(repo_root: Path, rel: str) -> Tuple[bool, Optional[bytes]]:
    """Return ``(ok, content)``; content is None when the path is absent from HEAD (created by the wave)."""
    ls = _git(repo_root, "ls-tree", "HEAD", "--", rel)
    if ls.returncode != 0:
        return False, None
    out = ls.stdout.decode("utf-8", "replace").strip()
    if not out:
        return True, None
    meta, _, name = out.partition("\t")
    parts = meta.split()
    if name != rel or len(parts) != 3 or parts[1] != "blob" or parts[0] == "120000":
        return False, None
    blob = _git(repo_root, "cat-file", "blob", parts[2])
    return (blob.returncode == 0, blob.stdout if blob.returncode == 0 else None)


def _has_symlink(root: Path, rel: str) -> bool:
    cur = root
    for part in Path(rel).parts:
        cur = cur / part
        if cur.is_symlink():
            return True
    return False


class ScopedNonGoalRepair:
    """Callable repair fn for one wave: ``(stratum, snapshot) -> (tokens, detail, rollback)``."""

    def __init__(self, repo_root: Path, anchor: IntentAnchor, results: Sequence[Any]) -> None:
        self.repo_root, self.anchor, self.results = Path(repo_root), anchor, results

    def _breaches(self, wt: Path, files: Sequence[str]) -> Optional[List[str]]:
        """Exact non-goal files from ``files``; None when any is unsafe (symlink, out-of-root, ``..``)."""
        forbidden = {p for ng in self.anchor.non_goals for p in ng.forbidden_paths}
        canon = TrajectorySentinel(wt, self.anchor).canonicalize_rel_path
        found: List[str] = []
        for raw in files:
            norm, real = canon(raw)
            if norm is None or real is None:
                return None  # '..', absolute, out-of-root or symlink-escaping path in the wave: refuse everything
            if _under(norm, forbidden) or _under(real, forbidden):
                if norm != real or _has_symlink(wt, norm):
                    return None
                found.append(norm)
        return sorted(set(found))

    def _plan(self) -> Optional[List[_Plan]]:
        plan: List[_Plan] = []
        forbidden = {p for ng in self.anchor.non_goals for p in ng.forbidden_paths}
        for r in self.results:
            wt, files = getattr(r, "worktree_path", None), list(getattr(r, "modified_files", None) or [])
            if not files:
                continue
            if not wt or not Path(wt).is_dir():
                if any(_under(str(f).replace("\\", "/"), forbidden) for f in files):
                    return None  # breach reported but no live worktree to repair
                continue
            wt = Path(wt)
            if wt.is_symlink() or wt.resolve() == self.repo_root.resolve():
                return None
            rels = self._breaches(wt, files)
            if rels is None:
                return None
            for rel in rels:
                ok, pre = _pre_wave(self.repo_root, rel)
                if not ok:
                    return None
                f = wt / rel
                cur = f.read_bytes() if f.is_file() else None
                if f.exists() and not f.is_file():
                    return None
                plan.append((wt, rel, pre, cur, r))
        return plan or None

    def __call__(self, _stratum: AlignmentStratum, snap: TrajectorySnapshot) -> RepairResult:
        if set(snap.signals.hard_vetoes) != {"non_goal_breach"}:
            return noop_repair(_stratum, snap)
        plan = self._plan()
        if plan is None:
            return 0, "no_safe_scoped_repair", lambda: None
        before = {id(r): list(getattr(r, "modified_files", [])) for _, _, _, _, r in plan}

        def apply(pairs: List[Tuple[Path, str, Optional[bytes]]]) -> None:
            for wt, rel, data in pairs:
                f = wt / rel
                if data is None:
                    f.unlink(missing_ok=True)
                else:
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_bytes(data)

        apply([(wt, rel, pre) for wt, rel, pre, _, _ in plan])
        for wt, rel, pre, _, r in plan:
            r.modified_files[:] = [m for m in r.modified_files if TrajectorySentinel(wt, self.anchor).canonicalize_rel_path(m)[0] != rel]

        def rollback() -> None:
            apply([(wt, rel, cur) for wt, rel, _, cur, _ in plan])
            for _, _, _, _, r in plan:
                r.modified_files[:] = before[id(r)]

        return 0, f"restored_non_goal_files: {sorted({rel for _, rel, *_ in plan})}", rollback
