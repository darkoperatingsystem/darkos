"""DarkOS Isolation Layer: runtime session helpers (config load, state merge, budget halt, finalize)."""

import json
import re
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from ..control.git import GitCommitter
from ..control.synthesizer import CodeSynthesizer


class FactoryConfigError(ValueError):
    """Raised when factory.config.json exists but cannot be used."""


def _load_factory_isolation_cfg(target_dir: Path) -> Dict[str, Any]:
    """Loads the isolation section of the first factory.config.json found.

    Returns {} when no config file exists. Raises FactoryConfigError when a config
    file exists but is unreadable or malformed, instead of silently dropping isolation.
    """
    candidates = [
        target_dir / "planning" / "factory.config.json",
        target_dir / ".planning" / "factory.config.json",
    ]
    for cfg_candidate in candidates:
        if cfg_candidate.is_file():
            try:
                cfg_data = json.loads(cfg_candidate.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise FactoryConfigError(f"Cannot parse {cfg_candidate}: {exc}") from exc
            if not isinstance(cfg_data, dict):
                raise FactoryConfigError(f"{cfg_candidate} must contain a JSON object")
            isolation = cfg_data.get("isolation", {})
            if not isinstance(isolation, dict):
                raise FactoryConfigError(f"'isolation' in {cfg_candidate} must be a JSON object")
            return isolation
    return {}


def _apply_state_update(
    current_state: Dict[str, Any],
    node_name: str,
    state_update: Dict[str, Any],
    on_event: Callable[[str, Dict[str, Any]], None],
) -> None:
    """Dispatches on_event callback and merges node state update into current state."""
    on_event(node_name, state_update)
    for k, v in state_update.items():
        if k in ("errors", "history") and isinstance(v, list):
            current_state.setdefault(k, []).extend(v)
        else:
            current_state[k] = v


def _find_budget_error(current_state: Dict[str, Any]) -> Optional[str]:
    """Returns the first error string reporting a tripped run budget, if any."""
    for err in current_state.get("errors", []) or []:
        if "Budget exceeded" in str(err):
            return str(err)
    return None


def _write_budget_halt_journal(
    current_state: Dict[str, Any], target_dir: Path, milestone: str, active_phase: str, budget_error: str
) -> None:
    """Writes a journal entry naming the tripped budget and records its path in state."""
    match = re.search(r"Budget exceeded:?\s*([A-Za-z_][A-Za-z0-9_]*)", budget_error)
    tripped = match.group(1) if match else "unknown"
    summary = f"Run halted: {budget_error} (tripped budget: {tripped})"
    try:
        result = GitCommitter.generate_journal_entry(
            target_dir,
            milestone,
            active_phase,
            current_state.get("test_results", {}) or {},
            summary=summary,
        )
    except Exception as exc:  # journaling must never mask the halt itself
        current_state.setdefault("history", []).append(
            f"Runtime: Failed to write budget-halt journal: {exc}"
        )
        return
    journal_path = getattr(result, "journal_path", result)
    if journal_path:
        current_state["journal_path"] = str(journal_path)
        current_state.setdefault("history", []).append(
            f"Runtime: Budget halt ({tripped}) journaled to {Path(str(journal_path)).name}."
        )


def _finalize_session(current_state: Dict[str, Any], target_dir: Path, milestone: str, active_phase: str) -> None:
    """Executes atomic commit or pre-synthesis rollback upon session termination."""
    is_shipped = current_state.get("status") == "shipped"
    is_passed = current_state.get("test_results", {}).get("passed", False)

    if is_shipped or is_passed:
        patched = CodeSynthesizer.commit_active(target_dir)
        current_state["rolled_back"] = False
        commit_res = GitCommitter.commit_on_pass(
            target_dir=target_dir,
            milestone=milestone,
            phase=active_phase,
            test_results=current_state.get("test_results", {}),
            paths=patched,
            ship_branch=True,
        )
        if not commit_res.success:
            current_state["status"] = "commit_failed"
            current_state.setdefault("errors", []).append(f"Commit failed: {commit_res.error}")
        elif (
            patched
            and (target_dir / ".git").is_dir()
            and not commit_res.commit_sha
            and GitCommitter._paths_dirty(target_dir, patched)
        ):
            current_state["status"] = "commit_failed"
            current_state.setdefault("errors", []).append(
                "Patched files remain uncommitted; refusing to report SHIPPED."
            )
        current_state["commit_sha"] = commit_res.commit_sha
        current_state["branch"] = commit_res.branch
        current_state["journal_path"] = str(commit_res.journal_path) if commit_res.journal_path else None
        current_state["files_staged"] = commit_res.files_staged
        if commit_res.journal_path:
            sha_label = commit_res.commit_sha or "clean"
            current_state.setdefault("history", []).append(
                f"Git Committer: Generated journal {commit_res.journal_path.name} and committed SHA {sha_label}."
            )
    else:
        rollback_info = CodeSynthesizer.rollback_active(target_dir)
        if rollback_info and rollback_info.get("rolled_back") and rollback_info.get("restored_count", 0) > 0:
            count = rollback_info["restored_count"]
            current_state["rolled_back"] = True
            current_state["rollback_info"] = rollback_info
            current_state.setdefault("history", []).append(
                f"Runtime: Non-convergent session rolled back {count} file(s) to pre-synthesis baseline."
            )
        budget_error = _find_budget_error(current_state)
        if budget_error:
            _write_budget_halt_journal(current_state, target_dir, milestone, active_phase, budget_error)
