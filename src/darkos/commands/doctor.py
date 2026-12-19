"""Environment diagnostic command (`darkos doctor`)."""

import argparse
import importlib.metadata
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .base import BaseCommand

MIN_PYTHON = (3, 12)
OPTIONAL_BINARIES: Tuple[Tuple[str, str], ...] = (
    ("cargo", "Install Rust toolchain via rustup for native builds"),
    ("rustc", "Install Rust compiler via rustup for native builds"),
    ("xorriso", "Install xorriso to build CVM/bootable ISO images"),
    ("qemu-img", "Install qemu-utils/qemu-img to build KVM/CVM disk images"),
)


def _probe_version(cmd: List[str]) -> Optional[str]:
    """Run a version command safely and return its first output line."""
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=5.0, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    output = (res.stdout or res.stderr or "").strip()
    return output.splitlines()[0].strip() if output else None


def _check_python() -> Dict[str, Any]:
    ver = sys.version_info
    ver_str = f"{ver.major}.{ver.minor}.{ver.micro}"
    ok = (ver.major, ver.minor) >= MIN_PYTHON
    return {
        "name": "python",
        "required": True,
        "ok": ok,
        "status": "ok" if ok else "unsupported",
        "detail": ver_str if ok else f"{ver_str} (requires >= {MIN_PYTHON[0]}.{MIN_PYTHON[1]})",
        "path": sys.executable,
    }


def _check_binary(name: str, *, required: bool, hint: str) -> Dict[str, Any]:
    found = shutil.which(name)
    if not found:
        return {
            "name": name,
            "required": required,
            "ok": False,
            "status": "missing",
            "detail": hint,
            "path": None,
        }
    ver = _probe_version([found, "--version"])
    return {
        "name": name,
        "required": required,
        "ok": True,
        "status": "ok",
        "detail": ver or "available",
        "path": found,
    }


def _check_darklang(repo_root: Path) -> Dict[str, Any]:
    env_bin = os.environ.get("DARKLANG_BIN")
    if env_bin:
        candidate = Path(env_bin).expanduser()
        source = "DARKLANG_BIN"
    else:
        candidate = repo_root / "src" / "darklang" / "target" / "release" / "darklang"
        source = "release build"

    if candidate.is_file() and os.access(candidate, os.X_OK):
        ver = _probe_version([str(candidate), "version"])
        return {
            "name": "darklang",
            "required": False,
            "ok": True,
            "status": "ok",
            "detail": f"{ver or 'available'} ({source})",
            "path": str(candidate),
        }

    hint = (
        f"DARKLANG_BIN not executable: {candidate}"
        if env_bin
        else "Run `cargo build --release` in src/darklang or set DARKLANG_BIN"
    )
    return {
        "name": "darklang",
        "required": False,
        "ok": False,
        "status": "missing",
        "detail": hint,
        "path": str(candidate),
    }


def _check_pyoxigraph() -> Dict[str, Any]:
    try:
        spec = importlib.util.find_spec("pyoxigraph")
    except (ImportError, ValueError):
        spec = None
    if spec is None:
        return {
            "name": "pyoxigraph",
            "required": False,
            "ok": False,
            "status": "missing",
            "detail": "Optional fast RDF store (`uv pip install -e '.[fast]'`)",
            "path": None,
        }
    try:
        ver = importlib.metadata.version("pyoxigraph")
    except importlib.metadata.PackageNotFoundError:
        ver = "installed"
    return {
        "name": "pyoxigraph",
        "required": False,
        "ok": True,
        "status": "ok",
        "detail": ver,
        "path": spec.origin,
    }


def _check_substrate_roots() -> Dict[str, Any]:
    raw = os.environ.get("DARKOS_TRUSTED_SUBSTRATE_ROOTS", "")
    roots = [r for r in raw.split(os.pathsep) if r.strip()]
    global_trust = os.environ.get("DARKOS_TRUST_REPO_HARMONY") == "1"
    if not roots:
        detail = (
            "unset (DARKOS_TRUST_REPO_HARMONY=1 active)"
            if global_trust
            else "unset (repo system_harmony overrides blocked)"
        )
        return {
            "name": "DARKOS_TRUSTED_SUBSTRATE_ROOTS",
            "required": False,
            "ok": True,
            "status": "unset",
            "detail": detail,
            "roots": [],
            "missing_roots": [],
        }

    missing = [r for r in roots if not Path(r).expanduser().exists()]
    ok = len(missing) == 0
    return {
        "name": "DARKOS_TRUSTED_SUBSTRATE_ROOTS",
        "required": False,
        "ok": ok,
        "status": "ok" if ok else "warn",
        "detail": (
            f"{len(roots)} trusted root(s) configured"
            if ok
            else f"missing root(s): {', '.join(missing)}"
        ),
        "roots": roots,
        "missing_roots": missing,
    }


def run_doctor_checks(repo_root: Optional[Path] = None, *, strict: bool = False) -> Dict[str, Any]:
    """Execute environment diagnostic checks and compute overall status."""
    root = repo_root or Path(__file__).resolve().parents[3]
    checks: List[Dict[str, Any]] = [
        _check_python(),
        _check_binary("uv", required=True, hint="Install uv (Astral) for DarkOS workflows"),
        *(_check_binary(name, required=False, hint=hint) for name, hint in OPTIONAL_BINARIES),
        _check_darklang(root),
        _check_pyoxigraph(),
        _check_substrate_roots(),
    ]
    core_ok = all(c["ok"] for c in checks if c["required"])
    optional_ok = all(c["ok"] for c in checks if not c["required"])
    overall_ok = (core_ok and optional_ok) if strict else core_ok
    passed = sum(1 for c in checks if c["ok"])
    return {
        "ok": overall_ok,
        "strict": strict,
        "summary": {
            "core_ok": core_ok,
            "optional_ok": optional_ok,
            "passed": passed,
            "total": len(checks),
        },
        "checks": checks,
    }


class DoctorCommand(BaseCommand):
    """Diagnostics for DarkOS Python, Rust, darklang, virtualization, and substrate config."""

    @property
    def name(self) -> str:
        return "doctor"

    @property
    def help(self) -> str:
        return "Check local DarkOS runtime, native toolchain, and substrate environment"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        p = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        p.add_argument("--json", action="store_true", help="Output diagnostics as JSON")
        p.add_argument(
            "--strict",
            action="store_true",
            help="Exit non-zero if any optional tool or substrate path check fails",
        )
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        repo_root = orch.target_dir if orch and getattr(orch, "target_dir", None) else None
        report = run_doctor_checks(repo_root=repo_root, strict=bool(getattr(args, "strict", False)))

        if getattr(args, "json", False):
            print(json.dumps(report, indent=2))
            return 0 if report["ok"] else 1

        print("DarkOS Environment Doctor:")
        for c in report["checks"]:
            tag = "PASS" if c["ok"] else ("FAIL" if c["required"] else "WARN")
            req_label = "core" if c["required"] else "opt"
            print(f"  [{tag}] {c['name']} ({req_label}): {c['detail']}")
        summary = report["summary"]
        verdict = "READY" if report["ok"] else "FAILED"
        print(f"Verdict: {verdict} ({summary['passed']}/{summary['total']} checks ok)")
        return 0 if report["ok"] else 1
