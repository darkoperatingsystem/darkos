"""P0-4: a stop issued from one process must be observed by another."""

import asyncio
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from darkos.control import kill_switch as ks


def _engage_in_other_process(home: Path, token: str, reason: str) -> None:
    env = dict(os.environ, DARKOS_HOME=str(home))
    code = (
        "from darkos.control import kill_switch as ks;"
        f"ks.engage({token!r}, {reason!r})"
    )
    subprocess.run([sys.executable, "-c", code], env=env, check=True, timeout=60)


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("DARKOS_HOME", str(tmp_path))
    return tmp_path


def test_stop_from_other_process_is_observed(home):
    since = time.time() - 1
    assert ks.is_engaged("task-1", since=since) is None
    _engage_in_other_process(home, "task-1", "operator stop")
    rec = ks.is_engaged("task-1", since=since)
    assert rec is not None and rec["reason"] == "operator stop"
    assert ks.is_engaged("other-task", since=since) is None  # token scoped


def test_broadcast_matches_every_token(home):
    since = time.time() - 1
    _engage_in_other_process(home, "*", "all stop")
    assert ks.is_engaged("anything", since=since) is not None


def test_stale_sentinel_ignored_but_cleared_explicitly(home):
    ks.engage("*", "old")
    assert ks.is_engaged("x", since=time.time() + 5) is None  # predates this run
    assert ks.is_engaged("x") is not None
    assert ks.clear("*") is True
    assert ks.is_engaged("x") is None
    assert ks.clear("*") is False


def test_corrupt_sentinel_fails_closed(home):
    ks.engage("t", "r")
    for p in ks.kill_dir().iterdir():
        p.write_text("{not json")
    assert ks.is_engaged("t") is not None


def test_engage_is_atomic_no_tmp_left(home):
    ks.engage("t", "r")
    assert all(not p.name.endswith(".tmp") for p in ks.kill_dir().iterdir())


def test_swarm_cli_preempt_writes_durable_signal(home):
    import argparse
    from darkos.commands.swarm import SwarmCommand

    args = argparse.Namespace(swarm_action="preempt", causality_token="tok", reason="r", json=False)
    assert SwarmCommand().execute(args) == 0
    assert ks.is_engaged("tok") is not None


def test_swarm_race_aborted_by_other_process(home):
    from darkos.control.events import AsyncIOEventBus
    from darkos.control.swarm import SpeculativeSwarmCoordinator
    from darkos.control.swarm_workers import InProcessWorker

    async def _run():
        coord = SpeculativeSwarmCoordinator(AsyncIOEventBus())
        coord.register_worker(InProcessWorker("w1", "m", delay=5.0))
        loop = asyncio.get_running_loop()
        loop.call_later(0.3, _engage_in_other_process, home, "race-1", "stop")
        # engage blocks the loop briefly (subprocess) which is fine for the test
        start = time.time()
        res = await coord.race_synthesis("t", "race-1", timeout=8.0)
        return res, time.time() - start

    res, elapsed = asyncio.run(_run())
    assert res.winner is None
    assert "Preempted" in (res.error or "")
    assert elapsed < 6.0


def test_boot_loop_halts_when_stop_engaged_mid_run(home, tmp_path):
    from darkos.isolation import runtime as rt

    class FakeGraph:
        async def astream(self, state, config=None):
            for name in ("a", "b", "c"):
                yield {name: {"status": "running"}}

    seen = []

    def on_event(node, upd):
        seen.append(node)
        if node == "a":
            _engage_in_other_process(home, "*", "halt")

    r = rt.FactoryRuntime.__new__(rt.FactoryRuntime)
    r.target_dir = tmp_path
    r.milestone, r.active_phase, r.max_iterations = "M1", "P1", 3
    r.on_event = on_event
    r.graph = FakeGraph()
    final = asyncio.run(r.execute("do it"))
    assert seen == ["a"]
    assert final["status"] == "halted"
