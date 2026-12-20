"""Steering fixes: finish reason, heartbeat, watch rendering."""

import argparse
import threading
import time

from darkos.commands.steer_cmd import WatchCommand, render_event
from darkos.steer import RunDir, SteeredClient


class UntilBeatsClient:
    """Stays "in flight" until it has seen `n` heartbeats (bounded), so the test does not depend
    on how many 0.1 s intervals fit into a fixed sleep on a loaded machine."""

    def __init__(self, n=2, limit_s=10.0):
        self.n, self.limit_s, self.seen, self.enough = n, limit_s, [], threading.Event()

    def on_progress(self, elapsed):
        self.seen.append(elapsed)
        if len(self.seen) >= self.n:
            self.enough.set()

    def complete(self, system_prompt, user_prompt, temperature=0.2, json_output=True, fallback=None):
        assert self.enough.wait(self.limit_s), f"saw {len(self.seen)} heartbeats in {self.limit_s}s"
        return {"files": []}


class BoomClient:
    def complete(self, *a, **k):
        time.sleep(0.15)
        raise RuntimeError("x")


def test_finish_summary_in_event(tmp_path):
    run = RunDir.create(tmp_path, "r")
    run.finish("halted", {"status": "env_error", "errors": ["DarkLang verifier not found"], "phase": "spec_gate", "report": "/p"})
    ev = [e for e in run.events() if e["kind"] == "run_finished"][0]["payload"]
    assert ev["state"] == "halted" and ev["status"] == "env_error" and ev["phase"] == "spec_gate"
    assert ev["errors"] == ["DarkLang verifier not found"]


def test_watch_renders_reason_on_final_line(tmp_path, capsys):
    run = RunDir.create(tmp_path, "r")
    run.finish("halted", {"status": "env_error", "errors": ["DarkLang verifier not found: build it"], "phase": "x"})
    args = argparse.Namespace(run=None, project=tmp_path, follow=False, since=0, as_json=False, poll=0.01)
    assert WatchCommand().execute(args) == 0
    last = capsys.readouterr().out.strip().splitlines()[-1]
    assert "env_error" in last and "DarkLang verifier not found" in last


def test_render_event_progress_line():
    ev = {"seq": 3, "ts": "2026-01-01T00:00:15.000+00:00", "actor": "factory", "kind": "llm_call_progress",
          "payload": {"elapsed_s": 45}}
    assert "45" in render_event(ev)


def test_heartbeat_emitted_while_call_in_flight(tmp_path):
    run = RunDir.create(tmp_path)
    inner = UntilBeatsClient(n=2)
    c = SteeredClient(inner, run, heartbeat_s=0.1, on_progress=inner.on_progress)
    c.complete("s", "u")
    beats = [e for e in run.events() if e["kind"] == "llm_call_progress"]
    assert len(beats) >= 2 and beats[0]["payload"]["elapsed_s"] >= 0 and "client" in beats[0]["payload"]
    assert len(inner.seen) == len(beats)
    n = len(run.events())
    time.sleep(0.3)
    assert len(run.events()) == n  # thread stopped


def test_heartbeat_stops_on_error(tmp_path):
    run = RunDir.create(tmp_path)
    c = SteeredClient(BoomClient(), run, heartbeat_s=0.05)
    try:
        c.complete("s", "u")
    except RuntimeError:
        pass
    n = len(run.events())
    time.sleep(0.2)
    assert len(run.events()) == n
