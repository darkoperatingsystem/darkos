"""Step 5: preflight checks and default budgets."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..control.budget import BudgetTracker
from ..langs.python_profile import PythonProfile as _PythonProfile
from .project import git

_DEFAULTS = (("max_tokens", "DARKOS_MAKE_MAX_TOKENS", 2_000_000, int),
             ("max_seconds", "DARKOS_MAKE_MAX_SECONDS", 3600, float),
             ("max_llm_calls", "DARKOS_MAKE_MAX_LLM_CALLS", 200, int))
_ENV_PLAIN = {"max_tokens": "DARKOS_MAX_TOKENS", "max_seconds": "DARKOS_MAX_SECONDS", "max_llm_calls": "DARKOS_MAX_LLM_CALLS"}


@dataclass
class Check:
    name: str
    ok: bool
    detail: str
    fatal: bool = True


def apply_budget_defaults(args: Any) -> None:
    """Fill unset budget flags with make defaults (env-overridable); a value <= 0 means unlimited.

    Records where each effective value came from (flag, env, default) for reports and --check.
    Processes --budget-time and --budget-tokens alias flags first.
    """
    # Apply alias flags first — must happen before mock check so budget_time/budget_tokens
    # are wired into max_seconds/max_tokens even in mock runs (enforcement still fires).
    bt = getattr(args, "budget_time", None)
    if bt is not None and getattr(args, "max_seconds", None) is None:
        args.max_seconds = float(bt)
    bk = getattr(args, "budget_tokens", None)
    if bk is not None and getattr(args, "max_tokens", None) is None:
        args.max_tokens = int(bk)
    if getattr(args, "mock", False):
        return
    sources: Dict[str, str] = {}
    for attr, env, default, cast in _DEFAULTS:
        val = getattr(args, attr, None)
        if val is not None:
            sources[attr] = "flag"
        elif os.environ.get(_ENV_PLAIN[attr]):
            sources[attr] = "env"
        elif os.environ.get(env):
            val, sources[attr] = cast(os.environ[env]), "env"
        else:
            val, sources[attr] = cast(default), "default"
        setattr(args, attr, None if val is not None and val <= 0 else val)
    try:
        args._budget_sources = sources
    except AttributeError:
        pass


def budget_summary(args: Any) -> str:
    """Effective ceilings with their source, e.g. 'max_tokens=2000000 (default), ...'."""
    if getattr(args, "mock", False):
        return "n/a (mock)"
    b = BudgetTracker.from_env(getattr(args, "max_tokens", None), getattr(args, "max_seconds", None),
                               getattr(args, "max_llm_calls", None))
    sources: Dict[str, str] = getattr(args, "_budget_sources", {}) or {}
    parts = []
    for attr, val in (("max_tokens", b.max_tokens), ("max_seconds", b.max_seconds), ("max_llm_calls", b.max_calls)):
        shown = "unlimited" if val is None else (f"{val:g}" if isinstance(val, float) else str(val))
        src = sources.get(attr) or ("flag" if getattr(args, attr, None) is not None else
                                    ("env" if val is not None else "default"))
        parts.append(f"{attr}={shown} ({src})")
    return ", ".join(parts)


SANDBOX_IMAGE = _PythonProfile().sandbox_image


def _sandbox_image_for(args: Any, profile: Any = None) -> str:
    """Prefer --image, then the selected language profile, then the Python default."""
    override = getattr(args, "image", None)
    if override:
        return str(override)
    if profile is not None and getattr(profile, "sandbox_image", None):
        return str(profile.sandbox_image)
    lang = getattr(args, "lang", None)
    if lang:
        try:
            from ..langs.registry import get
            return get(lang).sandbox_image or SANDBOX_IMAGE
        except Exception:
            pass
    return SANDBOX_IMAGE


def _image_check(rt: str, image: str) -> Check:
    """Tests and red baselines run in this image; a missing one halts the run after the LLM spend."""
    import subprocess
    try:
        ok = subprocess.run([rt, "image", "inspect", image], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        ok = False
    if ok:
        return Check("sandbox-image", True, f"{image} present")
    return Check("sandbox-image", False, f"sandbox image {image} not built. Run `darkos image build` "
                 "(or `darkos bootstrap --apply --build-image`)")


def _darklang_check(args: Any) -> Optional[Check]:
    """The SMT pre-flight needs the DarkLang verifier unless SMT is mocked."""
    if getattr(args, "mock", False) or getattr(args, "allow_mock_smt", False):
        return None
    from ..lang.bridge import RustDarkLangBridge
    found = RustDarkLangBridge.find_binary()
    if found is not None:
        return Check("darklang", True, f"verifier found ({found})")
    return Check("darklang", False, "DarkLang verifier not found (needed for SMT verification). Build it with "
                 "`darkos bootstrap --apply --build-darklang`, set DARKLANG_BIN, or pass --allow-mock-smt to skip real SMT")


def _agent_check(args: Any) -> Optional[Check]:
    agent = getattr(args, "llm_cvm", None)
    if not agent or getattr(args, "mock", False):
        return None
    try:
        from ..agents import agent_preflight
    except ImportError:
        return Check("agent", True, "agent preflight unavailable (skipped)", fatal=False)
    auth = getattr(args, "auth", "auto") or "auto"
    try:
        res = agent_preflight(agent, auth="subscription" if auth == "auto" else auth,
                              backend=getattr(args, "cvm_backend", "auto") or "auto")
    except Exception as exc:
        return Check("agent", False, f"agent preflight raised {type(exc).__name__}: {exc}")
    detail = "; ".join(map(str, res.problems)) if not res.ok else f"{agent} ready (cvm, {auth} auth)"
    if not res.ok and res.hints:
        detail += " | " + "; ".join(map(str, res.hints))
    return Check("agent", bool(res.ok), detail)


def run_preflight(args: Any, project: Optional[Path] = None, need_intent: bool = False,
                  yes_unbounded: bool = False, profile: Any = None) -> List[Check]:
    mock = bool(getattr(args, "mock", False))
    checks = [Check("git", shutil.which("git") is not None, "git found" if shutil.which("git") else "git not on PATH")]
    if project is not None and git(Path(project), "rev-parse", "--git-dir").returncode != 0:
        checks.append(Check("repo", False, f"{project} is not a git repository"))
    if need_intent and project is not None:
        has = (Path(project) / "planning" / "INTENT.md").is_file()
        checks.append(Check("intent", has, "planning/INTENT.md present" if has else f"no planning/INTENT.md in {project}"))
    cvm, cli = getattr(args, "llm_cvm", None), getattr(args, "llm_cli", None)
    provider = (os.environ.get("DARKOS_LLM_PROVIDER") or "").lower() == "cli"
    if mock:
        checks.append(Check("llm", True, "mock client (offline)"))
    elif not (cvm or cli or provider):
        checks.append(Check("llm", False, "no coding agent selected: pass --llm-cvm, --llm-cli claude|agy, or --mock"))
    else:
        checks.append(Check("llm", True, f"{'cvm' if cvm else 'cli'} agent selected"))
        if cvm:
            if (c := _agent_check(args)) is not None:
                checks.append(c)
    executor = (getattr(args, "executor", None) or "auto").lower()
    rt = next((r for r in ("docker", "podman") if shutil.which(r)), None)
    if not mock and (cvm or executor in ("docker", "cvm")):
        checks.append(Check("container", rt is not None, f"runtime {rt}" if rt else "no docker/podman on PATH"))
        if rt is not None:
            checks.append(_image_check(rt, _sandbox_image_for(args, profile)))
    elif not mock and executor == "auto" and rt is not None:
        # `auto` runs tests and the red baseline in the container whenever a runtime exists,
        # so the image must be there too; without a runtime `auto` stops with its own error.
        checks.append(_image_check(rt, _sandbox_image_for(args, profile)))
    if (d := _darklang_check(args)) is not None:
        checks.append(d)
    b = BudgetTracker.from_env(getattr(args, "max_tokens", None), getattr(args, "max_seconds", None),
                               getattr(args, "max_llm_calls", None))
    if mock or b.enabled or yes_unbounded:
        checks.append(Check("budget", True, "n/a (mock)" if mock else (budget_summary(args) if b.enabled else "unbounded (--yes-unbounded)")))
    else:
        checks.append(Check("budget", False, "no token/time/call budget; set --max-tokens/--max-seconds/--max-llm-calls or pass --yes-unbounded"))
    return checks


def render_checks(checks: List[Check]) -> str:
    return "\n".join(f"  [{'ok' if c.ok else ('FAIL' if c.fatal else 'warn')}] {c.name}: {c.detail}" for c in checks)


def preflight_ok(checks: List[Check]) -> bool:
    return all(c.ok or not c.fatal for c in checks)
