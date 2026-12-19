"""
Unit & Integration Tests for DarkOS Mutual Authentication Handshake & Sovereign Mesh Attestation.
Validates 3-way AKE handshake, Stratum privilege checks, ReplayDetector, and DarkMeshRouter integration.
"""

from datetime import datetime, timezone
import time
import uuid

import pytest
from darkos.control.mesh import DarkMeshRouter
from darkos.crypto.handshake import (
    HandshakeClientSession,
    HandshakeError,
    HandshakeServerSession,
    HandshakeState,
    MutualAuthHandshake,
    StratumPrivilegeError,
)
from darkos.crypto.identity import ComponentPKIEngine
from darkos.crypto.models import ComponentIdentityDocument, KeyType, TrustAnchor
from darkos.crypto.replay import ReplayDetector
from darkos.crypto.wire import DAWP2Frame


@pytest.fixture
def trust_anchor_and_identities():
    """Fixture providing a root trust anchor, and signed client/server identities."""
    # 1. Root Anchor
    root_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    anchor = TrustAnchor(
        root_id="genesis-anchor",
        name="Genesis Root Trust Anchor",
        signing_public_key=root_kp.public_hex(),
        created_at=datetime.now(timezone.utc).isoformat(),
    )

    # 2. Client Identity (Stratum 2)
    client_sign_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    client_exch_kp = ComponentPKIEngine.generate_keypair(KeyType.X25519)
    client_cid = ComponentPKIEngine.create_cid(
        component_id="agent-client-01",
        name="Swarm Coordinator Client",
        domain="darkos.swarm",
        stratum=2,
        signing_keypair=client_sign_kp,
        exchange_keypair=client_exch_kp,
        issuer_keypair=root_kp,
        issuer_id=anchor.root_id,
        capabilities=["CAP-SWARM-SPECULATIVE"],
    )

    # 3. Server Identity (Stratum 1)
    server_sign_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    server_exch_kp = ComponentPKIEngine.generate_keypair(KeyType.X25519)
    server_cid = ComponentPKIEngine.create_cid(
        component_id="agent-server-01",
        name="Core Line Lead Server",
        domain="darkos.core",
        stratum=1,
        signing_keypair=server_sign_kp,
        exchange_keypair=server_exch_kp,
        issuer_keypair=root_kp,
        issuer_id=anchor.root_id,
        capabilities=["CAP-CRYPTO-MESH"],
    )

    return {
        "anchor": anchor,
        "root_kp": root_kp,
        "client_cid": client_cid,
        "client_sign_kp": client_sign_kp,
        "client_exch_kp": client_exch_kp,
        "server_cid": server_cid,
        "server_sign_kp": server_sign_kp,
        "server_exch_kp": server_exch_kp,
    }


def test_mutual_auth_handshake_success(trust_anchor_and_identities):
    """Verify complete 3-step mutual attestation handshake and matching derived session keys."""
    env = trust_anchor_and_identities
    anchor = env["anchor"]
    client_cid = env["client_cid"]
    client_sign = env["client_sign_kp"]
    server_cid = env["server_cid"]
    server_sign = env["server_sign_kp"]

    # Step 1: Client sends hello
    hello, client_session = MutualAuthHandshake.initiate_client(
        client_cid=client_cid,
        client_signing_priv=client_sign.private_bytes,
    )
    assert client_session.state == HandshakeState.HELLO_SENT

    # Step 2: Server processes hello and returns challenge
    challenge, server_session = MutualAuthHandshake.process_client_hello(
        hello=hello,
        server_cid=server_cid,
        server_signing_priv=server_sign.private_bytes,
        trust_anchor=anchor,
    )
    assert server_session.state == HandshakeState.CHALLENGE_SENT

    # Step 3: Client processes challenge and returns auth
    auth, client_ctx = client_session.process_server_challenge(
        challenge=challenge,
        trust_anchor=anchor,
    )
    assert client_session.state == HandshakeState.AUTHENTICATED

    # Step 4: Server completes handshake with client auth
    server_ctx = server_session.complete(auth=auth)
    assert server_session.state == HandshakeState.AUTHENTICATED

    # Invariants: Session ID and derived AEAD symmetric key must be identical
    assert client_ctx.session_id == server_ctx.session_id
    assert client_ctx.session_key == server_ctx.session_key
    assert len(client_ctx.session_key) == 32
    assert client_ctx.peer_cid.component_id == server_cid.component_id
    assert server_ctx.peer_cid.component_id == client_cid.component_id


def test_handshake_rejected_on_expired_cid(trust_anchor_and_identities):
    """Verify handshake fails closed when client presents an expired CID."""
    env = trust_anchor_and_identities
    anchor = env["anchor"]
    server_cid = env["server_cid"]
    server_sign = env["server_sign_kp"]

    expired_client_sign = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    expired_client_exch = ComponentPKIEngine.generate_keypair(KeyType.X25519)
    expired_client_cid = ComponentPKIEngine.create_cid(
        component_id="agent-expired",
        name="Expired Client",
        domain="darkos.swarm",
        stratum=3,
        signing_keypair=expired_client_sign,
        exchange_keypair=expired_client_exch,
        issuer_keypair=env["root_kp"],
        issuer_id=anchor.root_id,
        validity_seconds=-60,
    )

    hello, _ = MutualAuthHandshake.initiate_client(
        client_cid=expired_client_cid,
        client_signing_priv=expired_client_sign.private_bytes,
    )

    with pytest.raises(HandshakeError) as exc_info:
        MutualAuthHandshake.process_client_hello(
            hello=hello,
            server_cid=server_cid,
            server_signing_priv=server_sign.private_bytes,
            trust_anchor=anchor,
        )
    assert "expired" in str(exc_info.value).lower()


def test_handshake_rejected_on_forged_server_challenge(trust_anchor_and_identities):
    """Verify client rejects handshake if server challenge signature was forged or altered."""
    env = trust_anchor_and_identities
    anchor = env["anchor"]
    client_cid = env["client_cid"]
    client_sign = env["client_sign_kp"]
    server_cid = env["server_cid"]
    server_sign = env["server_sign_kp"]

    hello, client_session = MutualAuthHandshake.initiate_client(
        client_cid=client_cid,
        client_signing_priv=client_sign.private_bytes,
    )

    challenge, _ = MutualAuthHandshake.process_client_hello(
        hello=hello,
        server_cid=server_cid,
        server_signing_priv=server_sign.private_bytes,
        trust_anchor=anchor,
    )

    # Forgery: Alter server signature by 1 byte
    sig_bytes = bytearray(bytes.fromhex(challenge.server_signature))
    sig_bytes[0] ^= 0x55
    challenge.server_signature = bytes(sig_bytes).hex()

    with pytest.raises(HandshakeError) as exc_info:
        client_session.process_server_challenge(challenge=challenge, trust_anchor=anchor)
    assert "signature verification failed" in str(exc_info.value).lower()
    assert client_session.state == HandshakeState.FAILED


def test_stratum_privilege_enforcement(trust_anchor_and_identities):
    """Verify Poset stratum policy rejects lower-stratum components attempting attestation."""
    env = trust_anchor_and_identities
    anchor = env["anchor"]
    server_cid = env["server_cid"]
    server_sign = env["server_sign_kp"]

    # Client at Stratum 4 (Sidecar/Untrusted)
    low_client_sign = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    low_client_exch = ComponentPKIEngine.generate_keypair(KeyType.X25519)
    low_client_cid = ComponentPKIEngine.create_cid(
        component_id="agent-sidecar",
        name="Low Stratum Worker",
        domain="darkos.sidecar",
        stratum=4,
        signing_keypair=low_client_sign,
        exchange_keypair=low_client_exch,
        issuer_keypair=env["root_kp"],
        issuer_id=anchor.root_id,
    )

    hello, _ = MutualAuthHandshake.initiate_client(
        client_cid=low_client_cid,
        client_signing_priv=low_client_sign.private_bytes,
    )

    # Server enforces maximum allowed client stratum = 2 (Core/Swarm only)
    with pytest.raises(StratumPrivilegeError) as exc_info:
        MutualAuthHandshake.process_client_hello(
            hello=hello,
            server_cid=server_cid,
            server_signing_priv=server_sign.private_bytes,
            trust_anchor=anchor,
            max_stratum=2,
        )
    assert "stratum 4 exceeds allowed threshold 2" in str(exc_info.value)


def test_replay_detector_rules(trust_anchor_and_identities):
    """Verify ReplayDetector enforces causality uniqueness, monotonic sequences, and skew clamps."""
    env = trust_anchor_and_identities
    detector = ReplayDetector(max_drift_seconds=5.0)

    src_id = uuid.uuid4()
    tgt_id = uuid.uuid4()
    recipient_pub = env["server_exch_kp"].public_bytes
    sender_priv = env["client_sign_kp"].private_bytes

    # 1. Valid Frame 1 (seq = 1)
    frame1 = DAWP2Frame.create(
        topic="darkos.control",
        payload=b"TASK_001",
        source_id=src_id,
        target_id=tgt_id,
        recipient_exchange_pub=recipient_pub,
        sender_signing_priv=sender_priv,
        seq_num=1,
    )
    valid, err = detector.verify_frame(frame1)
    assert valid is True and err is None

    # 2. Replayed Frame 1 -> Rejected (Duplicate Causality Token)
    valid_rep, err_rep = detector.verify_frame(frame1)
    assert valid_rep is False
    assert "REPLAY_ATTACK_DETECTED" in err_rep

    # 3. Non-monotonic Sequence -> Rejected (seq 1 <= last seen 1)
    frame_old_seq = DAWP2Frame.create(
        topic="darkos.control",
        payload=b"TASK_OUT_OF_ORDER",
        source_id=src_id,
        target_id=tgt_id,
        recipient_exchange_pub=recipient_pub,
        sender_signing_priv=sender_priv,
        seq_num=1,
    )
    valid_seq, err_seq = detector.verify_frame(frame_old_seq)
    assert valid_seq is False
    assert "NON_MONOTONIC_SEQUENCE" in err_seq

    # 4. Valid Frame 2 (seq = 2) -> Passes
    frame2 = DAWP2Frame.create(
        topic="darkos.control",
        payload=b"TASK_002",
        source_id=src_id,
        target_id=tgt_id,
        recipient_exchange_pub=recipient_pub,
        sender_signing_priv=sender_priv,
        seq_num=2,
    )
    valid2, err2 = detector.verify_frame(frame2)
    assert valid2 is True and err2 is None

    # 5. Skewed Frame (> 5.0 seconds in the past) -> Rejected
    now_us = int(time.time() * 1_000_000)
    stale_ts = now_us - 10_000_000  # 10 seconds ago
    frame_stale = DAWP2Frame.create(
        topic="darkos.control",
        payload=b"STALE_TASK",
        source_id=uuid.uuid4(),  # new peer
        target_id=tgt_id,
        recipient_exchange_pub=recipient_pub,
        sender_signing_priv=sender_priv,
        seq_num=1,
    )
    frame_stale.timestamp_us = stale_ts
    valid_stale, err_stale = detector.verify_frame(frame_stale, reference_time_us=now_us)
    assert valid_stale is False
    assert "TIMESTAMP_SKEW_EXCEEDED" in err_stale


def test_dark_mesh_router_dawp2_and_replay_integration(trust_anchor_and_identities):
    """Verify DarkMeshRouter routes DAWP2Frame, updates session telemetry, and drops replays."""
    env = trust_anchor_and_identities
    detector = ReplayDetector(max_drift_seconds=5.0)
    router = DarkMeshRouter(replay_detector=detector)

    frame = DAWP2Frame.create(
        topic="darkos.mesh.test",
        payload=b"AUTHENTICATED_ROUTER_PAYLOAD",
        source_id=uuid.uuid4(),
        target_id=uuid.uuid4(),
        recipient_exchange_pub=env["server_exch_kp"].public_bytes,
        sender_signing_priv=env["client_sign_kp"].private_bytes,
        seq_num=10,
    )

    # Route initial frame -> success
    assert router.route_message(frame, preferred_tier=0) is True
    assert router.telemetry["sent_frames"] == 1

    # Route identical frame -> dropped by replay detector
    assert router.route_message(frame, preferred_tier=0) is False
    assert router.telemetry["security_drops"] == 1
