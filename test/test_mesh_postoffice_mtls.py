"""
Unit & Integration Tests for Phase 65.4: Tier 4 PostOffice Distributed Mesh Transport & mgtls mTLS.
Verifies multi-protocol framing (MQTT 5/6, AMQP, Kafka), fail-closed X.509 mTLS validation,
symlink rejection, and DarkMeshRouter Tier 0 -> Tier 4 degradation cascade.
"""

from pathlib import Path
import uuid
import pytest

from darkos.control.mesh import (
    DarkMeshRouter,
    TCPTransport,
    UDSTransport,
)
from darkos.control.mesh_frame import DAWPFrame
from darkos.control.mesh_postoffice import MgTLSConfig, PostOfficeTransport


def _write_dummy_pem(path: Path, label: str = "CERTIFICATE") -> Path:
    path.write_text(f"-----BEGIN {label}-----\nMIIB+zCCAWSgAwIBAgIJAL\n-----END {label}-----\n", encoding="utf-8")
    return path


def test_mgtls_fail_closed_validation(tmp_path: Path) -> None:
    """Verifies MgTLSConfig enforces fail-closed X.509 certificate checks and rejects symlinks."""
    # Missing certs with require_mtls=True -> fails closed
    cfg_missing = MgTLSConfig(require_mtls=True)
    ok, reason = cfg_missing.verify()
    assert ok is False
    assert "Missing mandatory mgtls" in reason

    # Valid PEM files -> passes
    ca = _write_dummy_pem(tmp_path / "ca.pem", "CERTIFICATE")
    cert = _write_dummy_pem(tmp_path / "client.pem", "CERTIFICATE")
    key = _write_dummy_pem(tmp_path / "client.key", "PRIVATE KEY")

    cfg_valid = MgTLSConfig(ca_cert=ca, client_cert=cert, client_key=key, require_mtls=True)
    ok_valid, _ = cfg_valid.verify()
    assert ok_valid is True

    # Symlink attack on client_key -> rejected fail-closed
    symlink_key = tmp_path / "symlink.key"
    symlink_key.symlink_to(key)
    cfg_symlink = MgTLSConfig(ca_cert=ca, client_cert=cert, client_key=symlink_key, require_mtls=True)
    ok_sym, reason_sym = cfg_symlink.verify()
    assert ok_sym is False
    assert "Untrusted symlink rejected" in reason_sym


def test_postoffice_transport_protocols_and_roundtrip(tmp_path: Path) -> None:
    """Verifies PostOfficeTransport supports mqtt5, mqtt6, amqp, kafka and roundtrips DAWP frames."""
    ca = _write_dummy_pem(tmp_path / "ca.pem", "CERTIFICATE")
    cert = _write_dummy_pem(tmp_path / "client.pem", "CERTIFICATE")
    key = _write_dummy_pem(tmp_path / "client.key", "PRIVATE KEY")
    tls_cfg = MgTLSConfig(ca_cert=ca, client_cert=cert, client_key=key, require_mtls=True)

    for proto in ("mqtt5", "mqtt6", "amqp", "kafka"):
        transport = PostOfficeTransport(protocol=proto, mgtls_config=tls_cfg, loopback_mode=True)
        assert transport.tier == 4
        assert transport.name == "postoffice_mtls"

        frame = DAWPFrame(
            topic=f"darkos.postoffice.{proto}",
            payload=b'{"event":"DISTRIBUTED_SYNC"}',
            source_id=uuid.uuid4(),
            target_id=uuid.uuid4(),
        )
        assert transport.send(frame) is True
        received = transport.receive(timeout=0.2)
        assert received is not None
        assert received.topic == f"darkos.postoffice.{proto}"
        assert received.payload == b'{"event":"DISTRIBUTED_SYNC"}'

    with pytest.raises(ValueError, match="Unsupported PostOffice protocol"):
        PostOfficeTransport(protocol="invalid_proto")


def test_postoffice_blocks_send_when_mtls_invalid() -> None:
    """Verifies PostOfficeTransport drops frames when require_mtls=True and certs are missing."""
    transport = PostOfficeTransport(
        protocol="mqtt5",
        mgtls_config=MgTLSConfig(require_mtls=True),
        loopback_mode=True,
    )
    frame = DAWPFrame(
        topic="darkos.unauthenticated",
        payload=b"blocked",
        source_id=uuid.uuid4(),
        target_id=uuid.uuid4(),
    )
    assert transport.send(frame) is False


def test_mesh_router_degrades_to_tier4_postoffice(tmp_path: Path) -> None:
    """Verifies DarkMeshRouter cascades from failing Tier 1/2 transports down to Tier 4 PostOffice."""
    ca = _write_dummy_pem(tmp_path / "ca.pem", "CERTIFICATE")
    cert = _write_dummy_pem(tmp_path / "client.pem", "CERTIFICATE")
    key = _write_dummy_pem(tmp_path / "client.key", "PRIVATE KEY")
    tls_cfg = MgTLSConfig(ca_cert=ca, client_cert=cert, client_key=key, require_mtls=True)

    dead_uds = UDSTransport(socket_path=tmp_path / "missing.sock")
    dead_tcp = TCPTransport(host="127.0.0.1", port=59999)
    postoffice = PostOfficeTransport(protocol="amqp", mgtls_config=tls_cfg, loopback_mode=True)

    router = DarkMeshRouter(transports=[dead_uds, dead_tcp, postoffice])
    frame = DAWPFrame(
        topic="darkos.mesh.wan",
        payload=b"cross-node-payload",
        source_id=uuid.uuid4(),
        target_id=uuid.uuid4(),
    )

    assert router.route_message(frame, preferred_tier=1) is True
    telemetry = router.get_telemetry()
    assert telemetry["sent_frames"] == 1
    assert telemetry["degraded_frames"] == 1
    assert "postoffice_mtls" in telemetry["active_transports"]


def test_milestone_65_loc_complexity_budgets() -> None:
    """Enforces Standard 31 <= 250 LOC budget across all Milestone 65 modules and test suites."""
    files = [
        Path("src/darkos/discovery.py"),
        Path("src/darkos/control/mad_router.py"),
        Path("src/darkos/commands/route_cmd.py"),
        Path("src/darkos/control/bil_bridge.py"),
        Path("src/darkos/commands/ontology_bil.py"),
        Path("src/darkos/commands/ontology.py"),
        Path("src/darkos/control/mesh_postoffice.py"),
        Path("src/darkos/control/mesh.py"),
        Path("src/darkos/commands/mesh.py"),
        Path("test/test_ecosystem_substrates_stratum.py"),
        Path("test/test_mad_router_bridge.py"),
        Path("test/test_bil_logic_bridge.py"),
        Path("test/test_mesh_postoffice_mtls.py"),
    ]
    for f in files:
        assert f.is_file(), f"Missing file: {f}"
        loc = len(f.read_text(encoding="utf-8").splitlines())
        assert loc <= 250, f"{f} has {loc} LOC, exceeding 250 LOC budget"


@pytest.fixture(autouse=True)
def _isolated_keystore(tmp_path, monkeypatch):
    """Keep the generated PostOffice signing secret out of the real ~/.darkos keystore."""
    monkeypatch.setenv("DARKOS_KEYSTORE_DIR", str(tmp_path / "keystore"))
