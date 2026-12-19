"""Stage 2: Sparse/shallow metadata scanner and SubstrateRole distinctiveness scorer."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Type

try:
    import tomllib
except ImportError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]

from darkos.assimilate.triage_profiler import profile_source_tree
from darkos.control.substrate_types import SubstrateRole

_PARSE_ERRORS: Tuple[Type[BaseException], ...] = (
    (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, tomllib.TOMLDecodeError)
    if tomllib is not None
    else (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError)
)

PERMISSIVE_LICENSES: Set[str] = {"MIT", "Apache-2.0", "BSD-3-Clause", "BSD-2-Clause", "ISC", "Unlicense"}
SPARSE_PATTERNS: Tuple[str, ...] = (
    "README*", "pyproject.toml", "Cargo.toml", "package.json",
    "LICENSE*", "COPYING*", "docs/capabilities.json", "src/", "scripts/", "test/", "tests/",
)
ROLE_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    SubstrateRole.CONSTITUTIONAL_KERNEL: ("governance", "constitution", "policy", "compliance", "audit", "invariant", "shacl"),
    SubstrateRole.FORMAL_LOGIC_VERIFIER: ("verify", "verifier", "proof", "z3", "smt", "formal", "lean", "tla", "prover"),
    SubstrateRole.ONTOLOGY_TRANSLATOR: ("ontology", "rdf", "turtle", "ttl", "owl", "sparql", "oxigraph", "semantic"),
    SubstrateRole.SEMANTIC_CONTEXT_PROVIDER: ("context", "rag", "embedding", "memory", "knowledge", "graph", "codegraph", "vector"),
    SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER: ("crypto", "pki", "x509", "signature", "kms", "hsm", "tls", "cert"),
    SubstrateRole.SECURITY_VERIFIER: ("security", "vuln", "cve", "bandit", "sbom", "scanner", "secret", "threat", "fuzz"),
    SubstrateRole.COGNITIVE_ROUTER: ("llm", "agent", "router", "prompt", "inference", "swarm", "orchestrat", "mcp"),
    SubstrateRole.DISTRIBUTED_MESH_BUS: ("mesh", "bus", "grpc", "quic", "nats", "ipc", "rpc", "cluster", "distributed"),
    SubstrateRole.EXECUTION_SANDBOX_PROVIDER: ("sandbox", "container", "docker", "qemu", "kvm", "worktree", "isolate"),
}
TEST_FILE_RE = re.compile(r"(^test_.*\.py$|_test\.(py|rs|go)$|\.(test|spec)\.(ts|tsx|js|jsx)$)")
SKIP_DIRS: Set[str] = {".git", "node_modules", ".venv", "venv", "target", "__pycache__", "dist", "build"}


@dataclass
class TriageReport:
    """Distinctiveness evaluation result for a candidate repository."""

    repo: str
    head_sha: str
    detected_manifests: List[str]
    cli_entrypoints: List[str]
    test_files_count: int
    license_spdx: Optional[str]
    matched_substrate_roles: List[str]
    distinctiveness_score: float
    verdict: str
    rationale: str
    test_assertions_count: int = 0
    non_trivial_modules: int = 0
    public_symbols_count: int = 0


def _run_git(args: List[str], cwd: Optional[Path] = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=str(cwd) if cwd else None, capture_output=True, text=True, check=True)


def _detect_spdx_from_text(text: str) -> Optional[str]:
    low = text.lower()
    checks = (
        ("apache license" in low and "version 2.0" in low, "Apache-2.0"),
        ("permission is hereby granted, free of charge" in low, "MIT"),
        ("redistribution and use in source and binary forms" in low, "BSD-3-Clause" if "neither the name" in low else "BSD-2-Clause"),
        ("gnu general public license" in low, "GPL-3.0" if "version 3" in low else "GPL-2.0"),
        ("mozilla public license" in low, "MPL-2.0"),
        ("permission to use, copy, modify, and/or distribute this software" in low, "ISC"),
        ("unlicense" in low or "public domain" in low, "Unlicense"),
    )
    return next((spdx for matched, spdx in checks if matched), None)


def _parse_file(path: Path, is_json: bool = False) -> Any:
    if not path.is_file() or (not is_json and tomllib is None):
        return {} if not is_json else None
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
        return json.loads(raw) if is_json else tomllib.loads(raw)
    except _PARSE_ERRORS:
        return {} if not is_json else None


class DistinctivenessScanner:
    """Evaluates candidate repositories via shallow sparse checkout or local path."""

    def _checkout_repo(self, desc: Any, workspace_tmp: Path) -> Tuple[Path, str]:
        local_path = getattr(desc, "local_path", None)
        if local_path:
            root = Path(local_path)
            sha = "local"
            if (root / ".git").exists():
                try:
                    sha = _run_git(["rev-parse", "HEAD"], cwd=root).stdout.strip() or "local"
                except subprocess.CalledProcessError:
                    pass
            return root, sha

        full_name = getattr(desc, "full_name", "candidate")
        clone_url = getattr(desc, "clone_url", "")
        target = workspace_tmp / re.sub(r"[^A-Za-z0-9_.-]+", "_", full_name)
        if not target.exists():
            workspace_tmp.mkdir(parents=True, exist_ok=True)
            _run_git(["clone", "--depth", "1", "--filter=blob:none", "--sparse", clone_url, str(target)])
            _run_git(["sparse-checkout", "set", "--no-cone", *SPARSE_PATTERNS], cwd=target)
        return target, _run_git(["rev-parse", "HEAD"], cwd=target).stdout.strip()

    def _extract_metadata(self, root: Path) -> Tuple[List[str], List[str], List[str], Optional[str], str]:
        manifests: List[str] = []
        entrypoints: List[str] = []
        cap_names: List[str] = []
        license_spdx: Optional[str] = None
        chunks: List[str] = [
            p.read_text(encoding="utf-8", errors="replace")[:4096]
            for p in sorted(root.glob("README*")) if p.is_file()
        ]
        for p in sorted(list(root.glob("LICENSE*")) + list(root.glob("COPYING*"))):
            if p.is_file() and not license_spdx:
                license_spdx = _detect_spdx_from_text(p.read_text(encoding="utf-8", errors="replace")[:4096])

        if (root / "pyproject.toml").is_file():
            manifests.append("pyproject.toml")
            proj = _parse_file(root / "pyproject.toml").get("project", {})
            if isinstance(proj, dict):
                entrypoints.extend(str(k) for k in proj.get("scripts", {}).keys())
                chunks.append(str(proj.get("description", "")))
                lic = proj.get("license")
                if not license_spdx and lic:
                    license_spdx = lic.get("text") if isinstance(lic, dict) else str(lic)

        if (root / "Cargo.toml").is_file():
            manifests.append("Cargo.toml")
            cdata = _parse_file(root / "Cargo.toml")
            pkg = cdata.get("package", {})
            if isinstance(pkg, dict):
                chunks.append(str(pkg.get("description", "")))
                license_spdx = license_spdx or (str(pkg["license"]) if pkg.get("license") else None)
            entrypoints.extend(str(b["name"]) for b in cdata.get("bin", []) if isinstance(b, dict) and b.get("name"))

        if (root / "package.json").is_file():
            manifests.append("package.json")
            pdata = _parse_file(root / "package.json", is_json=True)
            if isinstance(pdata, dict):
                chunks.append(str(pdata.get("description", "")))
                bins = pdata.get("bin")
                if isinstance(bins, dict):
                    entrypoints.extend(str(k) for k in bins.keys())
                elif isinstance(bins, str) and pdata.get("name"):
                    entrypoints.append(str(pdata["name"]))
                license_spdx = license_spdx or (str(pdata["license"]) if pdata.get("license") else None)

        if (root / "docs" / "capabilities.json").is_file():
            manifests.append("docs/capabilities.json")
            jdata = _parse_file(root / "docs" / "capabilities.json", is_json=True)
            caps = jdata.get("capabilities", []) if isinstance(jdata, dict) else (jdata if isinstance(jdata, list) else [])
            for item in caps:
                if isinstance(item, dict):
                    if item.get("id") or item.get("name"):
                        cap_names.append(str(item.get("id") or item.get("name")))
                    chunks.append(str(item.get("description", "")))

        return manifests, sorted(set(entrypoints)), cap_names, license_spdx, " ".join(chunks)

    def scan_candidate(
        self,
        desc: Any,
        workspace_tmp: Path,
        existing_capabilities: Optional[Set[str]] = None,
    ) -> TriageReport:
        repo_name = getattr(desc, "full_name", str(desc))
        root, head_sha = self._checkout_repo(desc, workspace_tmp)
        manifests, entrypoints, cap_names, license_spdx, corpus = self._extract_metadata(root)
        profile = profile_source_tree(root, SKIP_DIRS, TEST_FILE_RE)
        full_corpus = f"{repo_name} {' '.join(entrypoints)} {' '.join(cap_names)} {corpus} {profile.corpus_text}".lower()
        roles = [r for r, kws in ROLE_KEYWORDS.items() if any(re.search(rf"\b{re.escape(kw)}", full_corpus) for kw in kws)]

        existing = {c.lower() for c in (existing_capabilities or set())}
        ep_low, cap_low = {e.lower() for e in entrypoints}, {c.lower() for c in cap_names}
        is_redundant = bool(existing and (
            repo_name.split("/")[-1].lower() in existing
            or (ep_low and ep_low.issubset(existing))
            or (cap_low and cap_low.issubset(existing))
        ))

        has_effective_tests = profile.effective_test_files > 0 and profile.test_assertions_count > 0
        score, reasons = 0.0, []
        if manifests:
            score += 0.20; reasons.append(f"manifests={','.join(manifests)}")
        if entrypoints or cap_names:
            score += 0.20; reasons.append(f"entrypoints={len(entrypoints)}")
        if has_effective_tests:
            score += 0.20; reasons.append(f"tests={profile.test_files_count}(assertions={profile.test_assertions_count})")
        elif profile.test_files_count > 0:
            score += 0.05; reasons.append(f"tests={profile.test_files_count}(assertions=0,stubs-only)")
        if license_spdx in PERMISSIVE_LICENSES:
            score += 0.20; reasons.append(f"license={license_spdx}")
        elif license_spdx:
            reasons.append(f"non-permissive-license={license_spdx}")
        else:
            score -= 0.10; reasons.append("missing-license")
        if roles:
            score += 0.20; reasons.append(f"roles={len(roles)}")
        if profile.public_symbols or profile.non_trivial_modules:
            reasons.append(f"symbols={len(profile.public_symbols)},modules={profile.non_trivial_modules}")
        if is_redundant:
            score -= 0.40; reasons.append("overlaps-existing-capability")

        score = round(max(0.0, min(1.0, score)), 2)
        if is_redundant:
            verdict = "redundant"
        elif not manifests and not entrypoints and profile.test_files_count == 0 and not license_spdx:
            verdict = "reject"
        elif score >= 0.65 and license_spdx in PERMISSIVE_LICENSES and has_effective_tests:
            verdict = "assimilate"
        elif score < 0.25:
            verdict = "reject"
        else:
            verdict = "defer"

        return TriageReport(
            repo=repo_name, head_sha=head_sha, detected_manifests=manifests,
            cli_entrypoints=entrypoints, test_files_count=profile.test_files_count,
            license_spdx=license_spdx, matched_substrate_roles=roles,
            distinctiveness_score=score, verdict=verdict,
            rationale="; ".join(reasons) or "empty repository",
            test_assertions_count=profile.test_assertions_count,
            non_trivial_modules=profile.non_trivial_modules,
            public_symbols_count=len(profile.public_symbols),
        )
