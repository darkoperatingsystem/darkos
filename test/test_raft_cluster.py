"""
DarkOS Raft Dynamic Cluster Reconfiguration & Resilience Test Suite.
Verifies single-server changes, non-voting promotion, partitions, and gossip failure detection.
"""

import time
import pytest

from darkos.consensus.raft_client import RaftClient
from darkos.consensus.raft_engine import RaftEngine
from darkos.consensus.raft_gossip import PeerHealthStatus, RaftGossipLayer
from darkos.consensus.raft_membership import MembershipManager
from darkos.consensus.raft_models import RaftLogEntry, RaftRole
from darkos.consensus.raft_poset_sm import PosetStateMachine
from darkos.consensus.raft_storage import RaftLogStore


def _create_cluster_node(node_id: str, peers: list[str], tmp_path):
    sm = PosetStateMachine()
    store = RaftLogStore(storage_dir=tmp_path / node_id)
    engine = RaftEngine(node_id=node_id, peers=peers, store=store, on_commit_cb=sm.apply_entry)
    mgr = MembershipManager(engine, initial_peers=peers)
    return engine, sm, mgr


def test_dynamic_cluster_expansion_and_promotion(tmp_path):
    peers = ["n1", "n2", "n3"]
    nodes, sms, mgrs = {}, {}, {}
    for p in peers:
        e, s, m = _create_cluster_node(p, peers, tmp_path)
        nodes[p], sms[p], mgrs[p] = e, s, m

    # Elect n1 as leader
    vote_args = nodes["n1"].start_election()
    nodes["n1"].handle_vote_reply(nodes["n2"].handle_request_vote(vote_args))
    nodes["n1"].handle_vote_reply(nodes["n3"].handle_request_vote(vote_args))
    assert nodes["n1"].role == RaftRole.LEADER

    client = RaftClient(nodes)
    # Commit initial tasks
    client.propose_and_commit("TASK_UPDATE", {"task_id": "T1", "status": "COMPLETED"})

    # Provision n4 as non-voting member
    e4, s4, m4 = _create_cluster_node("n4", peers, tmp_path)
    nodes["n4"], sms["n4"], mgrs["n4"] = e4, s4, m4
    assert mgrs["n1"].add_node("n4", non_voting=True) is True
    assert "n4" in mgrs["n1"].non_voting_members

    # Sync n4 log from leader
    is_snap, append_args = nodes["n1"].create_append_entries("n4")
    rep4 = nodes["n4"].handle_append_entries(append_args)
    nodes["n1"].handle_append_reply(rep4)
    assert nodes["n4"].store.last_log_index == nodes["n1"].store.last_log_index

    # Promote n4 to voting member
    assert mgrs["n1"].promote_node("n4") is True
    # Drive commit of promotion entry
    promote_entry = nodes["n1"].store.get_entry(nodes["n1"].store.last_log_index)
    assert promote_entry.command_type == "CONFIG_PROMOTE_NODE"

    # Replicate and commit promotion entry across cluster
    for pid in ["n2", "n3", "n4"]:
        _, args = nodes["n1"].create_append_entries(pid)
        rep = nodes[pid].handle_append_entries(args)
        nodes["n1"].handle_append_reply(rep)
        mgrs[pid].apply_config_entry(promote_entry)
    mgrs["n1"].apply_config_entry(promote_entry)

    cfg = mgrs["n1"].get_cluster_configuration()
    assert "n4" in cfg["voting_members"]
    assert cfg["quorum_size"] == 3  # 4 voting nodes -> quorum 3


def test_graceful_node_departure(tmp_path):
    peers = ["n1", "n2", "n3", "n4"]
    nodes, sms, mgrs = {}, {}, {}
    for p in peers:
        e, s, m = _create_cluster_node(p, peers, tmp_path)
        nodes[p], sms[p], mgrs[p] = e, s, m

    # Elect n1
    vote_args = nodes["n1"].start_election()
    nodes["n1"].handle_vote_reply(nodes["n2"].handle_request_vote(vote_args))
    nodes["n1"].handle_vote_reply(nodes["n3"].handle_request_vote(vote_args))

    # Remove n4 from cluster
    assert mgrs["n1"].remove_node("n4") is True
    rm_entry = nodes["n1"].store.get_entry(nodes["n1"].store.last_log_index)
    assert rm_entry.command_type == "CONFIG_REMOVE_NODE"

    # Apply configuration change
    for pid in ["n1", "n2", "n3"]:
        mgrs[pid].apply_config_entry(rm_entry)

    cfg = mgrs["n1"].get_cluster_configuration()
    assert "n4" not in cfg["voting_members"]
    assert cfg["quorum_size"] == 2  # 3 voting nodes -> quorum 2


def test_network_partition_resilience(tmp_path):
    all_nodes = ["n1", "n2", "n3", "n4", "n5"]
    nodes, sms = {}, {}
    for p in all_nodes:
        store = RaftLogStore(storage_dir=tmp_path / p)
        sm = PosetStateMachine()
        nodes[p] = RaftEngine(p, all_nodes, store, on_commit_cb=sm.apply_entry)
        sms[p] = sm

    # Elect n1 leader across all 5 nodes
    req = nodes["n1"].start_election()
    for p in ["n2", "n3", "n4", "n5"]:
        nodes["n1"].handle_vote_reply(nodes[p].handle_request_vote(req))
    assert nodes["n1"].role == RaftRole.LEADER

    # Partition: Majority = {n1, n2, n3}, Minority = {n4, n5}
    # Minority nodes attempt election but fail to achieve quorum (2/5 < 3)
    req4 = nodes["n4"].start_election()
    nodes["n4"].handle_vote_reply(nodes["n5"].handle_request_vote(req4))
    assert nodes["n4"].role != RaftRole.LEADER  # Candidate cannot win

    # Majority partition commits entry successfully
    entry = nodes["n1"].propose("TASK_UPDATE", {"task_id": "T-MAJ", "status": "COMPLETED"})
    for p in ["n2", "n3"]:
        _, args = nodes["n1"].create_append_entries(p)
        rep = nodes[p].handle_append_entries(args)
        nodes["n1"].handle_append_reply(rep)
    assert nodes["n1"].commit_index == entry.index

    # Minority state machines remain unpolluted
    assert sms["n4"].get_task("T-MAJ") is None
    assert sms["n5"].get_task("T-MAJ") is None


def test_gossip_health_failure_detector():
    peers = ["node-2", "node-3"]
    gossip = RaftGossipLayer(local_node_id="node-1", peers=peers, suspicion_timeout=0.1, dead_timeout=0.25)

    assert gossip.check_health()["node-2"] == PeerHealthStatus.ALIVE

    # Simulate node-2 going silent
    time.sleep(0.12)
    health = gossip.check_health()
    assert health["node-2"] == PeerHealthStatus.SUSPECT
    assert "node-2" in gossip.get_unhealthy_peers()

    # Node-2 remains silent beyond dead timeout
    time.sleep(0.15)
    health_dead = gossip.check_health()
    assert health_dead["node-2"] == PeerHealthStatus.DEAD

    # Node-2 sends heartbeat and recovers
    gossip.record_heartbeat("node-2")
    assert gossip.check_health()["node-2"] == PeerHealthStatus.ALIVE
