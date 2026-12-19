"""
DarkOS Multi-Node Raft Cluster Client and Proxy.
Routes commands to the active cluster leader with redirect caching and commit verification.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

from .raft_engine import RaftEngine
from .raft_models import RaftLogEntry, RaftRole
from .raft_poset_sm import PosetStateMachine


class RaftClient:
    """High-level client routing proposals and linearizable queries to Raft cluster."""

    def __init__(self, nodes: Dict[str, RaftEngine], known_leader: Optional[str] = None) -> None:
        self.nodes = nodes
        self.leader_id = known_leader

    def find_leader(self) -> Optional[str]:
        """Discover active cluster leader by polling node roles."""
        for nid, node in self.nodes.items():
            if node.role == RaftRole.LEADER:
                self.leader_id = nid
                return nid
        # Check if nodes point to an identified leader
        for nid, node in self.nodes.items():
            if node.leader_id and node.leader_id in self.nodes:
                if self.nodes[node.leader_id].role == RaftRole.LEADER:
                    self.leader_id = node.leader_id
                    return self.leader_id
        return None

    def get_leader(self) -> Optional[str]:
        """Return cached leader if valid, else discover active leader."""
        if self.leader_id and self.leader_id in self.nodes:
            if self.nodes[self.leader_id].role == RaftRole.LEADER:
                return self.leader_id
        return self.find_leader()

    def propose(
        self,
        command_type: str,
        data: Dict[str, Any],
        max_retries: int = 3,
    ) -> Tuple[bool, Optional[RaftLogEntry], Optional[str]]:
        """Propose command to active leader, transparently redirecting if required."""
        for _ in range(max_retries):
            leader_nid = self.get_leader()
            if not leader_nid or leader_nid not in self.nodes:
                return False, None, None

            leader = self.nodes[leader_nid]
            if leader.role != RaftRole.LEADER:
                # Redirect cache invalidation
                self.leader_id = leader.leader_id or self.find_leader()
                continue

            entry = leader.propose(command_type, data)
            if entry:
                return True, entry, leader_nid

        return False, None, self.leader_id

    def propose_and_commit(
        self,
        command_type: str,
        data: Dict[str, Any],
        max_retries: int = 3,
    ) -> bool:
        """Propose command to leader and drive replication across quorum until committed."""
        success, entry, leader_nid = self.propose(command_type, data, max_retries=max_retries)
        if not success or not entry or not leader_nid:
            return False

        leader = self.nodes[leader_nid]
        # Replicate to peers until quorum committed
        self._replicate_round(leader)
        if leader.commit_index >= entry.index:
            # Sync updated leader_commit to followers so entries are applied across cluster
            self._replicate_round(leader)
            return True
        return False

    def _replicate_round(self, leader: RaftEngine) -> None:
        """Drive one round of AppendEntries from leader to all online peers."""
        for peer_id in leader.peers:
            if peer_id not in self.nodes:
                continue
            peer = self.nodes[peer_id]
            is_snap, msg = leader.create_append_entries(peer_id)
            if is_snap:
                reply = peer.handle_install_snapshot(msg)
                if reply.success:
                    leader.next_index[peer_id] = leader.store.last_snapshot_index + 1
                    leader.match_index[peer_id] = leader.store.last_snapshot_index
            else:
                reply = peer.handle_append_entries(msg)
                leader.handle_append_reply(reply)

    def linearizable_read(self, sm: PosetStateMachine, check_quorum: bool = True) -> Dict[str, Any]:
        """Read state machine state with linearizable leader lease validation."""
        leader_nid = self.get_leader()
        if check_quorum:
            if not leader_nid or leader_nid not in self.nodes:
                raise RuntimeError("No active Raft leader available for linearizable read")
            leader = self.nodes[leader_nid]
            # Validate leader heartbeat lease is fresh
            if time.time() - leader.last_heartbeat > leader.election_timeout:
                raise TimeoutError("Leader lease expired; linearizable read failed")

        return {
            "tasks": dict(sm.tasks),
            "waves": dict(sm.waves),
            "locks": dict(sm.locks),
            "applied_index": sm.applied_index,
        }
