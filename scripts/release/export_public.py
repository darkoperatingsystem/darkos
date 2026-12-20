#!/usr/bin/env python3
"""Export the public downstream tree of darkos and optionally publish it.

The private repository is the upstream. This script copies a committed ref
(never the working tree) into a fresh directory, drops every path listed in
scripts/release/public-exclude.txt, writes a public-export marker, and runs the
sensitive-content scanner and link checker on the result.

With --publish it commits the tree to the public repository:
  * if the public repository has no commits, the tree becomes its first and
    only commit (no upstream history is carried over);
  * otherwise the tree replaces the previous release as one new commit on top.
With --base, a new --branch starts from the public --base branch, so the
release lands through a pull request; tag the merge commit afterwards.
It never force-pushes and never uses --mirror.

Usage:
    scripts/release/export_public.py --out DIR [--ref REF]
    scripts/release/export_public.py --out DIR --publish URL --message "Release v3.0.0" \
        --author "Bill Sommers <bil@bilism.org>" [--branch main] [--tag v3.0.0]
    scripts/release/export_public.py --out DIR --publish URL --message "Release v3.1.0" \
        --author "Bill Sommers <bil@bilism.org>" --branch release/v3.1.0 --base main
"""
from __future__ import annotations

import argparse
import fnmatch
import io
import json
import re
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXCLUDE_FILE = ROOT / "scripts" / "release" / "public-exclude.txt"
OVERLAY = ROOT / "scripts" / "release" / "public-overlay"
MARKER = Path(".darkos") / "public-export.json"


def run(*args: str, cwd: Path | None = None, env: dict | None = None, capture: bool = False) -> str:
    res = subprocess.run(args, cwd=cwd, env=env, check=True, text=True,
                         stdout=subprocess.PIPE if capture else None)
    return res.stdout if capture else ""


def load_patterns(path: Path) -> list[str]:
    return [ln.strip() for ln in path.read_text().splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def _matches(rel: str, pat: str) -> bool:
    if pat.endswith("/"):
        return rel == pat[:-1] or rel.startswith(pat)
    return rel == pat or fnmatch.fnmatchcase(rel, pat)


def excluded(rel: str, patterns: list[str]) -> bool:
    verdict = False
    for pat in patterns:
        negate = pat.startswith("!")
        if _matches(rel, pat[1:] if negate else pat):
            verdict = not negate
    return verdict


def apply_overlay(out: Path) -> int:
    count = 0
    for src in OVERLAY.rglob("*"):
        if src.is_file():
            dest = out / src.relative_to(OVERLAY)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            count += 1
    return count


LINK_RE = re.compile(r"(?<!!)\[([^\]\n]+)\]\(([^)\s#]+)(#[^)\s]*)?\)")


def unlink_excluded(out: Path, patterns: list[str]) -> int:
    """Replace Markdown links whose target is an excluded path with their link text."""
    root = out.resolve()
    count = 0
    for md in out.rglob("*.md"):
        text = md.read_text(encoding="utf-8", errors="surrogateescape")

        def repl(m: re.Match) -> str:
            nonlocal count
            target = m.group(2)
            if "://" in target or target.startswith("mailto:"):
                return m.group(0)
            resolved = (md.parent / target).resolve()
            try:
                rel = resolved.relative_to(root).as_posix()
            except ValueError:
                return m.group(0)
            if excluded(rel, patterns) and not resolved.exists():
                count += 1
                return m.group(1)
            return m.group(0)

        new = LINK_RE.sub(repl, text)
        if new != text:
            md.write_text(new, encoding="utf-8", errors="surrogateescape")
    return count


def export_tree(ref: str, out: Path, patterns: list[str]) -> list[str]:
    if out.exists() and any(out.iterdir()):
        sys.exit(f"export_public: {out} exists and is not empty")
    out.mkdir(parents=True, exist_ok=True)
    data = subprocess.run(["git", "archive", "--format=tar", ref], cwd=ROOT, check=True,
                          stdout=subprocess.PIPE).stdout
    dropped: list[str] = []
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        keep = []
        for m in tar.getmembers():
            name = m.name.rstrip("/")
            if m.isdir():
                keep.append(m)
                continue
            if excluded(name, patterns):
                dropped.append(name)
                continue
            keep.append(m)
        tar.extractall(out, members=keep, filter="tar")
    for d in sorted((p for p in out.rglob("*") if p.is_dir() and not p.is_symlink()), reverse=True):
        if not any(d.iterdir()):
            d.rmdir()
    overlaid = apply_overlay(out)
    print(f"export_public: applied {overlaid} overlay files")
    for link in [p for p in out.rglob("*") if p.is_symlink()]:
        target = (link.parent / os.readlink(link)).resolve()
        if not target.exists() or out.resolve() not in target.parents and target != out.resolve():
            dropped.append(str(link.relative_to(out)))
            link.unlink()
    unlinked = unlink_excluded(out, patterns)
    if unlinked:
        print(f"export_public: turned {unlinked} links to excluded paths into plain text")
    version = run(sys.executable, "-c",
                  "import re,sys;print(re.search(r'__version__\\s*=\\s*\"([^\"]+)\"',"
                  "open(sys.argv[1]).read()).group(1))",
                  str(out / "src" / "darkos" / "__init__.py"), capture=True).strip()
    marker = out / MARKER
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps({"public_export": True, "version": version,
                                  "excluded": load_patterns(EXCLUDE_FILE),
                                  "note": "Internal planning, journal and review history is kept in the private upstream."}, indent=2) + "\n")
    return sorted(set(p.split("/")[0] if p.count("/") > 1 else p for p in dropped))


def gate(out: Path) -> None:
    run("git", "init", "-q", cwd=out)
    run("git", "add", "-A", cwd=out)
    run(sys.executable, str(out / "scripts/release/scan_sensitive.py"), "--root", str(out),
        "--min-severity", "medium", cwd=out)
    run(sys.executable, str(out / "scripts/release/check_links.py"), cwd=out)
    shutil.rmtree(out / ".git")


def remote_has_branch(url: str, branch: str) -> bool:
    return subprocess.run(["git", "ls-remote", "--exit-code", "--heads", url, branch],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def publish(out: Path, url: str, branch: str, message: str, author: str, tag: str | None,
            base: str | None = None) -> None:
    name, _, email = author.partition("<")
    env = {**os.environ,
           "GIT_AUTHOR_NAME": name.strip(), "GIT_AUTHOR_EMAIL": email.rstrip(">").strip(),
           "GIT_COMMITTER_NAME": name.strip(), "GIT_COMMITTER_EMAIL": email.rstrip(">").strip()}
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        work = Path(tmp) / "public"
        if remote_has_branch(url, branch):
            run("git", "clone", "-q", "--branch", branch, url, str(work))
        elif base:
            if not remote_has_branch(url, base):
                sys.exit(f"export_public: base branch {base} not found in {url}")
            run("git", "clone", "-q", "--branch", base, url, str(work))
            run("git", "switch", "-q", "-c", branch, cwd=work)
        if work.exists():
            for child in work.iterdir():
                if child.name != ".git":
                    shutil.rmtree(child) if child.is_dir() and not child.is_symlink() else child.unlink()
        else:
            work.mkdir()
            run("git", "init", "-q", "-b", branch, cwd=work)
            run("git", "remote", "add", "origin", url, cwd=work)
        run("cp", "-a", f"{out}/.", str(work))
        run("git", "add", "-A", cwd=work)
        if not run("git", "status", "--porcelain", cwd=work, capture=True).strip():
            print("export_public: public tree unchanged; nothing to publish")
            return
        run("git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", message, cwd=work, env=env)
        if tag:
            run("git", "-c", "tag.gpgsign=false", "tag", "-a", tag, "-m", message, cwd=work, env=env)
        run("git", "push", "-q", "-u", "origin", branch, cwd=work)
        if tag:
            run("git", "push", "-q", "origin", f"refs/tags/{tag}", cwd=work)
        print(f"export_public: published {branch}{' and ' + tag if tag else ''} to {url}")
        if base and base != branch:
            print(f"export_public: open a pull request from {branch} into {base}, merge it, "
                  f"then tag the merge commit")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ref", default="HEAD", help="committed ref to export (default HEAD)")
    ap.add_argument("--out", type=Path, required=True, help="empty directory for the exported tree")
    ap.add_argument("--no-gate", action="store_true", help="skip the sensitive-content and link checks")
    ap.add_argument("--publish", metavar="URL", help="public repository to commit and push to")
    ap.add_argument("--branch", default="main", help="public branch to commit to (default main)")
    ap.add_argument("--base", help="existing public branch to start --branch from when --branch is new; "
                                   "use with a release branch to land the export through a pull request")
    ap.add_argument("--message", help="commit message for --publish")
    ap.add_argument("--author", help='"Name <email>" for the public commit (required with --publish)')
    ap.add_argument("--tag", help="annotated tag to create and push with --publish")
    args = ap.parse_args()
    if args.publish and not (args.message and args.author):
        ap.error("--publish needs --message and --author")
    if args.base and not args.publish:
        ap.error("--base needs --publish")
    if args.base and args.base != args.branch and args.tag:
        ap.error("--tag cannot be used with --base: tag the merge commit after the pull request merges")
    dropped = export_tree(args.ref, args.out, load_patterns(EXCLUDE_FILE))
    print(f"export_public: exported {args.ref} to {args.out}; dropped {len(dropped)} paths: {', '.join(dropped)}")
    if not args.no_gate:
        gate(args.out)
        print("export_public: sensitive-content scan and link check passed")
    if args.publish:
        publish(args.out, args.publish, args.branch, args.message, args.author, args.tag, args.base)
    return 0


if __name__ == "__main__":
    sys.exit(main())
