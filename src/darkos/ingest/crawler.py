"""GitHub repository crawler and shallow-clone engine for quarantine ingestion (Standard 50)."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
from typing import Callable, List, Optional, Tuple

from .models import CrawlRequest, CrawlSummary, QuarantineEntry, QuarantineStatus, RepoMetadata
from .quarantine import QuarantineWorkspace


class GitHubCrawler:
    """Discovers, filters, and shallow-clones candidate external repositories."""

    def __init__(
        self,
        quarantine: Optional[QuarantineWorkspace] = None,
        clone_fn: Optional[Callable[[RepoMetadata, Path], Tuple[bool, Optional[str], Optional[str]]]] = None,
    ) -> None:
        self.quarantine = quarantine or QuarantineWorkspace()
        self._clone_fn = clone_fn or self._default_shallow_clone

    def query_repositories(self, owner: str, limit: int = 100) -> List[RepoMetadata]:
        """Queries GitHub CLI for candidate repositories under an owner or org."""
        cmd = [
            "gh",
            "repo",
            "list",
            owner,
            "--limit",
            str(limit),
            "--json",
            "name,owner,description,url,isFork,isArchived,primaryLanguage,pushedAt,stargazerCount",
        ]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=True)
            raw_list = json.loads(res.stdout)
            repos = []
            for item in raw_list:
                owner_val = item.get("owner", {}).get("login", owner) if isinstance(item.get("owner"), dict) else owner
                lang_val = item.get("primaryLanguage", {}).get("name") if isinstance(item.get("primaryLanguage"), dict) else None
                repos.append(
                    RepoMetadata(
                        owner=owner_val,
                        name=item.get("name", ""),
                        clone_url=item.get("url", f"https://github.com/{owner_val}/{item.get('name', '')}"),
                        description=item.get("description"),
                        is_fork=item.get("isFork", False),
                        is_archived=item.get("isArchived", False),
                        primary_language=lang_val,
                        pushed_at=item.get("pushedAt"),
                        stars=item.get("stargazerCount", 0),
                    )
                )
            return repos
        except (subprocess.SubprocessError, FileNotFoundError, json.JSONDecodeError):
            return []

    def filter_repositories(self, repos: List[RepoMetadata], req: CrawlRequest) -> List[RepoMetadata]:
        """Applies filtering constraints to discovered repositories."""
        filtered = []
        for r in repos:
            if not req.include_forks and r.is_fork:
                continue
            if not req.include_archived and r.is_archived:
                continue
            if req.language and (not r.primary_language or req.language.lower() != r.primary_language.lower()):
                continue
            filtered.append(r)
            if len(filtered) >= req.limit:
                break
        return filtered

    def _default_shallow_clone(self, meta: RepoMetadata, dest: Path) -> Tuple[bool, Optional[str], Optional[str]]:
        """Executes shallow git clone (depth 1) into destination directory (Inv-Shallow-59.1)."""
        if dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
        dest.parent.mkdir(parents=True, exist_ok=True)

        cmd = ["git", "clone", "--depth", "1", meta.clone_url, str(dest)]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if res.returncode != 0:
                return False, None, res.stderr.strip()
            rev_cmd = ["git", "-C", str(dest), "rev-parse", "HEAD"]
            rev_res = subprocess.run(rev_cmd, capture_output=True, text=True, check=False)
            commit = rev_res.stdout.strip() if rev_res.returncode == 0 else None
            return True, commit, None
        except Exception as e:
            return False, None, str(e)

    def crawl(
        self,
        request: CrawlRequest,
        mock_repos: Optional[List[RepoMetadata]] = None,
    ) -> CrawlSummary:
        """Executes full crawl cycle: discovery, filtering, shallow clone, and quarantine staging."""
        discovered = mock_repos if mock_repos is not None else self.query_repositories(request.target, limit=request.limit * 2)
        filtered = self.filter_repositories(discovered, request)

        summary = CrawlSummary(
            target=request.target,
            total_discovered=len(discovered),
            total_filtered=len(filtered),
        )

        for meta in filtered:
            dest_dir = self.quarantine.root / meta.owner / meta.name
            if request.dry_run:
                entry = QuarantineEntry(
                    entry_id=meta.full_name,
                    repo_metadata=meta,
                    staged_path=dest_dir,
                    status=QuarantineStatus.STAGED,
                    staged_at="DRY_RUN",
                    is_non_executable=True,
                    hooks_disabled=True,
                )
                summary.entries.append(entry)
                summary.total_cloned += 1
                continue

            success, commit, _err = self._clone_fn(meta, dest_dir)
            if success and dest_dir.exists():
                entry = self.quarantine.record_entry(meta, dest_dir, commit_hash=commit)
                summary.entries.append(entry)
                summary.total_cloned += 1
            else:
                summary.total_failed += 1

        return summary
