"""Unit, property, and security tests for Phase 69.1 IntentAnchor (T1)."""

from __future__ import annotations

import ast
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from darkos.control.intent_anchor import (
    ANCHOR_REL_PATH,
    ANCHOR_SCHEMA_VERSION,
    IntentAnchor,
    NonGoalClause,
    RequirementClause,
    canonical_json_bytes,
    compute_anchor_hash,
    load_anchor,
    resolve_hmac_key,
    save_anchor,
    seal_anchor,
    verify_anchor,
)
from darkos.control.planner_dag import PlannerNode
from darkos.control.spec_gate import SpecDocument


def _sample_spec(**overrides) -> SpecDocument:
    kwargs = dict(
        milestone="M6",
        phase="Phase 69",
        domain="control-plane",
        intent_name="RedThreadAlignment",
        problem_statement="Seal intent anchors and verify integrity across waves.",
        acceptance_criteria=[
            "REQ-001: Seal IntentAnchor in src/darkos/control/intent_anchor.py with SHA-256 and HMAC",
            "Verify anchor_sha256 rejects tampered fields in test/test_intent_anchor.py",
        ],
        target_paths=["./src\\darkos\\control\\intent_anchor.py", "src/darkos/control/intent_anchor.py"],
        non_goals=[
            "NG-001: Do not mutate src/darkos/evolve/gate_lock.py",
        ],
        darkir_manifest='intent "RedThreadAlignment" { tier: 10 }',
        smt_verified=True,
        ambiguity_score=0.08,
    )
    kwargs.update(overrides)
    return SpecDocument(**kwargs)


def _clear_hmac_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DARKOS_ANCHOR_HMAC_KEY", raising=False)
    monkeypatch.delenv("DARKOS_GATE_LOCK_KEY", raising=False)


def test_canonical_json_key_order_invariance_and_utf8() -> None:
    a = {"z": 1, "a": {"d": "café", "b": [3, 2, 1]}, "m": True}
    b = {"m": True, "a": {"b": [3, 2, 1], "d": "café"}, "z": 1}
    assert canonical_json_bytes(a) == canonical_json_bytes(b)
    assert b"caf\xc3\xa9" in canonical_json_bytes(a)
    assert b": " not in canonical_json_bytes(a)

    with pytest.raises(ValueError):
        canonical_json_bytes({"bad": float("nan")})


def test_compute_anchor_hash_excludes_volatile_envelope_fields() -> None:
    base = {"version": "1.0", "domain": "control-plane", "spec_hash": "abc"}
    with_envelope = {
        **base,
        "anchor_id": "anc-deadbeef01234567",
        "anchor_sha256": "0" * 64,
        "hmac_sha256": "f" * 64,
    }
    assert compute_anchor_hash(base) == compute_anchor_hash(with_envelope)


def test_seal_anchor_distinct_anchor_sha256_vs_spec_hash_and_duck_typing(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_hmac_env(monkeypatch)
    intent_bytes = b"# INTENT\nSeal control-plane anchor.\n"
    source_sha = hashlib.sha256(intent_bytes).hexdigest()
    spec = _sample_spec()
    spec_hash = PlannerNode.compute_spec_hash(spec)

    anchor = seal_anchor(spec, source_intent_sha=source_sha, spec_hash=spec_hash)

    assert anchor.version == ANCHOR_SCHEMA_VERSION
    assert anchor.domain == "control-plane"
    assert anchor.spec_hash == spec_hash
    assert anchor.anchor_sha256 != anchor.spec_hash
    assert anchor.anchor_id == f"anc-{anchor.anchor_sha256[:16]}"
    assert anchor.target_paths == ("src/darkos/control/intent_anchor.py",)
    assert anchor.intent_id is None
    assert anchor.darkir_sha256 == hashlib.sha256(spec.darkir_manifest.encode("utf-8")).hexdigest()
    assert len(anchor.requirements) == 2
    assert anchor.requirements[0].req_id == "REQ-001"
    assert anchor.requirements[0].target_paths == ("src/darkos/control/intent_anchor.py",)
    assert anchor.requirements[1].req_id == "REQ-002"
    assert anchor.non_goals[0].ng_id == "NG-001"
    assert anchor.non_goals[0].forbidden_paths == ("src/darkos/evolve/gate_lock.py",)

    ok, errors = verify_anchor(anchor, current_intent_bytes=intent_bytes)
    assert ok is True
    assert errors == []

    # Colliding spec_hash == anchor_sha256 must be rejected
    colliding = replace(anchor, spec_hash=anchor.anchor_sha256)
    ok_col, errs_col = verify_anchor(colliding)
    assert ok_col is False
    assert any("spec_hash" in e for e in errs_col)


def test_source_intent_sha_matches_and_detects_post_seal_edit(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_hmac_env(monkeypatch)
    raw_intent = b"### `INTENT-069`: Red-Thread Alignment\n- Target: src/darkos/control/intent_anchor.py\n"
    spec = _sample_spec()
    anchor = seal_anchor(
        spec,
        source_intent_sha=hashlib.sha256(raw_intent).hexdigest(),
        spec_hash=PlannerNode.compute_spec_hash(spec),
        intent_id="INTENT-069",
    )

    ok, errors = verify_anchor(anchor, current_intent_bytes=raw_intent)
    assert ok is True
    assert errors == []

    edited_intent = raw_intent + b"- Sneaky extra target path\n"
    ok_edited, errors_edited = verify_anchor(anchor, current_intent_bytes=edited_intent)
    assert ok_edited is False
    assert "source_intent_sha_mismatch" in errors_edited


def test_hmac_key_resolution_and_round_trip(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_hmac_env(monkeypatch)
    assert resolve_hmac_key() is None

    monkeypatch.setenv("DARKOS_GATE_LOCK_KEY", "gate-secret")
    assert resolve_hmac_key() == b"gate-secret"

    monkeypatch.setenv("DARKOS_ANCHOR_HMAC_KEY", "anchor-secret")
    assert resolve_hmac_key() == b"anchor-secret"
    assert resolve_hmac_key(b"explicit-secret") == b"explicit-secret"

    with pytest.raises(ValueError):
        resolve_hmac_key(b"")

    spec = _sample_spec()
    spec_hash = PlannerNode.compute_spec_hash(spec)
    src_sha = hashlib.sha256(b"intent").hexdigest()

    # 1. Explicit key round-trip
    _clear_hmac_env(monkeypatch)
    a_exp = seal_anchor(spec, source_intent_sha=src_sha, spec_hash=spec_hash, hmac_key=b"explicit-k")
    assert a_exp.hmac_sha256 is not None
    assert verify_anchor(a_exp, hmac_key=b"explicit-k") == (True, [])
    # Missing key when anchor is signed -> fail closed
    ok_nokey, errs_nokey = verify_anchor(a_exp)
    assert ok_nokey is False and "hmac_key_required" in errs_nokey

    # 2. DARKOS_ANCHOR_HMAC_KEY round-trip
    monkeypatch.setenv("DARKOS_ANCHOR_HMAC_KEY", "env-anchor-k")
    a_env = seal_anchor(spec, source_intent_sha=src_sha, spec_hash=spec_hash)
    assert verify_anchor(a_env) == (True, [])
    assert verify_anchor(a_env, hmac_key=b"env-anchor-k") == (True, [])

    # 3. DARKOS_GATE_LOCK_KEY fallback round-trip
    monkeypatch.delenv("DARKOS_ANCHOR_HMAC_KEY")
    monkeypatch.setenv("DARKOS_GATE_LOCK_KEY", "env-gate-k")
    a_gate = seal_anchor(spec, source_intent_sha=src_sha, spec_hash=spec_hash)
    assert verify_anchor(a_gate) == (True, [])

    # 4. Unsigned anchor verified with a key -> fail closed
    _clear_hmac_env(monkeypatch)
    a_unsigned = seal_anchor(spec, source_intent_sha=src_sha, spec_hash=spec_hash)
    assert a_unsigned.hmac_sha256 is None
    ok_missing, errs_missing = verify_anchor(a_unsigned, hmac_key=b"some-key")
    assert ok_missing is False and "missing_hmac_sha256" in errs_missing


def test_tampered_field_source_sha_or_hmac_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """Threat Model T1: any post-seal field edit, INTENT.md edit, or HMAC tamper fails closed."""
    _clear_hmac_env(monkeypatch)
    key = b"t1-hmac-signing-key"
    raw_intent = b"# Phase 69 Intent\nDo not modify gate_lock.py\n"
    spec = _sample_spec()
    anchor = seal_anchor(
        spec,
        source_intent_sha=hashlib.sha256(raw_intent).hexdigest(),
        spec_hash=PlannerNode.compute_spec_hash(spec),
        hmac_key=key,
        intent_id="INTENT-069",
    )
    assert verify_anchor(anchor, hmac_key=key, current_intent_bytes=raw_intent) == (True, [])

    # 1. Tampered target_paths
    t_paths = replace(anchor, target_paths=(*anchor.target_paths, "src/darkos/evolve/gate_lock.py"))
    ok, errs = verify_anchor(t_paths, hmac_key=key, current_intent_bytes=raw_intent)
    assert ok is False and "anchor_sha256_mismatch" in errs and "hmac_sha256_mismatch" in errs

    # 2. Tampered non_goals (attacker deletes non-goal)
    t_ng = replace(anchor, non_goals=())
    ok, errs = verify_anchor(t_ng, hmac_key=key, current_intent_bytes=raw_intent)
    assert ok is False and "anchor_sha256_mismatch" in errs

    # 3. Tampered ambiguity_score
    t_amb = replace(anchor, ambiguity_score=0.0)
    ok, errs = verify_anchor(t_amb, hmac_key=key, current_intent_bytes=raw_intent)
    assert ok is False and "anchor_sha256_mismatch" in errs

    # 4. Attacker recomputes anchor_sha256 & anchor_id without knowing HMAC key
    forged_dict = t_paths.to_dict()
    new_sha = compute_anchor_hash(forged_dict)
    forged = replace(t_paths, anchor_sha256=new_sha, anchor_id=f"anc-{new_sha[:16]}")
    ok, errs = verify_anchor(forged, hmac_key=key, current_intent_bytes=raw_intent)
    assert ok is False and "hmac_sha256_mismatch" in errs

    # 5. Tampered source INTENT.md bytes
    ok, errs = verify_anchor(anchor, hmac_key=key, current_intent_bytes=raw_intent + b" ")
    assert ok is False and "source_intent_sha_mismatch" in errs

    # 6. Tampered HMAC hex digest
    bad_hmac = ("0" if anchor.hmac_sha256[0] != "0" else "1") + anchor.hmac_sha256[1:]
    t_hmac = replace(anchor, hmac_sha256=bad_hmac)
    ok, errs = verify_anchor(t_hmac, hmac_key=key, current_intent_bytes=raw_intent)
    assert ok is False and "hmac_sha256_mismatch" in errs


def test_atomic_save_and_load_round_trip_and_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_hmac_env(monkeypatch)
    assert load_anchor(tmp_path) is None

    spec = _sample_spec()
    anchor = seal_anchor(
        spec,
        source_intent_sha=hashlib.sha256(b"intent").hexdigest(),
        spec_hash=PlannerNode.compute_spec_hash(spec),
        hmac_key=b"disk-key",
        intent_id="INTENT-069",
    )

    replace_calls: list[tuple[Path, Path]] = []
    real_replace = os.replace

    def _spy_replace(src, dst):
        replace_calls.append((Path(src), Path(dst)))
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", _spy_replace)
    saved = save_anchor(tmp_path, anchor)

    assert saved == tmp_path / ANCHOR_REL_PATH
    assert saved.is_file()
    assert len(replace_calls) == 1
    assert replace_calls[0][0].parent == saved.parent
    assert replace_calls[0][1] == saved
    assert not list(saved.parent.glob("*.tmp"))

    loaded = load_anchor(tmp_path)
    assert loaded == anchor
    assert verify_anchor(loaded, hmac_key=b"disk-key") == (True, [])

    # Malformed JSON -> ValueError
    saved.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ValueError, match="Malformed intent anchor JSON"):
        load_anchor(tmp_path)

    # Non-object JSON root -> ValueError
    saved.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError):
        load_anchor(tmp_path)


def test_schema_version_domain_intent_id_and_path_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_hmac_env(monkeypatch)
    spec = _sample_spec(domain="control-plane")
    spec_hash = PlannerNode.compute_spec_hash(spec)
    src_sha = hashlib.sha256(b"x").hexdigest()

    # intent_id=None vs intent_id="INTENT-069"
    a_none = seal_anchor(spec, source_intent_sha=src_sha, spec_hash=spec_hash, intent_id=None)
    a_id = seal_anchor(spec, source_intent_sha=src_sha, spec_hash=spec_hash, intent_id="INTENT-069")
    assert a_none.intent_id is None
    assert IntentAnchor.from_dict(a_none.to_dict()).intent_id is None
    assert a_id.intent_id == "INTENT-069"
    assert IntentAnchor.from_dict(a_id.to_dict()).intent_id == "INTENT-069"

    # Omitted intent_id key in dict defaults cleanly to None
    d_omitted = a_none.to_dict()
    d_omitted.pop("intent_id")
    assert IntentAnchor.from_dict(d_omitted).intent_id is None

    # Schema version check in from_dict and verify_anchor
    bad_ver = {**a_id.to_dict(), "version": "2.0"}
    with pytest.raises(ValueError):
        IntentAnchor.from_dict(bad_ver)
    ok_v, errs_v = verify_anchor(replace(a_id, version="2.0"))
    assert ok_v is False and any("schema_version_mismatch" in e for e in errs_v)

    # Hyphenated domain validation in from_dict and verify_anchor
    bad_dom = {**a_id.to_dict(), "domain": "control_plane"}
    with pytest.raises(ValueError):
        IntentAnchor.from_dict(bad_dom)
    ok_d, errs_d = verify_anchor(replace(a_id, domain="control_plane"))
    assert ok_d is False and any("invalid_domain" in e for e in errs_d)

    # Duck-typed spec with underscored domain normalizes to hyphenated domain
    duck = SimpleNamespace(
        milestone="M6", phase="69.1", domain="control_plane",
        acceptance_criteria=[RequirementClause("REQ-001", "Keep leaf pure", ("./src/a.py",), True)],
        non_goals=[NonGoalClause("NG-001", "No writes outside scope", ("src/b.py",), ("secret",))],
        target_paths=["src/a.py"], smt_verified=False, ambiguity_score=0.1,
    )
    a_duck = seal_anchor(duck, source_intent_sha=src_sha, spec_hash=spec_hash, darkir_sha256="d" * 64)
    assert a_duck.domain == "control-plane"
    assert a_duck.requirements[0].target_paths == ("src/a.py",)
    assert a_duck.darkir_sha256 == "d" * 64
    assert verify_anchor(a_duck) == (True, [])

    # Unsafe paths rejected fail-closed
    for unsafe in ("../escape.py", "/abs/path.py", "C:/win/path.py", "a\x00b.py", ""):
        bad_paths = {**a_id.to_dict(), "target_paths": [unsafe]}
        with pytest.raises(ValueError):
            IntentAnchor.from_dict(bad_paths)

    # Wrong scalar types rejected fail-closed
    for field, bad_val in [
        ("smt_verified", "true"),
        ("ambiguity_score", True),
        ("ambiguity_score", float("inf")),
        ("intent_id", 123),
        ("requirements", "not-a-list"),
    ]:
        with pytest.raises(ValueError):
            IntentAnchor.from_dict({**a_id.to_dict(), field: bad_val})


def test_directory_level_forbidden_paths_and_unsafe_rejection(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_hmac_env(monkeypatch)
    spec = _sample_spec(
        non_goals=[
            "NG-001: Do not alter `.github/workflows/` or ontology/shapes/ or ./src/darkos/evolve/.",
            "NG-002: Do not call https://example.com/a/ or http://example.com/a/b.py or touch ../escape/ or a/../escape/ or /abs/path/",
        ],
    )
    anchor = seal_anchor(
        spec,
        source_intent_sha=hashlib.sha256(b"intent").hexdigest(),
        spec_hash=PlannerNode.compute_spec_hash(spec),
    )

    assert anchor.non_goals[0].ng_id == "NG-001"
    assert anchor.non_goals[0].forbidden_paths == (
        ".github/workflows",
        "ontology/shapes",
        "src/darkos/evolve",
    )
    assert anchor.non_goals[1].ng_id == "NG-002"
    assert anchor.non_goals[1].forbidden_paths == ()
    assert IntentAnchor.from_dict(anchor.to_dict()) == anchor
    assert verify_anchor(anchor) == (True, [])


def test_duck_typed_spec_requirements_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_hmac_env(monkeypatch)
    src_sha = hashlib.sha256(b"intent-reqs").hexdigest()
    spec_hash = hashlib.sha256(b"spec-reqs").hexdigest()

    # Absent acceptance_criteria falls back to requirements
    duck_absent = SimpleNamespace(
        milestone="M6",
        phase="69.1",
        domain="control-plane",
        requirements=[
            "REQ-001: Enforce sealed anchor in src/darkos/control/intent_anchor.py",
            RequirementClause("REQ-002", "Keep leaf stdlib-only", ("./src/darkos/control/intent_anchor.py",), True),
        ],
        non_goals=["Do not touch ontology/shapes/"],
        target_paths=["src/darkos/control/intent_anchor.py"],
        smt_verified=True,
        ambiguity_score=0.05,
    )
    a_absent = seal_anchor(duck_absent, source_intent_sha=src_sha, spec_hash=spec_hash)
    assert [r.req_id for r in a_absent.requirements] == ["REQ-001", "REQ-002"]
    assert a_absent.requirements[1].target_paths == ("src/darkos/control/intent_anchor.py",)
    assert a_absent.non_goals[0].forbidden_paths == ("ontology/shapes",)
    assert verify_anchor(a_absent) == (True, [])

    # Empty acceptance_criteria also falls back to requirements
    duck_empty = SimpleNamespace(
        milestone="M6",
        phase="69.1",
        domain="control-plane",
        acceptance_criteria=[],
        requirements=["REQ-010: Verify fallback when acceptance_criteria is empty in test/test_intent_anchor.py"],
        non_goals=[],
        target_paths=["src/darkos/control/intent_anchor.py"],
    )
    a_empty = seal_anchor(duck_empty, source_intent_sha=src_sha, spec_hash=spec_hash)
    assert len(a_empty.requirements) == 1
    assert a_empty.requirements[0].req_id == "REQ-010"
    assert verify_anchor(a_empty) == (True, [])


def test_intent_anchor_is_pure_stdlib_leaf() -> None:
    src = Path(__file__).resolve().parents[1] / "src" / "darkos" / "control" / "intent_anchor.py"
    tree = ast.parse(src.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("darkos")
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0
            assert not (node.module or "").startswith("darkos")
