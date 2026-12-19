"""Fail-closed peer authentication tests for the darkosd IPC server (docs/ARCHITECTURE_REVIEW.md P0.2)."""

import os
import socket
import stat
import struct
from pathlib import Path

import pytest

from darkos.daemon.ipc_server import IPCDaemonServer

pytestmark = pytest.mark.skipif(not hasattr(socket, "SO_PEERCRED"), reason="Linux SO_PEERCRED only")


class FakeSock:
    def __init__(self, uid=None, error=None):
        self.uid = uid
        self.error = error

    def getsockopt(self, *_args):
        if self.error is not None:
            raise self.error
        return struct.pack("3i", 1234, self.uid, os.getgid())


def _server(tmp_path: Path, verify: bool = True) -> IPCDaemonServer:
    return IPCDaemonServer(socket_path=tmp_path / "d.sock", verify_peer_uid=verify)


def test_same_uid_accepted(tmp_path: Path):
    assert _server(tmp_path)._verify_peer_credentials(FakeSock(uid=os.getuid())) is True


def test_root_peer_accepted(tmp_path: Path):
    assert _server(tmp_path)._verify_peer_credentials(FakeSock(uid=0)) is True


@pytest.mark.skipif(os.getuid() == 0, reason="as root, the server UID is 0 so every root-UID check is trivially true")
def test_other_uid_rejected(tmp_path: Path):
    assert _server(tmp_path)._verify_peer_credentials(FakeSock(uid=os.getuid() + 1)) is False


def test_credential_read_error_rejects_client(tmp_path: Path):
    assert _server(tmp_path)._verify_peer_credentials(FakeSock(error=OSError("boom"))) is False


def test_verification_disabled_accepts(tmp_path: Path):
    assert _server(tmp_path, verify=False)._verify_peer_credentials(FakeSock(error=OSError("boom"))) is True


def test_socket_file_is_owner_only(tmp_path: Path):
    server = _server(tmp_path)
    server.start()
    try:
        assert stat.S_IMODE(os.stat(server.socket_path).st_mode) == 0o600
    finally:
        server.stop()


def test_umask_restored_after_start(tmp_path: Path):
    before = os.umask(0o022)
    os.umask(before)
    server = _server(tmp_path)
    server.start()
    try:
        current = os.umask(before)
        os.umask(current)
        assert current == before
    finally:
        server.stop()
