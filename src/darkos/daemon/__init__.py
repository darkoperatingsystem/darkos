"""DarkOS production daemon architecture (darkosd).

Standard 01 / Standard 05 / Standard 31 / Standard 49 compliance.
"""

from darkos.daemon.config import DaemonConfig
from darkos.daemon.health import DaemonHealthServer
from darkos.daemon.ipc_client import DaemonIPCError, DaemonNotRunningError, IPCDaemonClient
from darkos.daemon.ipc_server import IPCDaemonServer
from darkos.daemon.k8s_controller import DarkOSOperatorReconciler
from darkos.daemon.k8s_models import (
    DarkOSWaveTask,
    DarkOSWorkspace,
    ObjectMeta,
    ResourcePhase,
    WaveTaskSpec,
    WaveTaskStatus,
    WorkspaceSpec,
    WorkspaceStatus,
)
from darkos.daemon.protocol import IPCRequest, IPCResponse, IPCStatus
from darkos.daemon.server import DaemonState, DarkOSDaemon
from darkos.daemon.systemd import SystemdNotifier

__all__ = [
    "DaemonConfig",
    "DaemonHealthServer",
    "DaemonIPCError",
    "DaemonNotRunningError",
    "DaemonState",
    "DarkOSDaemon",
    "DarkOSOperatorReconciler",
    "DarkOSWaveTask",
    "DarkOSWorkspace",
    "IPCDaemonClient",
    "IPCDaemonServer",
    "IPCRequest",
    "IPCResponse",
    "IPCStatus",
    "ObjectMeta",
    "ResourcePhase",
    "SystemdNotifier",
    "WaveTaskSpec",
    "WaveTaskStatus",
    "WorkspaceSpec",
    "WorkspaceStatus",
]
