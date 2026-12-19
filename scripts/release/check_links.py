#!/usr/bin/env python3
"""Check Markdown links in a repository (stdlib only).

Checks, for every tracked-looking ``*.md`` file:
  * relative file links (``[t](path)``, ``[t](path#anchor)``, ``<img src>`` is ignored)
  * in-page and cross-file ``#anchor`` fragments against GitHub-style heading slugs
  * with ``--external``: HEAD (fallback GET) requests to ``http(s)`` URLs

Fenced code blocks and inline code spans are ignored. Exit 0 when clean, 1 when
broken links were found, 2 on usage errors.

Usage:
    python3 scripts/release/check_links.py [--root DIR] [--external] [--json]
        [--exclude GLOB ...] [--timeout SECONDS] [paths ...]
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DEFAULT_EXCLUDES = [
    ".git/*", "*/node_modules/*", "*/.venv/*", ".venv/*", "target/*", "*/target/*",
    "*/__pycache__/*", "uv.lock",
]
LINK_RE = re.compile(r"(?<!\!)\[(?:[^\]\\]|\\.)*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
IMG_RE = re.compile(r"!\[(?:[^\]\\]|\\.)*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
REFDEF_RE = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*<?(\S+?)>?(?:\s+.*)?$")
HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
HTML_ID_RE = re.compile(r"""<a\s+[^>]*?(?:name|id)=["']([^"']+)["']""", re.I)
FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
CODE_SPAN_RE = re.compile(r"`+[^`\n]*`+")


def slugify(text: str) -> str:
    """GitHub-style heading slug (close approximation)."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)  # links -> text
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("`", "").replace("*", "").strip().lower()
    out = []
    for ch in text:
        if ch.isalnum() or ch in "-_":
            out.append(ch)
        elif ch in " ":
            out.append("-")
        # all other punctuation is dropped
    return "".join(out)


def strip_code(lines: list[str]) -> list[tuple[int, str]]:
    """Return (lineno, text) for non-fenced lines with inline code removed."""
    out: list[tuple[int, str]] = []
    fence: str | None = None
    for i, line in enumerate(lines, 1):
        m = FENCE_RE.match(line)
        if m:
            marker = m.group(1)[0]
            if fence is None:
                fence = marker
            elif fence == marker:
                fence = None
            continue
        if fence is not None:
            continue
        out.append((i, CODE_SPAN_RE.sub("", line)))
    return out


def anchors_of(path: Path, cache: dict[Path, set[str]]) -> set[str]:
    if path in cache:
        return cache[path]
    seen: dict[str, int] = {}
    result: set[str] = set()
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        cache[path] = result
        return result
    raw = "\n".join(lines)
    result.update(HTML_ID_RE.findall(raw))
    for _, line in strip_code(lines):
        m = HEADING_RE.match(line)
        if not m:
            continue
        slug = slugify(m.group(2))
        n = seen.get(slug, 0)
        seen[slug] = n + 1
        result.add(slug if n == 0 else f"{slug}-{n}")
    cache[path] = result
    return result


def list_markdown(root: Path, excludes: list[str]) -> list[Path]:
    try:
        out = subprocess.run(
            ["git", "ls-files", "-co", "--exclude-standard", "*.md"],
            cwd=root, capture_output=True, text=True, check=True,
        ).stdout.split("\n")
        files = [root / p for p in out if p]
    except (OSError, subprocess.CalledProcessError):
        files = sorted(root.rglob("*.md"))
    keep = []
    for f in files:
        rel = f.relative_to(root).as_posix()
        if f.is_file() and not any(fnmatch.fnmatch(rel, g) for g in excludes):
            keep.append(f)
    return sorted(keep)


def extract_links(path: Path) -> list[tuple[int, str]]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    found: list[tuple[int, str]] = []
    for lineno, text in strip_code(lines):
        for rx in (LINK_RE, IMG_RE):
            found += [(lineno, m.group(1)) for m in rx.finditer(text)]
        m = REFDEF_RE.match(text)
        if m:
            found.append((lineno, m.group(1)))
        found += [(lineno, h) for h in re.findall(r"""<a\s+[^>]*href=["']([^"']+)["']""", text, re.I)]
    return found


def check_internal(root: Path, files: list[Path]) -> tuple[list[dict], list[tuple[Path, int, str]], int]:
    problems: list[dict] = []
    externals: list[tuple[Path, int, str]] = []
    cache: dict[Path, set[str]] = {}
    total = 0
    for f in files:
        rel = f.relative_to(root).as_posix()
        for lineno, target in extract_links(f):
            total += 1
            if re.match(r"^(mailto:|tel:|data:|javascript:)", target, re.I):
                continue
            if re.match(r"^https?://", target, re.I):
                externals.append((f, lineno, target))
                continue
            if target.startswith("//"):
                continue
            path_part, _, frag = target.partition("#")
            path_part = urllib.parse.unquote(path_part)
            frag = urllib.parse.unquote(frag)
            if path_part.startswith("/") and not path_part.startswith(str(root)):
                dest = (root / path_part.lstrip("/")).resolve()
            else:
                dest = (f.parent / path_part).resolve() if path_part else f
            try:
                dest.relative_to(root.resolve())
            except ValueError:
                problems.append({"file": rel, "line": lineno, "link": target, "reason": "points outside repository"})
                continue
            if path_part and not dest.exists():
                problems.append({"file": rel, "line": lineno, "link": target, "reason": "missing file"})
                continue
            if frag:
                if dest.is_dir() or dest.suffix.lower() != ".md":
                    continue  # cannot verify anchors outside Markdown
                if frag.lower() not in {a.lower() for a in anchors_of(dest, cache)} and not re.match(r"^L\d+", frag):
                    problems.append({"file": rel, "line": lineno, "link": target, "reason": "missing anchor"})
    return problems, externals, total


def head_check(url: str, timeout: float) -> str | None:
    headers = {"User-Agent": "darkos-link-check/1.0"}
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - http(s) only
                if r.status < 400:
                    return None
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 429):
                return None  # reachable but gated or rate limited
            if method == "GET" or e.code not in (400, 403, 405, 501):
                return f"HTTP {e.code}"
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if method == "GET":
                return f"unreachable ({getattr(e, 'reason', e)})"
    return "failed"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*", help="Markdown files to check (default: all in the repo)")
    ap.add_argument("--root", default=".", help="repository root (default: cwd)")
    ap.add_argument("--external", action="store_true", help="also HEAD-check http(s) URLs")
    ap.add_argument("--timeout", type=float, default=10.0)
    ap.add_argument("--exclude", action="append", default=[], help="glob relative to root; repeatable")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(argv)

    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    excludes = DEFAULT_EXCLUDES + args.exclude
    files = [Path(p).resolve() for p in args.paths] if args.paths else list_markdown(root, excludes)

    problems, externals, total = check_internal(root, files)
    if args.external:
        urls = sorted({u for _, _, u in externals})
        with ThreadPoolExecutor(max_workers=8) as ex:
            results = dict(zip(urls, ex.map(lambda u: head_check(u, args.timeout), urls)))
        for f, lineno, u in externals:
            if results.get(u):
                problems.append({"file": f.relative_to(root).as_posix(), "line": lineno, "link": u,
                                 "reason": f"external: {results[u]}"})

    summary = {"files": len(files), "links": total, "external_links": len(externals),
              "external_checked": bool(args.external), "broken": len(problems)}
    if args.json:
        print(json.dumps({"summary": summary, "broken": problems}, indent=2))
    else:
        for p in problems:
            print(f"{p['file']}:{p['line']}: {p['reason']}: {p['link']}")
        print(f"checked {summary['files']} files, {summary['links']} links "
              f"({summary['external_links']} external, {'checked' if args.external else 'not checked'}); "
              f"{summary['broken']} broken")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
