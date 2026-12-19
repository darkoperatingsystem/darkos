"""
DarkOS Raft Peer Gossip and Health Failure Detection Layer.
Monitors swarm peer heartbeats and surfaces unresponsive nodes to the consensus cluster.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Set


class PeerHealthStatus:
    ALIVE = "ALIVE"
    SUSPECT = "SUSPECT"
    DEAD = "DEAD"


class RaftGossipLayer:
    """Decentralized failure detector and topology gossip layer for Raft nodes."""

    def __init__(
        self,
        local_node_id: str,
        peers: Optional[List[str]] = None,
        suspicion_timeout: float = 1.0,
        dead_timeout: float = 2.5,
    ) -> None:
        self.local_node_id = local_node_id
        self.peers: Set[str] = set(peers or [])
        self.suspicion_timeout = suspicion_timeout
        self.dead_timeout = dead_timeout

        self.last_seen: Dict[str, float] = {}
        self.peer_status: Dict[str, str] = {}
        self.incarnations: Dict[str, int] = {local_node_id: 1}

        now = time.time()
        for p in self.peers:
            self.last_seen[p] = now
            self.peer_status[p] = PeerHealthStatus.ALIVE
            self.incarnations[p] = 1

    def record_heartbeat(self, peer_id: str, timestamp: Optional[float] = None) -> None:
        """Record received heartbeat from peer, refreshing its ALIVE state."""
        ts = timestamp if timestamp is not None else time.time()
        self.peers.add(peer_id)
        self.last_seen[peer_id] = ts
        self.peer_status[peer_id] = PeerHealthStatus.ALIVE

    def check_health(self, current_time: Optional[float] = None) -> Dict[str, str]:
        """Evaluate peer health against suspicion and dead timeouts."""
        ts = current_time if current_time is not None else time.time()
        for p in list(self.peers):
            last = self.last_seen.get(p, 0.0)
            elapsed = ts - last
            if elapsed >= self.dead_timeout:
                self.peer_status[p] = PeerHealthStatus.DEAD
            elif elapsed >= self.suspicion_timeout:
                self.peer_status[p] = PeerHealthStatus.SUSPECT
            else:
                self.peer_status[p] = PeerHealthStatus.ALIVE
        return dict(self.peer_status)

    def get_topology_digest(self) -> Dict[str, Any]:
        """Generate gossip state digest for wire dissemination."""
        self.check_health()
        return {
            "origin": self.local_node_id,
            "incarnation": self.incarnations.get(self.local_node_id, 1),
            "peers": dict(self.peer_status),
            "timestamp": time.time(),
        }

    def merge_topology_digest(
        self,
        peer_id: str,
        digest: Dict[str, Any],
        current_time: Optional[float] = None,
    ) -> bool:
        """Merge received gossip digest from peer into local view."""
        self.record_heartbeat(peer_id, current_time)
        peer_updates = digest.get("peers", {})
        now = current_time if current_time is not None else time.time()

        for pid, remote_status in peer_updates.items():
            if pid == self.local_node_id:
                # If remote considers us suspect/dead, increment local incarnation
                if remote_status in (PeerHealthStatus.SUSPECT, PeerHealthStatus.DEAD):
                    self.incarnations[self.local_node_id] = self.incarnations.get(self.local_node_id, 1) + 1
                continue

            self.peers.add(pid)
            # Prioritize more severe status if remote observation is recent
            if remote_status == PeerHealthStatus.DEAD and self.peer_status.get(pid) != PeerHealthStatus.DEAD:
                self.peer_status[pid] = PeerHealthStatus.DEAD
            elif pid not in self.last_seen:
                self.last_seen[pid] = now
                self.peer_status[pid] = remote_status

        return True

    def get_unhealthy_peers(self) -> List[str]:
        """Return list of peers currently flagged as SUSPECT or DEAD."""
        self.check_health()
        return [
            p
            for p, st in self.peer_status.items()
            if st in (PeerHealthStatus.SUSPECT, PeerHealthStatus.DEAD)
        ]

    def remove_peer(self, peer_id: str) -> None:
        """Remove peer from gossip monitoring."""
        self.peers.discard(peer_id)
        self.last_seen.pop(peer_id, None)
        self.peer_status.pop(peer_id, None)
        self.incarnations.pop(peer_id, None)
