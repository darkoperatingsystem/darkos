"""
DarkOS Control Layer: Event Bus & Messaging Fabric
Provides abstract interfaces and Tier 0 embedded implementations for decoupled task dispatch.
"""

import asyncio
import fnmatch
import json
import sqlite3
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional, Union


@dataclass
class EventEnvelope:
    """Standardized inter-agent message and task event envelope (Standard 47)."""

    topic: str
    payload: Dict[str, Any]
    id: str = field(default_factory=lambda: f"evt_{uuid.uuid4().hex}")
    timestamp: float = field(default_factory=time.time)
    causality_token: str = field(default_factory=lambda: f"causal_{uuid.uuid4().hex[:12]}")
    source: Dict[str, Any] = field(default_factory=lambda: {"agent_id": "system", "role": "kernel", "stratum": 50})
    target: str = "*"
    priority: int = 100
    toulmin_evidence: Optional[Dict[str, str]] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EventEnvelope":
        return cls(
            id=data.get("id", f"evt_{uuid.uuid4().hex}"),
            topic=data["topic"],
            timestamp=data.get("timestamp", time.time()),
            causality_token=data.get("causality_token", f"causal_{uuid.uuid4().hex[:12]}"),
            source=data.get("source", {"agent_id": "system", "role": "kernel", "stratum": 50}),
            target=data.get("target", "*"),
            payload=data.get("payload", {}),
            priority=data.get("priority", 100),
            toulmin_evidence=data.get("toulmin_evidence"),
        )


class EventBus:
    """Abstract base class for DarkOS event and messaging transports."""

    async def publish(self, envelope: EventEnvelope) -> None:
        raise NotImplementedError

    async def subscribe(self, topic_pattern: str, handler: Callable[[EventEnvelope], Awaitable[None]]) -> str:
        raise NotImplementedError

    async def unsubscribe(self, subscription_id: str) -> None:
        raise NotImplementedError

    async def request_reply(self, envelope: EventEnvelope, timeout: float = 5.0) -> EventEnvelope:
        raise NotImplementedError


class AsyncIOEventBus(EventBus):
    """Tier 0 In-memory asyncio event bus with wildcard topic subscriptions."""

    def __init__(self) -> None:
        self._subscribers: Dict[str, tuple[str, Callable[[EventEnvelope], Awaitable[None]]]] = {}
        self._pending_replies: Dict[str, tuple[str, asyncio.Future[EventEnvelope]]] = {}

    async def publish(self, envelope: EventEnvelope) -> None:
        if envelope.causality_token in self._pending_replies:
            origin_id, fut = self._pending_replies[envelope.causality_token]
            if envelope.id != origin_id and not fut.done():
                fut.set_result(envelope)

        tasks = []
        for _, (pattern, handler) in list(self._subscribers.items()):
            if fnmatch.fnmatch(envelope.topic, pattern):
                tasks.append(asyncio.create_task(handler(envelope)))
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def subscribe(self, topic_pattern: str, handler: Callable[[EventEnvelope], Awaitable[None]]) -> str:
        sub_id = f"sub_{uuid.uuid4().hex[:8]}"
        self._subscribers[sub_id] = (topic_pattern, handler)
        return sub_id

    async def unsubscribe(self, subscription_id: str) -> None:
        self._subscribers.pop(subscription_id, None)

    async def request_reply(self, envelope: EventEnvelope, timeout: float = 5.0) -> EventEnvelope:
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[EventEnvelope] = loop.create_future()
        self._pending_replies[envelope.causality_token] = (envelope.id, fut)
        try:
            await self.publish(envelope)
            return await asyncio.wait_for(fut, timeout=timeout)
        finally:
            self._pending_replies.pop(envelope.causality_token, None)


class SQLiteWALEventBus(EventBus):
    """Tier 0 Persistent ACID event ledger using SQLite in Write-Ahead Logging (WAL) mode."""

    def __init__(self, db_path: Union[Path, str], poll_interval: float = 0.05) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.poll_interval = poll_interval
        self._async_bus = AsyncIOEventBus()
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        return conn

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS darkos_events (
                    id TEXT PRIMARY KEY,
                    topic TEXT NOT NULL,
                    timestamp REAL NOT NULL,
                    causality_token TEXT NOT NULL,
                    priority INTEGER DEFAULT 100,
                    source TEXT NOT NULL,
                    target TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    status TEXT DEFAULT 'pending',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_events_topic_status ON darkos_events(topic, status);")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_events_causality ON darkos_events(causality_token);")

    async def publish(self, envelope: EventEnvelope) -> None:
        with self._get_connection() as conn:
            conn.execute(
                """
                INSERT INTO darkos_events (id, topic, timestamp, causality_token, priority, source, target, payload)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    envelope.id,
                    envelope.topic,
                    envelope.timestamp,
                    envelope.causality_token,
                    envelope.priority,
                    json.dumps(envelope.source),
                    envelope.target,
                    json.dumps(envelope.payload),
                ),
            )
        await self._async_bus.publish(envelope)

    async def subscribe(self, topic_pattern: str, handler: Callable[[EventEnvelope], Awaitable[None]]) -> str:
        return await self._async_bus.subscribe(topic_pattern, handler)

    async def unsubscribe(self, subscription_id: str) -> None:
        await self._async_bus.unsubscribe(subscription_id)

    async def request_reply(self, envelope: EventEnvelope, timeout: float = 5.0) -> EventEnvelope:
        return await self._async_bus.request_reply(envelope, timeout=timeout)

    def replay(self, topic_pattern: str = "*", start_time: Optional[float] = None) -> List[EventEnvelope]:
        query = "SELECT id, topic, timestamp, causality_token, priority, source, target, payload FROM darkos_events WHERE 1=1"
        params: List[Any] = []
        if start_time is not None:
            query += " AND timestamp >= ?"
            params.append(start_time)
        query += " ORDER BY timestamp ASC"

        with self._get_connection() as conn:
            cursor = conn.execute(query, params)
            events = []
            for row in cursor.fetchall():
                if fnmatch.fnmatch(row[1], topic_pattern):
                    events.append(
                        EventEnvelope(
                            id=row[0],
                            topic=row[1],
                            timestamp=row[2],
                            causality_token=row[3],
                            priority=row[4],
                            source=json.loads(row[5]),
                            target=row[6],
                            payload=json.loads(row[7]),
                        )
                    )
            return events


class CancellationToken:
    """Cooperative cancellation token for out-of-band preemption."""

    def __init__(self) -> None:
        self._is_cancelled = False
        self._reason = ""
        self._callbacks: List[Callable[[], None]] = []

    @property
    def is_cancelled(self) -> bool:
        return self._is_cancelled

    @property
    def reason(self) -> str:
        return self._reason

    def cancel(self, reason: str = "") -> None:
        if not self._is_cancelled:
            self._is_cancelled = True
            self._reason = reason
            for cb in self._callbacks:
                try:
                    cb()
                except Exception:
                    pass

    def register_callback(self, callback: Callable[[], None]) -> None:
        if self._is_cancelled:
            callback()
        else:
            self._callbacks.append(callback)

    def check_cancelled(self) -> None:
        if self._is_cancelled:
            raise asyncio.CancelledError(f"Task cancelled: {self._reason}")
