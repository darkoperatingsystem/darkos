"""Bootstrap orchestration: run checks, optionally apply the safe local fixes, render."""

from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from . import checks, registry_sync, state
from .checks import FAIL, OK, SKIPPED, WARN, Step

SCHEMA = "darkos.bootstrap/v1"
DEFAULT_AGENTS = ("claude", "agy", "cursor", "codex")


@dataclass
class Action:
    action: str
    status: str  # ok | fail | skipped
    detail: str

    def to_dict(self) -> Dict[str, str]:
        return {"action": self.action, "status": self.status, "detail": self.detail}


@dataclass
class Report:
    mode: str
    steps: List[Step]
    actions: List[Action] = field(default_factory=list)
    state_path: str = ""

    @property
    def ok(self) -> bool:
        return not any(s.status == FAIL for s in self.steps)

    def summary(self) -> Dict[str, int]:
        return {k: sum(1 for s in self.steps if s.status == k) for k in (OK, WARN, FAIL, SKIPPED)}

    def to_dict(self) -> Dict[str, Any]:
        return {"schema": SCHEMA, "mode": self.mode, "ok": self.ok, "summary": self.summary(),
                "steps": [s.to_dict() for s in self.steps], "actions": [a.to_dict() for a in self.actions],
                "state_path": self.state_path}


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def build_darklang(root: Optional[Path] = None, timeout: float = 3600.0) -> Action:
    root = root or repo_root()
    manifest = root / "src" / "darklang" / "Cargo.toml"
    if not manifest.is_file():
        return Action("build-darklang", "skipped", f"{manifest} not found (not a source checkout)")
    cargo = shutil.which("cargo")
    if not cargo:
        return Action("build-darklang", "fail", "cargo not on PATH; install rustup (https://rustup.rs)")
    try:
        p = subprocess.run([cargo, "build", "--release", "--manifest-path", str(manifest)],
                           capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return Action("build-darklang", "fail", str(exc))
    if p.returncode != 0:
        tail = (p.stderr or p.stdout).strip().splitlines()[-1:] or [""]
        return Action("build-darklang", "fail", f"cargo exited {p.returncode}: {tail[0]}")
    return Action("build-darklang", "ok", f"built under {manifest.parent / 'target' / 'release'}")


def _versions(steps: Sequence[Step]) -> Dict[str, str]:
    return {s.name: s.detail for s in steps if s.name in ("python", "uv", "git", "cvm") and s.status == OK}


def build_sandbox_image(timeout: float = 3600.0, lang: Optional[str] = None) -> Action:
    """Build the language-profile sandbox image via `darkos image build`."""
    import subprocess
    import sys
    try:
        exe = Path(sys.executable).with_name("darkos")
        argv = [str(exe) if exe.is_file() else (shutil.which("darkos") or "darkos"), "image", "build"]
        if lang:
            argv.extend(["--lang", lang])
        p = subprocess.run(argv, capture_output=True, text=True,
                           timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return Action("build-image", "fail", str(exc))
    if p.returncode != 0:
        tail = (p.stderr or p.stdout).strip().splitlines()[-1:] or ["no output"]
        return Action("build-image", "fail", f"darkos image build exited {p.returncode}: {tail[0]}")
    tag = "darkos/cvm-rust:latest" if lang == "rust" else "darkos/cvm:latest"
    return Action("build-image", "ok", f"built {tag}")


def run(mode: str = "check", agents: Sequence[str] = DEFAULT_AGENTS, projects: Optional[Path] = None,
        build_darklang_flag: bool = False, update_registry: bool = True, build_image_flag: bool = False,
        set_default_agent: Optional[str] = None, lang: Optional[str] = None) -> Report:
    steps = checks.run_checks(agents, projects)
    report = Report(mode=mode, steps=steps, state_path=str(state.state_path()))
    if mode != "apply":
        return report

    pdir = checks.projects_dir(projects)
    try:
        pdir.mkdir(parents=True, exist_ok=True)
        report.actions.append(Action("projects-dir", "ok", str(pdir)))
    except OSError as exc:
        report.actions.append(Action("projects-dir", "fail", f"{pdir}: {exc}"))

    if update_registry:
        res = registry_sync.sync()
        report.actions.append(Action("registry-sync", "skipped" if res.skipped else ("ok" if res.ok else "fail"), res.detail))
    else:
        report.actions.append(Action("registry-sync", "skipped", "--no-update-registry"))

    if build_darklang_flag:
        if checks.find_darklang() is not None:
            report.actions.append(Action("build-darklang", "skipped", "darklang already present"))
        else:
            report.actions.append(build_darklang())

    if build_image_flag:
        image = "darkos/cvm-rust:latest" if lang == "rust" else "darkos/cvm:latest"
        if checks.check_sandbox_image(image).status == OK:
            report.actions.append(Action("build-image", "skipped", f"{image} already present"))
        else:
            report.actions.append(build_sandbox_image(lang=lang))

    # Re-check so the report and exit code reflect the post-fix machine.
    report.steps = checks.run_checks(agents, projects)

    st = state.load()
    st["last_run"] = state.now_iso()
    st["versions"] = _versions(report.steps)
    st["projects_dir"] = str(pdir)
    st["agents_checked"] = list(agents)
    usable = [s.name.split(":", 1)[1] for s in report.steps if s.name.startswith("agent:") and s.status == OK]
    st["agents_usable"] = usable
    if set_default_agent:
        st["default_agent"] = set_default_agent
    elif not st.get("default_agent") and usable:
        st["default_agent"] = usable[0]
    try:
        report.state_path = str(state.save(st))
        report.actions.append(Action("state", "ok", report.state_path))
    except OSError as exc:
        report.actions.append(Action("state", "fail", f"{report.state_path}: {exc}"))
    return report


def render_table(report: Report) -> str:
    mark = {OK: "ok  ", WARN: "warn", FAIL: "FAIL", SKIPPED: "skip"}
    lines = [f"darkos bootstrap ({report.mode})", ""]
    width = max((len(s.name) for s in report.steps), default=4)
    for s in report.steps:
        lines.append(f"[{mark.get(s.status, s.status)}] {s.name.ljust(width)}  {s.detail}")
        if s.status in (WARN, FAIL) and s.fix_hint:
            lines.append(f"       {' ' * width}  fix: {s.fix_hint}")
    if report.actions:
        lines += ["", "applied:"]
        lines += [f"  [{a.status}] {a.action}: {a.detail}" for a in report.actions]
    sm = report.summary()
    lines += ["", f"{sm[OK]} ok, {sm[WARN]} warn, {sm[FAIL]} fail, {sm[SKIPPED]} skipped"]
    if any(s.fixable and s.status != OK for s in report.steps) and report.mode != "apply":
        lines.append("run `darkos bootstrap --apply` to perform the safe local fixes")
    return "\n".join(lines)


def to_json(report: Report) -> str:
    return json.dumps(report.to_dict(), indent=2)
