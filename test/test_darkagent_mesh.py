"""
DarkOS Verification Suite: DarkAgent Inter-Agent Communication Protocol & Wire Mesh (Milestone 36).
Tests DAWP-1 binary framing, cryptographic HMAC signatures, multi-tier transports, and degradation.
"""

import argparse
import hashlib
from pathlib import Path
import tempfile
import time
from typing import Any
import uuid
import pytest

from darkos.control.mesh_frame import (
    DAWPFrame,
    WireProtocolError,
    MAGIC_BYTES,
    PROTOCOL_VERSION,
)
from darkos.control.mesh import (
    SharedMemoryTransport,
    UDSTransport,
    TCPTransport,
    FileMailboxTransport,
    CausalityTokenTracker,
    DarkMeshRouter,
)
from darkos.commands.mesh import MeshCommand


def test_dawp_frame_pack_unpack_roundtrip() -> None:
    src_id = uuid.uuid4()
    tgt_id = uuid.uuid4()
    caus_id = uuid.uuid4()
    evidence = "pytest test/test_darkagent_mesh.py -> PASSED"
    toulmin_hash = DAWPFrame.compute_toulmin_hash(evidence)

    frame = DAWPFrame(
        topic="darkos.tasks.synthesis",
        payload=b'{"action": "SYNTHESIZE", "status": "REQUESTED"}',
        source_id=src_id,
        target_id=tgt_id,
        causality_token=caus_id,
        priority=200,
        toulmin_hash=toulmin_hash,
    )

    packed = frame.pack(secret=b"test-cluster-key")
    assert len(packed) >= 140
    assert packed[:4] == MAGIC_BYTES

    unpacked = DAWPFrame.unpack(packed, secret=b"test-cluster-key")
    assert unpacked.topic == "darkos.tasks.synthesis"
    assert unpacked.payload == b'{"action": "SYNTHESIZE", "status": "REQUESTED"}'
    assert unpacked.source_id == src_id
    assert unpacked.target_id == tgt_id
    assert unpacked.causality_token == caus_id
    assert unpacked.priority == 200
    assert unpacked.toulmin_hash == toulmin_hash


def test_dawp_frame_magic_validation() -> None:
    frame = DAWPFrame(
        topic="test",
        payload=b"data",
        source_id=uuid.uuid4(),
        target_id=uuid.uuid4(),
    )
    packed = bytearray(frame.pack())
    packed[:4] = b"NOPE"

    with pytest.raises(WireProtocolError, match="Invalid magic bytes"):
        DAWPFrame.unpack(bytes(packed))


def test_dawp_frame_hmac_authentication() -> None:
    frame = DAWPFrame(
        topic="test.auth",
        payload=b"secure-data",
        source_id=uuid.uuid4(),
        target_id=uuid.uuid4(),
    )
    packed = bytearray(frame.pack(secret=b"valid-key"))

    # Tamper with payload byte
    packed[80] ^= 0xFF

    with pytest.raises(WireProtocolError, match="HMAC signature verification failed"):
        DAWPFrame.unpack(bytes(packed), secret=b"valid-key")

    # Mismatched secret
    valid_packed = frame.pack(secret=b"valid-key")
    with pytest.raises(WireProtocolError, match="HMAC signature verification failed"):
        DAWPFrame.unpack(valid_packed, secret=b"wrong-key")


def test_transport_shared_memory() -> None:
    shm = SharedMemoryTransport()
    assert shm.tier == 0
    assert shm.name == "shared_memory"

    frame = DAWPFrame(
        topic="darkos.shm",
        payload=b"fast-payload",
        source_id=uuid.uuid4(),
        target_id=uuid.uuid4(),
    )
    assert shm.send(frame) is True
    recv = shm.receive(timeout=0.1)
    assert recv is not None
    assert recv.topic == "darkos.shm"
    assert recv.payload == b"fast-payload"


def test_transport_file_mailbox() -> None:
    with tempfile.TemporaryDirectory() as td:
        mailbox = FileMailboxTransport(mailbox_dir=td)
        assert mailbox.tier == 3
        assert mailbox.name == "file_mailbox"

        tgt = uuid.uuid4()
        frame = DAWPFrame(
            topic="darkos.mailbox",
            payload=b"durable-message",
            source_id=uuid.uuid4(),
            target_id=tgt,
        )
        assert mailbox.send(frame) is True

        box_file = Path(td) / f"{tgt}.box"
        assert box_file.exists()
        assert box_file.stat().st_size > 0


def test_router_dynamic_degradation_cascade() -> None:
    # Router with mock transports: Tier 1 (failing UDS), Tier 2 (failing TCP), Tier 3 (working FileMailbox)
    with tempfile.TemporaryDirectory() as td:
        mock_uds = UDSTransport(socket_path=Path(td) / "nonexistent.sock")
        mock_tcp = TCPTransport(host="127.0.0.1", port=49999)  # Closed port
        mailbox = FileMailboxTransport(mailbox_dir=td)

        router = DarkMeshRouter(transports=[mock_uds, mock_tcp, mailbox])
        frame = DAWPFrame(
            topic="darkos.degraded",
            payload=b"fall-through",
            source_id=uuid.uuid4(),
            target_id=uuid.uuid4(),
        )

        # Send preferring Tier 1 -> should degrade to Tier 3
        delivered = router.route_message(frame, preferred_tier=1)
        assert delivered is True

        telemetry = router.get_telemetry()
        assert telemetry["sent_frames"] == 1
        assert telemetry["degraded_frames"] == 1


def test_router_deduplication() -> None:
    tracker = CausalityTokenTracker(capacity=10)
    token = uuid.uuid4()

    assert tracker.is_duplicate(token) is False
    tracker.record(token)
    assert tracker.is_duplicate(token) is True

    # Router deduplication
    shm = SharedMemoryTransport()
    router = DarkMeshRouter(transports=[shm])

    frame = DAWPFrame(
        topic="darkos.dedup",
        payload=b"duplicate-check",
        source_id=uuid.uuid4(),
        target_id=uuid.uuid4(),
        causality_token=token,
    )

    # First send -> delivered
    assert router.route_message(frame) is True
    assert router.get_telemetry()["sent_frames"] == 1

    # Second send with same token -> dropped by deduplication
    assert router.route_message(frame) is True
    telemetry = router.get_telemetry()
    assert telemetry["duplicate_drops"] == 1
    assert telemetry["sent_frames"] == 1


def test_cli_mesh_status(capsys: pytest.CaptureFixture) -> None:
    cmd = MeshCommand()
    args = argparse.Namespace(mesh_action="status", json=True)
    ret = cmd.execute(args)
    assert ret == 0

    captured = capsys.readouterr()
    assert "DAWP-1" in captured.out
    assert "shared_memory" in captured.out


def test_cli_mesh_ping(capsys: pytest.CaptureFixture) -> None:
    cmd = MeshCommand()
    tgt = str(uuid.uuid4())
    args = argparse.Namespace(mesh_action="ping", target=tgt, tier=0, json=True)
    ret = cmd.execute(args)
    assert ret == 0

    captured = capsys.readouterr()
    assert "delivered" in captured.out
    assert tgt in captured.out


def test_cli_mesh_trace(capsys: pytest.CaptureFixture) -> None:
    cmd = MeshCommand()
    token = str(uuid.uuid4())
    args = argparse.Namespace(mesh_action="trace", token=token, json=True)
    ret = cmd.execute(args)
    assert ret == 0

    captured = capsys.readouterr()
    assert "TRACKED" in captured.out
    assert token in captured.out
