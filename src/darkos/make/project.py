"""Step 1: resolve and initialise the project directory for `darkos make`."""

from __future__ import annotations

import json
import os
import re
import subprocess
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Optional

MARKER = Path(".darkos") / "project.json"
MAX_SLUG = 40
_STOP = frozenset("a an the to of and for that with please i we it is be this my our in on as".split())
GITIGNORE = ".darkos/\n__pycache__/\n*.pyc\n.venv/\n.pytest_cache/\nnode_modules/\n"


@dataclass
class ProjectResult:
    path: Path
    slug: str
    created: bool = False
    resumed: bool = False
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error


def derive_slug(prose: str) -> str:
    """Lowercase ascii dash slug (<= 40 chars) from the first meaningful words of the prose."""
    text = unicodedata.normalize("NFKD", prose).encode("ascii", "ignore").decode("ascii").lower()
    words = [w for w in re.findall(r"[a-z0-9]+", text) if w not in _STOP] or re.findall(r"[a-z0-9]+", text)
    slug = ""
    for w in words:
        cand = f"{slug}-{w}" if slug else w
        if len(cand) > MAX_SLUG:
            break
        slug = cand
    return slug or (words[0][:MAX_SLUG] if words else "project")


def clean_slug(name: str) -> str:
    return derive_slug(name) if name.strip() else "project"


def projects_root(env: Optional[Mapping[str, str]] = None) -> Path:
    e = os.environ if env is None else env
    return Path(e.get("DARKOS_PROJECTS_DIR") or Path.home() / "darkos-projects").expanduser()


def _non_empty(p: Path) -> bool:
    return p.is_dir() and any(p.iterdir())


def unique_dir(root: Path, slug: str) -> Path:
    cand, n = root / slug, 1
    while _non_empty(cand) or (cand.exists() and not cand.is_dir()):
        n += 1
        cand = root / f"{slug}-{n}"
    return cand


def git(project: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=str(project), capture_output=True, text=True)


def commit_paths(project: Path, paths: list, message: str) -> bool:
    """Stage and commit only `paths` (other staged work is untouched). True when a commit was made."""
    existing = [p for p in paths if (Path(project) / p).exists()]
    if not existing:
        return False
    git(project, "add", "--", *existing)
    if git(project, "diff", "--cached", "--quiet", "--", *existing).returncode == 0:
        return False
    return git(project, "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
               "commit", "-q", "-m", message, "--", *existing).returncode == 0


def _init_git(project: Path) -> Optional[str]:
    if git(project, "init", "-q", "-b", "main").returncode != 0:
        return "git init failed"
    if not git(project, "config", "--get", "user.name").stdout.strip():
        git(project, "config", "user.name", "DarkOS Make")
    if not git(project, "config", "--get", "user.email").stdout.strip():
        git(project, "config", "user.email", "make@darkos.local")
    return None


def resolve_project(prose: str, *, into: Optional[Path] = None, name: str = "", resume: bool = False,
                    env: Optional[Mapping[str, str]] = None, lang: Optional[str] = None) -> ProjectResult:
    """Create (or, with resume, reopen) the project dir; git init, .gitignore, PROMPT.md, first commit."""
    from ..langs.registry import get as _get_profile, UnknownLanguageError
    if lang:
        try:
            profile = _get_profile(lang)
        except UnknownLanguageError:
            raise
        gitignore_text = profile.gitignore
    else:
        gitignore_text = GITIGNORE
    slug = clean_slug(name) if name else derive_slug(prose)
    if into is not None:
        path = Path(into).expanduser().resolve()
    elif name:
        path = (projects_root(env) / slug).resolve()
    else:
        path = unique_dir(projects_root(env), slug).resolve()
    if into is not None and not name:
        slug = path.name
    marked = (path / MARKER).is_file()
    if _non_empty(path):
        if not marked:
            return ProjectResult(path, slug, error=f"{path} is not empty and is not a darkos make project; choose another --into/--name.")
        if not resume:
            return ProjectResult(path, slug, error=f"{path} is an existing darkos make project; pass --resume to continue it, or `darkos build {path}`.")
        return ProjectResult(path, slug, resumed=True)
    if resume and marked:
        return ProjectResult(path, slug, resumed=True)
    path.mkdir(parents=True, exist_ok=True)
    err = _init_git(path)
    if err:
        return ProjectResult(path, slug, error=err)
    (path / ".gitignore").write_text(gitignore_text, encoding="utf-8")
    (path / "planning").mkdir(exist_ok=True)
    (path / "planning" / "PROMPT.md").write_text(prose if prose.endswith("\n") else prose + "\n", encoding="utf-8")
    (path / MARKER).parent.mkdir(exist_ok=True)
    marker_data: dict = {"slug": slug, "created_by": "darkos make"}
    if lang:
        marker_data["language"] = lang
    (path / MARKER).write_text(json.dumps(marker_data, indent=2) + "\n", encoding="utf-8")
    commit_paths(path, [".gitignore", "planning/PROMPT.md"], "Initial commit: darkos make prompt")
    return ProjectResult(path, slug, created=True)
