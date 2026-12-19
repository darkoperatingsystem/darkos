#!/usr/bin/env python3
"""Build the darkos static site (stdlib only).

Reads: site/src/*.html (page fragments), site/templates/base.html, site/assets/,
the repo's assets/, docs/**.md and docs/diagrams/**.svg.
Writes: site/public/ (git-ignored). Open site/public/index.html directly (file://).

Config (environment, all optional):
  SITE_BASE_URL  public URL of the deployed site (used for canonical/og tags only)
  SITE_REPO_URL  repository web URL; when empty, links to files that are not
                 rendered on the site degrade to plain text.
  SITE_REPO_REF  branch for repo blob links (default: main)
"""
from __future__ import annotations

import html
import json
import os
import posixpath
import re
import shutil
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent
ROOT = SITE.parent
OUT = SITE / "public"
BASE_URL = os.environ.get("SITE_BASE_URL", "").rstrip("/")
REPO_URL = os.environ.get("SITE_REPO_URL", "").rstrip("/")
REPO_REF = os.environ.get("SITE_REPO_REF", "main")

# Fixed docs rendered on the site (repo-relative). Whole trees are added below.
FIXED_DOCS = ["docs/MAKE.md", "docs/HOW_TO_USE.md", "docs/STEERING.md", "docs/LANGUAGES.md",
              "docs/CI_RECEIPTS.md", "docs/CHANGELOG.md", "ROADMAP.md", "docs/TENETS.md",
              "docs/CAPABILITIES.md"]
DOC_TREES = ["docs/manual", "docs/architecture"]
NAV = [("index.html", "home"), ("quickstart.html", "quickstart"), ("flow.html", "flow"),
       ("gallery.html", "gallery"), ("docs.html", "docs"), ("roadmap.html", "roadmap")]

# ---------------------------------------------------------------- markdown

def inline(s: str, link) -> str:
    codes: list[str] = []

    def stash(m):
        codes.append(f"<code>{html.escape(m.group(1))}</code>")
        return f"\x00{len(codes) - 1}\x00"

    s = re.sub(r"`([^`]+)`", stash, s)
    s = html.escape(s, quote=False)
    s = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)[^)]*\)",
               lambda m: f'<img src="{html.escape(link(m.group(2), True))}" alt="{m.group(1)}" loading="lazy">', s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)[^)]*\)", lambda m: link_html(m, link), s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
    s = re.sub(r"~~(.+?)~~", r"<del>\1</del>", s)
    s = re.sub(r"&lt;(https?://[^&\s]+)&gt;", r'<a href="\1">\1</a>', s)
    return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], s)


def link_html(m, link) -> str:
    href = link(html.unescape(m.group(2)), False)
    if href is None:
        return f"<span class='muted'>{m.group(1)}</span>"
    return f'<a href="{html.escape(href)}">{m.group(1)}</a>'


def slug(t: str) -> str:
    t = re.sub(r"<[^>]+>|`", "", html.unescape(t)).lower()
    return re.sub(r"[\s]+", "-", re.sub(r"[^\w\s-]", "", t)).strip("-")


def render_md(text: str, link) -> tuple[str, str]:
    """Return (html, first_heading). Covers headings, fences, lists, tables, quotes, rules."""
    lines = text.replace("\r\n", "\n").split("\n")
    if lines and lines[0] == "---":  # front matter
        try:
            end = lines.index("---", 1)
            lines = lines[end + 1:]
        except ValueError:
            pass
    out: list[str] = []
    title = ""
    i, n = 0, len(lines)
    seen: dict[str, int] = {}
    while i < n:
        ln = lines[i]
        if ln.startswith("```") or ln.startswith("~~~"):
            fence = ln[:3]
            buf = []
            i += 1
            while i < n and not lines[i].startswith(fence):
                buf.append(lines[i])
                i += 1
            i += 1
            out.append(f"<pre><code>{html.escape(chr(10).join(buf))}</code></pre>")
        elif re.match(r"\s*<(p|div|details|summary|img|a|br|/)", ln):  # raw HTML: show text only
            buf = []
            while i < n and lines[i].strip():
                buf.append(lines[i])
                i += 1
            raw = "\n".join(buf)
            # keep only images and plain text from raw html; drop the tags
            imgs = re.findall(r'<img[^>]*?src="([^"]+)"[^>]*?(?:alt="([^"]*)")?[^>]*>', raw)
            for src, alt in imgs:
                out.append(f'<p><img src="{html.escape(link(src, True))}" alt="{html.escape(alt)}" loading="lazy"></p>')
            txt = re.sub(r"<[^>]+>", "", raw).strip()
            if txt:
                out.append(f"<p>{inline(txt, link)}</p>")
        elif m := re.match(r"(#{1,6})\s+(.*?)\s*#*\s*$", ln):
            lvl, body = len(m.group(1)), m.group(2)
            if not title and lvl == 1:
                title = re.sub(r"[`*]", "", body)
            sl = slug(body)
            seen[sl] = seen.get(sl, 0) + 1
            if seen[sl] > 1:
                sl += f"-{seen[sl] - 1}"
            out.append(f'<h{lvl} id="{sl}">{inline(body, link)}</h{lvl}>')
            i += 1
        elif re.match(r"\s*([-*_])(\s*\1){2,}\s*$", ln):
            out.append("<hr>")
            i += 1
        elif ln.lstrip().startswith(">"):
            buf = []
            while i < n and lines[i].lstrip().startswith(">"):
                buf.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            inner, _ = render_md("\n".join(buf), link)
            out.append(f"<blockquote>{inner}</blockquote>")
        elif "|" in ln and i + 1 < n and re.match(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$", lines[i + 1]):
            def cells(r):
                r = r.strip().strip("|")
                return [c.strip() for c in re.split(r"(?<!\\)\|", r)]
            head = cells(ln)
            i += 2
            rows = []
            while i < n and "|" in lines[i] and lines[i].strip():
                rows.append(cells(lines[i]))
                i += 1
            t = "<table><thead><tr>" + "".join(f"<th>{inline(c, link)}</th>" for c in head) + "</tr></thead><tbody>"
            for r in rows:
                t += "<tr>" + "".join(f"<td>{inline(c, link)}</td>" for c in r) + "</tr>"
            out.append(t + "</tbody></table>")
        elif re.match(r"\s*([-*+]|\d+[.)])\s+", ln):
            ordered = bool(re.match(r"\s*\d", ln))
            base = len(ln) - len(ln.lstrip())
            items: list[str] = []
            while i < n and lines[i].strip() and (
                    re.match(r"\s*([-*+]|\d+[.)])\s+", lines[i]) or lines[i].startswith(" ")):
                cur = lines[i]
                if re.match(r"\s*([-*+]|\d+[.)])\s+", cur) and len(cur) - len(cur.lstrip()) <= base + 1:
                    items.append(re.sub(r"^\s*([-*+]|\d+[.)])\s+", "", cur))
                elif items:
                    items[-1] += " " + cur.strip()  # continuation or nested item: flattened
                i += 1
            tag = "ol" if ordered else "ul"
            lis = ""
            for it in items:
                it = re.sub(r"^\[( |x)\]\s", lambda m: "&#9745; " if m.group(1) == "x" else "&#9744; ", it)
                lis += f"<li>{inline(it, link)}</li>"
            out.append(f"<{tag}>{lis}</{tag}>")
        elif not ln.strip():
            i += 1
        else:
            buf = []
            while i < n and lines[i].strip() and not re.match(r"(#{1,6}\s|```|~~~|>|\s*([-*+]|\d+[.)])\s)", lines[i]):
                buf.append(lines[i].strip())
                i += 1
            if not buf:  # safety against non-progress
                buf = [lines[i]]
                i += 1
            out.append(f"<p>{inline(' '.join(buf), link)}</p>")
    return "\n".join(out), title

# ---------------------------------------------------------------- site

def facts() -> dict[str, str]:
    f = {"version": "unknown", "tenets": "?", "standards": "?", "caps": "?", "caps_op": "?", "commands": "?"}
    init = (ROOT / "src/darkos/__init__.py").read_text(encoding="utf-8")
    if m := re.search(r'__version__\s*=\s*"([^"]+)"', init):
        f["version"] = m.group(1)
    try:
        caps = json.loads((ROOT / "docs/capabilities.json").read_text(encoding="utf-8"))["capabilities"]
        f["caps"] = str(len(caps))
        f["caps_op"] = str(sum(1 for c in caps if c.get("status") == "OPERATIONAL"))
    except (OSError, KeyError, ValueError):
        pass
    stds = [p for p in (ROOT / "standards").glob("[0-9][0-9]_*.md")]
    if stds:
        f["standards"] = str(len(stds))
    tenets = ROOT / "docs/TENETS.md"
    if tenets.exists():
        nums = {int(x) for x in re.findall(r"^(\d+)\.\s+\*\*", tenets.read_text(encoding="utf-8"), re.M)}
        if nums:
            f["tenets"] = str(len(nums))
    return f


def sub(tpl: str, vals: dict[str, str]) -> str:
    return re.sub(r"\{\{(\w+)\}\}", lambda m: vals.get(m.group(1), m.group(0)), tpl)


def rel(frm: str, to: str) -> str:
    """Relative URL from output file `frm` to output file `to` (both public-relative)."""
    return posixpath.relpath(to, posixpath.dirname(frm) or ".")


def page(name: str, title: str, body: str, vals: dict[str, str], desc: str = "") -> None:
    depth = name.count("/")
    root = "../" * depth
    nav = "".join(
        f'<a href="{root}{h}"{" aria-current=page" if h == name else ""}>{lbl}</a>' for h, lbl in NAV)
    repo = f'<a href="{REPO_URL}">repository</a>' if REPO_URL else ""
    canon = f'<link rel="canonical" href="{BASE_URL}/{name}">' if BASE_URL else ""
    og_img = f'<meta property="og:image" content="{BASE_URL}/assets/logo.svg">' if BASE_URL else ""
    tpl = (SITE / "templates/base.html").read_text(encoding="utf-8")
    out = sub(tpl, {**vals, "root": root, "title": html.escape(title), "nav": nav, "body": body,
                    "desc": html.escape(desc or "DarkOS: make, review, build, ship software from a prose spec."),
                    "repo": repo, "canon": canon, "og_image": og_img})
    p = OUT / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(out, encoding="utf-8")


def collect_docs() -> list[str]:
    docs = [d for d in FIXED_DOCS if (ROOT / d).is_file()]
    for t in DOC_TREES:
        docs += sorted(str(p.relative_to(ROOT)) for p in (ROOT / t).rglob("*.md"))
    return list(dict.fromkeys(docs))


def doc_out(src: str) -> str:
    return "docs/" + (src[5:] if src.startswith("docs/") else src)[:-3] + ".html"


def build_docs(vals: dict[str, str]) -> dict[str, str]:
    docs = collect_docs()
    rendered = {d: doc_out(d) for d in docs}
    for d in docs:
        outname = rendered[d]
        src_dir = posixpath.dirname(d)

        def link(url: str, is_img: bool, d=d, outname=outname, src_dir=src_dir):
            if re.match(r"^(https?:|mailto:)", url):
                return url
            path, _, frag = url.partition("#")
            if not path:
                return "#" + frag
            tgt = posixpath.normpath(posixpath.join(src_dir, path))
            if tgt.startswith(".."):
                return None
            frag = "#" + frag if frag else ""
            if tgt in rendered:
                return rel(outname, rendered[tgt]) + frag
            f = ROOT / tgt
            if is_img or tgt.endswith((".svg", ".png", ".jpg", ".jpeg", ".gif")):
                if f.is_file():
                    dest = OUT / "repo" / tgt
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, dest)
                    return rel(outname, "repo/" + tgt)
            if REPO_URL and (f.exists()):
                kind = "tree" if f.is_dir() else "blob"
                return f"{REPO_URL}/{kind}/{REPO_REF}/{tgt}{frag}"
            return None

        text = (ROOT / d).read_text(encoding="utf-8")
        text = re.sub(r"/(?:home|Users)/[\w.-]+", "~", text)  # never publish user home paths
        for prefix in filter(None, os.environ.get("SITE_SCRUB_PREFIXES", "").split(os.pathsep)):
            text = re.sub(re.escape(prefix) + r"\S*", "<local>", text)  # machine-local mounts, supplied by the publisher
        body, title = render_md(text, link)
        raw = f'<p class="muted">Rendered from <code>{html.escape(d)}</code> by <code>site/build.py</code>.</p>'
        page(outname, title or d, f'<article class="doc">{raw}{body}</article>', vals)
    return rendered


def build_gallery(vals: dict[str, str]) -> int:
    items = []  # (cat, title, public path, kind)
    for svg in sorted((ROOT / "docs/diagrams").rglob("*.svg")):
        cat = svg.parent.name
        dest = f"diagrams/{cat}/{svg.name}"
        (OUT / dest).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(svg, OUT / dest)
        items.append((cat, svg.stem.replace("_", " ").replace("-", " "), dest))
    cards, cats = [], []
    for cat, t, dest in items:
        cats.append(cat)
        cards.append(
            f'<figure class="card fig" data-cat="{html.escape(cat)}"><img src="{dest}" data-zoom alt="{html.escape(t)}" '
            f'loading="lazy"><figcaption>{html.escape(t)} <span class="tag">{html.escape(cat)}</span> '
            f'<a href="{dest}">svg</a></figcaption></figure>')
    brand = [("brand", "Master logo", "assets/logo.svg"), ("brand", "Dark factory (comic)", "assets/dark_factory_comic.jpg")]
    for cat, t, src in brand:
        cats.append(cat)
        cards.append(f'<figure class="card fig" data-cat="{cat}"><img src="{src}" data-zoom alt="{t}" loading="lazy">'
                     f'<figcaption>{t} <span class="tag">{cat}</span></figcaption></figure>')
    note = ""
    if not items:
        note = ('<div class="card placeholder"><h3>Diagrams pending</h3><p>No SVGs found under '
                '<code>docs/diagrams/</code> at build time. Re-run <code>python3 site/build.py</code> after '
                'the manual and architecture diagrams are rendered.</p></div>')
    pills = '<button type="button" data-cat="all" aria-pressed="true">all</button>' + "".join(
        f'<button type="button" data-cat="{html.escape(c)}" aria-pressed="false">{html.escape(c)}</button>'
        for c in sorted(set(cats)))
    body = ((SITE / "src/gallery.html").read_text(encoding="utf-8"))
    body = sub(body, {"pills": pills, "cards": "".join(cards), "note": note})
    page("gallery.html", "Gallery", body, vals, "Diagrams and graphics for darkos")
    return len(items)


def docs_hub(vals: dict[str, str], rendered: dict[str, str]) -> None:
    def card(title, src, blurb):
        if src in rendered:
            return f'<a class="card" href="{rendered[src]}"><h3>{title}</h3><p>{blurb}</p></a>'
        return (f'<div class="card placeholder"><h3>{title}</h3><p>{blurb}</p><p><span class="tag">pending</span> '
                f'<code>{src}</code> is not in the tree yet; re-run <code>site/build.py</code>.</p></div>')

    def tree(prefix):
        return "".join(f'<li><a href="{o}">{html.escape(s[len(prefix):-3])}</a></li>'
                       for s, o in sorted(rendered.items()) if s.startswith(prefix))
    body = sub((SITE / "src/docs.html").read_text(encoding="utf-8"), {
        "manual_card": card("User manual", "docs/manual/README.md", "Install, make and build, budgets, steering, command reference, FAQ."),
        "arch_card": card("Architecture", "docs/architecture/README.md", "How the pipeline, control plane and sandbox fit together."),
        "manual_list": tree("docs/manual/") or "<li class='muted'>not built yet</li>",
        "arch_list": tree("docs/architecture/") or "<li class='muted'>not built yet</li>",
        "make": rendered.get("docs/MAKE.md", "#"), "steer": rendered.get("docs/STEERING.md", "#"),
        "lang": rendered.get("docs/LANGUAGES.md", "#"), "howto": rendered.get("docs/HOW_TO_USE.md", "#"),
        "changelog": rendered.get("docs/CHANGELOG.md", "#"),
        "receipts": rendered.get("docs/CI_RECEIPTS.md", "#")})
    page("docs.html", "Documentation", body, vals)


def roadmap(vals: dict[str, str], rendered: dict[str, str]) -> None:
    def ln(src, label):
        if src in rendered:
            return f'<a class="btn" href="{rendered[src]}">{label}</a>'
        return f'<span class="card placeholder">{label}: <span class="tag">pending</span> <code>{src}</code></span>'
    body = sub((SITE / "src/roadmap.html").read_text(encoding="utf-8"),
               {"roadmap_link": ln("ROADMAP.md", "Roadmap"), "changelog_link": ln("docs/CHANGELOG.md", "Changelog"),
                "caps_link": ln("docs/CAPABILITIES.md", "Capability status")})
    page("roadmap.html", "Roadmap and changelog", body, vals)


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    shutil.copytree(SITE / "assets", OUT / "assets")
    for name in ("logo.svg", "icon.svg", "favicon.svg", "favicon.ico", "dark_factory_comic.jpg", "icon-192.png"):
        if (ROOT / "assets" / name).is_file():
            shutil.copy2(ROOT / "assets" / name, OUT / "assets" / name)
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    vals = facts()
    vals["repo_link"] = f'<a class="btn" href="{REPO_URL}">Repository</a>' if REPO_URL else ""
    rendered = build_docs(vals)
    n = build_gallery(vals)
    docs_hub(vals, rendered)
    roadmap(vals, rendered)
    for name, title in (("index.html", "DarkOS"), ("quickstart.html", "Quickstart"), ("flow.html", "The flow")):
        body = sub((SITE / "src" / name).read_text(encoding="utf-8"), {
            **vals, "manual": rendered.get("docs/manual/README.md", "docs.html"),
            "arch": rendered.get("docs/architecture/README.md", "docs.html"),
            "make": rendered.get("docs/MAKE.md", "docs.html")})
        page(name, title, body, vals)
    print(f"site built: {len(rendered)} docs, {n} diagrams -> {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
