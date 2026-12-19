"""
DarkOS Control Layer: Capability Registry & Machine-Processable Manifest Engine.
Implements Standard 43 (Continuous Capability Manifest & Machine-Processable Registry).
100% Python-Native.
"""

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union

from .capability_evidence import runnable, verify_evidence
from .paths import find_factory_root


@dataclass
class CapabilityRecord:
    """Represents a single granular capability entry."""
    id: str
    name: str
    category: str
    status: str
    description: str
    entrypoints: Dict[str, Any] = field(default_factory=dict)
    inputs: List[str] = field(default_factory=list)
    outputs: List[str] = field(default_factory=list)
    verification_command: str = ""
    tags: List[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CapabilityRecord":
        return cls(
            id=data.get("id", "UNKNOWN"),
            name=data.get("name", "Unnamed Capability"),
            category=data.get("category", "General"),
            status=data.get("status", "OPERATIONAL"),
            description=data.get("description", ""),
            entrypoints=data.get("entrypoints", {}),
            inputs=data.get("inputs", []),
            outputs=data.get("outputs", []),
            verification_command=data.get("verification_command", ""),
            tags=data.get("tags", []),
        )

    def matches(self, query: Optional[str] = None, category: Optional[str] = None, status: Optional[str] = None) -> bool:
        """Evaluates if this capability satisfies search criteria."""
        if category and category.lower() not in self.category.lower():
            return False
        if status and status.upper() != self.status.upper():
            return False
        if not query:
            return True

        q = query.lower()
        search_blob = f"{self.id} {self.name} {self.description} {' '.join(self.tags)} {json.dumps(self.entrypoints)}".lower()
        return q in search_blob


class CapabilityRegistry:
    """Manages programmatic ingestion, querying, and verification of project capabilities."""

    @classmethod
    def resolve_manifest_path(cls, repo_root: Optional[Union[Path, str]] = None) -> Path:
        """Resolves the canonical path to docs/capabilities.json."""
        root = Path(repo_root).resolve() if repo_root else find_factory_root()
        candidates = [
            root / "docs" / "capabilities.json",
            root / "capabilities.json",
        ]
        for c in candidates:
            if c.is_file() and not c.is_symlink():
                return c
        return root / "docs" / "capabilities.json"

    @classmethod
    def load_manifest(cls, repo_root: Optional[Union[Path, str]] = None) -> Dict[str, Any]:
        """Loads and returns the raw capabilities JSON manifest."""
        manifest_path = cls.resolve_manifest_path(repo_root)
        if not manifest_path.is_file():
            return {"error": f"Manifest not found at {manifest_path}", "capabilities": []}
        try:
            return json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception as e:
            return {"error": f"Failed to parse JSON manifest: {e}", "capabilities": []}

    @classmethod
    def list_capabilities(cls, repo_root: Optional[Union[Path, str]] = None) -> List[CapabilityRecord]:
        """Returns all capability records loaded from the manifest."""
        data = cls.load_manifest(repo_root)
        raw_list = data.get("capabilities", [])
        return [CapabilityRecord.from_dict(item) for item in raw_list]

    @classmethod
    def query(
        cls,
        query_str: Optional[str] = None,
        category: Optional[str] = None,
        status: Optional[str] = None,
        repo_root: Optional[Union[Path, str]] = None,
    ) -> List[CapabilityRecord]:
        """Filters capabilities by search string, category, or status."""
        all_caps = cls.list_capabilities(repo_root)
        return [c for c in all_caps if c.matches(query=query_str, category=category, status=status)]

    @classmethod
    def get_quick_answers(cls, repo_root: Optional[Union[Path, str]] = None) -> Dict[str, Any]:
        """Returns quick answers to common capability inquiries (docker, iso, kvm, etc.)."""
        data = cls.load_manifest(repo_root)
        return data.get("quick_answers", {})

    @classmethod
    def verify_manifest(
        cls,
        repo_root: Optional[Union[Path, str]] = None,
        run_commands: bool = False,
        command_timeout: float = 900,
        allow_requires: Optional[Set[str]] = None,
    ) -> Tuple[bool, List[str]]:
        """Verifies schema completeness and presence of both JSON and Markdown manifests.

        Static by default. With ``run_commands`` each OPERATIONAL capability's
        ``verification_command`` is executed (shlex split, no shell, per-command timeout),
        except those whose ``requires`` (``native``, ``network``) are not in ``allow_requires``.
        Schema v3 manifests are also checked for evidence grades (``capability_evidence``).
        """
        root = Path(repo_root).resolve() if repo_root else find_factory_root()
        errors: List[str] = []

        json_path = root / "docs" / "capabilities.json"
        md_path = root / "docs" / "CAPABILITIES.md"

        if not json_path.is_file():
            errors.append(f"Missing canonical JSON manifest at {json_path}")
        if not md_path.is_file():
            errors.append(f"Missing canonical Markdown catalog at {md_path}")

        if json_path.is_file():
            try:
                data = json.loads(json_path.read_text(encoding="utf-8"))
                caps = data.get("capabilities", [])
                if not caps:
                    errors.append("Manifest contains zero capabilities")
                for i, c in enumerate(caps):
                    for req_field in ["id", "name", "category", "status", "description", "entrypoints"]:
                        if req_field not in c:
                            errors.append(f"Capability index {i} missing required field '{req_field}'")
                errors.extend(cls._verify_truth(root, data, caps))
                errors.extend(verify_evidence(root, data, caps))
                if md_path.is_file():
                    errors.extend(cls._verify_markdown(md_path, caps))
                if run_commands:
                    allowed = set(allow_requires or ())
                    to_run = [c for c in caps if runnable(c, allowed)]
                    errors.extend(cls._run_verification_commands(root, to_run, command_timeout))
            except Exception as e:
                errors.append(f"Corrupted JSON in {json_path}: {e}")

        return len(errors) == 0, errors

    @staticmethod
    def _resolve_api(dotted: str) -> bool:
        """True if a dotted 'pkg.module.Class.attr' path imports and resolves."""
        import importlib

        parts = dotted.split(".")
        for i in range(len(parts), 0, -1):
            try:
                obj: Any = importlib.import_module(".".join(parts[:i]))
            except ImportError:
                continue
            try:
                for attr in parts[i:]:
                    obj = getattr(obj, attr)
            except AttributeError:
                return False
            return True
        return False

    @classmethod
    def _verify_truth(cls, root: Path, data: Dict[str, Any], caps: List[Dict[str, Any]]) -> List[str]:
        """Checks claims against reality: entrypoints resolve, counts match summary and README."""
        import re

        errors: List[str] = []
        for c in caps:
            cid = c.get("id", "?")
            eps = c.get("entrypoints") or {}
            api = eps.get("api")
            if isinstance(api, str) and api.startswith("darkos.") and re.fullmatch(r"[\w.]+", api):
                if not cls._resolve_api(api):
                    errors.append(f"{cid}: api entrypoint '{api}' does not resolve")
            script = eps.get("script")
            if isinstance(script, str) and re.fullmatch(r"scripts/\S+", script):
                if not (root / script).is_file():
                    errors.append(f"{cid}: script entrypoint '{script}' does not exist")

        total = len(caps)
        operational = sum(1 for c in caps if c.get("status") == "OPERATIONAL")
        mech = sum(1 for c in caps if c.get("status") == "MECHANISM_VERIFIED")
        summary = data.get("summary") or {}
        for key, actual in (("total_capabilities", total), ("operational", operational),
                            ("mechanism_verified", mech)):
            if key in summary and summary[key] != actual:
                errors.append(f"summary.{key}={summary[key]} but manifest has {actual}")

        readme = root / "README.md"
        if readme.is_file():
            text = readme.read_text(encoding="utf-8")
            for m in re.finditer(r"all (\d+) DarkOS capabilities \((\d+) operational", text):
                if (int(m.group(1)), int(m.group(2))) != (total, operational):
                    errors.append(
                        f"README claims {m.group(1)} capabilities ({m.group(2)} operational) "
                        f"but manifest has {total} ({operational})"
                    )
            for m in re.finditer(r"\((\d+) operational capabilities\)", text):
                if int(m.group(1)) != operational:
                    errors.append(f"README claims {m.group(1)} operational capabilities but manifest has {operational}")
        return errors

    @staticmethod
    def _verify_markdown(md_path: Path, caps: List[Dict[str, Any]]) -> List[str]:
        """Cross-checks docs/CAPABILITIES.md ids, per-id status, and count text against the JSON."""
        import re

        text = md_path.read_text(encoding="utf-8")
        errors: List[str] = []
        sections: Dict[str, str] = {}
        for m in re.finditer(r"####\s+`([^`]+)`(.*?)(?=\n####\s|\n##\s|\Z)", text, re.S):
            sections[m.group(1)] = m.group(2)
        for c in caps:
            cid = c.get("id", "?")
            if cid not in text:
                errors.append(f"{cid}: not documented in docs/CAPABILITIES.md")
                continue
            if cid not in sections:
                continue
            sm = re.search(r"\*\*Status:\*\*\s*`([A-Z_]+)`", sections[cid])
            if not sm or sm.group(1) != c.get("status"):
                errors.append(
                    f"{cid}: CAPABILITIES.md status {sm.group(1) if sm else None} != manifest status {c.get('status')}"
                )
        total = len(caps)
        operational = sum(1 for c in caps if c.get("status") == "OPERATIONAL")
        for m in re.finditer(r"(\d+) capabilities \((\d+) operational", text):
            if (int(m.group(1)), int(m.group(2))) != (total, operational):
                errors.append(
                    f"CAPABILITIES.md claims {m.group(1)} capabilities ({m.group(2)} operational) "
                    f"but manifest has {total} ({operational})"
                )
        return errors

    @staticmethod
    def _run_verification_commands(root: Path, caps: List[Dict[str, Any]], timeout: float) -> List[str]:
        """Runs each OPERATIONAL capability's verification_command (no shell); returns failures."""
        import shlex
        import subprocess
        import sys

        errors: List[str] = []
        for c in caps:
            if c.get("status") != "OPERATIONAL":
                continue
            cid = c.get("id", "?")
            cmd = (c.get("verification_command") or "").strip()
            if not cmd:
                continue
            try:
                argv = shlex.split(cmd)
            except ValueError as e:
                errors.append(f"{cid}: unparseable verification_command: {e}")
                continue
            steps: List[List[str]] = [[]]
            for tok in argv:  # "a && b" chains run sequentially without a shell
                if tok == "&&":
                    steps.append([])
                else:
                    steps[-1].append(tok)
            for step in steps:
                if step and step[0] == "pytest":
                    step[:1] = [sys.executable, "-m", "pytest"]
            for step in steps:
                if not step:
                    errors.append(f"{cid}: malformed verification_command: {cmd}")
                    break
                try:
                    r = subprocess.run(step, cwd=root, shell=False, capture_output=True, text=True, timeout=timeout)
                except subprocess.TimeoutExpired:
                    errors.append(f"{cid}: verification_command timeout after {timeout}s: {cmd}")
                    break
                except OSError as e:
                    errors.append(f"{cid}: verification_command could not run ({e}): {cmd}")
                    break
                if r.returncode != 0:
                    errors.append(f"{cid}: verification_command failed (exit {r.returncode}): {cmd}")
                    break
        return errors

    @classmethod
    def reconcile_subordinates(
        cls,
        repo_root: Optional[Union[Path, str]] = None,
        recursive: bool = False,
        dry_run: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        Recursively discovers subordinate or assimilated repositories in the hierarchy,
        validates their capabilities manifests, and generates or updates missing manifests
        (Standard 48 / Tenet 46).
        """
        from .reconcile import RecursiveCapabilityReconciler
        root = Path(repo_root).resolve() if repo_root else find_factory_root()
        reports = RecursiveCapabilityReconciler.reconcile_hierarchy(root, recursive=recursive, dry_run=dry_run)
        return [
            {
                "repository": r.repository,
                "path": r.path,
                "stratum": r.stratum,
                "reconciled": r.modified,
                "modified": r.modified,
                "manifest_exists": (Path(r.path) / "docs" / "capabilities.json").is_file(),
                "manifest_sha256": r.manifest_sha256,
                "capabilities_count": r.capabilities_count,
            }
            for r in reports
        ]
