"""Tests for Stage 1 LongRangeSensors (GitHub & local discovery)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any, List
from unittest.mock import patch

import pytest

from darkos.assimilate.sensors import (
    LongRangeSensors,
    RateLimitExhaustedError,
    RepoDescriptor,
)


def _gh_repo(
    full_name: str,
    *,
    archived: bool = False,
    fork: bool = False,
    pushed_at: str = "2026-11-01T00:00:00Z",
    language: str = "Python",
) -> dict[str, Any]:
    return {
        "full_name": full_name,
        "clone_url": f"https://github.com/{full_name}.git",
        "default_branch": "main",
        "pushed_at": pushed_at,
        "language": language,
        "topics": ["cli"],
        "archived": archived,
        "fork": fork,
    }


def _cp(stdout: str = "", returncode: int = 0, stderr: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(args=["gh"], returncode=returncode, stdout=stdout, stderr=stderr)


class _StubLedger:
    def __init__(self, skip_names: set[str]) -> None:
        self.skip_names = skip_names

    def should_skip(self, full_name: str, pushed_at: str) -> bool:
        return full_name in self.skip_names


def test_discover_github_pagination_and_filtering(tmp_path: Path) -> None:
    calls: List[List[str]] = []

    def fake_run(args: List[str], **_: Any) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        if args[:3] == ["gh", "api", "/rate_limit"]:
            return _cp(json.dumps({"resources": {"core": {"remaining": 500}}}))
        if "&page=1" in args[-1]:
            body = json.dumps([
                _gh_repo("bsommers/alpha"),
                _gh_repo("bsommers/old-arch", archived=True),
            ])
            raw = (
                'HTTP/2 200\r\nETag: "etag-v1"\r\n'
                'Link: <https://api.github.com/users/bsommers/repos?page=2>; rel="next"\r\n\r\n'
                + body
            )
            return _cp(raw)
        if "&page=2" in args[-1]:
            body = json.dumps([
                _gh_repo("bsommers/beta"),
                _gh_repo("bsommers/forked", fork=True),
                _gh_repo("bsommers/skip-me"),
            ])
            return _cp("HTTP/2 200\r\n\r\n" + body)
        raise AssertionError(f"Unexpected call: {args}")

    sensors = LongRangeSensors(cache_dir=tmp_path / "cache", min_rate_remaining=100)
    ledger = _StubLedger({"bsommers/skip-me"})
    with patch("darkos.assimilate.sensors.subprocess.run", side_effect=fake_run):
        repos = sensors.discover_github(owner="bsommers", include_forks=False, ledger=ledger)
        assert [r.full_name for r in repos] == ["bsommers/alpha", "bsommers/beta"]
        assert repos[0].etag == '"etag-v1"'

        with_forks = sensors.discover_github(owner="bsommers", include_forks=True, refresh=True)
        assert [r.full_name for r in with_forks] == [
            "bsommers/alpha",
            "bsommers/beta",
            "bsommers/forked",
            "bsommers/skip-me",
        ]

    cache_file = tmp_path / "cache" / "bsommers.json"
    assert cache_file.exists()
    cached = json.loads(cache_file.read_text(encoding="utf-8"))
    assert cached["etag"] == '"etag-v1"'
    assert len(cached["repos"]) == 5


def test_discover_github_304_etag_cache_hit(tmp_path: Path) -> None:
    cache_dir = tmp_path / "cache"
    sensors = LongRangeSensors(cache_dir=cache_dir, min_rate_remaining=100)
    sensors._save_cache(
        "bsommers",
        '"etag-123"',
        [
            RepoDescriptor(
                full_name="bsommers/cached-tool",
                clone_url="https://github.com/bsommers/cached-tool.git",
                default_branch="main",
                pushed_at="2026-11-01T00:00:00Z",
                etag='"etag-123"',
                primary_language="Python",
                topics=[],
                is_archived=False,
                is_fork=False,
            )
        ],
    )

    seen_cmds: List[List[str]] = []

    def fake_run(args: List[str], **_: Any) -> subprocess.CompletedProcess[str]:
        seen_cmds.append(args)
        if args[:3] == ["gh", "api", "/rate_limit"]:
            return _cp(json.dumps({"resources": {"core": {"remaining": 250}}}))
        return _cp("HTTP/2 304 Not Modified\r\n\r\n", returncode=0)

    with patch("darkos.assimilate.sensors.subprocess.run", side_effect=fake_run):
        repos = sensors.discover_github(owner="bsommers")

    assert len(repos) == 1
    assert repos[0].full_name == "bsommers/cached-tool"
    api_cmd = seen_cmds[1]
    assert "If-None-Match: \"etag-123\"" in api_cmd


def test_discover_github_rate_limit_and_missing_gh(tmp_path: Path) -> None:
    sensors = LongRangeSensors(cache_dir=tmp_path / "cache", min_rate_remaining=100)

    def low_rate(args: List[str], **_: Any) -> subprocess.CompletedProcess[str]:
        return _cp(json.dumps({"resources": {"core": {"remaining": 42}}}))

    with patch("darkos.assimilate.sensors.subprocess.run", side_effect=low_rate):
        with pytest.raises(RateLimitExhaustedError):
            sensors.discover_github(owner="bsommers")

    # With cached entry and not refresh, low rate limit falls back to cache
    sensors._save_cache(
        "bsommers",
        '"e1"',
        [
            RepoDescriptor(
                full_name="bsommers/cached",
                clone_url="https://github.com/bsommers/cached.git",
                default_branch="main",
                pushed_at="2026-11-01T00:00:00Z",
                etag='"e1"',
                primary_language="Python",
                topics=[],
                is_archived=False,
                is_fork=False,
            )
        ],
    )
    with patch("darkos.assimilate.sensors.subprocess.run", side_effect=low_rate):
        cached = sensors.discover_github(owner="bsommers", refresh=False)
        assert [r.full_name for r in cached] == ["bsommers/cached"]
        with pytest.raises(RateLimitExhaustedError):
            sensors.discover_github(owner="bsommers", refresh=True)

    # Missing gh CLI
    with patch("darkos.assimilate.sensors.subprocess.run", side_effect=FileNotFoundError):
        assert [r.full_name for r in sensors.discover_github(owner="bsommers")] == ["bsommers/cached"]
        assert sensors.discover_github(owner="bsommers", refresh=True) == []


def test_discover_local_temp_git_repo(tmp_path: Path) -> None:
    repo = tmp_path / "org" / "sample-tool"
    repo.mkdir(parents=True)
    subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "remote", "add", "origin", "https://github.com/bsommers/sample-tool.git"],
        check=True,
    )
    (repo / "README.md").write_text("# sample\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "README.md"], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "commit.gpgsign=false", "commit", "-m", "init"], check=True, capture_output=True)

    # Depth 3 should be ignored
    deep = tmp_path / "a" / "b" / "c" / "too-deep"
    deep.mkdir(parents=True)
    subprocess.run(["git", "init", str(deep)], check=True, capture_output=True)

    sensors = LongRangeSensors(cache_dir=tmp_path / "cache")
    found = sensors.discover_local([tmp_path])
    assert len(found) == 1
    desc = found[0]
    assert desc.full_name == "bsommers/sample-tool"
    assert desc.clone_url == "https://github.com/bsommers/sample-tool.git"
    assert desc.default_branch == "main"
    assert desc.pushed_at != ""
    assert desc.local_path == repo.resolve()
