#!/usr/bin/env python3
"""Generate a CycloneDX 1.6 JSON SBOM for darkos from the checked-in lockfiles.

Inputs (repo-relative):
  pyproject.toml, uv.lock           Python runtime, optional extras, dependency groups
  src/darklang/Cargo.lock           Rust crates (darklang-core)
  docker/Dockerfile.*               base images, apt packages, pip installs
  src/darkos/__init__.py            darkos version
  LICENSE                           presence check for the darkos license

Outputs:
  docs/release/sbom/darkos.cdx.json
  docs/release/sbom/license-cache.json   (written only with --fetch-licenses)

Stdlib only. Requires Python 3.11+ (tomllib).

Usage:
  python3 docs/release/sbom/gen_sbom.py                    # regenerate from lockfiles + license cache
  python3 docs/release/sbom/gen_sbom.py --fetch-licenses   # also refresh license cache (PyPI, crates.io)
  python3 docs/release/sbom/gen_sbom.py --check            # exit 1 if committed SBOM is stale
                                                           # (ignores timestamp, serialNumber, git commit)

Determinism: components sorted by bom-ref; serialNumber is uuid5 over git commit
and uv.lock/Cargo.lock hashes; timestamp honours SOURCE_DATE_EPOCH.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    sys.exit("gen_sbom.py needs Python 3.11+ (tomllib)")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / "darkos.cdx.json"
CACHE = HERE / "license-cache.json"
GENERATOR = ("gen_sbom.py", "1.0")
USER_AGENT = "darkos-sbom-generator/1.0 (release preparation)"

# External programs invoked at runtime (not Python/Rust dependencies).
# Evidence paths are repo-relative and were confirmed by grep when this script was written.
EXTERNAL_TOOLS = [
    ("git", "required", "src/darkos/control/git.py; src/darkos/commands/init.py"),
    ("docker", "optional", "src/darkos/isolation/cvm.py; src/darkos/make/preflight.py:165"),
    ("podman", "optional", "src/darkos/isolation/cvm.py:106; src/darkos/make/preflight.py:165"),
    ("cvm", "optional", "src/darkos/agents/cvm_client.py:122; src/darkos/agents/preflight.py:43"),
    ("claude", "optional", "src/darkos/agents/spec.py:5; src/darkos/agents/cli_args.py:18"),
    ("agy", "optional", "src/darkos/agents/spec.py:5"),
    ("cursor-agent", "optional", "src/darkos/bootstrap/checks.py:25"),
    ("codex", "optional", "src/darkos/bootstrap/checks.py:26"),
    ("cargo", "optional", "src/darkos/substrates/build.py:54; src/darkos/langs/rust_profile.py:109"),
    ("rustc", "optional", "src/darkos/langs/rust_profile.py:109"),
    ("rustfmt", "optional", "src/darkos/langs/rust_profile.py:109"),
    ("clippy-driver", "optional", "src/darkos/langs/rust_profile.py:109"),
    ("uv", "optional", "src/darkos/supplychain/provenance_builder.py:59"),
    ("gh", "optional", "src/darkos/ingest/crawler.py:29; src/darkos/bootstrap/checks.py:97"),
    ("cosign", "optional", "src/darkos/commands/sign.py:50"),
    ("xorriso", "optional", "src/darkos/control/image.py:240; src/darkos/commands/doctor.py:20"),
    ("grub-mkrescue", "optional", "src/darkos/control/image.py:241"),
    ("qemu-img", "optional", "src/darkos/control/kvm.py:100; src/darkos/commands/doctor.py:21"),
    ("mke2fs", "optional", "src/darkos/control/kvm.py:100"),
    ("ontologic", "optional", "src/darkos/ontology/ontology.py:77 (sibling checkout)"),
    ("ontofire", "optional", "src/darkos/ontology/ontofire_bridge.py:38 (sibling checkout)"),
]

# Trove classifiers that map to SPDX identifiers.
CLASSIFIER_SPDX = {
    "License :: OSI Approved :: MIT License": "MIT",
    "License :: OSI Approved :: Apache Software License": "Apache-2.0",
    "License :: OSI Approved :: ISC License (ISCL)": "ISC",
    "License :: OSI Approved :: Python Software Foundation License": "PSF-2.0",
    "License :: OSI Approved :: Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "License :: OSI Approved :: GNU General Public License v2 (GPLv2)": "GPL-2.0-only",
    "License :: OSI Approved :: GNU General Public License v2 or later (GPLv2+)": "GPL-2.0-or-later",
    "License :: OSI Approved :: GNU General Public License v3 (GPLv3)": "GPL-3.0-only",
    "License :: OSI Approved :: GNU General Public License v3 or later (GPLv3+)": "GPL-3.0-or-later",
    "License :: OSI Approved :: GNU Affero General Public License v3": "AGPL-3.0-only",
    "License :: OSI Approved :: GNU Lesser General Public License v2 (LGPLv2)": "LGPL-2.0-only",
    "License :: OSI Approved :: GNU Lesser General Public License v2 or later (LGPLv2+)": "LGPL-2.0-or-later",
    "License :: OSI Approved :: GNU Lesser General Public License v3 (LGPLv3)": "LGPL-3.0-only",
    "License :: OSI Approved :: GNU Lesser General Public License v3 or later (LGPLv3+)": "LGPL-3.0-or-later",
    "License :: OSI Approved :: BSD License": "BSD-UNSPECIFIED",
}


# SPDX identifiers accepted verbatim when a package records them as plain text.
SPDX_IDS = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "MPL-2.0", "PSF-2.0", "Unlicense"}

# License texts that PyPI records verbatim; mapped to SPDX.
RAW_TEXT_SPDX = {
    "BSD 2-Clause License": "BSD-2-Clause",
    "BSD 3-Clause License": "BSD-3-Clause",
    "MIT License": "MIT",
    "Apache 2.0": "Apache-2.0",
    "Apache License 2.0": "Apache-2.0",
}

# Manual overrides for packages whose PyPI metadata is classifier-only. Each was checked
# against the LICENSE file shipped inside the wheel (see docs/release/LICENSES.md).
LICENSE_OVERRIDES = {
    "colorama@0.4.6": ("BSD-3-Clause", "LICENSE.txt in wheel: 3 conditions incl. endorsement clause"),
}

# ---------------------------------------------------------------- helpers

def norm_pypi(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def sha256_field(value: str | None) -> str | None:
    if not value:
        return None
    return value.split(":", 1)[1] if value.startswith("sha256:") else value


def git_head() -> str:
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                             capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def darkos_version() -> str:
    text = (ROOT / "src/darkos/__init__.py").read_text(encoding="utf-8")
    m = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    if not m:
        raise SystemExit("cannot find darkos.__version__")
    return m.group(1)


def load_cache() -> dict:
    if CACHE.exists():
        return json.loads(CACHE.read_text(encoding="utf-8")).get("entries", {})
    return {}


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:  # fixed https hosts only
        return json.load(resp)


def refresh_license_cache(pypi_keys: list[tuple[str, str]], crate_keys: list[tuple[str, str]]) -> None:
    cache = load_cache()
    for name, ver in pypi_keys:
        key = f"pypi:{norm_pypi(name)}@{ver}"
        if key in cache:
            continue
        try:
            d = fetch_json(f"https://pypi.org/pypi/{norm_pypi(name)}/{ver}/json")
        except OSError as exc:
            print(f"warn: {key}: {exc}", file=sys.stderr)
            continue
        info = d.get("info", {})
        cache[key] = {
            "license": info.get("license") or "",
            "license_expression": info.get("license_expression") or "",
            "classifiers": sorted(c for c in info.get("classifiers", []) if c.startswith("License ::")),
        }
    for name, ver in crate_keys:
        key = f"crates:{name}@{ver}"
        if key in cache:
            continue
        time.sleep(1.1)  # crates.io asks for at most one request per second
        try:
            d = fetch_json(f"https://crates.io/api/v1/crates/{name}/{ver}")
        except OSError as exc:
            print(f"warn: {key}: {exc}", file=sys.stderr)
            continue
        cache[key] = {"license": (d.get("version") or {}).get("license") or ""}
    CACHE.write_text(json.dumps({"schema": 1, "entries": dict(sorted(cache.items()))},
                                indent=2, sort_keys=True) + "\n", encoding="utf-8")


def pypi_license(name: str, ver: str, cache: dict) -> tuple[list[dict], str, str]:
    """Return (cyclonedx licenses, confidence, raw text)."""
    key = f"{norm_pypi(name)}@{ver}"
    if key in LICENSE_OVERRIDES:
        spdx, _why = LICENSE_OVERRIDES[key]
        return [{"license": {"id": spdx}}], "override", spdx
    entry = cache.get(f"pypi:{key}")
    if entry is None:
        return [], "missing-from-cache", ""
    expr = entry.get("license_expression", "")
    if expr:
        return [{"expression": expr}], "normalized", expr
    text = entry.get("license", "").strip()
    if text in RAW_TEXT_SPDX:
        return [{"license": {"id": RAW_TEXT_SPDX[text]}}], "raw-spdx-id", RAW_TEXT_SPDX[text]
    classifiers = [c for c in entry.get("classifiers", []) if c in CLASSIFIER_SPDX]
    if classifiers:
        lics = []
        for c in classifiers:
            spdx = CLASSIFIER_SPDX[c]
            if spdx == "BSD-UNSPECIFIED":
                lics.append({"license": {"name": "BSD (clause count unspecified)"}})
            else:
                lics.append({"license": {"id": spdx}})
        return lics, "classifier", "; ".join(CLASSIFIER_SPDX[c] for c in classifiers)
    raw = entry.get("license", "").strip()
    if raw in SPDX_IDS:
        return [{"license": {"id": raw}}], "raw-spdx-id", raw
    if raw and len(raw) <= 100 and "\n" not in raw:
        return [{"license": {"name": raw}}], "raw", raw
    return [], "unknown", raw


def crate_license(name: str, ver: str, cache: dict) -> tuple[list[dict], str, str]:
    entry = cache.get(f"crates:{name}@{ver}")
    if entry is None:
        return [], "missing-from-cache", ""
    expr = entry.get("license", "")
    if not expr:
        return [], "unknown", ""
    return [{"expression": expr}], "normalized", expr


# ---------------------------------------------------------------- python (uv.lock)

def python_inventory(cache: dict) -> dict:
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    pkgs = lock["package"]
    root = next(p for p in pkgs if p["name"] == "darkos")
    third = [p for p in pkgs if p is not root]

    by_name: dict[str, list[dict]] = {}
    for p in third:
        by_name.setdefault(norm_pypi(p["name"]), []).append(p)

    def targets(dep: dict) -> list[dict]:
        cands = by_name.get(norm_pypi(dep["name"]), [])
        if "version" in dep:
            return [c for c in cands if c["version"] == dep["version"]]
        return cands

    def all_deps(p: dict) -> list[dict]:
        deps = list(p.get("dependencies", []))
        for group in p.get("optional-dependencies", {}).values():
            deps.extend(group)
        return deps

    def purl(p: dict) -> str:
        return f"pkg:pypi/{norm_pypi(p['name'])}@{p['version']}"

    edges = {purl(p): sorted({purl(t) for d in all_deps(p) for t in targets(d)}) for p in third}

    labels: dict[str, set[str]] = {}

    def walk(seeds: list[dict], label: str) -> None:
        stack = [t for d in seeds for t in targets(d)]
        seen: set[str] = set()
        while stack:
            p = stack.pop()
            ref = purl(p)
            if ref in seen:
                continue
            seen.add(ref)
            labels.setdefault(ref, set()).add(label)
            stack.extend(t for d in all_deps(p) for t in targets(d))

    walk(root.get("dependencies", []), "runtime")
    for extra, deps in root.get("optional-dependencies", {}).items():
        walk(deps, f"extra:{extra}")
    for group, deps in root.get("dev-dependencies", {}).items():
        walk(deps, f"group:{group}")

    direct: dict[str, list[str]] = {}
    for label, seeds in ([("runtime", root.get("dependencies", []))]
                         + [(f"extra:{k}", v) for k, v in root.get("optional-dependencies", {}).items()]
                         + [(f"group:{k}", v) for k, v in root.get("dev-dependencies", {}).items()]):
        direct[label] = sorted({purl(t) for d in seeds for t in targets(d)})

    comps = []
    for p in sorted(third, key=purl):
        ref = purl(p)
        lbl = sorted(labels.get(ref, set())) or ["unreachable"]
        name = norm_pypi(p["name"])
        lic, conf, raw = pypi_license(name, p["version"], cache)
        comp = {
            "type": "library",
            "bom-ref": ref,
            "name": name,
            "version": p["version"],
            "purl": ref,
            "scope": "required" if "runtime" in lbl else "optional",
            "properties": [
                {"name": "darkos:ecosystem", "value": "pypi"},
                {"name": "darkos:scope-labels", "value": ",".join(lbl)},
                {"name": "darkos:license-confidence", "value": conf},
            ],
        }
        if lic:
            comp["licenses"] = lic
        if raw and conf in ("normalized", "classifier", "raw", "raw-spdx-id", "override"):
            comp["properties"].append({"name": "darkos:license-raw", "value": raw})
        h = sha256_field((p.get("sdist") or {}).get("hash"))
        if h:
            comp["hashes"] = [{"alg": "SHA-256", "content": h}]
        url = (p.get("sdist") or {}).get("url")
        if url:
            comp["externalReferences"] = [{"type": "distribution", "url": url}]
        comps.append(comp)

    return {"components": comps, "edges": edges, "direct": direct}


# ---------------------------------------------------------------- rust (Cargo.lock)

def rust_inventory(cache: dict) -> dict | None:
    path = ROOT / "src/darklang/Cargo.lock"
    if not path.exists():
        return None
    lock = tomllib.loads(path.read_text(encoding="utf-8"))
    pkgs = lock.get("package", [])

    def resolve(dep: str) -> str | None:
        parts = dep.split(" ")
        name = parts[0]
        ver = parts[1] if len(parts) > 1 and not parts[1].startswith("(") else None
        for p in pkgs:
            if p["name"] == name and (ver is None or p["version"] == ver):
                return f"pkg:cargo/{p['name']}@{p['version']}"
        return None

    comps, edges = [], {}
    for p in pkgs:
        ref = f"pkg:cargo/{p['name']}@{p['version']}"
        edges[ref] = sorted({r for r in (resolve(d) for d in p.get("dependencies", [])) if r})
        if "source" not in p:
            # first-party crate (darklang-core): recorded as component, not a third-party dependency
            comps.append({
                "type": "application",
                "bom-ref": ref,
                "name": p["name"],
                "version": p["version"],
                "purl": ref,
                "scope": "required",
                "properties": [{"name": "darkos:ecosystem", "value": "cargo"},
                               {"name": "darkos:first-party", "value": "true"},
                               {"name": "darkos:license-confidence", "value": "first-party"}],
            })
            continue
        lic, conf, raw = crate_license(p["name"], p["version"], cache)
        comp = {
            "type": "library",
            "bom-ref": ref,
            "name": p["name"],
            "version": p["version"],
            "purl": ref,
            "scope": "required",  # Cargo.toml declares no dev-dependencies
            "properties": [{"name": "darkos:ecosystem", "value": "cargo"},
                           {"name": "darkos:license-confidence", "value": conf}],
            "externalReferences": [{"type": "distribution",
                                    "url": f"https://static.crates.io/crates/{p['name']}/{p['name']}-{p['version']}.crate"}],
        }
        if lic:
            comp["licenses"] = lic
        if p.get("checksum"):
            comp["hashes"] = [{"alg": "SHA-256", "content": p["checksum"]}]
        comps.append(comp)
    return {"components": comps, "edges": edges}


# ---------------------------------------------------------------- containers, apt, pip in docker/

def docker_inventory() -> list[dict]:
    comps: dict[str, dict] = {}

    def add(key: str, comp: dict, source: str) -> None:
        if key in comps:
            props = comps[key]["properties"]
            srcs = sorted({p["value"] for p in props if p["name"] == "darkos:source"} | {source})
            comps[key]["properties"] = [p for p in props if p["name"] != "darkos:source"] + \
                [{"name": "darkos:source", "value": s} for s in srcs]
            return
        comp["properties"].append({"name": "darkos:source", "value": source})
        comps[key] = comp

    for df in sorted((ROOT / "docker").glob("Dockerfile.*")):
        rel = df.relative_to(ROOT).as_posix()
        text = re.sub(r"\\\n", " ", df.read_text(encoding="utf-8"))

        for m in re.finditer(r"^\s*FROM\s+(\S+)", text, re.M):
            image = m.group(1)
            name, _, tag = image.partition(":")
            pinned = "digest" if "@sha256:" in image else "tag-only"
            add(f"image:{image}", {
                "type": "container",
                "bom-ref": f"pkg:docker/{name}@{tag}?{rel}",
                "name": name,
                "version": tag,
                "purl": f"pkg:docker/library/{name}@{tag}",
                "scope": "required",
                "properties": [{"name": "darkos:ecosystem", "value": "docker"},
                               {"name": "darkos:pinned", "value": pinned}],
            }, rel)

        for seg in re.findall(r"apt-get install([^\n]*)", text):
            seg = re.split(r"&&|\|\|", seg)[0]
            for tok in seg.split():
                if tok.startswith("-") or tok == "\\":
                    continue
                add(f"deb:{tok}", {
                    "type": "library",
                    "bom-ref": f"pkg:deb/debian/{tok}",
                    "name": tok,
                    "purl": f"pkg:deb/debian/{tok}",
                    "scope": "required",
                    "properties": [{"name": "darkos:ecosystem", "value": "apt"},
                                   {"name": "darkos:pinned", "value": "false"}],
                }, rel)

        for seg in re.findall(r"pip install([^\n]*)", text):
            seg = re.sub(r"(?<!\S)\d*>\S*", "", re.split(r"&&|\|\|", seg)[0])  # drop shell redirects only
            for tok in seg.split():
                tok = tok.strip("\"'")
                m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(.*)$", tok)
                if tok.startswith("-") or not m:
                    continue  # flags and local paths (e.g. -e /opt/darkos/)
                name, req = norm_pypi(m.group(1)), m.group(2) or "any"
                add(f"pip:{name}", {
                    "type": "library",
                    "bom-ref": f"pkg:pypi/{name}?unpinned",
                    "name": name,
                    "purl": f"pkg:pypi/{name}",
                    "scope": "optional",
                    "properties": [{"name": "darkos:ecosystem", "value": "pypi"},
                                   {"name": "darkos:pinned", "value": "false"},
                                   {"name": "darkos:requirement", "value": req}],
                }, rel)
    return list(comps.values())


def external_tools() -> list[dict]:
    return [{
        "type": "application",
        "bom-ref": f"tool:{name}",
        "name": name,
        "scope": scope,
        "properties": [{"name": "darkos:ecosystem", "value": "external-tool"},
                       {"name": "darkos:evidence", "value": evidence},
                       {"name": "darkos:version", "value": "not-pinned"}],
    } for name, scope, evidence in EXTERNAL_TOOLS]


# ---------------------------------------------------------------- assemble

def build(fetch: bool) -> dict:
    cache = load_cache()
    py = python_inventory(cache)
    rs = rust_inventory(cache)
    if fetch:
        refresh_license_cache(
            [(c["name"], c["version"]) for c in py["components"]],
            [(c["name"], c["version"]) for c in (rs["components"] if rs else [])
             if "darkos:first-party" not in {p["name"] for p in c["properties"]}],
        )
        cache = load_cache()
        py = python_inventory(cache)
        rs = rust_inventory(cache)

    version = darkos_version()
    root_ref = f"pkg:pypi/darkos@{version}"
    has_license = any((ROOT / n).exists() for n in ("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING"))

    components = py["components"] + (rs["components"] if rs else []) + docker_inventory() + external_tools()
    components.sort(key=lambda c: c["bom-ref"])

    deps: dict[str, set[str]] = {}
    deps.setdefault(root_ref, set()).update(d for lst in py["direct"].values() for d in lst)
    for ref, out in py["edges"].items():
        deps.setdefault(ref, set()).update(out)
    if rs:
        for ref, out in rs["edges"].items():
            deps.setdefault(ref, set()).update(out)
        deps.setdefault(root_ref, set())
    dependencies = [{"ref": r, "dependsOn": sorted(deps[r])} for r in sorted(deps)]

    lock_digest = hashlib.sha256()
    for f in ("uv.lock", "src/darklang/Cargo.lock"):
        if (ROOT / f).exists():
            lock_digest.update((ROOT / f).read_bytes())
    commit = git_head()
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    ts = dt.datetime.fromtimestamp(int(epoch), dt.timezone.utc) if epoch else dt.datetime.now(dt.timezone.utc)

    root_comp = {
        "type": "application",
        "bom-ref": root_ref,
        "name": "darkos",
        "version": version,
        "purl": root_ref,
        "description": "Dark Software Factory Operating System (DarkOS) Unified Orchestrator",
        "properties": [
            {"name": "darkos:license-file-present", "value": str(has_license).lower()},
            {"name": "darkos:license-status",
             "value": "declared" if has_license else "UNDECLARED (no LICENSE file; pyproject has no license field)"},
        ],
    }

    return {
        "$schema": "http://cyclonedx.org/schema/bom-1.6.schema.json",
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "serialNumber": f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, f'darkos-sbom:{commit}:{lock_digest.hexdigest()}')}",
        "version": 1,
        "metadata": {
            "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "tools": {"components": [{"type": "application", "name": GENERATOR[0], "version": GENERATOR[1]}]},
            "component": root_comp,
            "properties": [
                {"name": "darkos:git-commit", "value": commit},
                {"name": "darkos:lock-digest-sha256", "value": lock_digest.hexdigest()},
                {"name": "darkos:scope",
                 "value": "all locked Python groups/extras, Rust crates, docker/ images and pkgs, external tools"},
            ],
        },
        "components": components,
        "dependencies": dependencies,
    }


def summarize(bom: dict) -> dict:
    def prop(c: dict, key: str) -> str | None:
        return next((p["value"] for p in c.get("properties", []) if p["name"] == key), None)

    by_eco: dict[str, int] = {}
    by_scope: dict[str, int] = {}
    conf: dict[str, int] = {}
    unknown = []
    for c in bom["components"]:
        eco = prop(c, "darkos:ecosystem") or "?"
        by_eco[eco] = by_eco.get(eco, 0) + 1
        by_scope[c.get("scope", "?")] = by_scope.get(c.get("scope", "?"), 0) + 1
        cf = prop(c, "darkos:license-confidence")
        if cf:
            conf[cf] = conf.get(cf, 0) + 1
            if cf in ("unknown", "missing-from-cache"):
                unknown.append(c["bom-ref"])
    return {"components": len(bom["components"]), "by_ecosystem": dict(sorted(by_eco.items())),
            "by_scope": dict(sorted(by_scope.items())), "license_confidence": dict(sorted(conf.items())),
            "unknown_or_missing_license": unknown, "dependency_edges": sum(len(d["dependsOn"]) for d in bom["dependencies"])}


def license_table(bom: dict) -> str:
    def prop(c: dict, key: str) -> str | None:
        return next((p["value"] for p in c.get("properties", []) if p["name"] == key), None)

    def lic_text(c: dict) -> str:
        out = []
        for lic in c.get("licenses", []):
            if "expression" in lic:
                out.append(lic["expression"])
            else:
                out.append(lic["license"].get("id") or lic["license"].get("name", "?"))
        return " ; ".join(out) or "**UNKNOWN**"

    rows = ["| Ecosystem | Component | Version | Scope | License | Source of license | Scope labels |",
            "|---|---|---|---|---|---|---|"]
    for c in sorted(bom["components"], key=lambda c: (prop(c, "darkos:ecosystem") or "", c["name"], c.get("version", ""))):
        eco = prop(c, "darkos:ecosystem") or ""
        if eco not in ("pypi", "cargo"):
            continue
        rows.append(f"| {eco} | {c['name']} | {c.get('version', '')} | {c['scope']} | {lic_text(c)} | "
                    f"{prop(c, 'darkos:license-confidence')} | {prop(c, 'darkos:scope-labels') or '-'} |")
    return "\n".join(rows) + "\n"


def stable_view(text: str) -> str:
    """Drop volatile fields (timestamp, serialNumber, git commit) before --check compares."""
    bom = json.loads(text)
    bom["metadata"].pop("timestamp", None)
    bom.pop("serialNumber", None)
    bom["metadata"]["properties"] = [p for p in bom["metadata"].get("properties", [])
                                     if p["name"] != "darkos:git-commit"]
    return json.dumps(bom, indent=2, sort_keys=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fetch-licenses", action="store_true",
                    help="query PyPI/crates.io for license metadata and refresh license-cache.json")
    ap.add_argument("--license-table", action="store_true",
                    help="also write licenses-table.md (per-component license table)")
    ap.add_argument("--check", action="store_true",
                    help="do not write; exit 1 if the committed SBOM differs from regenerated output")
    args = ap.parse_args(argv)

    bom = build(fetch=args.fetch_licenses)
    text = json.dumps(bom, indent=2, ensure_ascii=False) + "\n"
    if args.check:
        if not OUT.exists() or stable_view(OUT.read_text(encoding="utf-8")) != stable_view(text):
            print("SBOM is stale: run python3 docs/release/sbom/gen_sbom.py", file=sys.stderr)
            return 1
        print("SBOM up to date")
        return 0
    OUT.write_text(text, encoding="utf-8")
    if args.license_table:
        (HERE / "licenses-table.md").write_text(license_table(bom), encoding="utf-8")
    print(json.dumps(summarize(bom), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
