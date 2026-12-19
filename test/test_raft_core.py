"""
Unit and Integration Tests for DarkOS Embedded Raft Consensus Core (Phase 51.1).
Validates leader election, log replication, partition truncation, snapshot compaction, and CLI.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import tempfile
from typing import Any, Dict, List

import pytest

from darkos.commands.raft import RaftCommand
from darkos.consensus.raft_engine import RaftEngine
from darkos.consensus.raft_models import (
    AppendEntriesArgs,
    AppendEntriesReply,
    RaftLogEntry,
    RaftRole,
    RaftSnapshot,
    RequestVoteArgs,
    RequestVoteReply,
)
from darkos.consensus.raft_storage import RaftLogStore


def test_raft_models_and_serialization() -> None:
    entry = RaftLogEntry(index=1, term=2, command_type="SET", data={"k": "v"})
    entry_dict = entry.to_dict()
    assert entry_dict["index"] == 1
    assert entry_dict["term"] == 2
    restored = RaftLogEntry.from_dict(entry_dict)
    assert restored.data == {"k": "v"}

    req_vote = RequestVoteArgs(term=3, candidate_id="n1", last_log_index=10, last_log_term=2)
    assert RequestVoteArgs.from_dict(req_vote.to_dict()).candidate_id == "n1"

    rep_vote = RequestVoteReply(term=3, vote_granted=True, voter_id="n2")
    assert RequestVoteReply.from_dict(rep_vote.to_dict()).vote_granted is True

    app_args = AppendEntriesArgs(term=3, leader_id="n1", prev_log_index=5, prev_log_term=2, entries=[entry], leader_commit=4)
    assert len(AppendEntriesArgs.from_dict(app_args.to_dict()).entries) == 1

    snap = RaftSnapshot(last_included_index=15, last_included_term=3, data={"state": "settled"})
    assert RaftSnapshot.from_dict(snap.to_dict()).last_included_index == 15


def test_raft_log_store_persistence_and_compaction(tmp_path: Path) -> None:
    store = RaftLogStore(tmp_path / "raft_store")
    store.set_term_and_vote(1, "node1")
    assert store.current_term == 1
    assert store.voted_for == "node1"

    entries = [
        RaftLogEntry(index=1, term=1, command_type="C1", data={"id": 1}),
        RaftLogEntry(index=2, term=1, command_type="C2", data={"id": 2}),
        RaftLogEntry(index=3, term=1, command_type="C3", data={"id": 3}),
    ]
    store.append_entries(entries)
    assert store.last_log_index == 3
    assert store.last_log_term == 1

    # Truncation test
    store.truncate_after(2)
    assert store.last_log_index == 2
    assert store.get_entry(3) is None

    # Hybrid compaction test
    store.append(RaftLogEntry(index=3, term=1, command_type="C3", data={"id": 3}))
    store.compact(last_included_index=2, last_included_term=1, data={"wave": 1})
    assert store.last_snapshot_index == 2
    assert len(store.log) == 1
    assert store.last_log_index == 3

    # Reload from disk
    reloaded = RaftLogStore(tmp_path / "raft_store")
    assert reloaded.current_term == 1
    assert reloaded.last_snapshot_index == 2
    assert reloaded.last_log_index == 3


def test_raft_election_and_quorum_transition() -> None:
    s1, s2, s3 = RaftLogStore(), RaftLogStore(), RaftLogStore()
    n1 = RaftEngine("node1", ["node2", "node3"], s1)
    n2 = RaftEngine("node2", ["node1", "node3"], s2)
    n3 = RaftEngine("node3", ["node1", "node2"], s3)

    assert n1.role == RaftRole.FOLLOWER
    vote_args = n1.start_election()
    assert n1.role == RaftRole.CANDIDATE
    assert s1.current_term == 1

    # node2 votes for node1
    reply2 = n2.handle_request_vote(vote_args)
    assert reply2.vote_granted is True
    became_leader = n1.handle_vote_reply(reply2)

    # 2 out of 3 votes -> quorum achieved!
    assert became_leader is True
    assert n1.role == RaftRole.LEADER
    assert n1.leader_id == "node1"


def test_raft_log_replication_and_commit() -> None:
    s1, s2, s3 = RaftLogStore(), RaftLogStore(), RaftLogStore()
    committed_entries: List[RaftLogEntry] = []

    n1 = RaftEngine("node1", ["node2", "node3"], s1, on_commit_cb=committed_entries.append)
    n2 = RaftEngine("node2", ["node1", "node3"], s2)
    n3 = RaftEngine("node3", ["node1", "node2"], s3)

    # Make n1 leader
    vote_args = n1.start_election()
    n1.handle_vote_reply(n2.handle_request_vote(vote_args))
    assert n1.role == RaftRole.LEADER

    # Propose new entry
    entry = n1.propose("TASK_UPDATE", {"task_id": "T-01", "status": "COMPLETED"})
    assert entry is not None and entry.index == 1
    assert n1.commit_index == 0

    # Replicate to node2
    is_snap, append_args = n1.create_append_entries("node2")
    assert not is_snap
    reply2 = n2.handle_append_entries(append_args)
    assert reply2.success is True

    # Handle reply on leader -> commits entry!
    n1.handle_append_reply(reply2)
    assert n1.commit_index == 1
    assert len(committed_entries) == 1
    assert committed_entries[0].command_type == "TASK_UPDATE"

    # Next heartbeat propagates commit to node2
    _, hb_args = n1.create_append_entries("node2")
    n2.handle_append_entries(hb_args)
    assert n2.commit_index == 1


def test_raft_partition_and_conflict_truncation() -> None:
    s1, s2 = RaftLogStore(), RaftLogStore()
    n1 = RaftEngine("node1", ["node2"], s1)
    n2 = RaftEngine("node2", ["node1"], s2)

    # Inject stale uncommitted entry in node2 at index 1, term 1
    s2.set_term_and_vote(1, "node2")
    s2.append(RaftLogEntry(index=1, term=1, command_type="OLD_STALE", data={"v": 0}))

    # Node 1 is leader in term 2 with authoritative entry at index 1
    s1.set_term_and_vote(2, "node1")
    n1.role = RaftRole.LEADER
    n1.next_index["node2"] = 1
    n1.match_index["node2"] = 0
    n1.propose("AUTHORITATIVE", {"v": 1})

    # Send append entries from leader to node2
    _, app_args = n1.create_append_entries("node2")
    reply = n2.handle_append_entries(app_args)
    assert reply.success is True
    assert s2.get_entry(1).command_type == "AUTHORITATIVE"


def test_raft_snapshot_lagging_follower_catchup() -> None:
    s1, s2 = RaftLogStore(), RaftLogStore()
    n1 = RaftEngine("node1", ["node2"], s1)
    n2 = RaftEngine("node2", ["node1"], s2)

    s1.set_term_and_vote(3, "node1")
    n1.role = RaftRole.LEADER
    n1.next_index["node2"] = 1

    # Leader has compacted up through index 20
    s1.compact(last_included_index=20, last_included_term=3, data={"wave": 5})

    # Leader prepares append entries for lagging node2
    is_snap, snap_args = n1.create_append_entries("node2")
    assert is_snap is True
    assert snap_args.last_included_index == 20

    # Follower handles snapshot
    snap_reply = n2.handle_install_snapshot(snap_args)
    assert snap_reply.success is True
    assert s2.last_snapshot_index == 20
    assert n2.commit_index == 20


def test_raft_cli_commands(tmp_path: Path) -> None:
    raft_dir = tmp_path / "raft_cli_test"
    store = RaftLogStore(raft_dir)
    store.set_term_and_vote(2, "node1")
    store.append(RaftLogEntry(index=1, term=2, command_type="CLI_TEST", data={"status": "ok"}))

    cmd = RaftCommand()

    # 1. status
    res_status = cmd.execute(argparse.Namespace(raft_action="status", dir=raft_dir, json=True))
    assert res_status == 0

    # 2. log
    res_log = cmd.execute(argparse.Namespace(raft_action="log", dir=raft_dir, limit=10, json=True))
    assert res_log == 0

    # 3. cluster
    res_cluster = cmd.execute(argparse.Namespace(raft_action="cluster", dir=raft_dir, json=True))
    assert res_cluster == 0
