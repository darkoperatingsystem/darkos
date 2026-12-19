"""DarkOS Control Layer: bounded, read-only worker diff metrics (modified LOC + added-line text) for the trajectory sentinel."""
from __future__ import annotations

from pathlib import Path
import subprocess
from typing import Any, Sequence, Tuple

MAX_DIFF_BYTES = 1_000_000
MAX_UNTRACKED_BYTES = 200_000


def _git(cwd: Path, *args: str) -> str:
    try:
        out = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, timeout=20, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.stdout[:MAX_DIFF_BYTES].decode("utf-8", "replace") if out.returncode == 0 else ""


def worker_diff(root: Path, results: Sequence[Any]) -> Tuple[int, str]:
    """Return ``(max_modified_loc_per_worker, added_text)`` from each worker worktree vs the root HEAD; ``(0, "")`` when unavailable."""
    base = _git(root, "rev-parse", "HEAD").strip()
    max_loc, chunks, total = 0, [], 0
    for r in results:
        wt = getattr(r, "worktree_path", None)
        if not base or wt is None or not Path(wt).is_dir():
            continue
        wt, loc = Path(wt), 0
        for line in _git(wt, "diff", "--no-color", "--no-ext-diff", "-U0", base).splitlines():
            if line.startswith(("+++", "---")):
                continue
            if line[:1] in "+-" and line:
                loc += 1
                if line[0] == "+" and total < MAX_DIFF_BYTES:
                    chunks.append(line[1:])
                    total += len(line)
        for rel in _git(wt, "ls-files", "--others", "--exclude-standard").splitlines()[:200]:
            try:
                text = (wt / rel).read_bytes()[:MAX_UNTRACKED_BYTES].decode("utf-8", "replace")
            except OSError:
                continue
            loc += text.count("\n") + 1
            if total < MAX_DIFF_BYTES:
                chunks.append(text)
                total += len(text)
        max_loc = max(max_loc, loc)
    return max_loc, "\n".join(chunks)
