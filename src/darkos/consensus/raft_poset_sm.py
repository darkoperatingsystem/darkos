"""
DarkOS Replicated Poset State Machine for Raft Consensus.
Enforces join-semilattice monotonic state transitions and deterministic snapshots.
"""

from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional

from .raft_models import RaftLogEntry
from ..control.registry_models import canonical_json

# Monotonic status lattice rank: higher rank dominates
STATUS_LATTICE: Dict[str, int] = {
    "PENDING": 0,
    "READY": 1,
    "RUNNING": 2,
    "COMPLETED": 3,
    "FAILED": 3,
    "CANCELLED": 3,
}


class PosetStateMachine:
    """Replicated state machine maintaining Poset task graphs and wave locks."""

    def __init__(self) -> None:
        self.tasks: Dict[str, Dict[str, Any]] = {}
        self.waves: Dict[str, Dict[str, Any]] = {}
        self.locks: Dict[str, Dict[str, Any]] = {}
        self.applied_index: int = 0

    def apply_entry(self, entry: RaftLogEntry) -> Any:
        """Apply a committed Raft entry deterministically to local state."""
        self.applied_index = max(self.applied_index, entry.index)
        cmd = entry.command_type
        data = entry.data

        if cmd == "TASK_UPDATE":
            return self._apply_task_update(data)
        elif cmd == "WAVE_BARRIER":
            return self._apply_wave_barrier(data)
        elif cmd == "LOCK_ACQUIRE":
            return self._apply_lock_acquire(data)
        elif cmd == "LOCK_RENEW":
            return self._apply_lock_renew(data)
        elif cmd == "LOCK_RELEASE":
            return self._apply_lock_release(data)
        return None

    def _apply_task_update(self, data: Dict[str, Any]) -> Dict[str, Any]:
        task_id = data.get("task_id", "")
        new_status = data.get("status", "PENDING")
        existing = self.tasks.get(task_id)

        if existing:
            current_status = existing.get("status", "PENDING")
            cur_rank = STATUS_LATTICE.get(current_status, 0)
            new_rank = STATUS_LATTICE.get(new_status, 0)
            # Monotonic semi-lattice join: status cannot regress
            if new_rank >= cur_rank:
                existing.update(data)
                existing["status"] = new_status
            return existing

        task_record = dict(data)
        task_record["status"] = new_status
        self.tasks[task_id] = task_record
        return task_record

    def _apply_wave_barrier(self, data: Dict[str, Any]) -> Dict[str, Any]:
        wave_id = data.get("wave_id", "")
        record = self.waves.setdefault(wave_id, {})
        record.update(data)
        return record

    def _apply_lock_acquire(self, data: Dict[str, Any]) -> bool:
        wave_id = data.get("wave_id", "")
        holder_id = data.get("holder_id", "")
        token = data.get("lease_token", "")
        ttl_ms = data.get("lease_ttl_ms", 500)
        ts = data.get("timestamp", time.time())

        current_lock = self.locks.get(wave_id)
        if current_lock:
            # Check if active and owned by another token
            if ts < current_lock.get("expires_at", 0.0):
                if current_lock.get("lease_token") != token:
                    return False

        self.locks[wave_id] = {
            "holder_id": holder_id,
            "lease_token": token,
            "lease_ttl_ms": ttl_ms,
            "acquired_at": ts,
            "expires_at": ts + (ttl_ms / 1000.0),
        }
        return True

    def _apply_lock_renew(self, data: Dict[str, Any]) -> bool:
        wave_id = data.get("wave_id", "")
        token = data.get("lease_token", "")
        ttl_ms = data.get("lease_ttl_ms", 500)
        ts = data.get("timestamp", time.time())

        current_lock = self.locks.get(wave_id)
        if not current_lock or current_lock.get("lease_token") != token:
            return False
        if ts >= current_lock.get("expires_at", 0.0):
            return False

        current_lock["expires_at"] = ts + (ttl_ms / 1000.0)
        return True

    def _apply_lock_release(self, data: Dict[str, Any]) -> bool:
        wave_id = data.get("wave_id", "")
        token = data.get("lease_token", "")
        current_lock = self.locks.get(wave_id)
        if current_lock and current_lock.get("lease_token") == token:
            self.locks.pop(wave_id, None)
            return True
        return False

    def is_locked(self, wave_id: str, current_time: Optional[float] = None) -> bool:
        ts = current_time if current_time is not None else time.time()
        lock = self.locks.get(wave_id)
        if not lock:
            return False
        return ts < lock.get("expires_at", 0.0)

    def get_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        return self.tasks.get(task_id)

    def get_wave(self, wave_id: str) -> Optional[Dict[str, Any]]:
        return self.waves.get(wave_id)

    def get_lock(self, wave_id: str) -> Optional[Dict[str, Any]]:
        return self.locks.get(wave_id)

    def take_snapshot(self) -> bytes:
        """Serialize state into RFC 8785 canonical JSON bytes."""
        payload = {
            "applied_index": self.applied_index,
            "tasks": self.tasks,
            "waves": self.waves,
            "locks": self.locks,
        }
        return canonical_json(payload)

    def restore_snapshot(self, snapshot_data: bytes) -> None:
        """Restore state machine from snapshot bytes."""
        payload = json.loads(snapshot_data.decode("utf-8"))
        self.applied_index = payload.get("applied_index", 0)
        self.tasks = payload.get("tasks", {})
        self.waves = payload.get("waves", {})
        self.locks = payload.get("locks", {})
