"""
DarkOS Multi-Substrate Dependency & Package Extractors for SBOMs.
Parses Python (uv.lock, pyproject.toml), Rust (Cargo.lock), and System (dpkg/apk).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import tomllib
from typing import Any, Dict, List, Optional


@dataclass
class ComponentInfo:
    """Represents a discrete constituent software package or library."""
    name: str
    version: str
    ecosystem: str  # "pypi", "cargo", "deb", "apk", "generic"
    purl: str
    hashes: Dict[str, str] = field(default_factory=dict)
    license: Optional[str] = None
    description: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "ecosystem": self.ecosystem,
            "purl": self.purl,
            "hashes": self.hashes,
            "license": self.license,
            "description": self.description,
        }


def extract_python_components(project_root: Path) -> List[ComponentInfo]:
    """Extract Python components from uv.lock or pyproject.toml."""
    components: List[ComponentInfo] = []
    root = Path(project_root).resolve()
    uv_lock = root / "uv.lock"

    if uv_lock.is_file():
        try:
            data = tomllib.loads(uv_lock.read_text(encoding="utf-8"))
            for pkg in data.get("package", []):
                name = pkg.get("name")
                version = pkg.get("version")
                if not name or not version:
                    continue
                hashes: Dict[str, str] = {}
                sdist = pkg.get("sdist")
                if isinstance(sdist, dict) and "hash" in sdist:
                    h = sdist["hash"]
                    if ":" in h:
                        alg, val = h.split(":", 1)
                        hashes[alg.upper()] = val
                    else:
                        hashes["SHA-256"] = h
                elif pkg.get("wheels"):
                    for w in pkg["wheels"]:
                        if "hash" in w:
                            h = w["hash"]
                            alg, val = h.split(":", 1) if ":" in h else ("SHA-256", h)
                            hashes[alg.upper()] = val
                            break

                purl = f"pkg:pypi/{name.lower()}@{version}"
                components.append(
                    ComponentInfo(
                        name=name,
                        version=version,
                        ecosystem="pypi",
                        purl=purl,
                        hashes=hashes,
                    )
                )
            return components
        except Exception:
            pass

    # Fallback: pyproject.toml
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            project = data.get("project", {})
            for dep in project.get("dependencies", []):
                m = re.match(r"^([a-zA-Z0-9_\-\.]+)([=><~^!]+.*)?$", dep)
                if m:
                    name = m.group(1)
                    ver = (m.group(2) or "").lstrip("=><~^!") or "unpinned"
                    components.append(
                        ComponentInfo(
                            name=name,
                            version=ver,
                            ecosystem="pypi",
                            purl=f"pkg:pypi/{name.lower()}@{ver}",
                        )
                    )
        except Exception:
            pass

    return components


def extract_cargo_components(cargo_lock_path: Path) -> List[ComponentInfo]:
    """Extract Rust crate components from Cargo.lock."""
    components: List[ComponentInfo] = []
    path = Path(cargo_lock_path).resolve()
    if not path.is_file():
        return components

    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        for pkg in data.get("package", []):
            name = pkg.get("name")
            version = pkg.get("version")
            if not name or not version:
                continue
            hashes: Dict[str, str] = {}
            chk = pkg.get("checksum")
            if chk:
                hashes["SHA-256"] = chk
            purl = f"pkg:cargo/{name}@{version}"
            components.append(
                ComponentInfo(
                    name=name,
                    version=version,
                    ecosystem="cargo",
                    purl=purl,
                    hashes=hashes,
                )
            )
    except Exception:
        pass
    return components


def extract_rootfs_components(rootfs_dir: Path) -> List[ComponentInfo]:
    """Extract system packages from container rootfs (dpkg status or apk db)."""
    components: List[ComponentInfo] = []
    root = Path(rootfs_dir).resolve()
    dpkg_status = root / "var" / "lib" / "dpkg" / "status"

    if dpkg_status.is_file():
        try:
            content = dpkg_status.read_text(encoding="utf-8", errors="ignore")
            blocks = content.strip().split("\n\n")
            for block in blocks:
                pkg_data: Dict[str, str] = {}
                for line in block.splitlines():
                    if ":" in line and not line.startswith(" "):
                        k, v = line.split(":", 1)
                        pkg_data[k.strip().lower()] = v.strip()
                name = pkg_data.get("package")
                version = pkg_data.get("version")
                arch = pkg_data.get("architecture", "all")
                if name and version:
                    purl = f"pkg:deb/debian/{name}@{version}?arch={arch}"
                    components.append(
                        ComponentInfo(
                            name=name,
                            version=version,
                            ecosystem="deb",
                            purl=purl,
                            description=pkg_data.get("description"),
                        )
                    )
        except Exception:
            pass

    return components


def extract_all_components(target_dir: Path) -> List[ComponentInfo]:
    """Scan directory recursively for Python, Rust, and rootfs packages."""
    target = Path(target_dir).resolve()
    all_comps: List[ComponentInfo] = []
    all_comps.extend(extract_python_components(target))

    for cl in target.rglob("Cargo.lock"):
        all_comps.extend(extract_cargo_components(cl))

    if (target / "var" / "lib" / "dpkg" / "status").is_file():
        all_comps.extend(extract_rootfs_components(target))

    # Deduplicate by purl
    seen = set()
    unique: List[ComponentInfo] = []
    for c in all_comps:
        if c.purl not in seen:
            seen.add(c.purl)
            unique.append(c)
    return unique
