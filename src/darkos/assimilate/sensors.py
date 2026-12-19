"""Stage 1: Long-Range Sensors — GitHub & local git repository discovery."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


class RateLimitExhaustedError(RuntimeError):
    """Raised when GitHub API rate limit remaining is below the safety threshold."""


@dataclass(frozen=True)
class RepoDescriptor:
    """Normalized metadata for a discovered GitHub or local repository."""

    full_name: str
    clone_url: str
    default_branch: str
    pushed_at: str
    etag: Optional[str]
    primary_language: Optional[str]
    topics: List[str]
    is_archived: bool
    is_fork: bool
    local_path: Optional[Path] = None


def _run_cmd(args: List[str], timeout: int = 20) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout, check=False)


def _split_http_response(raw: str) -> Tuple[int, Dict[str, str], str]:
    """Parse `gh api -i` output into (status_code, lower_headers, body)."""
    sep = "\r\n\r\n" if "\r\n\r\n" in raw else "\n\n"
    head, _, body = raw.partition(sep)
    lines = head.splitlines()
    status = 0
    if lines:
        m = re.search(r"\b(\d{3})\b", lines[0])
        if m:
            status = int(m.group(1))
    headers: Dict[str, str] = {}
    for line in lines[1:]:
        if ":" in line:
            k, _, v = line.partition(":")
            headers[k.strip().lower()] = v.strip()
    return status, headers, body


def _desc_to_dict(desc: RepoDescriptor) -> Dict[str, Any]:
    data = asdict(desc)
    data["local_path"] = str(desc.local_path) if desc.local_path is not None else None
    return data


def _desc_from_dict(data: Dict[str, Any]) -> RepoDescriptor:
    lp = data.get("local_path")
    return RepoDescriptor(
        full_name=data["full_name"], clone_url=data["clone_url"],
        default_branch=data.get("default_branch") or "main", pushed_at=data.get("pushed_at") or "",
        etag=data.get("etag"), primary_language=data.get("primary_language"),
        topics=list(data.get("topics") or []), is_archived=bool(data.get("is_archived", False)),
        is_fork=bool(data.get("is_fork", False)), local_path=Path(lp) if lp else None,
    )


def _repo_from_gh_json(item: Dict[str, Any], etag: Optional[str]) -> RepoDescriptor:
    return RepoDescriptor(
        full_name=item["full_name"], clone_url=item.get("clone_url") or item.get("html_url") or "",
        default_branch=item.get("default_branch") or "main", pushed_at=item.get("pushed_at") or "",
        etag=etag, primary_language=item.get("language"), topics=list(item.get("topics") or []),
        is_archived=bool(item.get("archived", False)), is_fork=bool(item.get("fork", False)),
    )


def _extract_full_name(clone_url: str, repo_dir: Path) -> str:
    m = re.search(r"[:/]([^/:]+/[^/]+?)(?:\.git)?$", clone_url.strip())
    if m and ("github.com" in clone_url or "://" in clone_url or clone_url.startswith("git@")):
        return m.group(1)
    return repo_dir.name


class LongRangeSensors:
    """Discovers GitHub and local git repositories with ETag caching and rate-limit safety."""

    def __init__(self, cache_dir: Path, min_rate_remaining: int = 100) -> None:
        self.cache_dir = Path(cache_dir)
        self.min_rate_remaining = min_rate_remaining

    def _cache_file(self, owner: str) -> Path:
        return self.cache_dir / f"{owner}.json"

    def _load_cache(self, owner: str) -> Tuple[Optional[str], List[RepoDescriptor]]:
        path = self._cache_file(owner)
        if not path.exists():
            return None, []
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            repos = [_desc_from_dict(r) for r in payload.get("repos", [])]
            return payload.get("etag"), repos
        except (OSError, json.JSONDecodeError, KeyError):
            return None, []

    def _save_cache(self, owner: str, etag: Optional[str], repos: List[RepoDescriptor]) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        payload = {"etag": etag, "repos": [_desc_to_dict(r) for r in repos]}
        self._cache_file(owner).write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _filter(
        self, repos: List[RepoDescriptor], include_forks: bool, ledger: Optional[Any]
    ) -> List[RepoDescriptor]:
        out: List[RepoDescriptor] = []
        for r in repos:
            if r.is_archived or (r.is_fork and not include_forks):
                continue
            if ledger is not None and ledger.should_skip(r.full_name, r.pushed_at):
                continue
            out.append(r)
        return out

    def _check_rate_limit(self) -> Optional[int]:
        """Return core remaining quota, or None if `gh` is unavailable."""
        try:
            proc = _run_cmd(["gh", "api", "/rate_limit"])
        except FileNotFoundError:
            return None
        if proc.returncode != 0:
            return None
        try:
            data = json.loads(proc.stdout)
            core = data.get("resources", {}).get("core") or data.get("rate") or {}
            rem = core.get("remaining")
            return int(rem) if rem is not None else None
        except (json.JSONDecodeError, ValueError, TypeError):
            return None

    def _fetch_pages(
        self, owner: str, cached_etag: Optional[str], refresh: bool
    ) -> Tuple[bool, Optional[str], List[RepoDescriptor]]:
        """Return (not_modified, new_etag, repos)."""
        endpoint_tpl = f"/users/{owner}/repos"
        repos: List[RepoDescriptor] = []
        top_etag: Optional[str] = None
        page = 1

        while True:
            cmd = ["gh", "api", "-i", f"{endpoint_tpl}?per_page=100&page={page}"]
            if page == 1 and cached_etag and not refresh:
                cmd.extend(["-H", f"If-None-Match: {cached_etag}"])
            proc = _run_cmd(cmd)
            status, headers, body = _split_http_response(proc.stdout)

            if status == 304 or ("304 Not Modified" in proc.stdout):
                return True, cached_etag, []
            if status == 404 and page == 1 and endpoint_tpl.startswith("/users/"):
                endpoint_tpl = f"/orgs/{owner}/repos"
                continue
            if proc.returncode != 0 and status not in (200, 201):
                raise RuntimeError(f"gh api failed ({proc.returncode}): {proc.stderr.strip()}")

            if page == 1:
                top_etag = headers.get("etag")
            items = json.loads(body) if body.strip() else []
            if not isinstance(items, list) or not items:
                break
            repos.extend(_repo_from_gh_json(item, top_etag) for item in items)

            link = headers.get("link", "")
            if link:
                if 'rel="next"' not in link:
                    break
            elif len(items) < 100:
                break
            page += 1

        return False, top_etag, repos

    def discover_github(
        self,
        owner: str = "bsommers",
        include_forks: bool = False,
        refresh: bool = False,
        ledger: Optional[Any] = None,
    ) -> List[RepoDescriptor]:
        """Discover GitHub repositories for `owner` using ETag cache and rate-limit guard."""
        cached_etag, cached_repos = self._load_cache(owner)
        remaining = self._check_rate_limit()
        if remaining is None:
            return self._filter(cached_repos, include_forks, ledger) if not refresh else []
        if remaining < self.min_rate_remaining:
            if not refresh and cached_repos:
                return self._filter(cached_repos, include_forks, ledger)
            raise RateLimitExhaustedError(
                f"GitHub rate limit {remaining} < min_rate_remaining {self.min_rate_remaining}"
            )

        not_modified, new_etag, repos = self._fetch_pages(owner, cached_etag, refresh)
        if not_modified:
            return self._filter(cached_repos, include_forks, ledger)
        self._save_cache(owner, new_etag, repos)
        return self._filter(repos, include_forks, ledger)

    def discover_local(self, roots: List[Path]) -> List[RepoDescriptor]:
        """Discover local `.git` repositories under `roots` up to depth 2."""
        found: List[Path] = []
        seen: set[Path] = set()

        def _walk(path: Path, depth: int) -> None:
            if not path.is_dir() or path.name.startswith("."):
                return
            resolved = path.resolve()
            if (path / ".git").exists():
                if resolved not in seen:
                    seen.add(resolved)
                    found.append(resolved)
                return
            if depth < 2:
                for child in sorted(path.iterdir()):
                    if child.is_dir():
                        _walk(child, depth + 1)

        for root in roots:
            _walk(Path(root), 0)

        return [self._inspect_local_repo(repo_dir) for repo_dir in found]

    def _inspect_local_repo(self, repo_dir: Path) -> RepoDescriptor:
        remote = _run_cmd(["git", "-C", str(repo_dir), "remote", "get-url", "origin"])
        clone_url = remote.stdout.strip() if remote.returncode == 0 else str(repo_dir)
        head_ref = _run_cmd(
            ["git", "-C", str(repo_dir), "symbolic-ref", "--short", "refs/remotes/origin/HEAD"]
        )
        if head_ref.returncode == 0 and head_ref.stdout.strip():
            default_branch = head_ref.stdout.strip().split("/", 1)[-1]
        else:
            cur = _run_cmd(["git", "-C", str(repo_dir), "rev-parse", "--abbrev-ref", "HEAD"])
            default_branch = cur.stdout.strip() if cur.returncode == 0 and cur.stdout.strip() else "main"
        pushed = _run_cmd(["git", "-C", str(repo_dir), "log", "-1", "--format=%cI"])
        pushed_at = pushed.stdout.strip() if pushed.returncode == 0 else ""
        return RepoDescriptor(
            full_name=_extract_full_name(clone_url, repo_dir), clone_url=clone_url,
            default_branch=default_branch, pushed_at=pushed_at, etag=None,
            primary_language=None, topics=[], is_archived=False, is_fork=False, local_path=repo_dir,
        )
