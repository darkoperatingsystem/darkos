"""
DarkOS Distributed Raft Consensus Protocol Models.
Defines roles, log entries, RPC message arguments, and snapshot schemas.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import json
from typing import Any, Dict, List, Optional

from ..control.registry_models import canonical_json


class RaftRole(str, Enum):
    """Raft consensus roles as defined in Ongaro & Ousterhout 2014."""
    FOLLOWER = "follower"
    CANDIDATE = "candidate"
    LEADER = "leader"


@dataclass
class RaftLogEntry:
    """Individual entry in a Raft distributed log."""
    index: int
    term: int
    command_type: str
    data: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index": self.index,
            "term": self.term,
            "command_type": self.command_type,
            "data": self.data,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> RaftLogEntry:
        return cls(
            index=d["index"],
            term=d["term"],
            command_type=d.get("command_type", ""),
            data=d.get("data", {}),
        )


@dataclass
class RequestVoteArgs:
    """Invoked by candidates to gather votes (Raft §5.2)."""
    term: int
    candidate_id: str
    last_log_index: int
    last_log_term: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "term": self.term,
            "candidate_id": self.candidate_id,
            "last_log_index": self.last_log_index,
            "last_log_term": self.last_log_term,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> RequestVoteArgs:
        return cls(
            term=d["term"],
            candidate_id=d["candidate_id"],
            last_log_index=d["last_log_index"],
            last_log_term=d["last_log_term"],
        )


@dataclass
class RequestVoteReply:
    """Response to RequestVote RPC."""
    term: int
    vote_granted: bool
    voter_id: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "term": self.term,
            "vote_granted": self.vote_granted,
            "voter_id": self.voter_id,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> RequestVoteReply:
        return cls(
            term=d["term"],
            vote_granted=d["vote_granted"],
            voter_id=d.get("voter_id", ""),
        )


@dataclass
class AppendEntriesArgs:
    """Invoked by leader to replicate log entries and as heartbeat (Raft §5.3)."""
    term: int
    leader_id: str
    prev_log_index: int
    prev_log_term: int
    entries: List[RaftLogEntry] = field(default_factory=list)
    leader_commit: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "term": self.term,
            "leader_id": self.leader_id,
            "prev_log_index": self.prev_log_index,
            "prev_log_term": self.prev_log_term,
            "entries": [e.to_dict() for e in self.entries],
            "leader_commit": self.leader_commit,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> AppendEntriesArgs:
        entries = [RaftLogEntry.from_dict(e) for e in d.get("entries", [])]
        return cls(
            term=d["term"],
            leader_id=d["leader_id"],
            prev_log_index=d["prev_log_index"],
            prev_log_term=d["prev_log_term"],
            entries=entries,
            leader_commit=d.get("leader_commit", 0),
        )


@dataclass
class AppendEntriesReply:
    """Response to AppendEntries RPC."""
    term: int
    success: bool
    match_index: int
    node_id: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "term": self.term,
            "success": self.success,
            "match_index": self.match_index,
            "node_id": self.node_id,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> AppendEntriesReply:
        return cls(
            term=d["term"],
            success=d["success"],
            match_index=d.get("match_index", 0),
            node_id=d.get("node_id", ""),
        )


@dataclass
class RaftSnapshot:
    """Compacted state machine snapshot representing state up through an index (Raft §7)."""
    last_included_index: int
    last_included_term: int
    data: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "last_included_index": self.last_included_index,
            "last_included_term": self.last_included_term,
            "data": self.data,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> RaftSnapshot:
        return cls(
            last_included_index=d["last_included_index"],
            last_included_term=d["last_included_term"],
            data=d.get("data", {}),
        )


@dataclass
class InstallSnapshotArgs:
    """Sent by leader to bring a lagging follower up to date (Raft §7)."""
    term: int
    leader_id: str
    last_included_index: int
    last_included_term: int
    snapshot_data: Dict[str, Any]
    done: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "term": self.term,
            "leader_id": self.leader_id,
            "last_included_index": self.last_included_index,
            "last_included_term": self.last_included_term,
            "snapshot_data": self.snapshot_data,
            "done": self.done,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> InstallSnapshotArgs:
        return cls(
            term=d["term"],
            leader_id=d["leader_id"],
            last_included_index=d["last_included_index"],
            last_included_term=d["last_included_term"],
            snapshot_data=d.get("snapshot_data", {}),
            done=d.get("done", True),
        )


@dataclass
class InstallSnapshotReply:
    """Response to InstallSnapshot RPC."""
    term: int
    node_id: str
    success: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "term": self.term,
            "node_id": self.node_id,
            "success": self.success,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> InstallSnapshotReply:
        return cls(
            term=d["term"],
            node_id=d.get("node_id", ""),
            success=d.get("success", True),
        )
