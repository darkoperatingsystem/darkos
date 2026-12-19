"""
DarkOS System Discovery: System Discovery Engine for Cataloging Repositories.
Decomposed into modular inspectors and classifiers per Standard 31.
"""

from datetime import datetime, timezone
import os
from pathlib import Path
import platform
import socket
from typing import Dict, List, Optional, Set

from .classifier import classify_domain, classify_stratum, determine_action
from .inspectors import analyze_stack, compute_sizes, count_git_stashes, extract_git_branch, extract_git_remote, inspect_git_status_and_log
from .models import DiscoveredItem, DiscoveryReport, ItemType, RepoHealth


class SystemScanner:
    """Recursively scans directories across macOS and Linux to catalog projects."""

    DEFAULT_IGNORE_DIRS: Set[str] = {
        ".cache", ".npm", ".cargo", ".rustup", ".pyenv", ".nvm", ".asdf",
        ".docker", ".local", ".Trash", ".Spotlight-V100", ".fseventsd",
        "Library", "Applications", "Music", "Movies", "Pictures",
        "node_modules", ".venv", "venv", "__pycache__", "Pods", "DerivedData",
    }

    BLOAT_SUBDIRS: List[str] = [
        "node_modules", ".venv", "venv", "target", "build", "dist",
        "Pods", "DerivedData", ".pytest_cache", ".mypy_cache", ".tox",
    ]

    PROJECT_INDICATORS: Dict[str, str] = {
        "Cargo.toml": "Rust",
        "pyproject.toml": "Python",
        "setup.py": "Python",
        "requirements.txt": "Python",
        "package.json": "JavaScript/TypeScript",
        "go.mod": "Go",
        "Package.swift": "Swift",
        "CMakeLists.txt": "C/C++",
        "Makefile": "C/Make",
        "build.zig": "Zig",
        "pom.xml": "Java",
        "build.gradle": "Java/Kotlin",
    }

    def __init__(
        self,
        max_depth: int = 5,
        exclude_dirs: Optional[List[str]] = None,
        include_non_git: bool = True,
        compute_sizes: bool = True,
    ) -> None:
        self.max_depth = max_depth
        self.exclude_dirs = set(self.DEFAULT_IGNORE_DIRS)
        if exclude_dirs:
            self.exclude_dirs.update(exclude_dirs)
        self.include_non_git = include_non_git
        self.compute_sizes = compute_sizes

    def scan(self, root_dir: Path) -> DiscoveryReport:
        """Execute discovery scan rooted at root_dir."""
        root = root_dir.expanduser().resolve()
        now_utc = datetime.now(timezone.utc).isoformat()
        hostname = socket.gethostname()
        sys_platform = f"{platform.system()} {platform.release()} ({platform.machine()})"

        report = DiscoveryReport(
            scanned_root=str(root),
            timestamp=now_utc,
            hostname=hostname,
            platform=sys_platform,
        )

        visited_paths: Set[str] = set()
        self._crawl_directory(root, root, 0, report, visited_paths)
        self._aggregate_statistics(report)
        return report

    def _aggregate_statistics(self, report: DiscoveryReport) -> None:
        """Computes summary metrics and distributions across discovered items."""
        report.total_items = len(report.items)
        report.git_repos_count = sum(1 for i in report.items if i.has_git)
        report.clean_repos_count = sum(1 for i in report.items if i.git_health == RepoHealth.CLEAN)
        report.dirty_repos_count = sum(1 for i in report.items if i.git_health == RepoHealth.DIRTY)
        report.non_git_projects_count = sum(1 for i in report.items if not i.has_git)
        report.dark_factory_aware_count = sum(1 for i in report.items if i.is_dark_factory_aware)
        report.total_disk_bytes = sum(i.approx_size_bytes for i in report.items)
        report.total_bloat_bytes = sum(i.bloat_size_bytes for i in report.items)

        for item in report.items:
            lang = item.primary_language
            report.language_counts[lang] = report.language_counts.get(lang, 0) + 1
            tier_str = item.recommended_tier.value
            report.tier_counts[tier_str] = report.tier_counts.get(tier_str, 0) + 1
            dom = item.recommended_domain
            report.domain_counts[dom] = report.domain_counts.get(dom, 0) + 1

    def _crawl_directory(
        self,
        current_dir: Path,
        root_dir: Path,
        current_depth: int,
        report: DiscoveryReport,
        visited_paths: Set[str],
    ) -> None:
        if current_depth > self.max_depth:
            return

        try:
            path_str = str(current_dir.resolve())
            if path_str in visited_paths:
                return
            visited_paths.add(path_str)
        except (OSError, PermissionError):
            return

        if (current_dir / ".git").exists():
            report.items.append(self._inspect_git_repository(current_dir))
            return

        if self.include_non_git and current_dir != root_dir:
            detected_lang = self._detect_project_marker(current_dir)
            if detected_lang:
                report.items.append(self._inspect_non_git_project(current_dir, detected_lang))
                return

        subdirs = self._list_crawlable_subdirs(current_dir)
        for subdir in sorted(subdirs):
            self._crawl_directory(subdir, root_dir, current_depth + 1, report, visited_paths)

    def _is_valid_subdir(self, entry: os.DirEntry) -> bool:
        return (
            entry.is_dir(follow_symlinks=False)
            and entry.name not in self.exclude_dirs
            and not entry.name.startswith(".")
        )

    def _list_crawlable_subdirs(self, current_dir: Path) -> List[Path]:
        """Lists child directories that are not in exclude_dirs."""
        try:
            with os.scandir(current_dir) as entries:
                return [Path(e.path) for e in entries if self._is_valid_subdir(e)]
        except (PermissionError, OSError):
            return []

    def _detect_project_marker(self, directory: Path) -> Optional[str]:
        """Detect project manifest in directory."""
        try:
            return next((lang for marker, lang in self.PROJECT_INDICATORS.items() if (directory / marker).is_file()), None)
        except (PermissionError, OSError):
            return None

    def _inspect_git_repository(self, repo_dir: Path) -> DiscoveredItem:
        """Inspect a git repository for status, remotes, and stack."""
        name = repo_dir.name
        remote_url = extract_git_remote(repo_dir)
        branch = extract_git_branch(repo_dir)
        stash_count = count_git_stashes(repo_dir)
        health, uncommitted, untracked, last_date, last_msg = inspect_git_status_and_log(repo_dir)
        primary_lang, all_langs, frameworks = analyze_stack(repo_dir, self.PROJECT_INDICATORS)

        is_df_aware = any((repo_dir / p).is_file() or (repo_dir / p).is_dir() for p in [
            ".planning", "planning", "planning/factory.config.json"
        ])
        has_readme = any((repo_dir / f).is_file() for f in ["README.md", "README", "readme.md", "README.txt"])
        has_tests = any((repo_dir / d).is_dir() for d in ["test", "tests", "spec", "__tests__"])
        approx_size, bloat_dirs, bloat_size = compute_sizes(repo_dir, self.BLOAT_SUBDIRS, self.compute_sizes)

        tier = classify_stratum(name, primary_lang, frameworks, repo_dir)
        domain = classify_domain(name, tier, frameworks)
        action = determine_action(has_git=True, health=health, uncommitted=uncommitted, is_df_aware=is_df_aware)

        tags: List[str] = []
        if is_df_aware:
            tags.append("dark-factory")
        if remote_url:
            tags.append("has-remote")
        if bloat_size > 50 * 1024 * 1024:
            tags.append("heavy-bloat")

        return DiscoveredItem(
            path=str(repo_dir.resolve()),
            name=name,
            item_type=ItemType.GIT_REPO,
            primary_language=primary_lang,
            detected_languages=all_langs,
            frameworks=frameworks,
            has_git=True,
            git_branch=branch,
            git_remote_url=remote_url,
            git_health=health,
            git_uncommitted_count=uncommitted,
            git_untracked_count=untracked,
            git_last_commit_date=last_date,
            git_last_commit_msg=last_msg,
            git_stash_count=stash_count,
            is_dark_factory_aware=is_df_aware,
            has_readme=has_readme,
            has_tests=has_tests,
            approx_size_bytes=approx_size,
            bloat_dirs=bloat_dirs,
            bloat_size_bytes=bloat_size,
            recommended_tier=tier,
            recommended_domain=domain,
            assimilation_action=action,
            tags=tags,
        )

    def _inspect_non_git_project(self, project_dir: Path, marker_lang: str) -> DiscoveredItem:
        """Inspect non-git project directory."""
        name = project_dir.name
        primary_lang, all_langs, frameworks = analyze_stack(project_dir, self.PROJECT_INDICATORS)
        if primary_lang == "Unknown":
            primary_lang = marker_lang

        has_readme = any((project_dir / f).is_file() for f in ["README.md", "README", "readme.md"])
        has_tests = any((project_dir / d).is_dir() for d in ["test", "tests"])
        approx_size, bloat_dirs, bloat_size = compute_sizes(project_dir, self.BLOAT_SUBDIRS, self.compute_sizes)

        tier = classify_stratum(name, primary_lang, frameworks, project_dir)
        domain = classify_domain(name, tier, frameworks)
        action = determine_action(has_git=False, health=RepoHealth.UNKNOWN, uncommitted=0, is_df_aware=False)

        return DiscoveredItem(
            path=str(project_dir.resolve()),
            name=name,
            item_type=ItemType.NON_GIT_CODE,
            primary_language=primary_lang,
            detected_languages=all_langs,
            frameworks=frameworks,
            has_git=False,
            git_health=RepoHealth.UNKNOWN,
            has_readme=has_readme,
            has_tests=has_tests,
            approx_size_bytes=approx_size,
            bloat_dirs=bloat_dirs,
            bloat_size_bytes=bloat_size,
            recommended_tier=tier,
            recommended_domain=domain,
            assimilation_action=action,
            tags=["non-git", "needs-vcs"],
        )
