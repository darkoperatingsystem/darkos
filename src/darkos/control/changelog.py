"""
DarkOS Control Layer: Consolidated Changelog & Documentation Synchronization Engine.
Implements Standard 42 (Continuous Pre-Commit Consolidated Changelog & Synchronous Documentation Maintenance).
100% Python-Native.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any, Dict, List, Optional, Union

from .paths import find_factory_root


@dataclass
class ChangelogStatus:
    """Telemetry status of changelog and documentation synchronization."""
    changelog_path: Path
    exists: bool
    is_fresh: bool
    staged_substantive_files: List[str]
    staged_docs_files: List[str]
    drift_detected: bool
    message: str


class ChangelogManager:
    """Manages consolidated changelog maintenance and pre-commit verification gates."""

    @classmethod
    def resolve_changelog(cls, repo_root: Optional[Union[Path, str]] = None) -> Path:
        """Resolves the canonical docs/CHANGELOG.md path."""
        root = Path(repo_root).resolve() if repo_root else find_factory_root()
        candidates = [
            root / "docs" / "CHANGELOG.md",
            root / "CHANGELOG.md",
        ]
        for c in candidates:
            if c.is_file() and not c.is_symlink():
                return c
        return root / "docs" / "CHANGELOG.md"

    @classmethod
    def verify_pre_commit(
        cls,
        repo_root: Optional[Union[Path, str]] = None,
        strict: bool = False,
    ) -> ChangelogStatus:
        """
        Inspects git staged changes to verify that docs/CHANGELOG.md or living documentation
        have been updated whenever substantive source or standards files are modified.
        """
        root = Path(repo_root).resolve() if repo_root else find_factory_root()
        cl_path = cls.resolve_changelog(root)
        exists = cl_path.is_file()

        staged_substantive: List[str] = []
        staged_docs: List[str] = []

        try:
            # Query staged files in git
            res = subprocess.run(
                ["git", "diff", "--cached", "--name-only"],
                cwd=str(root),
                capture_output=True,
                text=True,
                check=False,
            )
            files = [line.strip() for line in res.stdout.splitlines() if line.strip()]

            for f in files:
                p = Path(f)
                if any(p.parts[0] == prefix for prefix in ["src", "lib", "standards", "templates", "scripts"]) or f == "FACTORY_INSTRUCTIONS.md":
                    staged_substantive.append(f)
                elif any(p.parts[0] == prefix for prefix in ["docs", "planning", "journal"]) or f.endswith(".md") or "CHANGELOG" in f:
                    staged_docs.append(f)
        except Exception:
            pass

        # Drift is detected if substantive files are modified without any docs/changelog update
        drift_detected = False
        is_fresh = True
        message = "Changelog and documentation are synchronized."

        if not exists:
            drift_detected = True
            is_fresh = False
            message = f"Missing canonical changelog at {cl_path} (Standard 42 violation)"
        elif staged_substantive and not staged_docs:
            drift_detected = True
            is_fresh = False
            message = (
                f"Substantive files modified ({len(staged_substantive)} files) "
                f"without accompanying docs/CHANGELOG.md update. "
                "Update docs/CHANGELOG.md before committing (Standard 42)."
            )

        return ChangelogStatus(
            changelog_path=cl_path,
            exists=exists,
            is_fresh=is_fresh,
            staged_substantive_files=staged_substantive,
            staged_docs_files=staged_docs,
            drift_detected=drift_detected,
            message=message,
        )

    @classmethod
    def generate_entry(
        cls,
        version: str = "v1.33.0",
        title: Optional[str] = None,
        added: Optional[List[str]] = None,
        changed: Optional[List[str]] = None,
        security: Optional[List[str]] = None,
        fixed: Optional[List[str]] = None,
        tests_passed: bool = True,
    ) -> str:
        """Formulates a standard Markdown changelog entry."""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        lines = [f"## [{version}] - {today}"]

        if title:
            lines.append(f"### Summary\n- {title}\n")

        if added:
            lines.append("### Added")
            for item in added:
                lines.append(f"- {item}")
            lines.append("")

        if changed:
            lines.append("### Changed")
            for item in changed:
                lines.append(f"- {item}")
            lines.append("")

        if security:
            lines.append("### Security")
            for item in security:
                lines.append(f"- {item}")
            lines.append("")

        if fixed:
            lines.append("### Fixed")
            for item in fixed:
                lines.append(f"- {item}")
            lines.append("")

        lines.append("### Verification Evidence")
        lines.append("- Record the `./scripts/local_ci.sh` result for this change here (tests, coverage floor, ratchet, docs truth).\n")

        return "\n".join(lines)

    @classmethod
    def append_entry(
        cls,
        entry_text: str,
        repo_root: Optional[Union[Path, str]] = None,
    ) -> bool:
        """Prepends a new release entry into docs/CHANGELOG.md below the header."""
        cl_path = cls.resolve_changelog(repo_root)
        cl_path.parent.mkdir(parents=True, exist_ok=True)

        if not cl_path.is_file():
            header = "# Consolidated Master Changelog: Dark Software Factory OS (DarkOS)\n\n---\n\n"
            cl_path.write_text(header + entry_text.strip() + "\n", encoding="utf-8")
            return True

        content = cl_path.read_text(encoding="utf-8")
        parts = re.split(r"(##\s+\[v[0-9]+\.[0-9]+\.[0-9]+\])", content, maxsplit=1)
        if len(parts) >= 3:
            new_content = parts[0] + entry_text.strip() + "\n\n---\n\n" + parts[1] + parts[2]
        else:
            new_content = content.strip() + "\n\n---\n\n" + entry_text.strip() + "\n"

        cl_path.write_text(new_content, encoding="utf-8")
        return True
