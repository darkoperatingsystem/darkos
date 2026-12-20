"""Individual bootstrap checks. Each returns a :class:`Step`; none reads credential contents."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .. import toolreg

OK, WARN, FAIL, SKIPPED = "ok", "warn", "fail", "skipped"
ENV_PROJECTS_DIR = "DARKOS_PROJECTS_DIR"
REGISTRY_STALE_DAYS = 7
PROBE_TIMEOUT = 10.0

# agent name -> (CLI executable, credential files relative to $HOME, subscription env vars, API-key env vars)
AGENTS: Dict[str, Tuple[str, Tuple[str, ...], Tuple[str, ...], Tuple[str, ...]]] = {
    "claude": ("claude", (".claude/.credentials.json",), ("CLAUDE_CODE_OAUTH_TOKEN",), ("ANTHROPIC_API_KEY",)),
    "agy": ("agy", (".gemini/antigravity-cli/antigravity-oauth-token",), (), ("GEMINI_API_KEY",)),
    "cursor": ("cursor-agent", (".config/cursor/auth.json",), (), ("CURSOR_API_KEY",)),
    "codex": ("codex", (".codex/auth.json",), (), ("OPENAI_API_KEY",)),
}
LOGIN_HINT = {
    "claude": "claude auth login",
    "agy": "run `agy` once and sign in",
    "cursor": "cursor-agent login",
    "codex": "codex login",
}


@dataclass
class Step:
    name: str
    status: str
    detail: str
    fix_hint: str = ""
    fixable: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _probe(cmd: Sequence[str], timeout: Optional[float] = None) -> Tuple[Optional[int], str]:
    try:
        p = subprocess.run(list(cmd), capture_output=True, text=True, timeout=timeout or PROBE_TIMEOUT, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return None, "timed out"
    except OSError as exc:
        return None, str(exc)
    return p.returncode, ((p.stdout or "") + (p.stderr or "")).strip()


def _first_line(text: str) -> str:
    return text.splitlines()[0][:120] if text else ""


def check_python() -> Step:
    v = sys.version_info
    ver = f"{v.major}.{v.minor}.{v.micro}"
    if (v.major, v.minor) < (3, 12):
        return Step("python", FAIL, f"python {ver} (need >= 3.12)", "install Python 3.12+")
    return Step("python", OK, f"python {ver}")


def check_uv() -> Step:
    uv = shutil.which("uv")
    if not uv:
        return Step("uv", FAIL, "uv not on PATH", "curl -LsSf https://astral.sh/uv/install.sh | sh")
    _, out = _probe([uv, "--version"])
    return Step("uv", OK, _first_line(out) or uv)


def check_git() -> Step:
    git = shutil.which("git")
    if not git:
        return Step("git", FAIL, "git not on PATH", "install git with your package manager")
    _, ver = _probe([git, "--version"])
    _, name = _probe([git, "config", "--get", "user.name"])
    _, email = _probe([git, "config", "--get", "user.email"])
    if not name or not email:
        return Step("git", WARN, f"{_first_line(ver)}; user identity not set",
                    'git config --global user.name "Your Name" && git config --global user.email you@example.com')
    return Step("git", OK, f"{_first_line(ver)}; identity set")


def check_gh() -> Step:
    gh = shutil.which("gh")
    if not gh:
        return Step("gh", WARN, "gh not on PATH (only needed to open PRs)", "install the GitHub CLI")
    rc, _ = _probe([gh, "auth", "status"])
    if rc == 0:
        return Step("gh", OK, "gh authenticated")
    return Step("gh", WARN, "gh not authenticated", "gh auth login")


def check_container_runtime() -> Step:
    found: List[str] = []
    notes: List[str] = []
    for rt in ("docker", "podman"):
        exe = shutil.which(rt)
        if not exe:
            notes.append(f"{rt}: not installed")
            continue
        rc, out = _probe([exe, "info"])
        if rc == 0:
            found.append(rt)
        else:
            notes.append(f"{rt}: `info` failed ({_first_line(out) or 'no output'})")
    if found:
        return Step("container-runtime", OK, "usable: " + ", ".join(found))
    return Step("container-runtime", FAIL, "; ".join(notes),
                "install docker or podman and make sure `docker info` / `podman info` works as your user")


def check_sandbox_image(image: str = "darkos/cvm:latest") -> Step:
    for rt in ("docker", "podman"):
        exe = shutil.which(rt)
        if exe and _probe([exe, "image", "inspect", image])[0] == 0:
            return Step("sandbox-image", OK, f"{image} present ({rt})")
    return Step("sandbox-image", WARN, f"{image} not built (tests and red baselines run in it)",
                "darkos image build", fixable=True)


def check_cli() -> Step:
    """`darkos make ...` must work from any directory, from this checkout."""
    exe = shutil.which("darkos")
    fix = "uv tool install --editable <path-to-darkos-checkout> --force"
    if exe is None:
        return Step("darkos-cli", WARN, "`darkos` is not on PATH", fix)
    rc, out = _probe([exe, "make", "--help"])
    if rc != 0:
        return Step("darkos-cli", WARN, f"{exe}: `make --help` failed ({_first_line(out) or 'no output'}); likely a stale install", fix)
    return Step("darkos-cli", OK, f"{exe} runs `make`")


CVM_OPTIONAL = "optional: only `--llm-cvm` (or DARKOS_LLM_PROVIDER=cvm) runs agents through cvm"


def check_cvm() -> Step:
    """cvm is an optional backend; `darkos make --llm-cli ...` and the container executor do not need it."""
    exe = toolreg.resolve_executable("cvm", "CVM_BIN", relative="cvm")
    if exe is None:
        return Step("cvm", WARN, f"cvm not found ({CVM_OPTIONAL})",
                    "only if you use --llm-cvm: put cvm on PATH or set CVM_BIN", fixable=False)
    rc, out = _probe([str(exe), "--version"])
    if rc != 0:
        return Step("cvm", WARN, f"{exe}: `--version` failed ({_first_line(out) or 'no output'}; {CVM_OPTIONAL})",
                    "repair the cvm install or unset CVM_BIN")
    return Step("cvm", OK, f"{exe}: {_first_line(out)}")


def agent_credentials(agent: str, home: Optional[Path] = None) -> Tuple[bool, str]:
    """(subscription credentials present, how). Uses ``exists()`` only; never reads contents."""
    _, files, sub_env, api_env = AGENTS[agent]
    root = home or Path.home()
    for rel in files:
        if (root / rel).exists():
            return True, f"login file ~/{rel}"
    for name in sub_env:
        if os.environ.get(name):
            return True, f"env {name}"
    for name in api_env:
        if os.environ.get(name):
            return False, f"only API key env {name} set (not a subscription login; darkos will not use it unless opted in)"
    return False, "no subscription login found"


def check_agent(agent: str) -> Step:
    exe_name = AGENTS[agent][0]
    exe = shutil.which(exe_name)
    name = f"agent:{agent}"
    if not exe:
        return Step(name, WARN, f"{exe_name} not on PATH", f"install the {exe_name} CLI")
    creds, how = agent_credentials(agent)
    if not creds:
        return Step(name, WARN, f"{exe_name} found; {how}", LOGIN_HINT[agent])
    return Step(name, OK, f"{exe_name} found; {how}")


def check_agents(agents: Sequence[str]) -> List[Step]:
    steps = [check_agent(a) for a in agents]
    usable = [s.name.split(":", 1)[1] for s in steps if s.status == OK]
    if usable:
        steps.append(Step("agents-usable", OK, "ready: " + ", ".join(usable)))
    else:
        steps.append(Step("agents-usable", FAIL, "no selected agent has both a CLI and a subscription login",
                          "log in to at least one agent, e.g. `claude auth login`"))
    return steps


def find_darklang() -> Optional[Path]:
    from ..lang.bridge import RustDarkLangBridge

    return RustDarkLangBridge.find_binary()


def check_darklang() -> Step:
    exe = find_darklang()
    if exe is None:
        return Step("darklang", WARN, "darklang binary not found (native tier only)",
                    "darkos bootstrap --apply --build-darklang", fixable=True)
    return Step("darklang", OK, str(exe))


def check_registry() -> Step:
    """The tool registry is optional: without one, tools are found on PATH or via their *_BIN variables."""
    from . import registry_sync

    path = toolreg.registry_path()
    if not path.is_file():
        if registry_sync.find_script() is None:
            return Step("tool-registry", SKIPPED,
                        "no tool registry (optional; tools are found on PATH or via CVM_BIN/DARKLANG_BIN)")
        return Step("tool-registry", WARN, f"{path} missing", "darkos bootstrap --apply", fixable=True)
    age_days = (time.time() - path.stat().st_mtime) / 86400.0
    names = {str(t.get("name", "")).lower() for t in toolreg.load_registry(path)}
    missing = [n for n in registry_sync.REQUIRED if n not in names]
    if missing:
        return Step("tool-registry", WARN, f"{path} lacks entries: {', '.join(missing)}", "darkos bootstrap --apply", fixable=True)
    if age_days > REGISTRY_STALE_DAYS:
        return Step("tool-registry", WARN, f"{path} is {age_days:.0f} days old", "darkos bootstrap --apply", fixable=True)
    return Step("tool-registry", OK, f"{path} ({age_days:.1f} days old; darkos present)")


def projects_dir(override: Optional[Path] = None) -> Path:
    if override is not None:
        return Path(override).expanduser()
    env = os.environ.get(ENV_PROJECTS_DIR)
    return Path(env).expanduser() if env else Path.home() / "darkos-projects"


def check_projects_dir(path: Path) -> Step:
    if not path.exists():
        return Step("projects-dir", WARN, f"{path} does not exist", "darkos bootstrap --apply", fixable=True)
    if not path.is_dir() or not os.access(path, os.W_OK | os.X_OK):
        return Step("projects-dir", FAIL, f"{path} is not a writable directory", f"chmod u+rwx {path}")
    return Step("projects-dir", OK, str(path))


def check_receipts() -> Step:
    d, s = os.environ.get("DARKOS_RECEIPT_DIR"), os.environ.get("DARKOS_RECEIPT_SIGNERS")
    if d and s and Path(d).expanduser().is_dir() and Path(s).expanduser().is_file():
        return Step("ci-receipts", OK, f"receipt dir {d}, signers {s}")
    return Step("ci-receipts", WARN, "DARKOS_RECEIPT_DIR / DARKOS_RECEIPT_SIGNERS not configured (needed by `darkos approve` on darkos itself)",
                "see docs/CI_RECEIPTS.md (one-time administrator setup)")


def run_checks(agents: Sequence[str], projects: Optional[Path] = None,
               hooks: Optional[Dict[str, Callable[[], Step]]] = None) -> List[Step]:
    """Run every check in a fixed order. ``hooks`` can replace a check by name (tests)."""
    hooks = hooks or {}
    plan: List[Tuple[str, Callable[[], Any]]] = [
        ("python", check_python), ("uv", check_uv), ("git", check_git), ("gh", check_gh),
        ("container-runtime", check_container_runtime), ("sandbox-image", check_sandbox_image), ("darkos-cli", check_cli), ("cvm", check_cvm),
        ("agents", lambda: check_agents(agents)), ("darklang", check_darklang),
        ("tool-registry", check_registry),
        ("projects-dir", lambda: check_projects_dir(projects_dir(projects))),
        ("ci-receipts", check_receipts),
    ]
    steps: List[Step] = []
    for name, fn in plan:
        res = hooks[name]() if name in hooks else fn()
        steps.extend(res if isinstance(res, list) else [res])
    return steps
