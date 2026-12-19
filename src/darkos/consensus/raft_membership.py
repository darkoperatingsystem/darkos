"""
DarkOS Raft Single-Server Cluster Membership Reconfiguration Engine.
Implements Raft §6 single-node additions, non-voting catchup, and removals.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from .raft_engine import RaftEngine
from .raft_models import RaftLogEntry


class MembershipManager:
    """Manages single-server Raft cluster reconfiguration and node promotion."""

    def __init__(self, engine: RaftEngine, initial_peers: Optional[List[str]] = None) -> None:
        self.engine = engine
        self.voting_members: Set[str] = {engine.node_id}
        if initial_peers:
            self.voting_members.update(initial_peers)
        else:
            self.voting_members.update(engine.peers)
        self.non_voting_members: Set[str] = set()
        self.node_endpoints: Dict[str, str] = {}
        self.pending_config: Optional[Dict[str, Any]] = None

    def add_node(
        self,
        node_id: str,
        address: Optional[str] = None,
        non_voting: bool = True,
    ) -> bool:
        """Add node to cluster configuration. New nodes join as non-voting by default."""
        if node_id in self.voting_members or node_id in self.non_voting_members:
            return False

        if address:
            self.node_endpoints[node_id] = address

        if non_voting:
            self.non_voting_members.add(node_id)
            if node_id not in self.engine.peers and node_id != self.engine.node_id:
                self.engine.peers.append(node_id)
                self.engine.next_index[node_id] = 1
                self.engine.match_index[node_id] = 0
            return True

        # Direct voting addition must satisfy single-server rule
        if self.pending_config is not None:
            return False

        entry = self.engine.propose("CONFIG_ADD_NODE", {"node_id": node_id, "address": address or ""})
        if not entry:
            return False

        self.pending_config = {"type": "ADD", "node_id": node_id, "index": entry.index}
        return True

    def promote_node(self, node_id: str, catchup_threshold: int = 2) -> bool:
        """Promote caught-up non-voting member to full voting member (Raft §6)."""
        if node_id not in self.non_voting_members:
            return False
        if self.pending_config is not None:
            return False

        # Verify follower has caught up to within watermark
        match_idx = self.engine.match_index.get(node_id, 0)
        target_idx = self.engine.store.last_log_index
        if match_idx < target_idx - catchup_threshold:
            return False

        entry = self.engine.propose("CONFIG_PROMOTE_NODE", {"node_id": node_id})
        if not entry:
            return False

        self.pending_config = {"type": "PROMOTE", "node_id": node_id, "index": entry.index}
        return True

    def remove_node(self, node_id: str) -> bool:
        """Gracefully remove node from active cluster topology."""
        if self.pending_config is not None:
            return False

        if node_id in self.non_voting_members:
            self.non_voting_members.discard(node_id)
            self.node_endpoints.pop(node_id, None)
            if node_id in self.engine.peers:
                self.engine.peers.remove(node_id)
                self.engine.next_index.pop(node_id, None)
                self.engine.match_index.pop(node_id, None)
            return True

        if node_id not in self.voting_members:
            return False

        entry = self.engine.propose("CONFIG_REMOVE_NODE", {"node_id": node_id})
        if not entry:
            return False

        self.pending_config = {"type": "REMOVE", "node_id": node_id, "index": entry.index}
        return True

    def apply_config_entry(self, entry: RaftLogEntry) -> None:
        """Apply committed cluster configuration change to local membership tables."""
        cmd = entry.command_type
        data = entry.data
        node_id = data.get("node_id", "")

        if cmd in ("CONFIG_ADD_NODE", "CONFIG_PROMOTE_NODE"):
            self.voting_members.add(node_id)
            self.non_voting_members.discard(node_id)
            if node_id not in self.engine.peers and node_id != self.engine.node_id:
                self.engine.peers.append(node_id)
                self.engine.next_index[node_id] = self.engine.store.last_log_index + 1
                self.engine.match_index[node_id] = self.engine.match_index.get(node_id, 0)
        elif cmd == "CONFIG_REMOVE_NODE":
            self.voting_members.discard(node_id)
            self.non_voting_members.discard(node_id)
            self.node_endpoints.pop(node_id, None)
            if node_id in self.engine.peers:
                self.engine.peers.remove(node_id)
                self.engine.next_index.pop(node_id, None)
                self.engine.match_index.pop(node_id, None)

        if self.pending_config and self.pending_config.get("node_id") == node_id:
            self.pending_config = None

    def get_cluster_configuration(self) -> Dict[str, Any]:
        """Return snapshot of current voting and non-voting membership."""
        return {
            "voting_members": sorted(list(self.voting_members)),
            "non_voting_members": sorted(list(self.non_voting_members)),
            "quorum_size": (len(self.voting_members)) // 2 + 1,
            "pending_config": self.pending_config,
        }

    def is_voting(self, node_id: str) -> bool:
        return node_id in self.voting_members

    def is_member(self, node_id: str) -> bool:
        return node_id in self.voting_members or node_id in self.non_voting_members
