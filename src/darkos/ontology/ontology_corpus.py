"""
DarkOS Control Layer: Normative Realist Ontology Corpus Ingestion & Verification.
Manages authoritative ISO/IEC 21838-2 BFO 2020 and 11-module CCO schemas.
"""

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional


class CorpusSecurityError(Exception):
    """Raised when a security invariant or path jail boundary is violated."""
    pass


class CorpusIntegrityError(Exception):
    """Raised when a module checksum fails cryptographic verification."""
    pass


@dataclass
class CorpusModule:
    """Metadata representing a vendored normative ontology module."""
    name: str
    file: str
    iri: str
    prefix: str
    sha256: str
    classes: int
    object_properties: int
    datatype_properties: int
    size_bytes: int


class NormativeCorpusLoader:
    """
    Hermetic loader and validator for normative BFO 2020 and CCO ontologies.
    Enforces path jail containment and cryptographic integrity.
    """

    CANONICAL_PREFIXES: Dict[str, str] = {
        "bfo": "http://purl.obolibrary.org/obo/BFO_",
        "cco": "http://www.ontologyrepository.com/CommonCoreOntologies/",
        "ro": "http://purl.obolibrary.org/obo/RO_",
        "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
        "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
        "owl": "http://www.w3.org/2002/07/owl#",
        "xsd": "http://www.w3.org/2001/XMLSchema#",
    }

    def __init__(self, corpus_dir: Optional[Path] = None):
        if corpus_dir is None:
            # Locate ontology/normative relative to repo root or package root
            repo_root = Path.cwd()
            candidate = repo_root / "ontology" / "normative"
            if not candidate.is_dir():
                candidate = Path(__file__).resolve().parent.parent.parent.parent / "ontology" / "normative"
            self.corpus_dir = candidate.resolve()
        else:
            self.corpus_dir = corpus_dir.resolve()

        self._manifest_path = self.corpus_dir / "manifest.json"
        self._manifest_cache: Optional[Dict[str, Any]] = None

    def _load_manifest(self) -> Dict[str, Any]:
        """Loads and caches manifest.json safely."""
        if self._manifest_cache is not None:
            return self._manifest_cache

        if not self._manifest_path.is_file():
            raise FileNotFoundError(f"Normative manifest not found at {self._manifest_path}")

        try:
            data = json.loads(self._manifest_path.read_text(encoding="utf-8"))
            self._manifest_cache = data
            return data
        except json.JSONDecodeError as exc:
            raise CorpusIntegrityError(f"Corrupt manifest.json: {exc}") from exc

    def discover_modules(self) -> List[CorpusModule]:
        """Lists all registered normative modules in the catalog."""
        manifest = self._load_manifest()
        results: List[CorpusModule] = []
        for mod in manifest.get("modules", []):
            name = mod.get("name", "")
            prefix = "bfo" if "bfo" in name.lower() else "cco"
            results.append(
                CorpusModule(
                    name=name,
                    file=mod.get("file", ""),
                    iri=mod.get("iri", ""),
                    prefix=prefix,
                    sha256=mod.get("sha256", ""),
                    classes=int(mod.get("classes", 0)),
                    object_properties=int(mod.get("object_properties", 0)),
                    datatype_properties=int(mod.get("datatype_properties", 0)),
                    size_bytes=int(mod.get("size_bytes", 0)),
                )
            )
        return results

    def _resolve_safe_path(self, filename: str) -> Path:
        """Enforces path containment within self.corpus_dir (Inv-Corpus-01)."""
        clean_name = os.path.basename(filename.strip())
        if clean_name != filename.strip() or ".." in filename:
            raise CorpusSecurityError(f"Path traversal detected: {filename}")

        target = (self.corpus_dir / clean_name).resolve()
        try:
            target.relative_to(self.corpus_dir)
        except ValueError as exc:
            raise CorpusSecurityError(f"Path escapes normative jail: {filename}") from exc

        return target

    def load_module(self, name: str) -> str:
        """Loads raw text content of a normative module safely."""
        target_name = name.removesuffix(".ttl")
        manifest = self._load_manifest()

        mod_entry = None
        for m in manifest.get("modules", []):
            if m.get("name") == target_name or m.get("file") == f"{target_name}.ttl":
                mod_entry = m
                break

        if not mod_entry:
            raise FileNotFoundError(f"Module '{name}' not found in normative catalog")

        file_path = self._resolve_safe_path(mod_entry["file"])
        if not file_path.is_file():
            raise FileNotFoundError(f"Module file missing: {file_path}")

        content = file_path.read_text(encoding="utf-8")

        # Verify checksum on load (Inv-Corpus-03)
        actual_sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
        if actual_sha != mod_entry.get("sha256"):
            raise CorpusIntegrityError(
                f"Checksum mismatch for {target_name}: expected {mod_entry.get('sha256')}, got {actual_sha}"
            )

        return content

    def verify_integrity(self) -> Dict[str, bool]:
        """Asserts cryptographic integrity across all registered corpus files."""
        manifest = self._load_manifest()
        status: Dict[str, bool] = {}

        for mod in manifest.get("modules", []):
            name = mod["name"]
            try:
                path = self._resolve_safe_path(mod["file"])
                if not path.is_file():
                    status[name] = False
                    continue
                content = path.read_bytes()
                actual_sha = hashlib.sha256(content).hexdigest()
                status[name] = (actual_sha == mod.get("sha256"))
            except Exception:
                status[name] = False

        return status

    def resolve_prefix(self, prefix: str) -> Optional[str]:
        """Resolves standard semantic prefix to canonical IRI namespace."""
        return self.CANONICAL_PREFIXES.get(prefix.lower().strip(":"))
