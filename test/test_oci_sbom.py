"""
Unit & Integration Tests for DarkOS Multi-Substrate SBOM Pipeline.
Tests Python/Cargo/Rootfs extractors, CycloneDX/SPDX generators, and OCI attacher.
"""

import argparse
import json
from pathlib import Path
import tempfile

from darkos.control.registry_client import RegistryClient
from darkos.control.registry_storage import RegistryStorageEngine
from darkos.supplychain.sbom_extractors import (
    ComponentInfo,
    extract_python_components,
    extract_cargo_components,
    extract_rootfs_components,
    extract_all_components,
)
from darkos.supplychain.sbom_generators import CycloneDXGenerator, SPDXGenerator
from darkos.supplychain.sbom_attacher import SBOMRegistryAttacher, get_sbom_tag
from darkos.commands.sbom import SBOMCommand


def test_python_and_cargo_extractors() -> None:
    repo_root = Path(__file__).parent.parent
    py_comps = extract_python_components(repo_root)
    assert len(py_comps) > 0
    names = {c.name for c in py_comps}
    assert "cryptography" in names or "cffi" in names
    sample = next(c for c in py_comps if c.name in ("cryptography", "cffi"))
    assert sample.purl.startswith("pkg:pypi/")
    assert sample.version

    cargo_lock = repo_root / "src" / "darklang" / "Cargo.lock"
    cargo_comps = extract_cargo_components(cargo_lock)
    assert len(cargo_comps) > 0
    cargo_names = {c.name for c in cargo_comps}
    assert "darklang-core" in cargo_names or "serde" in cargo_names


def test_rootfs_extractor() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        dpkg_dir = root / "var" / "lib" / "dpkg"
        dpkg_dir.mkdir(parents=True, exist_ok=True)
        status_file = dpkg_dir / "status"
        status_file.write_text(
            "Package: curl\nVersion: 7.88.1-10\nArchitecture: amd64\nDescription: command line tool\n\n"
            "Package: openssl\nVersion: 3.0.11-1\nArchitecture: amd64\nDescription: SSL cryptography\n\n",
            encoding="utf-8",
        )
        comps = extract_rootfs_components(root)
        assert len(comps) == 2
        assert comps[0].name == "curl"
        assert comps[0].purl == "pkg:deb/debian/curl@7.88.1-10?arch=amd64"


def test_cyclonedx_and_spdx_generators() -> None:
    components = [
        ComponentInfo(
            name="test-lib",
            version="1.2.3",
            ecosystem="pypi",
            purl="pkg:pypi/test-lib@1.2.3",
            hashes={"SHA-256": "abcdef1234567890"},
            license="MIT",
            description="A test library",
        )
    ]
    meta = {"name": "test-app", "version": "0.1.0"}

    # CycloneDX 1.5
    cdx = CycloneDXGenerator.generate(components, meta)
    assert cdx["bomFormat"] == "CycloneDX"
    assert cdx["specVersion"] == "1.5"
    assert len(cdx["components"]) == 1
    assert cdx["components"][0]["purl"] == "pkg:pypi/test-lib@1.2.3"
    assert cdx["components"][0]["hashes"][0]["content"] == "abcdef1234567890"

    # SPDX 2.3
    spdx = SPDXGenerator.generate(components, meta)
    assert spdx["spdxVersion"] == "SPDX-2.3"
    assert spdx["dataLicense"] == "CC0-1.0"
    assert len(spdx["packages"]) == 1
    assert spdx["packages"][0]["name"] == "test-lib"
    assert spdx["packages"][0]["versionInfo"] == "1.2.3"
    assert spdx["packages"][0]["checksums"][0]["checksumValue"] == "abcdef1234567890"


def test_registry_sbom_attachment_and_fetch() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        storage = RegistryStorageEngine(Path(tmpdir))
        client = RegistryClient(storage=storage)

        cfg = b'{"os":"linux"}'
        _, img_digest = client.push_image("apps/web", "v1.0", cfg, [b"layer1"])

        cdx_doc = {"bomFormat": "CycloneDX", "components": [{"name": "pkg1", "version": "1.0"}]}
        tag_cdx = SBOMRegistryAttacher.attach_sbom(client, "apps/web:v1.0", cdx_doc, "cyclonedx")
        assert tag_cdx == get_sbom_tag(img_digest, "cyclonedx")

        fetched = SBOMRegistryAttacher.fetch_sbom(client, "apps/web:v1.0", "cyclonedx")
        assert fetched is not None
        assert fetched["bomFormat"] == "CycloneDX"
        assert fetched["components"][0]["name"] == "pkg1"

        spdx_doc = {"spdxVersion": "SPDX-2.3", "packages": [{"name": "pkg2", "versionInfo": "2.0"}]}
        tag_spdx = SBOMRegistryAttacher.attach_sbom(client, "apps/web:v1.0", spdx_doc, "spdx")
        assert tag_spdx == get_sbom_tag(img_digest, "spdx")

        fetched_spdx = SBOMRegistryAttacher.fetch_sbom(client, "apps/web:v1.0", "spdx")
        assert fetched_spdx is not None
        assert fetched_spdx["spdxVersion"] == "SPDX-2.3"


def test_cli_sbom_commands() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        reg_dir = Path(tmpdir) / "reg"
        storage = RegistryStorageEngine(reg_dir)
        client = RegistryClient(storage=storage)

        cfg = b'{"os":"linux"}'
        client.push_image("test/repo", "v1", cfg, [b"layer"])

        cmd = SBOMCommand()
        parser = argparse.ArgumentParser()
        sub = parser.add_subparsers(dest="command")
        cmd.register_parser(sub, argparse.ArgumentParser(add_help=False))

        # Generate to file
        out_file = Path(tmpdir) / "bom.json"
        args_gen = parser.parse_args(["sbom", "generate", "--format", "cyclonedx", "--output", str(out_file)])
        assert cmd.execute(args_gen) == 0
        assert out_file.is_file()

        # Attach
        args_att = parser.parse_args(["sbom", "attach", "test/repo:v1", "--format", "cyclonedx", "--dir", str(reg_dir)])
        assert cmd.execute(args_att) == 0

        # Inspect
        args_ins = parser.parse_args(["sbom", "inspect", "test/repo:v1", "--format", "cyclonedx", "--dir", str(reg_dir), "--json"])
        assert cmd.execute(args_ins) == 0
