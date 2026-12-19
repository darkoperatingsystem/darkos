"""
DarkOS CLI: Normative Ontology Corpus Command Handler.
Implements 'darkos ontology corpus' actions (list, inspect, verify).
"""

import argparse
import json
import sys
from typing import Any

from ..ontology.ontology_corpus import NormativeCorpusLoader


def handle_corpus_command(args: argparse.Namespace) -> int:
    """Executes 'darkos ontology corpus [list|inspect|verify]' actions."""
    sub_action = getattr(args, "corpus_action", None) or "list"
    json_mode = getattr(args, "json", False)

    try:
        loader = NormativeCorpusLoader()
    except Exception as exc:
        print(f"❌ [Corpus] Failed to initialize normative loader: {exc}", file=sys.stderr)
        return 1

    if sub_action == "list":
        modules = loader.discover_modules()
        if json_mode:
            data = [
                {
                    "name": m.name,
                    "file": m.file,
                    "iri": m.iri,
                    "prefix": m.prefix,
                    "classes": m.classes,
                    "object_properties": m.object_properties,
                    "size_bytes": m.size_bytes,
                }
                for m in modules
            ]
            print(json.dumps({"total_modules": len(data), "modules": data}, indent=2))
            return 0

        print(f"📚 [DarkOS] Normative Realist Ontology Corpus ({len(modules)} modules)")
        print(f"  • Corpus Directory : {loader.corpus_dir}")
        print(f"  {'Module Name':<28} {'Prefix':<8} {'Classes':<9} {'Properties':<12} {'Size'}")
        print(f"  {'-'*28} {'-'*8} {'-'*9} {'-'*12} {'-'*8}")
        for m in modules:
            size_kb = f"{m.size_bytes / 1024:.1f} KB"
            print(f"  {m.name:<28} {m.prefix:<8} {m.classes:<9} {m.object_properties:<12} {size_kb}")
        return 0

    elif sub_action == "verify":
        status = loader.verify_integrity()
        all_ok = all(status.values()) and len(status) > 0

        if json_mode:
            print(json.dumps({"verified": all_ok, "modules": status}, indent=2))
            return 0 if all_ok else 1

        print("🔍 [DarkOS] Normative Ontology Corpus Integrity Verification")
        for mod_name, ok in status.items():
            mark = "✅ PASS" if ok else "❌ FAIL"
            print(f"  • {mod_name:<28} : {mark}")

        if all_ok:
            print("🎉 All normative corpus modules verified against cryptographic manifest.")
            return 0
        else:
            print("⚠️  Checksum mismatch or missing files in normative corpus!", file=sys.stderr)
            return 1

    elif sub_action == "inspect":
        target = getattr(args, "module", None)
        if not target:
            print("❌ Module name required for inspect (e.g. 'darkos ontology corpus inspect bfo_2020')", file=sys.stderr)
            return 1

        try:
            content = loader.load_module(target)
            modules = {m.name: m for m in loader.discover_modules()}
            meta = modules.get(target.removesuffix(".ttl"))

            if json_mode:
                data = {
                    "module": target,
                    "metadata": {
                        "iri": meta.iri if meta else "",
                        "classes": meta.classes if meta else 0,
                        "properties": meta.object_properties if meta else 0,
                        "sha256": meta.sha256 if meta else "",
                    },
                    "content_preview": content[:1000],
                }
                print(json.dumps(data, indent=2))
                return 0

            print(f"📄 [DarkOS] Normative Module Inspection: {target}")
            if meta:
                print(f"  • IRI        : {meta.iri}")
                print(f"  • Classes    : {meta.classes}")
                print(f"  • Properties : {meta.object_properties}")
                print(f"  • SHA-256    : {meta.sha256}")
            print("\n--- Preview (first 25 lines) ---")
            for line in content.splitlines()[:25]:
                print(f"  {line}")
            return 0
        except Exception as exc:
            print(f"❌ Failed to inspect module '{target}': {exc}", file=sys.stderr)
            return 1

    print(f"Unknown corpus action: {sub_action}", file=sys.stderr)
    return 1
