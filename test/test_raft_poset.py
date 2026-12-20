"""
DarkOS Poset State Machine Replication & Distributed Wave Locks Test Suite.
Verifies monotonic semilattice transitions, distributed lease locks, and leader failover.
"""

import time
import pytest

from darkos.consensus.raft_client import RaftClient
from darkos.consensus.raft_engine import RaftEngine
from darkos.consensus.raft_models import RaftLogEntry, RaftRole
from darkos.consensus.raft_poset_sm import PosetStateMachine
from darkos.consensus.raft_storage import RaftLogStore
from darkos.consensus.raft_wave_lock import DistributedWaveLock


def test_poset_state_machine_monotonicity():
    sm = PosetStateMachine()
    e1 = RaftLogEntry(1, 1, "TASK_UPDATE", {"task_id": "T-1", "status": "PENDING", "phase": "51.2"})
    sm.apply_entry(e1)
    assert sm.get_task("T-1")["status"] == "PENDING"

    e2 = RaftLogEntry(2, 1, "TASK_UPDATE", {"task_id": "T-1", "status": "RUNNING"})
    sm.apply_entry(e2)
    assert sm.get_task("T-1")["status"] == "RUNNING"

    e3 = RaftLogEntry(3, 1, "TASK_UPDATE", {"task_id": "T-1", "status": "COMPLETED", "result": "OK"})
    sm.apply_entry(e3)
    assert sm.get_task("T-1")["status"] == "COMPLETED"

    # Regressive update must be ignored by join-semilattice invariant
    e4 = RaftLogEntry(4, 1, "TASK_UPDATE", {"task_id": "T-1", "status": "PENDING"})
    sm.apply_entry(e4)
    assert sm.get_task("T-1")["status"] == "COMPLETED"
    assert sm.applied_index == 4


def test_poset_sm_snapshot_and_restore():
    sm1 = PosetStateMachine()
    sm1.apply_entry(RaftLogEntry(1, 1, "TASK_UPDATE", {"task_id": "T-1", "status": "COMPLETED"}))
    sm1.apply_entry(RaftLogEntry(2, 1, "WAVE_BARRIER", {"wave_id": "W-1", "status": "PASSED"}))

    snap_bytes = sm1.take_snapshot()
    assert isinstance(snap_bytes, bytes)

    sm2 = PosetStateMachine()
    sm2.restore_snapshot(snap_bytes)
    assert sm2.applied_index == 2
    assert sm2.get_task("T-1")["status"] == "COMPLETED"
    assert sm2.get_wave("W-1")["status"] == "PASSED"


def test_wave_lock_acquire_renew_release():
    sm = PosetStateMachine()
    lock = DistributedWaveLock("wave-alpha", "worker-1", sm, lease_ttl_ms=300)

    ok, token = lock.acquire()
    assert ok is True
    assert token is not None
    assert sm.is_locked("wave-alpha") is True

    # Renew lease
    assert lock.renew() is True
    assert sm.is_locked("wave-alpha") is True

    # Release lease
    assert lock.release() is True
    assert sm.is_locked("wave-alpha") is False


def test_wave_lock_contention_and_expiry():
    sm = PosetStateMachine()
    lock1 = DistributedWaveLock("wave-beta", "worker-1", sm, lease_ttl_ms=100)
    lock2 = DistributedWaveLock("wave-beta", "worker-2", sm, lease_ttl_ms=100)

    ok1, _ = lock1.acquire()
    assert ok1 is True

    # Worker 2 should fail while lease is active
    ok2, _ = lock2.acquire()
    assert ok2 is False

    # Wait for lease expiration
    time.sleep(0.12)
    assert sm.is_locked("wave-beta") is False

    # Worker 2 should now succeed
    ok2_after, _ = lock2.acquire()
    assert ok2_after is True
    assert sm.is_locked("wave-beta") is True


def _setup_3node_cluster(tmp_path):
    nodes = {}
    sms = {}
    peers = ["n1", "n2", "n3"]
    for p in peers:
        sm = PosetStateMachine()
        sms[p] = sm
        store = RaftLogStore(storage_dir=tmp_path / p)
        engine = RaftEngine(node_id=p, peers=peers, store=store, on_commit_cb=sm.apply_entry)
        nodes[p] = engine
    return nodes, sms


def test_raft_cluster_poset_replication(tmp_path):
    nodes, sms = _setup_3node_cluster(tmp_path)
    client = RaftClient(nodes)

    # Elect n1 leader
    req = nodes["n1"].start_election()
    rep2 = nodes["n2"].handle_request_vote(req)
    rep3 = nodes["n3"].handle_request_vote(req)
    nodes["n1"].handle_vote_reply(rep2)
    nodes["n1"].handle_vote_reply(rep3)
    assert nodes["n1"].role == RaftRole.LEADER

    # Propose task update and wave barrier through client
    ok = client.propose_and_commit("TASK_UPDATE", {"task_id": "T-99", "status": "RUNNING"})
    assert ok is True
    ok_wave = client.propose_and_commit("WAVE_BARRIER", {"wave_id": "W-99", "status": "BARRIER_SYNC"})
    assert ok_wave is True

    # Verify replication across cluster state machines
    for nid in ["n1", "n2", "n3"]:
        assert sms[nid].get_task("T-99")["status"] == "RUNNING"
        assert sms[nid].get_wave("W-99")["status"] == "BARRIER_SYNC"


def test_leader_failover_lock_preservation(tmp_path):
    nodes, sms = _setup_3node_cluster(tmp_path)
    client = RaftClient(nodes)

    # Elect n1
    req = nodes["n1"].start_election()
    nodes["n1"].handle_vote_reply(nodes["n2"].handle_request_vote(req))
    nodes["n1"].handle_vote_reply(nodes["n3"].handle_request_vote(req))

    # Acquire distributed wave lock through n1
    lock = DistributedWaveLock("wave-critical", "worker-main", client, lease_ttl_ms=2000)
    ok, token = lock.acquire()
    assert ok is True

    # n1 crashes; elect n2
    nodes.pop("n1")
    req2 = nodes["n2"].start_election()
    nodes["n2"].handle_vote_reply(nodes["n3"].handle_request_vote(req2))
    assert nodes["n2"].role == RaftRole.LEADER

    # n2 state machine must still preserve the active lock
    assert sms["n2"].is_locked("wave-critical") is True
    active_lock = sms["n2"].get_lock("wave-critical")
    assert active_lock["lease_token"] == token
    assert active_lock["holder_id"] == "worker-main"

    # Linearizable read from new leader. The lease is checked against wall-clock
    # time and defaults to a random 150-300 ms election timeout, which a loaded
    # host (coverage, CI VM) can use up between the election and the read. Pin a
    # generous lease so this test checks lock preservation, not scheduler speed;
    # lease expiry itself is covered by test_linearizable_read_rejects_expired_lease.
    nodes["n2"].election_timeout = 60.0
    state = client.linearizable_read(sms["n2"])
    assert "wave-critical" in state["locks"]


def test_linearizable_read_rejects_expired_lease(tmp_path):
    nodes, sms = _setup_3node_cluster(tmp_path)
    client = RaftClient(nodes)

    req = nodes["n1"].start_election()
    nodes["n1"].handle_vote_reply(nodes["n2"].handle_request_vote(req))
    assert nodes["n1"].role == RaftRole.LEADER

    # Fresh lease: read succeeds.
    nodes["n1"].election_timeout = 60.0
    client.linearizable_read(sms["n1"])

    # Lease older than the election timeout: read is refused.
    nodes["n1"].last_heartbeat = time.time() - 120.0
    with pytest.raises(TimeoutError, match="Leader lease expired"):
        client.linearizable_read(sms["n1"])

    # Without the quorum check the read is served regardless of the lease.
    state = client.linearizable_read(sms["n1"], check_quorum=False)
    assert "locks" in state
