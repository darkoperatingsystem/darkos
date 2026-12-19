"""
DarkOS Distributed Wave Barrier Locks.
Implements bounded lease TTLs and heartbeat renewals for distributed wave execution.
"""

from __future__ import annotations

import asyncio
import threading
import time
import uuid
from typing import Any, Callable, Optional, Tuple

from .raft_models import RaftLogEntry


class DistributedWaveLock:
    """Distributed wave execution barrier lease backed by Raft consensus."""

    DEFAULT_LEASE_TTL_MS = 500
    DEFAULT_RENEWAL_MS = 150

    def __init__(
        self,
        wave_id: str,
        holder_id: str,
        proposer: Any,
        lease_ttl_ms: int = DEFAULT_LEASE_TTL_MS,
        renewal_interval_ms: int = DEFAULT_RENEWAL_MS,
    ) -> None:
        self.wave_id = wave_id
        self.holder_id = holder_id
        self.proposer = proposer
        self.lease_ttl_ms = lease_ttl_ms
        self.renewal_interval_ms = renewal_interval_ms

        self.lease_token: Optional[str] = None
        self.is_held: bool = False
        self._renewal_task: Optional[asyncio.Task[None]] = None
        self._renew_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

    def _dispatch_command(self, command_type: str, data: dict[str, Any]) -> Any:
        if hasattr(self.proposer, "propose_and_commit"):
            return self.proposer.propose_and_commit(command_type, data)
        elif hasattr(self.proposer, "propose"):
            return self.proposer.propose(command_type, data)
        elif hasattr(self.proposer, "apply_entry"):
            entry = RaftLogEntry(index=0, term=0, command_type=command_type, data=data)
            return self.proposer.apply_entry(entry)
        elif callable(self.proposer):
            return self.proposer(command_type, data)
        raise TypeError(f"Unsupported proposer target: {type(self.proposer)}")

    def acquire(self) -> Tuple[bool, Optional[str]]:
        """Attempt to acquire distributed wave barrier lease."""
        token = str(uuid.uuid4())
        data = {
            "wave_id": self.wave_id,
            "holder_id": self.holder_id,
            "lease_token": token,
            "lease_ttl_ms": self.lease_ttl_ms,
            "timestamp": time.time(),
        }
        res = self._dispatch_command("LOCK_ACQUIRE", data)
        # Truthy response or successful entry replication indicates lock acquisition
        success = bool(res)
        if success:
            self.lease_token = token
            self.is_held = True
            return True, token
        return False, None

    def renew(self) -> bool:
        """Renew active lease prior to expiry watermark."""
        if not self.is_held or not self.lease_token:
            return False
        data = {
            "wave_id": self.wave_id,
            "lease_token": self.lease_token,
            "lease_ttl_ms": self.lease_ttl_ms,
            "timestamp": time.time(),
        }
        res = self._dispatch_command("LOCK_RENEW", data)
        success = bool(res)
        if not success:
            self.is_held = False
        return success

    def release(self) -> bool:
        """Release active wave lease."""
        self.stop_auto_renew()
        if not self.is_held or not self.lease_token:
            return False
        data = {
            "wave_id": self.wave_id,
            "lease_token": self.lease_token,
        }
        res = self._dispatch_command("LOCK_RELEASE", data)
        self.is_held = False
        self.lease_token = None
        return bool(res)

    def start_auto_renew(self) -> None:
        """Start background renewal thread."""
        if self._renew_thread and self._renew_thread.is_alive():
            return
        self._stop_event.clear()

        def _loop() -> None:
            interval = self.renewal_interval_ms / 1000.0
            while not self._stop_event.wait(timeout=interval):
                if not self.renew():
                    break

        self._renew_thread = threading.Thread(target=_loop, daemon=True)
        self._renew_thread.start()

    def stop_auto_renew(self) -> None:
        """Stop background renewal thread and tasks."""
        self._stop_event.set()
        if self._renew_thread and self._renew_thread.is_alive():
            self._renew_thread.join(timeout=0.5)
            self._renew_thread = None
        if self._renewal_task and not self._renewal_task.done():
            self._renewal_task.cancel()
            self._renewal_task = None

    def __enter__(self) -> DistributedWaveLock:
        ok, _ = self.acquire()
        if not ok:
            raise TimeoutError(f"Failed to acquire lock for wave {self.wave_id}")
        self.start_auto_renew()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.release()

    async def __aenter__(self) -> DistributedWaveLock:
        ok, _ = self.acquire()
        if not ok:
            raise TimeoutError(f"Failed to acquire lock for wave {self.wave_id}")

        async def _async_renew() -> None:
            interval = self.renewal_interval_ms / 1000.0
            while self.is_held:
                await asyncio.sleep(interval)
                if not self.renew():
                    break

        self._renewal_task = asyncio.create_task(_async_renew())
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.release()
