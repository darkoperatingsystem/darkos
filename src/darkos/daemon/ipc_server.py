"""High-performance streaming Unix Domain Socket server for DarkOS daemon.

Standard 01 / Standard 05 / Standard 31 / Standard 49:
Pure Python, streaming AF_UNIX, peer credential validation (SO_PEERCRED),
secure 0o600 permissions, concurrent client handling.
"""

from __future__ import annotations

import logging
import os
import socket
import struct
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from darkos.daemon.protocol import (
    IPCRequest,
    IPCResponse,
    IPCStatus,
    encode_frame,
    read_frame,
)

logger = logging.getLogger(__name__)


class IPCDaemonServer:
    """Streaming Unix Domain Socket server for daemon command dispatch."""

    def __init__(
        self,
        socket_path: Path,
        verify_peer_uid: bool = True,
    ) -> None:
        self.socket_path = Path(socket_path).expanduser().resolve()
        self.verify_peer_uid = verify_peer_uid
        self._handlers: Dict[str, Callable[[Dict[str, Any]], Any]] = {}
        self._server_sock: Optional[socket.socket] = None
        self._listener_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self.start_time = time.time()
        self._register_default_handlers()

    def register_handler(
        self, command: str, handler: Callable[[Dict[str, Any]], Any]
    ) -> None:
        """Register command handler callback function."""
        self._handlers[command] = handler

    def _register_default_handlers(self) -> None:
        """Register baseline ping, health, and status handlers."""
        self.register_handler("ping", lambda _p: {"pong": True, "server_time": time.time()})
        self.register_handler(
            "health",
            lambda _p: {
                "status": "healthy",
                "uptime_sec": round(time.time() - self.start_time, 2),
                "pid": os.getpid(),
            },
        )

    def _verify_peer_credentials(self, client_sock: socket.socket) -> bool:
        """Accept only peers running as this server's UID or as root (Linux SO_PEERCRED).

        Fails closed: if the credentials cannot be read, the client is rejected.
        Platforms without SO_PEERCRED rely on the socket's 0o600 file mode alone.
        """
        if not self.verify_peer_uid or not hasattr(socket, "SO_PEERCRED"):
            return True

        try:
            creds = client_sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
            _pid, uid, _gid = struct.unpack("3i", creds)
        except (OSError, struct.error) as exc:
            logger.warning("Rejecting IPC client: peer credential check failed: %s", exc)
            return False
        return uid in (os.getuid(), 0)

    def start(self) -> None:
        """Bind, listen, and start background connection listener thread."""
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        if self.socket_path.exists():
            self.socket_path.unlink()

        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        # Create the socket file as 0o600 from the start (no window with umask-default permissions).
        old_umask = os.umask(0o177)
        try:
            server.bind(str(self.socket_path))
        finally:
            os.umask(old_umask)
        os.chmod(str(self.socket_path), 0o600)
        server.listen(128)
        server.settimeout(0.5)
        self._server_sock = server
        self._stop_event.clear()

        self._listener_thread = threading.Thread(
            target=self._listen_loop,
            name="darkosd-uds-listener",
            daemon=True,
        )
        self._listener_thread.start()

    def _listen_loop(self) -> None:
        """Accept incoming client connections until stopped."""
        while not self._stop_event.is_set():
            try:
                client_sock, _ = self._server_sock.accept()
            except (socket.timeout, BlockingIOError):
                continue
            except OSError:
                break

            client_thread = threading.Thread(
                target=self._handle_client,
                args=(client_sock,),
                name="darkosd-client-worker",
                daemon=True,
            )
            client_thread.start()

    def _handle_client(self, client_sock: socket.socket) -> None:
        """Process requests from a single client connection."""
        client_sock.settimeout(5.0)
        try:
            if not self._verify_peer_credentials(client_sock):
                client_sock.close()
                return

            while not self._stop_event.is_set():
                try:
                    frame = read_frame(client_sock)
                except (ConnectionResetError, socket.timeout):
                    break
                except Exception as e:
                    resp = IPCResponse(
                        request_id="err",
                        status=IPCStatus.ERROR,
                        error=f"Malformed frame: {e}",
                    )
                    client_sock.sendall(encode_frame(resp.to_dict()))
                    break

                if frame is None:
                    break

                req = IPCRequest.from_dict(frame)
                t0 = time.time()
                handler = self._handlers.get(req.command)
                if handler is None:
                    resp = IPCResponse(
                        request_id=req.request_id,
                        status=IPCStatus.ERROR,
                        error=f"Unknown command: {req.command}",
                        duration_ms=(time.time() -t0) * 1000.0,
                    )
                else:
                    try:
                        result = handler(req.payload)
                        resp = IPCResponse(
                            request_id=req.request_id,
                            status=IPCStatus.OK,
                            data=result,
                            duration_ms=(time.time() - t0) * 1000.0,
                        )
                    except Exception as ex:
                        resp = IPCResponse(
                            request_id=req.request_id,
                            status=IPCStatus.ERROR,
                            error=str(ex),
                            duration_ms=(time.time() - t0) * 1000.0,
                        )

                client_sock.sendall(encode_frame(resp.to_dict()))
        finally:
            try:
                client_sock.close()
            except OSError:
                pass

    def stop(self) -> None:
        """Stop server listener, close active sockets, and remove socket file."""
        self._stop_event.set()
        if self._server_sock:
            try:
                self._server_sock.close()
            except OSError:
                pass
            self._server_sock = None

        if self._listener_thread and self._listener_thread.is_alive():
            self._listener_thread.join(timeout=2.0)
            self._listener_thread = None

        if self.socket_path.exists():
            try:
                self.socket_path.unlink()
            except OSError:
                pass
