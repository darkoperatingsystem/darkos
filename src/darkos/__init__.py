"""Dark Software Factory Operating System (DarkOS) Orchestrator."""

from typing import Any

__version__ = "3.0.1"
__author__ = "Dark Software Factory Swarm"

__all__ = ["__version__", "WorkspaceManager", "ECOSYSTEM_DOMAINS"]


def __getattr__(name: str) -> Any:
    # Lazy so that "import darkos" does not load the control plane (see docs/ARCHITECTURE_REVIEW.md P1.1).
    if name in ("WorkspaceManager", "ECOSYSTEM_DOMAINS"):
        from . import workspace

        value = getattr(workspace, name)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
