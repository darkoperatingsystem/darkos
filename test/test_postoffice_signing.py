"""Regression tests: PostOffice envelopes fail closed and have no built-in signing secret (security scan 2026-11-07)."""

import json
import uuid
from pathlib import Path

import pytest

from darkos.control.mesh_frame import DAWPFrame
from darkos.control.mesh_postoffice import PostOfficeTransport
from darkos.control.mgtls_pki import POSTOFFICE_SECRET_ENV, load_postoffice_secret


@pytest.fixture(autouse=True)
def _keystore(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    ks = tmp_path / "ks"
    monkeypatch.setenv("DARKOS_KEYSTORE_DIR", str(ks))
    monkeypatch.delenv(POSTOFFICE_SECRET_ENV, raising=False)
    return ks


def _frame() -> DAWPFrame:
    return DAWPFrame(topic="t", source_id=uuid.uuid4(), target_id=uuid.uuid4(),
                     causality_token=uuid.uuid4(), payload=b"p")


def _signed(t: PostOfficeTransport) -> dict:
    return json.loads(t.format_envelope(_frame()))


def test_no_hardcoded_default_secret_in_source():
    src = Path(__file__).resolve().parents[1] / "src" / "darkos"
    assert [p for p in src.rglob("*.py") if "darkos-postoffice-default-key" in p.read_text()] == []


def test_secret_is_generated_per_install_with_owner_only_mode(_keystore: Path):
    s1 = load_postoffice_secret()
    assert len(s1) >= 32 and load_postoffice_secret() == s1
    assert (_keystore / "postoffice.secret").stat().st_mode & 0o077 == 0


def test_secret_from_env_and_short_env_rejected(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv(POSTOFFICE_SECRET_ENV, "x" * 40)
    assert load_postoffice_secret() == "x" * 40
    monkeypatch.setenv(POSTOFFICE_SECRET_ENV, "short")
    with pytest.raises(ValueError):
        load_postoffice_secret()


def test_insecure_secret_file_refused(_keystore: Path):
    load_postoffice_secret()
    (_keystore / "postoffice.secret").chmod(0o644)
    with pytest.raises(PermissionError):
        load_postoffice_secret()


def test_construction_does_no_keystore_io(_keystore: Path):
    PostOfficeTransport()
    assert not (_keystore / "postoffice.secret").exists()


def test_signed_envelope_roundtrip():
    t = PostOfficeTransport(loopback_mode=True)
    assert t.send(_frame()) and t.receive(timeout=1.0) is not None


@pytest.mark.parametrize("strip", [("postoffice_sig",), ("postoffice_kid",), ("postoffice_sig", "postoffice_kid")])
def test_unsigned_envelope_rejected(strip):
    t = PostOfficeTransport()
    env = _signed(t)
    for k in strip:
        env.pop(k)
    assert t.verify_envelope(json.dumps(env).encode()) is None


def test_wrong_kid_and_wrong_secret_rejected(monkeypatch: pytest.MonkeyPatch):
    t = PostOfficeTransport()
    env = _signed(t)
    env["postoffice_kid"] = "attacker-kid"
    assert t.verify_envelope(json.dumps(env).encode()) is None
    forger = PostOfficeTransport(signing_secret="f" * 40)
    assert t.verify_envelope(forger.format_envelope(_frame())) is None


@pytest.mark.parametrize("raw", [b"[1,2]", b'"str"', b"\xff\xfe", b'{"postoffice_sig": 5, "postoffice_kid": "darkos-k1"}',
                                 b'{"postoffice_sig": ["a"], "postoffice_kid": "darkos-k1"}'])
def test_malformed_envelopes_rejected_without_raising(raw: bytes):
    assert PostOfficeTransport().verify_envelope(raw) is None


def test_empty_or_short_secret_file_refused(_keystore: Path):
    _keystore.mkdir(mode=0o700)
    (_keystore / "postoffice.secret").write_text("")
    (_keystore / "postoffice.secret").chmod(0o600)
    with pytest.raises(PermissionError):
        load_postoffice_secret()



def test_envelope_carries_ts_and_nonce_and_replay_rejected():
    t = PostOfficeTransport()
    raw = t.format_envelope(_frame())
    body = json.loads(raw)
    assert isinstance(body["ts"], int) and len(body["nonce"]) == 32
    assert t.verify_envelope(raw) is not None
    assert t.verify_envelope(raw) is None  # replay


def test_stale_and_future_ts_rejected(monkeypatch: pytest.MonkeyPatch):
    import time as _time
    t = PostOfficeTransport()
    now = _time.time()
    monkeypatch.setattr("darkos.mesh.mesh_postoffice.time.time", lambda: now - 1000)
    old = t.format_envelope(_frame())
    monkeypatch.undo()
    assert t.verify_envelope(old) is None
    monkeypatch.setattr("darkos.mesh.mesh_postoffice.time.time", lambda: now + 1000)
    future = t.format_envelope(_frame())
    monkeypatch.undo()
    assert t.verify_envelope(future) is None


def test_missing_or_nonint_ts_rejected():
    from darkos.control.postoffice_signing import sign_event
    t = PostOfficeTransport()
    for extra in ({}, {"ts": "1", "nonce": "n"}, {"ts": True, "nonce": "n"}, {"ts": 1.5, "nonce": "n"}):
        body = {"frame_hex": "00", **extra}
        s = sign_event(json.dumps(body, sort_keys=True), t.signing_kid, t.signing_secret)
        body.update(postoffice_sig=s["sig"], postoffice_kid=s["kid"])
        assert t.verify_envelope(json.dumps(body).encode()) is None


def test_nonce_memory_is_bounded():
    from darkos.control.postoffice_signing import ReplayGuard
    g = ReplayGuard(max_nonces=8)
    import time as _time
    for i in range(50):
        assert g.accept(int(_time.time()), f"n{i}")
    assert len(g._seen) == 8


def test_plaintext_nonloopback_refused_without_optin(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("DARKOS_ALLOW_PLAINTEXT_POSTOFFICE", raising=False)
    t = PostOfficeTransport(loopback_mode=False, port=1)
    assert t.send(_frame()) is False
    monkeypatch.setenv("DARKOS_ALLOW_PLAINTEXT_POSTOFFICE", "1")
    sent = []
    import socket
    class _S:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def sendall(self, b): sent.append(b)
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: _S())
    assert t.send(_frame()) is True and sent


def test_receive_survives_garbage_frame_in_validly_signed_envelope():
    from darkos.control.postoffice_signing import sign_event
    t = PostOfficeTransport()
    for hexv in ("deadbeef", "zz", "00" * 200):
        body = {"frame_hex": hexv, "ts": int(__import__("time").time()), "nonce": hexv + "n"}
        s = sign_event(json.dumps(body, sort_keys=True), t.signing_kid, t.signing_secret)
        body.update(postoffice_sig=s["sig"], postoffice_kid=s["kid"])
        t._queue.put(json.dumps(body, sort_keys=True).encode())
        assert t.receive(timeout=0.2) is None
