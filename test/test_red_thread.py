"""Tests for Phase 69.2 RedThreadLedger, trailers, and observer (T2)."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from darkos.control.intent_anchor import seal_anchor
from darkos.control.red_thread import (
    GENESIS_HASH, LEDGER_REL_PATH, STAGES, RedThreadLedger, RedThreadObserver, format_red_thread_trailers,
)


@pytest.fixture
def anchor():
    spec = SimpleNamespace(domain="foundational", ambiguity_score=0.1, milestone="M69", phase="69.2",
                           acceptance_criteria=["REQ-001: must create src/a/b.py and return 0", "REQ-002: verify exit code == 0"],
                           non_goals=["NG-001: no edits to docs/x.md"], target_paths=["src/a/b.py"])
    return seal_anchor(spec, source_intent_sha="a" * 64, spec_hash="b" * 64)


def _append(led, anchor, stage="spec_gate", status="aligned", reqs=("REQ-001",)):
    return led.append(anchor_id=anchor.anchor_id, spec_hash=anchor.spec_hash, stage=stage, status=status, req_ids=reqs)


def test_chain_links_and_genesis(tmp_path, anchor):
    led = RedThreadLedger(tmp_path, "run-1")
    assert led.tip_sha256() == GENESIS_HASH and led.verify_chain() == (True, [])
    e0, e1 = _append(led, anchor), _append(led, anchor, "planner_dag")
    assert (e0.seq, e1.seq) == (0, 1)
    assert e0.prev_event_sha256 == GENESIS_HASH and e1.prev_event_sha256 == e0.event_sha256
    assert led.tip_sha256() == e1.event_sha256 and led.verify_chain(e1.event_sha256[:16])[0]


def test_all_eight_stages_accepted(tmp_path, anchor):
    led = RedThreadLedger(tmp_path, "r")
    for s in STAGES:
        _append(led, anchor, s)
    assert [e.stage for e in led.trace()] == list(STAGES) and led.verify_chain()[0]


def test_invalid_stage_status_rejected(tmp_path, anchor):
    led = RedThreadLedger(tmp_path, "r")
    with pytest.raises(ValueError):
        _append(led, anchor, "bogus")
    with pytest.raises(ValueError):
        _append(led, anchor, status="bogus")


def test_verify_chain_detects_edit_deletion_and_tail_truncation(tmp_path, anchor):
    led = RedThreadLedger(tmp_path, "r")
    for s in STAGES[:4]:
        _append(led, anchor, s)
    tip = led.tip_sha256()
    path = tmp_path / LEDGER_REL_PATH
    orig = path.read_text().splitlines()
    # edit
    d = json.loads(orig[1]); d["status"] = "halted"
    path.write_text("\n".join([orig[0], json.dumps(d), *orig[2:]]) + "\n")
    ok, errs = led.verify_chain(tip)
    assert not ok and any(e.startswith("event_hash_mismatch:1") for e in errs)
    # middle deletion
    path.write_text("\n".join([orig[0], orig[2], orig[3]]) + "\n")
    assert not led.verify_chain()[0]
    # tail truncation: chain valid on its own, caught only by pinned tip
    path.write_text("\n".join(orig[:3]) + "\n")
    assert led.verify_chain()[0]
    ok, errs = led.verify_chain(expected_tip=tip[:16])
    assert not ok and "tip_mismatch" in errs


def test_corrupt_ledger_blocks_append_and_garbage_reported(tmp_path, anchor):
    led = RedThreadLedger(tmp_path, "r")
    _append(led, anchor)
    with open(tmp_path / LEDGER_REL_PATH, "a") as fh:
        fh.write("not json\n")
    assert not led.verify_chain()[0]
    with pytest.raises(ValueError):
        _append(led, anchor)


def test_trace_filter_and_coverage_summary(tmp_path, anchor):
    led = RedThreadLedger(tmp_path, "r")
    _append(led, anchor, "spec_gate", reqs=("REQ-001", "REQ-002"))
    _append(led, anchor, "test_synth", "drifting", reqs=("REQ-001",))
    assert len(led.trace("REQ-001")) == 2 and len(led.trace("REQ-002")) == 1 and led.trace("REQ-999") == []
    cov = led.coverage_summary(anchor)
    assert cov["per_req_stages"] == {"REQ-001": ["spec_gate", "test_synth"], "REQ-002": ["spec_gate"]}
    assert cov["uncovered_req_ids"] == [] and cov["latest_status"] == "drifting" and cov["worst_status"] == "drifting"
    assert RedThreadLedger(tmp_path / "empty", "r").coverage_summary(anchor)["uncovered_req_ids"] == ["REQ-001", "REQ-002"]


def test_trailer_format(anchor):
    out = format_red_thread_trailers(anchor.anchor_id, "f" * 32, ["REQ-001", "REQ-002"], "aligned", "7d2e8b19c4a0f31e99")
    assert out.splitlines() == [f"DarkOS-Anchor-ID: {anchor.anchor_id}", f"DarkOS-Spec-Hash: {'f' * 32}", "DarkOS-Reqs: REQ-001,REQ-002",
                                "DarkOS-Alignment: aligned", "DarkOS-Ledger-Tip: 7d2e8b19c4a0f31e"]


@pytest.mark.parametrize("bad", ["a\nSigned-off-by: x", "a\r\nb", "a\x00b", "é", "", " lead", "a;b"])
def test_trailer_formatter_blocks_newline_injection(bad):
    with pytest.raises(ValueError):
        format_red_thread_trailers("anc-1", "h", ["REQ-001"], bad, "t")
    with pytest.raises(ValueError):
        format_red_thread_trailers("anc-1", "h", [bad], "aligned", "t")
    with pytest.raises(ValueError):
        format_red_thread_trailers(bad, "h", [], "aligned", "t")


def test_observer_maps_pipeline_nodes_and_forwards(tmp_path, anchor):
    seen = []
    led = RedThreadLedger(tmp_path, "r")
    obs = RedThreadObserver(led, anchor, downstream=lambda n, p: seen.append(n))
    obs("spec_gate", {"ambiguity_score": 0.1})
    obs("worktree_swarm", {"wave": 0})
    obs("release_packager", {"errors": ["x"]})
    obs("unknown_node", {})
    evs = led.trace()
    assert [e.stage for e in evs] == ["spec_gate", "worktree_wave", "release_commit"]
    assert [e.status for e in evs] == ["aligned", "aligned", "halted"]
    assert evs[0].req_ids == ("REQ-001", "REQ-002") and seen == ["spec_gate", "worktree_swarm", "release_packager", "unknown_node"]
    assert led.verify_chain()[0]


def test_observer_runtime_loop_mapping(tmp_path, anchor):
    led = RedThreadLedger(tmp_path, "r")
    RedThreadObserver(led, anchor)("line_lead", {"iteration": 2})
    (ev,) = led.trace()
    assert ev.stage == "worktree_wave" and ev.metrics["mode"] == "runtime_loop" and ev.metrics["node"] == "line_lead"


def test_non_finite_metrics_rejected(tmp_path, anchor):
    with pytest.raises(ValueError):
        RedThreadLedger(tmp_path, "r").append(anchor_id="a", spec_hash="h", stage="spec_gate", status="aligned", metrics={"x": float("nan")})
