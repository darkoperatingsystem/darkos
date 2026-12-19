"""Contract tests for the single canonical PostOffice signer (P1.4)."""

import json
from pathlib import Path
import subprocess
import sys

import pytest

from darkos.control import mgtls_pki
from darkos.control.postoffice_signing import sign_event, verify_event
from darkos.control.substrate_registry import SubstrateRegistry, SubstrateRole

SECRET = "s" * 40
PAYLOAD = '{"a": 1, "b": "x"}'


def test_sign_verify_roundtrip():
    env = sign_event(PAYLOAD, "k1", SECRET)
    assert set(env) == {"kid", "sig", "payload"} and verify_event(env, "k1", SECRET)


def test_tampered_payload_wrong_kid_wrong_secret_false():
    env = sign_event(PAYLOAD, "k1", SECRET)
    assert not verify_event({**env, "payload": PAYLOAD + " "}, "k1", SECRET)
    assert not verify_event(env, "k2", SECRET)
    assert not verify_event(env, "k1", "t" * 40)


@pytest.mark.parametrize("bad", [
    {}, {"kid": "k1"}, {"kid": "k1", "sig": 5, "payload": PAYLOAD}, {"kid": "k1", "sig": ["a"], "payload": PAYLOAD},
    {"kid": "k1", "sig": "ab", "payload": None}, {"kid": "k1", "sig": "é", "payload": PAYLOAD}, None, "str",
])
def test_malformed_envelopes_return_false(bad):
    assert verify_event(bad, "k1", SECRET) is False


def test_compat_wrappers_delegate_and_have_no_foreign_import():
    env = mgtls_pki.sign_postoffice_event(PAYLOAD, "k1", SECRET)
    assert env == sign_event(PAYLOAD, "k1", SECRET)
    assert mgtls_pki.verify_postoffice_event(env, "k1", SECRET)
    src = Path(mgtls_pki.__file__).read_text()
    assert "sys.path" not in src and "postoffice.signing" not in src


def test_raising_verifier_yields_false_without_local_fallback(monkeypatch: pytest.MonkeyPatch):
    from darkos.control import mesh_postoffice
    from darkos.control.mesh_postoffice import PostOfficeTransport

    def boom(*_a, **_k):
        raise ValueError("boom")

    t = PostOfficeTransport(signing_secret=SECRET)
    monkeypatch.setattr(mesh_postoffice, "verify_event", boom)
    import uuid
    from darkos.control.mesh_frame import DAWPFrame
    f = DAWPFrame(topic="t", source_id=uuid.uuid4(), target_id=uuid.uuid4(), causality_token=uuid.uuid4(), payload=b"p")
    assert t.verify_envelope(t.format_envelope(f)) is None


_CHILD = (
    "import sys, json; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1]);"
    "from postoffice.signing import HmacSigner, sign_event, verify_event;"
    "a = json.loads(sys.argv[2]); s = HmacSigner({a['kid']: a['secret']});"
    "print(json.dumps({'signed': json.loads(sign_event(s, a['payload'])), 'ok': bool(verify_event(s, a['env']))}))"
)


@pytest.mark.live
def test_byte_equal_with_postoffice_provider():
    prov = SubstrateRegistry.resolve_primary(SubstrateRole.DISTRIBUTED_MESH_BUS)
    if not (prov and prov.python_src_dir and prov.python_src_dir.is_dir()):
        pytest.skip("PostOffice provider python src not available")
    local = sign_event(PAYLOAD, "k1", SECRET)
    args = json.dumps({"kid": "k1", "secret": SECRET, "payload": PAYLOAD, "env": local})
    out = subprocess.run([sys.executable, "-I", "-c", _CHILD, str(prov.python_src_dir), args],
                         capture_output=True, text=True, timeout=30)
    if out.returncode != 0:
        pytest.skip(f"provider signer not importable: {out.stderr[-200:]}")
    res = json.loads(out.stdout)
    assert res["signed"]["sig"] == local["sig"] and res["signed"]["kid"] == "k1"  # provider -> local bytes equal
    assert res["ok"] is True  # provider verifies local signature
    assert verify_event(res["signed"], "k1", SECRET)  # local verifies provider signature
