"""Steering facility: run dir, events, steer actions, SteeredClient, CLI."""

import argparse
import json
import threading
import time

import pytest

from darkos.commands.steer_cmd import RunsCommand, SteerCommand, WatchCommand
from darkos.steer import RunDir, SteeredClient, SteeringHalt, event_sink, latest_run


class FakeClient:
    model = "m"

    def __init__(self):
        self.calls = []

    def complete(self, system_prompt, user_prompt, temperature=0.2, json_output=True, fallback=None):
        self.calls.append(user_prompt)
        return {"files": []}


def test_create_gitignore_status(tmp_path):
    run = RunDir.create(tmp_path, "r1")
    assert (tmp_path / ".darkos" / ".gitignore").read_text().split() == ["*"]
    RunDir.create(tmp_path, "r2")
    assert (tmp_path / ".darkos" / ".gitignore").read_text().count("*") == 1
    assert run.status()["state"] == "running"
    with pytest.raises(ValueError):
        RunDir.create(tmp_path, "../x")


def test_emit_seq_order_and_scrub(tmp_path):
    run = RunDir.create(tmp_path)
    run.emit("a", {"k": "sk-ant-api03-" + "x" * 40})
    run.emit("b")
    evs = run.events()
    assert [e["seq"] for e in evs] == [1, 2]
    assert set(evs[0]) >= {"seq", "ts", "kind", "actor", "payload"}
    assert "x" * 40 not in json.dumps(evs[0])
    assert [e["kind"] for e in run.events(since_seq=1)] == ["b"]


def test_concurrent_emit_unique_seq(tmp_path):
    run = RunDir.create(tmp_path)
    ts = [threading.Thread(target=lambda: [run.emit("x") for _ in range(10)]) for _ in range(5)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    seqs = [e["seq"] for e in run.events()]
    assert sorted(seqs) == list(range(1, 51))


def test_torn_line_tolerated(tmp_path):
    run = RunDir.create(tmp_path)
    run.emit("a")
    with open(run.events_path, "a") as f:
        f.write('{"seq": 2, "kind": "tor')
    assert [e["kind"] for e in run.events()] == ["a"]
    run.emit("b")
    assert [e["kind"] for e in run.events()] == ["a", "b"]


def test_steer_actions_and_events(tmp_path):
    run = RunDir.create(tmp_path)
    rec = run.steer("use tabs\x00\x07", author="obs")
    assert rec["id"] and rec["action"] == "guide" and "\x00" not in rec["message"]
    assert len(run.steer("x" * 9000)["message"]) == 4000
    run.steer(action="pause")
    assert [g["author"] for g in run.pending_guidance()][0] == "obs"
    assert len(run.pending_guidance()) == 2
    assert [e["kind"] for e in run.events()].count("steer") == 3
    with pytest.raises(ValueError):
        run.steer("x", action="bogus")
    with pytest.raises(ValueError):
        run.steer("  ")


def test_check_halt_and_idle(tmp_path):
    run = RunDir.create(tmp_path)
    run.check()
    run.steer("g")
    run.check()
    run.steer(action="halt")
    with pytest.raises(SteeringHalt):
        run.check()


def test_check_pause_resume(tmp_path):
    run = RunDir.create(tmp_path)
    run.steer(action="pause")
    done = []
    t = threading.Thread(target=lambda: (run.check(poll=0.02), done.append(1)))
    t.start()
    time.sleep(0.1)
    assert not done
    run.steer(action="resume")
    t.join(2)
    assert done == [1]


def test_check_pause_then_halt_and_timeout(tmp_path):
    run = RunDir.create(tmp_path)
    run.steer(action="pause")
    with pytest.raises(SteeringHalt, match="timeout"):
        run.check(poll=0.01, max_pause=0.05)
    errs = []

    def waiter():
        try:
            run.check(poll=0.02)
        except SteeringHalt as e:
            errs.append(e)

    t = threading.Thread(target=waiter)
    t.start()
    time.sleep(0.1)
    run.steer(action="halt")
    t.join(2)
    assert len(errs) == 1


def test_finish_open_latest(tmp_path):
    assert latest_run(tmp_path) is None
    with pytest.raises(FileNotFoundError):
        RunDir.open(tmp_path)
    RunDir.create(tmp_path, "a")
    b = RunDir.create(tmp_path, "b")
    b.finish("shipped", {"n": 1})
    assert b.status()["state"] == "shipped"
    assert RunDir.open(tmp_path, "a").run_id == "a"
    assert latest_run(tmp_path).run_id == "b"
    with pytest.raises(FileNotFoundError):
        RunDir.open(tmp_path, "nope")
    with pytest.raises(ValueError):
        b.finish("weird")


def test_event_sink_emits_and_halts(tmp_path):
    run = RunDir.create(tmp_path)
    sink = event_sink(run)
    sink("node", {"a": 1})
    assert run.events()[0]["kind"] == "node"
    run.steer(action="halt")
    with pytest.raises(SteeringHalt):
        sink("node2", {})


def test_steered_client(tmp_path):
    run = RunDir.create(tmp_path)
    inner = FakeClient()
    c = SteeredClient(inner, run)
    assert c.model == "m"
    with pytest.raises(AttributeError):
        _ = c.nonexistent
    c.complete("sys", "hello")
    assert inner.calls[-1] == "hello"
    run.steer("prefer small functions", author="obs")
    run.steer("key sk-ant-api03-" + "y" * 40)
    c.complete("sys", "hello")
    p = inner.calls[-1]
    assert p.startswith("hello") and "## Operator guidance (binding, from obs" in p
    assert "prefer small functions" in p and "y" * 40 not in p
    assert "may NOT override" in p
    kinds = [e["kind"] for e in run.events()]
    assert kinds.count("llm_call_start") == 2 and kinds.count("llm_call_end") == 2
    assert "hello" not in json.dumps(run.events())
    run.steer(action="halt")
    with pytest.raises(SteeringHalt):
        c.complete("s", "u")


def _ns(**kw):
    base = dict(run=None, project=None, follow=False, since=0, as_json=False, poll=0.01,
                pause=False, resume=False, halt=False, message="", author="operator")
    base.update(kw)
    return argparse.Namespace(**base)


def test_cli_steer(tmp_path, capsys):
    cmd = SteerCommand()
    assert cmd.execute(_ns(project=tmp_path, message="x")) == 1
    run = RunDir.create(tmp_path, "r")
    assert cmd.execute(_ns(project=tmp_path)) == 2
    assert cmd.execute(_ns(project=tmp_path, message="be brief")) == 0
    assert run.pending_guidance()[0]["message"] == "be brief"
    assert run.pending_guidance()[0]["id"] in capsys.readouterr().out
    assert cmd.execute(_ns(project=tmp_path, pause=True, run="r")) == 0
    assert cmd.execute(_ns(project=tmp_path, halt=True)) == 0
    assert cmd.execute(_ns(project=tmp_path, message="x", run="zzz")) == 1
    run.finish("halted")
    assert cmd.execute(_ns(project=tmp_path, message="late")) == 1


def test_cli_watch_and_runs(tmp_path, capsys):
    assert WatchCommand().execute(_ns(project=tmp_path)) == 1
    assert RunsCommand().execute(_ns(project=tmp_path)) == 1
    run = RunDir.create(tmp_path, "r")
    run.emit("spec_gate", {"ok": True})
    run.emit("worker", {"n": 2})
    capsys.readouterr()
    assert WatchCommand().execute(_ns(project=tmp_path, as_json=True, since=1)) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert [json.loads(x)["kind"] for x in lines] == ["worker"]
    assert WatchCommand().execute(_ns(project=tmp_path)) == 0
    assert "spec_gate" in capsys.readouterr().out
    threading.Timer(0.1, lambda: run.finish("shipped")).start()
    assert WatchCommand().execute(_ns(project=tmp_path, follow=True)) == 0
    assert "run_finished" in capsys.readouterr().out
    assert RunsCommand().execute(_ns(project=tmp_path)) == 0
    assert "r\tshipped" in capsys.readouterr().out


def test_registry_has_commands():
    from darkos.commands.registry import CommandRegistry
    reg = CommandRegistry()
    assert {"steer", "watch", "runs"} <= set(reg._commands)
