#!/usr/bin/env python3
"""Check site/public: every relative href/src resolves; no private paths leak."""
import os, re, sys
from pathlib import Path
pub = Path(__file__).resolve().parent / "public"
extra = [re.escape(p) for p in os.environ.get("SITE_SCRUB_PREFIXES", "").split(os.pathsep) if p]
private = re.compile("|".join([r"/home/", r"/Users/", *extra]))
bad = 0
for f in pub.rglob("*.html"):
    t = f.read_text(encoding="utf-8")
    for m in re.finditer(r'(?:href|src)="([^"#:][^"]*?)(?:#[^"]*)?"', t):
        u = m.group(1)
        if u.startswith(("http", "mailto", "data:")) or not u:
            continue
        if not (f.parent / u).resolve().exists():
            print(f"BROKEN {f.relative_to(pub)} -> {u}"); bad += 1
    if private.search(t):
        print(f"PRIVATE PATH in {f.relative_to(pub)}"); bad += 1
print("ok" if not bad else f"{bad} problems")
sys.exit(1 if bad else 0)
