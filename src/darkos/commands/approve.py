"""Approve Command: explicit human merge gate for factory/* branches shipped by `darkos boot`."""

import argparse
from pathlib import Path
import subprocess
import sys
from typing import Any, List, Optional, Tuple

from .base import BaseCommand
from ..evolve import ci_receipt
from ..evolve.self_mod_guard import SelfModificationGuard

_IDENT = ["-c", "user.name=DarkOS Approver", "-c", "user.email=darkos@factory.ai",
          "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]


def _git(repo: Path, *args: str, check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True, check=check)


def _factory_branches(repo: Path) -> List[Tuple[str, str, str]]:
    """(name, short sha, subject) for refs/heads/factory/*, newest first."""
    fmt = "%(refname:short)\t%(objectname:short)\t%(subject)"
    out = _git(repo, "for-each-ref", "--sort=-committerdate", f"--format={fmt}", "refs/heads/factory/").stdout
    rows = [ln.split("\t", 2) for ln in out.splitlines() if ln.strip()]
    return [(r[0], r[1], r[2] if len(r) > 2 else "") for r in rows]


class ApproveCommand(BaseCommand):
    """Shows a factory branch and, only on explicit confirmation, merges it into the target branch."""

    @property
    def name(self) -> str:
        return "approve"

    @property
    def help(self) -> str:
        return "Review and merge a factory/* branch shipped by `darkos boot` (explicit human gate)"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        p = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        p.add_argument("branch", nargs="?", default=None, help="factory/* branch to merge")
        p.add_argument("--latest", action="store_true", help="Use the most recent factory/* branch")
        p.add_argument("--list", dest="list_branches", action="store_true", help="List factory/* branches")
        p.add_argument("--target", default="main", help="Branch to merge into (default: main)")
        p.add_argument("--yes", "-y", action="store_true", help="Confirm non-interactively")
        p.add_argument("--repo", type=Path, default=None, help="Repository directory (default: cwd)")
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        repo = Path(args.repo or Path.cwd()).resolve()
        if _git(repo, "rev-parse", "--git-dir").returncode != 0:
            print(f"❌ {repo} is not a git repository")
            return 1
        branches = _factory_branches(repo)
        if args.list_branches:
            if not branches:
                print("No factory/* branches.")
            for name, sha, subject in branches:
                print(f"{name}\t{sha}\t{subject}")
            return 0

        branch = args.branch
        if args.latest:
            if not branches:
                print("❌ No factory/* branches to approve.")
                return 1
            branch = branches[0][0]
        if not branch:
            print("❌ Specify a branch, --latest, or --list.")
            return 2
        if not branch.startswith("factory/"):
            print(f"❌ Refusing to merge non-factory branch {branch!r}.")
            return 2
        target = args.target
        for ref in (branch, target):
            if _git(repo, "rev-parse", "--verify", "--quiet", f"refs/heads/{ref}").returncode != 0:
                print(f"❌ Branch {ref!r} does not exist.")
                return 1

        self._show(repo, branch, target)

        if not args.yes:
            if not sys.stdin.isatty():
                print("⛔ Not confirmed (non-interactive; pass --yes to merge). Nothing merged.")
                return 2
            if input(f"Merge {branch} into {target}? [y/N] ").strip().lower() not in ("y", "yes"):
                print("Aborted. Nothing merged.")
                return 2
        return self._merge(repo, branch, target)

    @staticmethod
    def _show(repo: Path, branch: str, target: str) -> None:
        print(f"Branch {branch} -> {target}")
        print(_git(repo, "log", "--oneline", f"{target}..{branch}").stdout.rstrip() or "(no new commits)")
        journals = _git(repo, "diff", "--name-only", f"{target}...{branch}", "--", "journal/").stdout.split()
        for jp in journals:
            body = _git(repo, "show", f"{branch}:{jp}").stdout
            keep = [ln.strip() for ln in body.splitlines()
                    if ln.startswith(("**Milestone", "**Active Phase", "**Verification Verdict", "- Verification verdict"))]
            print(f"Journal {jp}:")
            for ln in keep:
                print(f"  {ln}")

    @staticmethod
    def _merge(repo: Path, branch: str, target: str) -> int:
        dirty = _git(repo, "status", "--porcelain", "--untracked-files=no").stdout.strip()
        if dirty:
            print("❌ Working tree has uncommitted changes; refusing to merge.")
            return 1
        if SelfModificationGuard.is_self_target(repo):
            audit = SelfModificationGuard.audit_branch_diff(
                repo, f"refs/heads/{target}", f"refs/heads/{branch}", merge_base=True
            )
            if not audit.allowed:
                paths = ", ".join(audit.violating_paths) or "; ".join(audit.reasons)
                print(
                    f"❌ Self-modification gate violation: refusing to merge {branch} into {target}. "
                    f"Violating paths: {paths}"
                )
                return 1
        allowed, note = ci_receipt.check_merge(repo, branch, target)
        if note:
            print(note)
        if not allowed:
            return 1
        head = _git(repo, "symbolic-ref", "--quiet", "--short", "HEAD")
        original = head.stdout.strip() if head.returncode == 0 else None
        if original != target and _git(repo, "checkout", "-q", target).returncode != 0:
            print(f"❌ Could not check out {target}.")
            return 1
        try:
            ff = _git(repo, "merge-base", "--is-ancestor", target, branch).returncode == 0
            if ff:
                proc = _git(repo, "merge", "--ff-only", branch)
            else:
                print(f"⚠️  {target} has diverged from {branch}; attempting a clean --no-ff merge.")
                proc = _git(repo, *_IDENT, "merge", "--no-ff", "--no-edit", branch)
                if proc.returncode != 0:
                    _git(repo, "merge", "--abort")
            if proc.returncode != 0:
                print(f"❌ Merge refused (conflicts or non-ff); {target} unchanged.\n{proc.stdout}{proc.stderr}".rstrip())
                return 1
            sha = _git(repo, "rev-parse", "--short", "HEAD").stdout.strip()
            print(f"✅ Merged {branch} into {target} ({sha}).")
            return 0
        finally:
            if original and original != target:
                _git(repo, "checkout", "-q", original)
