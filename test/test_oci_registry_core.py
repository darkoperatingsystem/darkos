"""
Unit & Integration Tests for DarkOS OCI Registry Core.
Tests models, content-addressable storage, HTTP server, and client.
"""

import json
from pathlib import Path
import tempfile
import urllib.request
import pytest

from darkos.control.registry_models import (
    Descriptor,
    OCIManifest,
    OCI_CONFIG_JSON,
    OCI_LAYER_TAR_GZIP,
    canonical_json,
    compute_sha256_digest,
    validate_digest,
)
from darkos.control.registry_storage import RegistryStorageEngine, StorageSecurityError
from darkos.control.registry_server import EmbeddedRegistryServer
from darkos.control.registry_client import RegistryClient, RegistryClientError
from darkos.commands.oci import parse_repo_tag, path_to_layer_bytes


def test_models_canonical_json() -> None:
    d1 = {"b": 2, "a": 1}
    d2 = {"a": 1, "b": 2}
    assert canonical_json(d1) == canonical_json(d2)
    desc = Descriptor(media_type=OCI_CONFIG_JSON, digest="sha256:" + "a" * 64, size=42)
    d_dict = desc.to_dict()
    assert d_dict["size"] == 42
    desc2 = Descriptor.from_dict(d_dict)
    assert desc2.digest == desc.digest

    man = OCIManifest(config=desc, layers=[desc])
    man_bytes = man.to_bytes()
    man2 = OCIManifest.from_bytes(man_bytes)
    assert man2.digest() == man.digest()
    assert validate_digest(man.digest())


def test_storage_blob_operations_and_security() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        storage = RegistryStorageEngine(Path(tmpdir))
        data = b"hello darkos container layer"
        digest = compute_sha256_digest(data)

        ok, actual = storage.put_blob(data, expected_digest=digest)
        assert ok and actual == digest
        assert storage.blob_exists(digest)
        assert storage.blob_size(digest) == len(data)
        assert storage.get_blob(digest) == data

        ok_bad, _ = storage.put_blob(data, expected_digest="sha256:" + "0" * 64)
        assert not ok_bad

        with pytest.raises(StorageSecurityError):
            storage.get_blob("sha256:../../etc/passwd")

        with pytest.raises(StorageSecurityError):
            storage.put_manifest("../malicious", "latest", b"{}")


def test_storage_chunked_upload() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        storage = RegistryStorageEngine(Path(tmpdir))
        repo = "darkos/kernel"
        up_id = storage.init_upload(repo)
        c1, c2 = b"chunk1-", b"chunk2"
        storage.append_upload(up_id, c1)
        size = storage.append_upload(up_id, c2)
        assert size == len(c1) + len(c2)

        exp_digest = compute_sha256_digest(c1 + c2)
        ok, res_digest = storage.commit_upload(up_id, exp_digest)
        assert ok and res_digest == exp_digest
        assert storage.get_blob(exp_digest) == c1 + c2


def test_storage_manifest_and_tags() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        storage = RegistryStorageEngine(Path(tmpdir))
        repo = "darkos/app"
        man = OCIManifest(
            config=Descriptor(media_type=OCI_CONFIG_JSON, digest="sha256:" + "1" * 64, size=10),
            layers=[],
        )
        man_bytes = man.to_bytes()
        digest = storage.put_manifest(repo, "v1.0", man_bytes)
        assert digest == man.digest()

        raw, got_digest = storage.get_manifest(repo, "v1.0")
        assert raw == man_bytes and got_digest == digest

        tags = storage.list_tags(repo)
        assert tags == ["v1.0"]
        assert storage.list_repositories() == [repo]


def test_embedded_server_http_roundtrip() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        storage = RegistryStorageEngine(Path(tmpdir))
        server = EmbeddedRegistryServer(storage, host="127.0.0.1", port=0)
        server.start()
        try:
            req = urllib.request.Request(f"{server.url}/v2/")
            with urllib.request.urlopen(req) as resp:
                assert resp.status == 200
                assert resp.headers.get("Docker-Distribution-API-Version") == "registry/2.0"

            client = RegistryClient(base_url=server.url)
            assert client.check_v2()

            blob_bytes = b"rootfs tar archive stream"
            blob_digest = client.push_blob("darkos/test", blob_bytes)
            assert client.pull_blob("darkos/test", blob_digest) == blob_bytes

            cfg = b'{"os":"linux"}'
            manifest, man_digest = client.push_image("darkos/test", "v1", cfg, [blob_bytes])
            pulled_man, pulled_dig = client.pull_manifest("darkos/test", "v1")
            assert pulled_dig == man_digest
            assert pulled_man.config.size == len(cfg)
            assert client.list_tags("darkos/test") == ["v1"]
        finally:
            server.stop()


def test_client_inprocess_and_cli_helpers() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        storage = RegistryStorageEngine(Path(tmpdir))
        client = RegistryClient(storage=storage)
        assert client.check_v2()

        layer = b"sample layer bytes"
        cfg = b'{"arch":"x86_64"}'
        man, dig = client.push_image("svc/micro", "0.1.0", cfg, [layer])
        pulled, p_dig = client.pull_manifest("svc/micro", "0.1.0")
        assert p_dig == dig
        assert client.pull_blob("svc/micro", man.layers[0].digest) == layer

        # Test CLI helpers
        r, t = parse_repo_tag("myrepo/sub:1.2.3")
        assert r == "myrepo/sub" and t == "1.2.3"
        r2, t2 = parse_repo_tag("simple")
        assert r2 == "simple" and t2 == "latest"

        src_file = Path(tmpdir) / "test.bin"
        src_file.write_bytes(b"payload")
        assert path_to_layer_bytes(src_file) == b"payload"


def test_cli_command_execution() -> None:
    import argparse
    from darkos.commands.oci import OCIRegistryCommand

    with tempfile.TemporaryDirectory() as tmpdir:
        reg_dir = Path(tmpdir) / "reg"
        img_file = Path(tmpdir) / "image.tar"
        img_file.write_bytes(b"image data content")
        pulled_file = Path(tmpdir) / "pulled.tar"

        cmd = OCIRegistryCommand()
        parser = argparse.ArgumentParser()
        sub = parser.add_subparsers(dest="command")
        cmd.register_parser(sub, argparse.ArgumentParser(add_help=False))

        # Push
        args = parser.parse_args(["registry", "push", str(img_file), "test/app:v1", "--dir", str(reg_dir)])
        assert cmd.execute(args) == 0

        # List
        args_list = parser.parse_args(["registry", "list", "--dir", str(reg_dir), "--json"])
        assert cmd.execute(args_list) == 0

        # Inspect
        args_inspect = parser.parse_args(["registry", "inspect", "test/app:v1", "--dir", str(reg_dir)])
        assert cmd.execute(args_inspect) == 0

        # Pull
        args_pull = parser.parse_args(["registry", "pull", "test/app:v1", str(pulled_file), "--dir", str(reg_dir)])
        assert cmd.execute(args_pull) == 0
        assert pulled_file.read_bytes() == b"image data content"

