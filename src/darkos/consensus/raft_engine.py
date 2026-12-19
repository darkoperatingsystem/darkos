"""
DarkOS Core Raft Consensus Protocol Engine.
Implements Leader Election, Log Replication, Quorum Commit, and Snapshot Application.
"""

from __future__ import annotations

import random
import time
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from .raft_models import (
    AppendEntriesArgs,
    AppendEntriesReply,
    InstallSnapshotArgs,
    InstallSnapshotReply,
    RaftLogEntry,
    RaftRole,
    RaftSnapshot,
    RequestVoteArgs,
    RequestVoteReply,
)
from .raft_storage import RaftLogStore


class RaftEngine:
    """Core state machine executing the Ongaro-Ousterhout Raft algorithm."""

    def __init__(
        self,
        node_id: str,
        peers: List[str],
        store: RaftLogStore,
        on_commit_cb: Optional[Callable[[RaftLogEntry], None]] = None,
    ) -> None:
        self.node_id = node_id
        self.peers = [p for p in peers if p != node_id]
        self.store = store
        self.on_commit_cb = on_commit_cb

        self.role: RaftRole = RaftRole.FOLLOWER
        self.leader_id: Optional[str] = None
        self.commit_index: int = store.last_snapshot_index
        self.last_applied: int = store.last_snapshot_index

        self.next_index: Dict[str, int] = {}
        self.match_index: Dict[str, int] = {}
        self.votes_received: Set[str] = set()

        self.last_heartbeat: float = time.time()
        self.election_timeout: float = self._random_timeout()

    def _random_timeout(self) -> float:
        return random.uniform(0.150, 0.300)

    @property
    def quorum_size(self) -> int:
        return (len(self.peers) + 1) // 2 + 1

    def start_election(self) -> RequestVoteArgs:
        self.role = RaftRole.CANDIDATE
        self.store.set_term_and_vote(self.store.current_term + 1, self.node_id)
        self.leader_id = None
        self.votes_received = {self.node_id}
        self.last_heartbeat = time.time()
        self.election_timeout = self._random_timeout()

        if len(self.votes_received) >= self.quorum_size:
            self.become_leader()

        return RequestVoteArgs(
            term=self.store.current_term,
            candidate_id=self.node_id,
            last_log_index=self.store.last_log_index,
            last_log_term=self.store.last_log_term,
        )

    def handle_request_vote(self, args: RequestVoteArgs) -> RequestVoteReply:
        if args.term > self.store.current_term:
            self.store.set_term_and_vote(args.term, None)
            self.role = RaftRole.FOLLOWER
            self.leader_id = None

        granted = False
        if args.term == self.store.current_term:
            can_vote = self.store.voted_for is None or self.store.voted_for == args.candidate_id
            log_ok = (args.last_log_term > self.store.last_log_term) or (
                args.last_log_term == self.store.last_log_term and args.last_log_index >= self.store.last_log_index
            )
            if can_vote and log_ok:
                granted = True
                self.store.set_term_and_vote(self.store.current_term, args.candidate_id)
                self.last_heartbeat = time.time()

        return RequestVoteReply(term=self.store.current_term, vote_granted=granted, voter_id=self.node_id)

    def handle_vote_reply(self, reply: RequestVoteReply) -> bool:
        if reply.term > self.store.current_term:
            self.store.set_term_and_vote(reply.term, None)
            self.role = RaftRole.FOLLOWER
            return False

        if self.role == RaftRole.CANDIDATE and reply.term == self.store.current_term and reply.vote_granted:
            self.votes_received.add(reply.voter_id)
            if len(self.votes_received) >= self.quorum_size:
                self.become_leader()
                return True
        return False

    def become_leader(self) -> None:
        self.role = RaftRole.LEADER
        self.leader_id = self.node_id
        for p in self.peers:
            self.next_index[p] = self.store.last_log_index + 1
            self.match_index[p] = 0

    def propose(self, command_type: str, data: Dict[str, Any]) -> Optional[RaftLogEntry]:
        if self.role != RaftRole.LEADER:
            return None
        entry = RaftLogEntry(
            index=self.store.last_log_index + 1,
            term=self.store.current_term,
            command_type=command_type,
            data=data,
        )
        self.store.append(entry)
        self.match_index[self.node_id] = entry.index
        if self.quorum_size == 1:
            self._advance_commit_index()
        return entry

    def create_append_entries(self, peer_id: str) -> Tuple[bool, Any]:
        if self.role != RaftRole.LEADER:
            return False, None
        p_next = self.next_index.get(peer_id, 1)
        if p_next <= self.store.last_snapshot_index and self.store.snapshot:
            return True, InstallSnapshotArgs(
                term=self.store.current_term,
                leader_id=self.node_id,
                last_included_index=self.store.snapshot.last_included_index,
                last_included_term=self.store.snapshot.last_included_term,
                snapshot_data=self.store.snapshot.data,
            )
        prev_index = p_next - 1
        prev_term = self.store.get_term(prev_index)
        entries = self.store.slice_from(p_next)
        return False, AppendEntriesArgs(
            term=self.store.current_term,
            leader_id=self.node_id,
            prev_log_index=prev_index,
            prev_log_term=prev_term,
            entries=entries,
            leader_commit=self.commit_index,
        )

    def handle_append_entries(self, args: AppendEntriesArgs) -> AppendEntriesReply:
        if args.term < self.store.current_term:
            return AppendEntriesReply(self.store.current_term, False, 0, self.node_id)

        if args.term > self.store.current_term or self.role == RaftRole.CANDIDATE:
            self.store.set_term_and_vote(args.term, None)
            self.role = RaftRole.FOLLOWER

        self.leader_id = args.leader_id
        self.last_heartbeat = time.time()

        if args.prev_log_index > self.store.last_log_index:
            return AppendEntriesReply(self.store.current_term, False, self.store.last_log_index, self.node_id)

        if args.prev_log_index > 0 and self.store.get_term(args.prev_log_index) != args.prev_log_term:
            self.store.truncate_after(args.prev_log_index - 1)
            return AppendEntriesReply(self.store.current_term, False, args.prev_log_index - 1, self.node_id)

        for entry in args.entries:
            existing = self.store.get_entry(entry.index)
            if existing and existing.term != entry.term:
                self.store.truncate_after(entry.index - 1)
                self.store.append(entry)
            elif not existing:
                self.store.append(entry)

        if args.leader_commit > self.commit_index:
            self.commit_index = min(args.leader_commit, self.store.last_log_index)
            self._apply_entries()

        return AppendEntriesReply(self.store.current_term, True, self.store.last_log_index, self.node_id)

    def handle_append_reply(self, reply: AppendEntriesReply) -> None:
        if reply.term > self.store.current_term:
            self.store.set_term_and_vote(reply.term, None)
            self.role = RaftRole.FOLLOWER
            return

        if self.role != RaftRole.LEADER or reply.term != self.store.current_term:
            return

        if reply.success:
            self.next_index[reply.node_id] = reply.match_index + 1
            self.match_index[reply.node_id] = reply.match_index
            self._advance_commit_index()
        else:
            self.next_index[reply.node_id] = max(1, self.next_index.get(reply.node_id, 1) - 1)

    def handle_install_snapshot(self, args: InstallSnapshotArgs) -> InstallSnapshotReply:
        if args.term < self.store.current_term:
            return InstallSnapshotReply(self.store.current_term, self.node_id, False)

        if args.term > self.store.current_term:
            self.store.set_term_and_vote(args.term, None)
            self.role = RaftRole.FOLLOWER

        self.leader_id = args.leader_id
        self.last_heartbeat = time.time()

        snap = RaftSnapshot(args.last_included_index, args.last_included_term, args.snapshot_data)
        self.store.restore_snapshot(snap)
        self.commit_index = max(self.commit_index, args.last_included_index)
        self.last_applied = max(self.last_applied, args.last_included_index)
        return InstallSnapshotReply(self.store.current_term, self.node_id, True)

    def _advance_commit_index(self) -> None:
        all_matches = [self.match_index.get(p, 0) for p in self.peers] + [self.store.last_log_index]
        all_matches.sort(reverse=True)
        median_n = all_matches[self.quorum_size - 1]

        if median_n > self.commit_index and self.store.get_term(median_n) == self.store.current_term:
            self.commit_index = median_n
            self._apply_entries()

    def _apply_entries(self) -> None:
        while self.last_applied < self.commit_index:
            self.last_applied += 1
            entry = self.store.get_entry(self.last_applied)
            if entry and self.on_commit_cb:
                self.on_commit_cb(entry)
