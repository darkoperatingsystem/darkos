#!/usr/bin/env python3
"""Check docs/architecture/model.json against its schema, the repository and itself.

Run from anywhere:  python3 docs/architecture/check_model.py
Checks: valid shape (uses `jsonschema` if installed), unique ids, relationship
endpoints exist, parents exist, every `path` exists in the repository, and
`running` elements are not nested under a `specified` parent.
Exit code 0 if clean, 1 otherwise.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent


def main() -> int:
    model = json.loads((HERE / "model.json").read_text(encoding="utf-8"))
    schema = json.loads((HERE / "model.schema.json").read_text(encoding="utf-8"))
    errors: list[str] = []
    try:
        import jsonschema  # type: ignore[import-untyped]

        for err in jsonschema.Draft202012Validator(schema).iter_errors(model):
            errors.append(f"schema: {'/'.join(map(str, err.path))}: {err.message}")
    except ImportError:
        print("note: jsonschema not installed; skipping schema validation", file=sys.stderr)
    els = {}
    for el in model["elements"]:
        if el["id"] in els:
            errors.append(f"duplicate id {el['id']}")
        els[el["id"]] = el
    for el in els.values():
        if "path" in el and not (ROOT / el["path"]).exists():
            errors.append(f"{el['id']}: path does not exist: {el['path']}")
        parent = el.get("parent")
        if parent and parent not in els:
            errors.append(f"{el['id']}: unknown parent {parent}")
        elif parent and els[parent]["status"] == "specified" and el["status"] == "running":
            errors.append(f"{el['id']}: running element under specified parent {parent}")
    for rel in model["relationships"]:
        for end in ("source", "target"):
            if rel[end] not in els:
                errors.append(f"relationship {rel['source']}->{rel['target']}: unknown {end}")
    for e in errors:
        print(e, file=sys.stderr)
    print(f"{len(els)} elements, {len(model['relationships'])} relationships, {len(errors)} problems")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
