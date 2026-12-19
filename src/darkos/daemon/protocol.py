"""Length-prefixed JSON IPC framing protocol and message models.

Standard 05 / Standard 31 / Standard 49 compliance: Pure Python,
4-byte big-endian framing with bounded memory caps (16MB).
"""

from __future__ import annotations

import json
import socket
import struct
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, Optional

MAX_FRAME_BYTES = 16 * 1024 * 1024  # 16MB ceiling


class IPCStatus(str, Enum):
    """IPC response status enumeration."""

    OK = "OK"
    ERROR = "ERROR"


@dataclass
class IPCRequest:
    """Structured IPC command request model."""

    command: str
    payload: Dict[str, Any] = field(default_factory=dict)
    request_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "request_id": self.request_id,
            "command": self.command,
            "payload": self.payload,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> IPCRequest:
        return cls(
            command=data["command"],
            payload=data.get("payload", {}),
            request_id=data.get("request_id", uuid.uuid4().hex[:12]),
            timestamp=data.get("timestamp", time.time()),
        )


@dataclass
class IPCResponse:
    """Structured IPC command response model."""

    request_id: str
    status: IPCStatus
    data: Any = None
    error: Optional[str] = None
    duration_ms: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "request_id": self.request_id,
            "status": self.status.value,
            "data": self.data,
            "error": self.error,
            "duration_ms": round(self.duration_ms, 3),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> IPCResponse:
        return cls(
            request_id=data.get("request_id", ""),
            status=IPCStatus(data.get("status", IPCStatus.OK.value)),
            data=data.get("data"),
            error=data.get("error"),
            duration_ms=float(data.get("duration_ms", 0.0)),
        )


def encode_frame(data: Dict[str, Any], max_bytes: int = MAX_FRAME_BYTES) -> bytes:
    """Encode dictionary into 4-byte length-prefixed UTF-8 JSON frame."""
    payload = json.dumps(data, separators=(",", ":")).encode("utf-8")
    if len(payload) > max_bytes:
        raise ValueError(f"Payload size {len(payload)} exceeds ceiling of {max_bytes} bytes")
    return struct.pack(">I", len(payload)) + payload


def _recv_exact(sock: socket.socket, num_bytes: int) -> Optional[bytes]:
    """Read exactly num_bytes from stream socket or return None on EOF."""
    chunks = []
    received = 0
    while received < num_bytes:
        try:
            chunk = sock.recv(min(num_bytes - received, 65536))
            if not chunk:
                if received == 0:
                    return None
                raise ConnectionResetError("Connection closed before complete frame received")
            chunks.append(chunk)
            received += len(chunk)
        except (socket.timeout, BlockingIOError):
            raise
    return b"".join(chunks)


def read_frame(
    sock: socket.socket, max_bytes: int = MAX_FRAME_BYTES
) -> Optional[Dict[str, Any]]:
    """Read and decode length-prefixed JSON frame from stream socket."""
    header = _recv_exact(sock, 4)
    if header is None:
        return None

    (frame_len,) = struct.unpack(">I", header)
    if frame_len > max_bytes:
        raise ValueError(f"Frame length {frame_len} exceeds ceiling of {max_bytes} bytes")

    body = _recv_exact(sock, frame_len)
    if body is None:
        raise ConnectionResetError("Truncated frame payload")

    return json.loads(body.decode("utf-8"))
