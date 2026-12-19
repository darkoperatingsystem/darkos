"""A registry outage must not be reported as 'image is unsigned' (round-2 R2-11)."""

from pathlib import Path

import pytest

from darkos.control.registry_client import RegistryClient, RegistryClientError
from darkos.control.registry_net import RegistryHTTPError, RegistryNotFoundError
from darkos.control.registry_storage import RegistryStorageEngine
from darkos.supplychain.signing_engine import ArtifactSigningEngine

DIGEST = "sha256:" + "a" * 64


class _Client:
    def __init__(self, exc: Exception) -> None:
        self.exc = exc

    def pull_manifest(self, repo, ref):
        raise self.exc


def test_missing_signature_manifest_means_unsigned() -> None:
    client = _Client(RegistryNotFoundError("Manifest x not found (HTTP 404)"))
    assert ArtifactSigningEngine.pull_signatures(client, "app", DIGEST) == []


def test_transport_failure_propagates() -> None:
    client = _Client(RegistryClientError("Registry request to http://r/v2/ failed: connection refused"))
    with pytest.raises(RegistryClientError, match="connection refused"):
        ArtifactSigningEngine.pull_signatures(client, "app", DIGEST)


def test_local_storage_missing_manifest_is_not_found(tmp_path: Path) -> None:
    client = RegistryClient(storage=RegistryStorageEngine(tmp_path))
    with pytest.raises(RegistryNotFoundError):
        client.pull_manifest("app", "nope")


@pytest.mark.parametrize("code,exc", [(404, RegistryNotFoundError), (500, RegistryClientError)])
def test_http_status_maps_to_error_type(monkeypatch, code: int, exc: type) -> None:
    client = RegistryClient(base_url="http://127.0.0.1:5000")

    def boom(req):
        raise RegistryHTTPError(f"HTTP {code}", code)

    monkeypatch.setattr(client, "_open", boom)
    with pytest.raises(exc) as info:
        client.pull_manifest("app", "tag")
    assert (type(info.value) is RegistryNotFoundError) == (code == 404)


def test_gate_reports_outage_not_unsigned() -> None:
    from darkos.supplychain.signing_gate import ArtifactSignatureGate

    gate = ArtifactSignatureGate(_Client(RegistryClientError("connection refused")))
    ok, info = gate.verify_image("app:tag", manifest_digest=DIGEST)
    assert ok is False
    assert "connection refused" in info["error"]
    assert "No cryptographic signatures" not in info["error"]
