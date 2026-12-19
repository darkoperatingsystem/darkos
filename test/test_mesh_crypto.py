"""
End-to-End Multi-Node Swarm Adversarial Security & Performance Test Suite.
Validates zero plaintext leakage, tamper rejection, anti-replay, forged identity rejection,
stratum privilege boundaries, and microsecond benchmarks.
"""

from collections import Counter
from datetime import datetime, timedelta, timezone
import math
import time
import uuid

import pytest
from darkos.control.mesh import DarkMeshRouter
from darkos.crypto.cipher import AEADCipherError
from darkos.crypto.gateway import SecurityGateway
from darkos.crypto.handshake import (
    HandshakeError,
    MutualAuthHandshake,
    StratumPrivilegeError,
)
from darkos.crypto.identity import ComponentPKIEngine
from darkos.crypto.models import KeyType, TrustAnchor
from darkos.crypto.paseto import PasetoTokenEngine
from darkos.crypto.replay import ReplayDetector
from darkos.crypto.wire import DAWP2Frame, WireSecurityError


def calc_shannon_entropy(data: bytes) -> float:
    """Calculate Shannon entropy for a byte sequence."""
    if not data:
        return 0.0
    counts = Counter(data)
    n = len(data)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def _cid(cid_id: str, stratum: int, s_kp, e_kp, issuer_kp, anchor_id: str, caps=None):
    return ComponentPKIEngine.create_cid(
        component_id=cid_id,
        name=cid_id,
        domain="darkos.mesh",
        stratum=stratum,
        signing_keypair=s_kp,
        exchange_keypair=e_kp,
        issuer_keypair=issuer_kp,
        issuer_id=anchor_id,
        capabilities=caps or ["CAP-CRYPTO-MESH"],
    )


@pytest.fixture
def mesh_env():
    """Harness providing LineLead (stratum 2) and SafetyOfficer (stratum 1) nodes."""
    root_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    anchor = TrustAnchor("root-0", "Root", root_kp.public_hex(), datetime.now(timezone.utc).isoformat())
    ll_s, ll_e = ComponentPKIEngine.generate_keypair(KeyType.ED25519), ComponentPKIEngine.generate_keypair(KeyType.X25519)
    so_s, so_e = ComponentPKIEngine.generate_keypair(KeyType.ED25519), ComponentPKIEngine.generate_keypair(KeyType.X25519)
    return {
        "anchor": anchor,
        "root_kp": root_kp,
        "ll_cid": _cid("linelead", 2, ll_s, ll_e, root_kp, anchor.root_id, ["CAP-SWARM-SPECULATIVE"]),
        "ll_sign": ll_s,
        "ll_exch": ll_e,
        "so_cid": _cid("safetyofficer", 1, so_s, so_e, root_kp, anchor.root_id),
        "so_sign": so_s,
        "so_exch": so_e,
    }


def test_e2e_eavesdropping_prevention(mesh_env):
    """Attack 1: Passive sniffing on wire/mailbox asserts zero plaintext leakage."""
    env = mesh_env
    secret, cmd, tag = "sk-secret-key-production-001", "execute_privileged_kernel()", "EVIDENCE_PROOF_99"
    payload = f'{{"k": "{secret}", "c": "{cmd}"}}'.encode()
    evidence = {"claim": "UNMODIFIED", "token": tag}

    frame = DAWP2Frame.create(
        topic="mesh.control",
        payload=payload,
        source_id=uuid.uuid4(),
        target_id=uuid.uuid4(),
        recipient_exchange_pub=env["so_exch"].public_bytes,
        sender_signing_priv=env["ll_sign"].private_bytes,
        toulmin_evidence=evidence,
        seq_num=1,
    )
    wire = frame.pack()
    assert secret.encode() not in wire and cmd.encode() not in wire and tag.encode() not in wire
    assert calc_shannon_entropy(frame.ciphertext) > 6.5

    unpacked = DAWP2Frame.unpack(wire)
    assert unpacked.verify_signature(env["ll_sign"].public_bytes)
    dec_p, dec_e = unpacked.decrypt(env["so_exch"].private_bytes)
    assert dec_p == payload and dec_e == evidence


def test_e2e_tamper_detection(mesh_env):
    """Attack 2: Active bit-flip tampering is caught fail-closed by MAC & signature."""
    env = mesh_env
    frame = DAWP2Frame.create(
        topic="mesh.tamper",
        payload=b"immutable_baseline",
        source_id=uuid.uuid4(),
        target_id=uuid.uuid4(),
        recipient_exchange_pub=env["so_exch"].public_bytes,
        sender_signing_priv=env["ll_sign"].private_bytes,
        seq_num=1,
    )
    wire = bytearray(frame.pack())

    # 1. Flip bit in ciphertext body -> MAC tag error
    t_body = bytearray(wire)
    t_body[180] ^= 0x01
    with pytest.raises((WireSecurityError, AEADCipherError)):
        DAWP2Frame.unpack(bytes(t_body)).decrypt(env["so_exch"].private_bytes)

    # 2. Corrupt origin signature -> Verification failure
    t_sig = bytearray(wire)
    t_sig[-5] ^= 0xFF
    assert not DAWP2Frame.unpack(bytes(t_sig)).verify_signature(env["ll_sign"].public_bytes)

    # 3. Corrupt magic header -> WireSecurityError
    t_hdr = bytearray(wire)
    t_hdr[0] = 0x00
    with pytest.raises(WireSecurityError):
        DAWP2Frame.unpack(bytes(t_hdr))


def test_e2e_replay_attack_prevention(mesh_env):
    """Attack 3: Replayed packets or stale causality tokens are rejected by mesh router."""
    env = mesh_env
    router = DarkMeshRouter(replay_detector=ReplayDetector(max_drift_seconds=5.0, capacity=1024))
    frame1 = DAWP2Frame.create(
        topic="mesh.sync",
        payload=b"seq_tick_1",
        source_id=uuid.uuid4(),
        target_id=uuid.uuid4(),
        recipient_exchange_pub=env["so_exch"].public_bytes,
        sender_signing_priv=env["ll_sign"].private_bytes,
        seq_num=1,
    )
    assert router.route_message(frame1) is True
    assert router.route_message(frame1) is False  # Replay drop
    assert router.telemetry["security_drops"] >= 1

    stale = DAWP2Frame.create(
        topic="mesh.sync",
        payload=b"stale_seq_tick",
        source_id=frame1.source_id,
        target_id=frame1.target_id,
        recipient_exchange_pub=env["so_exch"].public_bytes,
        sender_signing_priv=env["ll_sign"].private_bytes,
        seq_num=1,
    )
    assert router.route_message(stale) is False


def test_e2e_forged_identity_rejection(mesh_env):
    """Attack 4: Unanchored or forged credentials are authenticated fail-closed."""
    env = mesh_env
    r_s, r_e = ComponentPKIEngine.generate_keypair(KeyType.ED25519), ComponentPKIEngine.generate_keypair(KeyType.X25519)
    rogue_cid = _cid("rogue", 3, r_s, r_e, r_s, "untrusted-root")
    hello, _ = MutualAuthHandshake.initiate_client(rogue_cid, r_s.private_bytes)
    with pytest.raises(HandshakeError):
        MutualAuthHandshake.process_client_hello(
            hello=hello,
            server_cid=env["so_cid"],
            server_signing_priv=env["so_sign"].private_bytes,
            trust_anchor=env["anchor"],
        )


def test_e2e_stratum_privilege_enforcement(mesh_env):
    """Attack 5: Lower-stratum agents cannot invoke higher-stratum endpoints."""
    env = mesh_env
    hello, _ = MutualAuthHandshake.initiate_client(env["ll_cid"], env["ll_sign"].private_bytes)
    with pytest.raises(StratumPrivilegeError):
        MutualAuthHandshake.process_client_hello(
            hello=hello,
            server_cid=env["so_cid"],
            server_signing_priv=env["so_sign"].private_bytes,
            trust_anchor=env["anchor"],
            max_stratum=1,
        )

    # Gateway level: PASETO bearer authorization verifies capabilities & stratum
    gw = SecurityGateway(signing_pub_bytes=env["ll_sign"].public_bytes)
    claims = {
        "sub": "linelead",
        "stratum": 3,
        "capabilities": ["CAP-SWARM-SPECULATIVE"],
        "exp": (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat(),
    }
    token = PasetoTokenEngine.mint_public(claims, env["ll_sign"].private_bytes)
    status, body = gw.handle_http_headers(
        {"Authorization": f"Bearer {token}"},
        required_capability="CAP-CRYPTO-MESH",
    )
    assert status == 403 and "missing required capability" in body["detail"].lower()


def test_mesh_crypto_performance_benchmark(mesh_env):
    """Task 49.5-02: Microsecond latency benchmark across wire & handshake."""
    env = mesh_env
    rounds = 100

    # 1. Benchmark DAWP-2 frame roundtrip
    start = time.perf_counter()
    for seq in range(1, rounds + 1):
        f = DAWP2Frame.create(
            topic="bench",
            payload=b"x" * 128,
            source_id=uuid.uuid4(),
            target_id=uuid.uuid4(),
            recipient_exchange_pub=env["so_exch"].public_bytes,
            sender_signing_priv=env["ll_sign"].private_bytes,
            seq_num=seq,
        )
        dec_p, _ = DAWP2Frame.unpack(f.pack()).decrypt(env["so_exch"].private_bytes)
        assert len(dec_p) == 128
    assert ((time.perf_counter() - start) / rounds) * 1_000_000 < 3000.0

    # 2. Benchmark 3-way MutualAuthHandshake
    start = time.perf_counter()
    h_rounds = 30
    for _ in range(h_rounds):
        hello, c_sess = MutualAuthHandshake.initiate_client(env["ll_cid"], env["ll_sign"].private_bytes)
        chal, s_sess = MutualAuthHandshake.process_client_hello(
            hello, env["so_cid"], env["so_sign"].private_bytes, env["anchor"]
        )
        auth, c_ctx = c_sess.process_server_challenge(chal, env["anchor"])
        s_ctx = s_sess.complete(auth)
        assert c_ctx.session_id == s_ctx.session_id
    assert ((time.perf_counter() - start) / h_rounds) * 1000.0 < 25.0
