"""Pure filesystem/env preflight for running an agent in cvm. Never reads credential contents."""

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from ..toolreg import resolve_executable
from .spec import AGENT_NAMES, API_KEY_ENV, AUTH_MODES, CREDENTIAL_FILES, LOGIN_HINTS, SUBSCRIPTION_ENV


@dataclass
class PreflightResult:
    ok: bool
    problems: List[str] = field(default_factory=list)
    hints: List[str] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)


def _home(env: Mapping[str, str]) -> Path:
    return Path(env.get("HOME") or Path.home())


def agent_preflight(
    agent: str,
    auth: str = "subscription",
    cvm_bin: Optional[str] = None,
    backend: str = "auto",
    env: Optional[Mapping[str, str]] = None,
) -> PreflightResult:
    """Check cvm, a container runtime and the agent's login exist. No network, no agent run."""
    e = os.environ if env is None else env
    problems: List[str] = []
    hints: List[str] = []
    details: Dict[str, Any] = {"agent": agent, "auth": auth}
    if agent not in AGENT_NAMES:
        return PreflightResult(False, [f"unknown agent {agent!r}; expected one of {AGENT_NAMES}"], [], details)
    if auth not in AUTH_MODES:
        return PreflightResult(False, [f"unknown auth mode {auth!r}; expected one of {AUTH_MODES}"], [], details)
    mode = "subscription" if auth == "auto" else auth

    cvm = Path(cvm_bin).expanduser() if cvm_bin else resolve_executable("cvm", "CVM_BIN", relative="cvm")
    if cvm is None or not cvm.is_file() or not os.access(cvm, os.X_OK):
        problems.append("cvm not found")
        hints.append("set CVM_BIN or register cvm in the tool registry")
    else:
        details["cvm"] = str(cvm)

    runtimes = [r for r in ("docker", "podman") if shutil.which(r)]
    details["runtimes"] = runtimes
    if backend in ("docker", "podman"):
        if backend not in runtimes:
            problems.append(f"container runtime {backend!r} not on PATH")
    elif backend in ("auto", ""):
        if not runtimes:
            problems.append("no container runtime (docker or podman) on PATH")
            hints.append("install docker or podman, or pick another cvm backend")

    home = _home(e)
    if mode == "subscription":
        files = [home / rel for rel in CREDENTIAL_FILES[agent]]
        present = [str(f) for f in files if f.is_file()]
        tokens = [v for v in SUBSCRIPTION_ENV[agent] if e.get(v)]
        details["credential_files"] = present
        details["subscription_env"] = tokens
        if not present and not tokens:
            problems.append(f"no {agent} subscription login found")
            hints.append(f"{LOGIN_HINTS[agent]}; expected {', '.join('~/' + r for r in CREDENTIAL_FILES[agent])}")
    else:
        names = [v for v in API_KEY_ENV[agent] if e.get(v)]
        details["api_key_env"] = names
        if not names:
            problems.append(f"no API key set for {agent} (one of {', '.join(API_KEY_ENV[agent])})")
    return PreflightResult(not problems, problems, hints, details)
