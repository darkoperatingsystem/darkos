"""
DarkOS System Discovery: Inspection and Heuristic Analyzers
Handles Git metadata extraction, tech stack detection, and directory sizing.
"""

import os
from pathlib import Path
import re
import subprocess
from typing import Dict, List, Optional, Set, Tuple

from .models import RepoHealth


def extract_git_remote(repo_dir: Path) -> Optional[str]:
    """Extract origin or first remote URL from .git/config."""
    config_file = repo_dir / ".git" / "config"
    if not config_file.is_file():
        return None
    try:
        content = config_file.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'\[remote\s+"origin"\][^\[]*?url\s*=\s*([^\r\n]+)', content)
        if m:
            return m.group(1).strip()
        m2 = re.search(r'url\s*=\s*([^\r\n]+)', content)
        if m2:
            return m2.group(1).strip()
    except Exception:
        pass
    return None


def extract_git_branch(repo_dir: Path) -> Optional[str]:
    """Extract active git branch name from .git/HEAD."""
    head_file = repo_dir / ".git" / "HEAD"
    if not head_file.is_file():
        return None
    try:
        content = head_file.read_text(encoding="utf-8", errors="ignore").strip()
        if content.startswith("ref: refs/heads/"):
            return content.replace("ref: refs/heads/", "").strip()
        return f"detached({content[:7]})"
    except Exception:
        return None


def count_git_stashes(repo_dir: Path) -> int:
    """Count stashed revisions from .git/logs/refs/stash."""
    stash_log = repo_dir / ".git" / "logs" / "refs" / "stash"
    if not stash_log.is_file():
        return 0
    try:
        lines = stash_log.read_text(encoding="utf-8", errors="ignore").splitlines()
        return len(lines)
    except Exception:
        return 0


def inspect_git_status_and_log(
    repo_dir: Path,
) -> Tuple[RepoHealth, int, int, Optional[str], Optional[str]]:
    """Inspect git status and last commit using git porcelain and log."""
    uncommitted = 0
    untracked = 0
    last_date: Optional[str] = None
    last_msg: Optional[str] = None
    health = RepoHealth.CLEAN

    try:
        res = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=str(repo_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=3,
            check=False,
        )
        if res.returncode == 0:
            lines = [line for line in res.stdout.splitlines() if line.strip()]
            for line in lines:
                if line.startswith("??"):
                    untracked += 1
                else:
                    uncommitted += 1
            if uncommitted > 0 or untracked > 0:
                health = RepoHealth.DIRTY
        else:
            health = RepoHealth.UNKNOWN
    except Exception:
        health = RepoHealth.UNKNOWN

    try:
        res_log = subprocess.run(
            ["git", "log", "-1", "--format=%cs|%s"],
            cwd=str(repo_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=3,
            check=False,
        )
        if res_log.returncode == 0 and res_log.stdout.strip():
            parts = res_log.stdout.strip().split("|", 1)
            last_date = parts[0]
            if len(parts) > 1:
                last_msg = parts[1]
    except Exception:
        pass

    return health, uncommitted, untracked, last_date, last_msg


def _check_pkg_frameworks(pkg_json: Path, frameworks: Set[str]) -> None:
    """Scan package.json for JS/TS frameworks."""
    try:
        content = pkg_json.read_text(encoding="utf-8", errors="ignore")
        for fw in ["react", "vue", "svelte", "next", "vite", "express", "electron", "tailwindcss"]:
            if f'"{fw}"' in content:
                frameworks.add(fw.capitalize())
    except Exception:
        pass


def _check_python_frameworks(py_file: Path, frameworks: Set[str]) -> None:
    """Scan requirements/pyproject for Python frameworks."""
    try:
        content = py_file.read_text(encoding="utf-8", errors="ignore").lower()
        for fw in ["fastapi", "flask", "django", "pytest", "torch", "langchain", "networkx"]:
            if fw in content:
                frameworks.add(fw.capitalize())
    except Exception:
        pass


def _check_cargo_frameworks(cargo: Path, frameworks: Set[str]) -> None:
    """Scan Cargo.toml for Rust frameworks."""
    try:
        content = cargo.read_text(encoding="utf-8", errors="ignore").lower()
        for fw in ["tokio", "axum", "actix", "serde", "clap"]:
            if fw in content:
                frameworks.add(fw.capitalize())
    except Exception:
        pass


def _resolve_primary_language(langs: Set[str], dir_path: Path) -> str:
    """Resolve primary language from detected languages set."""
    if "Rust" in langs:
        return "Rust"
    if "Python" in langs:
        return "Python"
    if "JavaScript/TypeScript" in langs:
        return "TypeScript" if (dir_path / "tsconfig.json").is_file() else "JavaScript"
    if "Go" in langs:
        return "Go"
    if "Swift" in langs:
        return "Swift"
    if "C/C++" in langs:
        return "C/C++"
    if "Zig" in langs:
        return "Zig"
    if langs:
        return sorted(list(langs))[0]
    return "Unknown"


def analyze_stack(dir_path: Path, indicators: Dict[str, str]) -> Tuple[str, List[str], List[str]]:
    """Detect primary language, secondary languages, and frameworks."""
    langs: Set[str] = set()
    frameworks: Set[str] = set()

    for marker, lang in indicators.items():
        if (dir_path / marker).is_file():
            langs.add(lang)

    pkg_json = dir_path / "package.json"
    if pkg_json.is_file():
        langs.add("JavaScript/TypeScript")
        _check_pkg_frameworks(pkg_json, frameworks)

    for py_file in [dir_path / "requirements.txt", dir_path / "pyproject.toml"]:
        if py_file.is_file():
            langs.add("Python")
            _check_python_frameworks(py_file, frameworks)

    cargo = dir_path / "Cargo.toml"
    if cargo.is_file():
        langs.add("Rust")
        _check_cargo_frameworks(cargo, frameworks)

    primary = _resolve_primary_language(langs, dir_path)
    return primary, sorted(list(langs)), sorted(list(frameworks))


def estimate_dir_size(path: Path, max_files: int = 500, skip_subdirs: Optional[List[str]] = None) -> int:
    """Fast approximate directory size calculator."""
    size = 0
    count = 0
    skips = set(skip_subdirs or [])
    try:
        for root, dirs, files in os.walk(path):
            dirs[:] = [d for d in dirs if d not in skips]
            for f in files:
                fp = os.path.join(root, f)
                try:
                    if not os.path.islink(fp):
                        size += os.path.getsize(fp)
                except OSError:
                    pass
                count += 1
                if count >= max_files:
                    return size
    except (PermissionError, OSError):
        pass
    return size


def compute_sizes(dir_path: Path, bloat_subdirs: List[str], compute_sizes: bool = True) -> Tuple[int, List[str], int]:
    """Estimate total directory size and identify bloat subdirectories."""
    if not compute_sizes:
        return 0, [], 0

    bloat_found: List[str] = []
    bloat_size = 0

    for b in bloat_subdirs:
        b_path = dir_path / b
        if b_path.exists():
            bloat_found.append(b)
            try:
                bloat_size += estimate_dir_size(b_path, max_files=200)
            except Exception:
                pass

    try:
        total_size = bloat_size + estimate_dir_size(dir_path, max_files=500, skip_subdirs=bloat_subdirs)
    except Exception:
        total_size = bloat_size

    return total_size, bloat_found, bloat_size
