"""Single owner of DarkOS-managed state, cache, and ecosystem locations.

Every default location under the user's home directory is derived here, so all
of them can be relocated with environment variables:

- ``DARKOS_CACHE_DIR``      (default ``~/.cache/darkos``): quarantine, feed database
- ``DARKOS_HOME``           (default ``~/.darkos``): registry, raft log, identities, telemetry spool
- ``DARKOS_ECOSYSTEM_ROOT`` (default ``~/ecosystem``): root of the sibling repository fleet

An empty variable counts as unset. ``DARKOS_KEYSTORE_DIR`` (read by
``darkos.crypto.keystore``) still takes precedence over ``keystore`` below.
This module must stay dependency-free (stdlib only) so any package can import it.
"""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DarkOSPaths:
    """Resolved DarkOS locations. Build with ``darkos_paths()``."""

    cache: Path
    state: Path
    ecosystem_root: Path

    @classmethod
    def from_env(cls) -> "DarkOSPaths":
        home = Path.home()
        return cls(
            cache=Path(os.environ.get("DARKOS_CACHE_DIR") or home / ".cache" / "darkos"),
            state=Path(os.environ.get("DARKOS_HOME") or home / ".darkos"),
            ecosystem_root=Path(os.environ.get("DARKOS_ECOSYSTEM_ROOT") or home / "ecosystem"),
        )

    @property
    def quarantine(self) -> Path:
        return self.cache / "quarantine"

    @property
    def admitted_manifest(self) -> Path:
        return self.quarantine / "admitted" / "admitted_fleet.json"

    @property
    def raw_crawls(self) -> Path:
        return self.cache / "quarantine" / "raw_crawls"

    @property
    def feed_db(self) -> Path:
        return self.cache / "feed" / "sensory_graph.db"

    @property
    def substrate_cache(self) -> Path:
        """Private (0700) cache for substrate binaries and build trees. Never a shared temp dir."""
        return self.cache / "substrates"

    @property
    def registry(self) -> Path:
        return self.state / "registry"

    @property
    def raft(self) -> Path:
        return self.state / "raft"

    @property
    def keystore(self) -> Path:
        return self.state / "identities"

    @property
    def telemetry_spool(self) -> Path:
        return self.state / "telemetry" / "spool"


def darkos_paths() -> DarkOSPaths:
    """Resolve locations from the current environment. Not cached: call at the point of use."""
    return DarkOSPaths.from_env()
