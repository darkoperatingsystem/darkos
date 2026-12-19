"""
DarkOS Embedded Raft Persistent Log and Snapshot Storage Engine.
Manages persistent terms, vote status, log truncation, and hybrid log compaction.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .raft_models import RaftLogEntry, RaftSnapshot

DEFAULT_MAX_UNCOMPACTED = 2000


class RaftStorageError(Exception):
    """Raised when log store operations fail or data is corrupted."""


class RaftLogStore:
    """Manages Raft persistent state, append log, and snapshot compaction."""

    def __init__(self, storage_dir: Optional[Path] = None) -> None:
        self.storage_dir = Path(storage_dir).resolve() if storage_dir else None
        self.current_term: int = 0
        self.voted_for: Optional[str] = None
        self.log: List[RaftLogEntry] = []
        self.snapshot: Optional[RaftSnapshot] = None
        self.last_snapshot_index: int = 0
        self.last_snapshot_term: int = 0

        if self.storage_dir:
            self.storage_dir.mkdir(parents=True, exist_ok=True)
            self._load_from_disk()

    @property
    def last_log_index(self) -> int:
        return self.log[-1].index if self.log else self.last_snapshot_index

    @property
    def last_log_term(self) -> int:
        return self.log[-1].term if self.log else self.last_snapshot_term

    def set_term_and_vote(self, term: int, voted_for: Optional[str]) -> None:
        self.current_term = term
        self.voted_for = voted_for
        self._persist_metadata()

    def get_term(self, index: int) -> int:
        if index == 0:
            return 0
        if index == self.last_snapshot_index:
            return self.last_snapshot_term
        entry = self.get_entry(index)
        return entry.term if entry else 0

    def get_entry(self, index: int) -> Optional[RaftLogEntry]:
        if index <= self.last_snapshot_index:
            return None
        offset = index - (self.last_snapshot_index + 1)
        return self.log[offset] if 0 <= offset < len(self.log) else None

    def append(self, entry: RaftLogEntry) -> None:
        self.log.append(entry)
        self._persist_log()

    def append_entries(self, entries: List[RaftLogEntry]) -> None:
        self.log.extend(entries)
        self._persist_log()

    def truncate_after(self, index: int) -> None:
        if index < self.last_snapshot_index:
            return
        offset = index - self.last_snapshot_index
        if 0 <= offset < len(self.log):
            self.log = self.log[:offset]
            self._persist_log()

    def slice_from(self, from_index: int) -> List[RaftLogEntry]:
        if from_index <= self.last_snapshot_index:
            from_index = self.last_snapshot_index + 1
        offset = from_index - (self.last_snapshot_index + 1)
        return self.log[offset:] if 0 <= offset < len(self.log) else []

    def should_compact(self, force: bool = False, max_uncompacted: int = DEFAULT_MAX_UNCOMPACTED) -> bool:
        """Returns True if forced (e.g. wave barrier advance) or log exceeds safety ceiling."""
        return force or len(self.log) >= max_uncompacted

    def compact(self, last_included_index: int, last_included_term: int, data: Dict[str, Any]) -> RaftSnapshot:
        """Discard committed log entries up to last_included_index and save snapshot."""
        if last_included_index <= self.last_snapshot_index:
            return self.snapshot or RaftSnapshot(0, 0, {})

        keep_entries: List[RaftLogEntry] = []
        for e in self.log:
            if e.index > last_included_index:
                keep_entries.append(e)

        self.log = keep_entries
        self.last_snapshot_index = last_included_index
        self.last_snapshot_term = last_included_term
        self.snapshot = RaftSnapshot(
            last_included_index=last_included_index,
            last_included_term=last_included_term,
            data=data,
        )
        self._persist_snapshot()
        self._persist_log()
        return self.snapshot

    def restore_snapshot(self, snapshot: RaftSnapshot) -> None:
        """Install snapshot received from leader, discarding covered entries."""
        if snapshot.last_included_index <= self.last_snapshot_index:
            return
        self.last_snapshot_index = snapshot.last_included_index
        self.last_snapshot_term = snapshot.last_included_term
        self.snapshot = snapshot

        self.log = [e for e in self.log if e.index > snapshot.last_included_index]
        self._persist_snapshot()
        self._persist_log()

    def _persist_metadata(self) -> None:
        if not self.storage_dir:
            return
        meta_file = self.storage_dir / "meta.json"
        data = {"current_term": self.current_term, "voted_for": self.voted_for}
        meta_file.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def _persist_log(self) -> None:
        if not self.storage_dir:
            return
        log_file = self.storage_dir / "log.json"
        data = [e.to_dict() for e in self.log]
        log_file.write_text(json.dumps(data), encoding="utf-8")

    def _persist_snapshot(self) -> None:
        if not self.storage_dir or not self.snapshot:
            return
        snap_file = self.storage_dir / "snapshot.json"
        snap_file.write_text(json.dumps(self.snapshot.to_dict(), indent=2), encoding="utf-8")

    def _load_from_disk(self) -> None:
        assert self.storage_dir
        meta_file = self.storage_dir / "meta.json"
        if meta_file.is_file():
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            self.current_term = meta.get("current_term", 0)
            self.voted_for = meta.get("voted_for")

        snap_file = self.storage_dir / "snapshot.json"
        if snap_file.is_file():
            snap_data = json.loads(snap_file.read_text(encoding="utf-8"))
            self.snapshot = RaftSnapshot.from_dict(snap_data)
            self.last_snapshot_index = self.snapshot.last_included_index
            self.last_snapshot_term = self.snapshot.last_included_term

        log_file = self.storage_dir / "log.json"
        if log_file.is_file():
            entries_data = json.loads(log_file.read_text(encoding="utf-8"))
            self.log = [RaftLogEntry.from_dict(e) for e in entries_data]
