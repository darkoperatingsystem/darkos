"""
DarkOS Control Layer: Recursive Capability Reconciler & AST Inspector.
Implements Standard 48 (Recursive Capability Propagation & Subordinate Manifestation).
"""

import ast
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .llm import strip_secrets
from .manifest_v2 import (
    CapabilityManifestV2,
    CapabilityRecordV2,
    ReconciliationReport,
    generate_capabilities_markdown,
)
from .paths import find_factory_root


class ASTCapabilityInspector:
    """Safely extracts capability records via Python AST analysis without importing modules."""

    @classmethod
    def inspect_repository(cls, repo_path: Path) -> List[CapabilityRecordV2]:
        records: List[CapabilityRecordV2] = []
        resolved = repo_path.resolve()
        slug = resolved.name
        src_dir = resolved / "src"
        search_dirs = [src_dir] if src_dir.is_dir() else [resolved]

        for sdir in search_dirs:
            for py_file in sdir.rglob("*.py"):
                if "test" in py_file.parts or ".venv" in py_file.parts:
                    continue
                records.extend(cls._inspect_file(py_file, slug, repo_path))

        if not records:
            pname = slug.replace("_", " ").replace("-", " ").title()
            records.append(CapabilityRecordV2(
                id=f"CAP-{slug.upper().replace('-', '_')}-CORE",
                name=f"{pname} Functional Core",
                category="General",
                description=f"Core functionality for {pname}.",
                entrypoints={"python": f"{slug}.core"},
                verification={"test_command": "pytest test/ -q", "compliance_gate": "Grade A"},
                tags=["core", slug],
            ))
        return records

    @classmethod
    def _inspect_file(cls, py_file: Path, slug: str, root: Path) -> List[CapabilityRecordV2]:
        items: List[CapabilityRecordV2] = []
        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8", errors="replace"), filename=str(py_file))
        except Exception:
            return items

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                base_names = [b.id for b in node.bases if isinstance(b, ast.Name)]
                if "BaseCommand" in base_names or "Command" in node.name or any("Command" in b for b in base_names):
                    cmd_name, cmd_help = cls._extract_cmd_meta(node)
                    if cmd_name:
                        cid = f"CAP-{slug.upper().replace('-', '_')}-{cmd_name.upper().replace('-', '_')}"
                        test_file = root / "test" / f"test_{cmd_name}.py"
                        test_cmd = f"pytest test/test_{cmd_name}.py -q" if test_file.is_file() else "pytest test/ -q"
                        items.append(CapabilityRecordV2(
                            id=cid,
                            name=f"{cmd_name.title()} Command",
                            category="CLI",
                            description=strip_secrets(cmd_help or ast.get_docstring(node) or ""),
                            entrypoints={"cli": f"darkos {cmd_name}", "python": f"{py_file.stem}.{node.name}"},
                            verification={"test_command": test_cmd, "compliance_gate": "Grade A"},
                            tags=["cli", cmd_name, slug],
                        ))
        return items

    @classmethod
    def _extract_cmd_meta(cls, node: ast.ClassDef) -> Tuple[str, str]:
        cname, chelp = "", ""
        for item in node.body:
            if isinstance(item, ast.FunctionDef) and item.name == "name":
                for stmt in item.body:
                    if isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Constant):
                        cname = str(stmt.value.value)
            elif isinstance(item, ast.FunctionDef) and item.name == "help":
                for stmt in item.body:
                    if isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Constant):
                        chelp = str(stmt.value.value)
        return cname, chelp


class RecursiveCapabilityReconciler:
    """Fixed-point recursive reconciliation engine for subordinate capability manifests (Standard 48)."""

    @classmethod
    def discover_subordinates(cls, root_path: Path) -> List[Path]:
        root = root_path.resolve()
        candidates: List[Path] = []
        cfg_file = root / "planning" / "factory.config.json"
        if cfg_file.is_file():
            try:
                cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
                for node_info in cfg.get("ecosystem_nodes", {}).values():
                    rel = node_info.get("relative_path")
                    if rel:
                        p = (root / rel).resolve()
                        if p.is_dir() and p != root and p not in candidates:
                            candidates.append(p)
            except Exception:
                pass
        try:
            siblings = list(root.parent.iterdir())
        except OSError:
            siblings = []
        for sib in siblings:
            try:
                if sib.is_dir() and sib != root and ((sib / "planning").is_dir() or (sib / "src").is_dir()):
                    resolved = sib.resolve()
                    if resolved not in candidates:
                        candidates.append(resolved)
            except OSError:
                continue
        return sorted(candidates, key=lambda p: p.name)

    @classmethod
    def reconcile_node(cls, node_path: Path, dry_run: bool = False) -> ReconciliationReport:
        path = node_path.resolve()
        slug = path.name
        stratum = 50
        cfg_file = path / "planning" / "factory.config.json"
        if cfg_file.is_file():
            try:
                cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
                stratum = cfg.get("poset_stratum", cfg.get("stratum", 50))
            except (ValueError, OSError, AttributeError):
                pass

        json_path = path / "docs" / "capabilities.json"
        existing_hash = ""
        if json_path.is_file():
            try:
                raw = json.loads(json_path.read_text(encoding="utf-8"))
                existing_hash = raw.get("manifest_sha256", "")
            except (ValueError, OSError, AttributeError):
                pass

        records = ASTCapabilityInspector.inspect_repository(path)
        manifest = CapabilityManifestV2(repository=slug, stratum=stratum, capabilities=records)
        cand_hash = manifest.compute_sha256()

        if existing_hash and existing_hash == cand_hash:
            return ReconciliationReport(slug, str(path), stratum, False, cand_hash, len(records))

        if not dry_run:
            (path / "docs").mkdir(parents=True, exist_ok=True)
            json_path.write_text(manifest.to_json(), encoding="utf-8")
            (path / "docs" / "CAPABILITIES.md").write_text(generate_capabilities_markdown(manifest), encoding="utf-8")

        return ReconciliationReport(slug, str(path), stratum, True, cand_hash, len(records))

    @classmethod
    def reconcile_hierarchy(
        cls, root_path: Path, recursive: bool = True, dry_run: bool = False
    ) -> List[ReconciliationReport]:
        reports: List[ReconciliationReport] = []
        visited: Set[str] = set()

        def _traverse(curr: Path, depth: int) -> None:
            rpath = os.path.realpath(str(curr))
            if rpath in visited or depth > 10:
                return
            visited.add(rpath)

            subordinates = cls.discover_subordinates(curr)
            for sub in subordinates:
                sub_rpath = os.path.realpath(str(sub))
                if sub_rpath not in visited:
                    rep = cls.reconcile_node(sub, dry_run=dry_run)
                    reports.append(rep)
                    if recursive:
                        _traverse(sub, depth + 1)

        _traverse(root_path.resolve(), depth=0)
        return reports
