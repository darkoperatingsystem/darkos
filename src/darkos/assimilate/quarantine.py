"""Stage 3: Quarantine & Transpilation adapter for Borg assimilation."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List, Optional, Tuple

_PERMISSIVE_EXACT = {"MIT", "APACHE-2.0", "ISC"}
_SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".mypy_cache", ".pytest_cache"}
_BINARY_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".pyc", ".so", ".dylib", ".dll", ".whl", ".zip", ".tar", ".gz"}

_SECRET_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("github_pat", re.compile(r"ghp_[A-Za-z0-9]{20,}")),
    ("private_key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("hardcoded_api_key", re.compile(r"""(?i)\b(?:api_key|secret_key|access_token)\s*=\s*["'][^"'\s]{8,}["']""")),
)
_PIPE_TO_SHELL_RE = re.compile(r"(?i)\b(?:curl|wget)\b[^\n|]*\|\s*(?:sudo\s+)?(?:ba)?sh\b")
_HOME_PATH_RE = re.compile(r"(?:\$HOME|\$\{HOME\}|/home/[A-Za-z0-9._-]+/)")


@dataclass
class QuarantineResult:
    """Outcome of quarantining and scanning a candidate repository."""

    repo: str
    passed: bool
    sandbox_dir: Path
    license_ok: bool
    secrets_clean: bool
    bandit_high_count: int
    adapted_files: List[Path] = field(default_factory=list)
    findings: List[str] = field(default_factory=list)


def _is_license_permissive(spdx: Optional[str]) -> bool:
    """Return True only for approved permissive SPDX identifiers."""
    if not spdx:
        return False
    norm = spdx.strip().upper()
    return norm in _PERMISSIVE_EXACT or norm == "BSD" or norm.startswith("BSD-")


def _infer_license_from_dir(sandbox_dir: Path) -> Optional[str]:
    """Best-effort SPDX inference from LICENSE files when triage lacks one."""
    for name in ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING"):
        p = sandbox_dir / name
        if not p.is_file():
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        upper = text.upper()
        if "GNU GENERAL PUBLIC LICENSE" in upper or "GNU AFFERO" in upper:
            return "GPL"
        if "MIT LICENSE" in upper or "PERMISSION IS HEREBY GRANTED, FREE OF CHARGE" in upper:
            return "MIT"
        if "APACHE LICENSE" in upper and "VERSION 2.0" in upper:
            return "Apache-2.0"
        if "ISC LICENSE" in upper:
            return "ISC"
        if "REDISTRIBUTION AND USE IN SOURCE AND BINARY FORMS" in upper:
            return "BSD-3-Clause"
    return None


def _iter_source_files(root: Path) -> List[Path]:
    """Collect regular non-binary files under root, skipping VCS/cache dirs."""
    files: List[Path] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in _SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        if path.suffix.lower() in _BINARY_EXTS:
            continue
        files.append(path)
    return files


class QuarantineAdapter:
    """Isolates candidate repositories and enforces security/standard gates."""

    def __init__(self, executor: Optional[Any] = None, llm_client: Optional[Any] = None) -> None:
        self.executor = executor
        self.llm_client = llm_client

    def process(
        self,
        desc: Any,
        triage: Any,
        sandbox_root: Optional[Path] = None,
    ) -> QuarantineResult:
        """Copy/clone candidate into an isolated sandbox and run hygiene gates."""
        repo = getattr(desc, "full_name", None) or getattr(triage, "repo", None) or "unknown"
        slug = re.sub(r"[^A-Za-z0-9_.-]+", "_", repo).strip("_") or "candidate"
        if sandbox_root is not None:
            sandbox_root.mkdir(parents=True, exist_ok=True)
            sandbox_dir = Path(tempfile.mkdtemp(prefix=f"{slug}_", dir=str(sandbox_root)))
        else:
            sandbox_dir = Path(tempfile.mkdtemp(prefix=f"darkos_quarantine_{slug}_"))

        findings: List[str] = []
        if not self._stage_source(desc, sandbox_dir, findings):
            return QuarantineResult(
                repo=repo,
                passed=False,
                sandbox_dir=sandbox_dir,
                license_ok=False,
                secrets_clean=False,
                bandit_high_count=0,
                adapted_files=[],
                findings=findings,
            )

        spdx = getattr(triage, "license_spdx", None) or _infer_license_from_dir(sandbox_dir)
        license_ok = _is_license_permissive(spdx)
        if not license_ok:
            findings.append(f"license: incompatible or missing SPDX license ({spdx!r})")

        adapted_files = _iter_source_files(sandbox_dir)
        secrets_clean, no_pipe_to_shell = self._scan_files(sandbox_dir, adapted_files, findings)
        bandit_high_count = self._run_bandit(sandbox_dir, findings)

        passed = license_ok and secrets_clean and bandit_high_count == 0 and no_pipe_to_shell
        return QuarantineResult(
            repo=repo,
            passed=passed,
            sandbox_dir=sandbox_dir,
            license_ok=license_ok,
            secrets_clean=secrets_clean,
            bandit_high_count=bandit_high_count,
            adapted_files=adapted_files,
            findings=findings,
        )

    def _stage_source(self, desc: Any, sandbox_dir: Path, findings: List[str]) -> bool:
        """Populate sandbox_dir from local_path or shallow git clone without mutating source."""
        local_path = getattr(desc, "local_path", None)
        if local_path is not None:
            src = Path(local_path)
            if not src.is_dir():
                findings.append(f"stage: local_path does not exist ({src})")
                return False
            shutil.copytree(
                src,
                sandbox_dir,
                dirs_exist_ok=True,
                symlinks=False,
                ignore=shutil.ignore_patterns(*_SKIP_DIRS),
            )
            return True

        clone_url = getattr(desc, "clone_url", None)
        if not clone_url:
            findings.append("stage: neither local_path nor clone_url provided")
            return False
        cmd = ["git", "clone", "--depth", "1"]
        branch = getattr(desc, "default_branch", None)
        if branch:
            cmd.extend(["--branch", str(branch)])
        cmd.extend([str(clone_url), str(sandbox_dir)])
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if proc.returncode != 0:
            findings.append(f"stage: git clone failed ({proc.stderr.strip()})")
            return False
        return True

    def _scan_files(
        self,
        sandbox_dir: Path,
        files: List[Path],
        findings: List[str],
    ) -> Tuple[bool, bool]:
        """Scan files for secrets, pipe-to-shell, $HOME literals, and Standard 31 LOC."""
        secrets_clean = True
        no_pipe_to_shell = True

        for path in files:
            rel = path.relative_to(sandbox_dir)
            text = path.read_text(encoding="utf-8", errors="ignore")
            lines = text.splitlines()

            for label, pattern in _SECRET_PATTERNS:
                if pattern.search(text):
                    secrets_clean = False
                    findings.append(f"secret: {label} detected in {rel}")

            for idx, line in enumerate(lines, start=1):
                if _PIPE_TO_SHELL_RE.search(line):
                    no_pipe_to_shell = False
                    findings.append(f"pipe-to-shell (Standard 05): {rel}:{idx}")
                if _HOME_PATH_RE.search(line):
                    findings.append(f"hardcoded-home-path (Inv-Onto-Bind-01): {rel}:{idx}")

            if path.suffix == ".py" and len(lines) > 250:
                findings.append(f"standard-31-loc: {rel} has {len(lines)} LOC (> 250)")

        return secrets_clean, no_pipe_to_shell

    def _run_bandit(self, sandbox_dir: Path, findings: List[str]) -> int:
        """Run bandit -r if available on PATH and return HIGH severity finding count."""
        bandit_bin = shutil.which("bandit")
        if not bandit_bin:
            return 0
        try:
            proc = subprocess.run(
                [bandit_bin, "-r", "-f", "json", "-q", str(sandbox_dir)],
                capture_output=True,
                text=True,
                timeout=60,
            )
            data = json.loads(proc.stdout or "{}")
            results = data.get("results", [])
            high_count = sum(
                1 for item in results if str(item.get("issue_severity", "")).upper() == "HIGH"
            )
            if high_count > 0:
                findings.append(f"bandit: {high_count} HIGH severity finding(s)")
            return high_count
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            findings.append(f"bandit: non-blocking scan error ({exc})")
            return 0
