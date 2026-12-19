"""
DarkOS Control Layer: DarkAgent Topology-Adaptive Wire Mesh Router & Transports.
Implements Standard 47 (DarkAgent Wire DSL, Dynamic Transport Degradation & Causality).
"""

from abc import ABC, abstractmethod
from collections import deque
import fcntl
import json
import os
from pathlib import Path
import queue
import socket
import tempfile
import time
from typing import Any, Dict, List, Optional, Set, Union
import uuid

from .mesh_frame import DAWPFrame, WireProtocolError, MAGIC_BYTES, PROTOCOL_VERSION
from .mesh_postoffice import MgTLSConfig, PostOfficeTransport
from ..crypto.handshake_models import SessionContext
from ..crypto.replay import ReplayDetector
from ..crypto.wire import DAWP2Frame

DEFAULT_MESH_SOCKET = os.path.join(tempfile.gettempdir(), ".darkos-mesh.sock")
DEFAULT_MAILBOX_DIR = os.path.join(tempfile.gettempdir(), ".darkos-mailboxes")

AnyFrame = Union[DAWPFrame, DAWP2Frame]


class BaseTransport(ABC):
    """Abstract base class for DarkAgent spatial transports."""
    tier: int
    name: str

    @abstractmethod
    def send(self, frame: AnyFrame) -> bool:
        """Transmits a DAWP frame across the physical transport."""
        pass

    @abstractmethod
    def receive(self, timeout: float = 1.0) -> Optional[DAWPFrame]:
        """Receives a DAWP frame from the transport."""
        pass


class SharedMemoryTransport(BaseTransport):
    """Tier 0: Sub-microsecond in-memory queue transport for co-located agents."""
    tier = 0
    name = "shared_memory"

    def __init__(self) -> None:
        self.queue: queue.Queue = queue.Queue(maxsize=10000)

    def send(self, frame: DAWPFrame) -> bool:
        try:
            self.queue.put_nowait(frame)
            return True
        except queue.Full:
            return False

    def receive(self, timeout: float = 1.0) -> Optional[DAWPFrame]:
        try:
            return self.queue.get(timeout=timeout)
        except queue.Empty:
            return None


class UDSTransport(BaseTransport):
    """Tier 1: Unix Domain Socket transport for container boundary crossing."""
    tier = 1
    name = "uds"

    def __init__(self, socket_path: Union[Path, str] = DEFAULT_MESH_SOCKET) -> None:
        self.socket_path = Path(socket_path)

    def send(self, frame: DAWPFrame) -> bool:
        if not self.socket_path.exists():
            return False
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
                sock.settimeout(0.5)
                sock.sendto(frame.pack(), str(self.socket_path))
                return True
        except (OSError, socket.error):
            return False

    def receive(self, timeout: float = 1.0) -> Optional[DAWPFrame]:
        return None  # Receive handled by server listener in daemon mode


class TCPTransport(BaseTransport):
    """Tier 2: Localhost TCP transport for bridge-networked agents."""
    tier = 2
    name = "tcp"

    def __init__(self, host: str = "127.0.0.1", port: int = 42220) -> None:
        self.host = host
        self.port = port

    def send(self, frame: DAWPFrame) -> bool:
        try:
            with socket.create_connection((self.host, self.port), timeout=0.5) as sock:
                sock.sendall(frame.pack())
                return True
        except (OSError, socket.error):
            return False

    def receive(self, timeout: float = 1.0) -> Optional[DAWPFrame]:
        return None


class FileMailboxTransport(BaseTransport):
    """Tier 3: Durable POSIX fcntl file-locked mailbox for air-gapped / partitioned nodes."""
    tier = 3
    name = "file_mailbox"

    def __init__(self, mailbox_dir: Union[Path, str] = DEFAULT_MAILBOX_DIR) -> None:
        self.mailbox_dir = Path(mailbox_dir)
        self.mailbox_dir.mkdir(parents=True, exist_ok=True)

    def _get_target_file(self, target_id: uuid.UUID) -> Path:
        return self.mailbox_dir / f"{target_id}.box"

    def send(self, frame: DAWPFrame) -> bool:
        target_path = self._get_target_file(frame.target_id)
        try:
            packed = frame.pack()
            with open(target_path, "a+b") as f:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX)
                f.write(len(packed).to_bytes(4, "big") + packed)
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)
            return True
        except OSError:
            return False

    def receive(self, timeout: float = 1.0) -> Optional[DAWPFrame]:
        return None


class CausalityTokenTracker:
    """Sliding-window deduplication ring buffer for causality tokens."""
    def __init__(self, capacity: int = 1000) -> None:
        self.capacity = capacity
        self.seen: Set[uuid.UUID] = set()
        self.order: deque = deque()

    def is_duplicate(self, token: uuid.UUID) -> bool:
        return token in self.seen

    def record(self, token: uuid.UUID) -> None:
        if token in self.seen:
            return
        if len(self.order) >= self.capacity:
            oldest = self.order.popleft()
            self.seen.discard(oldest)
        self.order.append(token)
        self.seen.add(token)


class DarkMeshRouter:
    """Topology-adaptive inter-agent mesh router with dynamic degradation cascade & zero-trust support."""
    def __init__(
        self,
        transports: Optional[List[BaseTransport]] = None,
        secret: bytes = b"",
        replay_detector: Optional[ReplayDetector] = None,
    ) -> None:
        self.secret = secret
        self.tracker = CausalityTokenTracker()
        self.replay_detector = replay_detector
        self.sessions: Dict[str, SessionContext] = {}
        self.transports: Dict[int, BaseTransport] = {}
        if transports:
            for t in transports:
                self.transports[t.tier] = t
        else:
            self.transports[0] = SharedMemoryTransport()
            self.transports[1] = UDSTransport()
            self.transports[2] = TCPTransport()
            self.transports[3] = FileMailboxTransport()
            self.transports[4] = PostOfficeTransport()

        self.telemetry = {
            "sent_frames": 0,
            "degraded_frames": 0,
            "duplicate_drops": 0,
            "security_drops": 0,
            "failed_frames": 0,
        }

    def register_session(self, session: SessionContext) -> None:
        """Register an active mutually authenticated peer session."""
        self.sessions[session.peer_cid.component_id] = session

    def get_session(self, peer_id: str) -> Optional[SessionContext]:
        """Retrieve active peer session context."""
        return self.sessions.get(peer_id)

    def route_message(self, frame: AnyFrame, preferred_tier: Optional[int] = None) -> bool:
        """Dispatches frame, automatically cascading to lower tiers if delivery fails."""
        if isinstance(frame, DAWP2Frame) and self.replay_detector:
            valid, _ = self.replay_detector.verify_frame(frame)
            if not valid:
                self.telemetry["security_drops"] += 1
                return False

        if self.tracker.is_duplicate(frame.causality_token):
            self.telemetry["duplicate_drops"] += 1
            return True

        self.tracker.record(frame.causality_token)
        tiers_to_try = sorted(self.transports.keys())
        if preferred_tier is not None and preferred_tier in tiers_to_try:
            tiers_to_try.remove(preferred_tier)
            tiers_to_try.insert(0, preferred_tier)

        attempted = 0
        for tier in tiers_to_try:
            transport = self.transports[tier]
            attempted += 1
            if transport.send(frame):
                self.telemetry["sent_frames"] += 1
                if attempted > 1:
                    self.telemetry["degraded_frames"] += 1
                return True

        self.telemetry["failed_frames"] += 1
        return False

    def get_telemetry(self) -> Dict[str, Any]:
        """Returns live mesh routing metrics and active transport summary."""
        res = dict(self.telemetry)
        res["active_transports"] = [t.name for t in self.transports.values()]
        res["active_sessions"] = list(self.sessions.keys())
        return res
