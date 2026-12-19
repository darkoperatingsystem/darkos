"""Upload jail containment must not accept sibling directories sharing a prefix (finding 10)."""

from pathlib import Path

import pytest

from darkos.control.registry_storage import RegistryStorageEngine, StorageSecurityError


def test_upload_ids_cannot_reach_sibling_prefix_dir(tmp_path: Path) -> None:
    storage = RegistryStorageEngine(tmp_path / "reg")
    evil = storage.root_dir / "uploads_evil"
    evil.mkdir()
    target = evil / "f"
    target.write_bytes(b"orig")

    with pytest.raises(StorageSecurityError):
        storage.append_upload("../uploads_evil/f", b"injected")
    with pytest.raises(StorageSecurityError):
        storage.commit_upload("../uploads_evil/f", "sha256:" + "0" * 64)
    assert target.read_bytes() == b"orig"


def test_normal_upload_still_works(tmp_path: Path) -> None:
    storage = RegistryStorageEngine(tmp_path / "reg")
    up = storage.init_upload("repo")
    assert storage.append_upload(up, b"abc") == 3
