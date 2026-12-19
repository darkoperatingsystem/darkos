"""
DarkOS Control Layer: Substrate Trust Checks.
Decides which substrate binaries and provider roots DarkOS may execute or import:
binaries must be owned by the user (or root) and not replaceable by others, the
substrate cache lives in the user-private DARKOS_CACHE_DIR (never a shared temp
dir), repo-supplied `system_harmony` paths are honoured only for operator-trusted roots,
and only registry-trusted checkouts may be compiled (build scripts run arbitrary code).
"""

import os
import sys
from pathlib import Path

from ..state_paths import darkos_paths
from ..substrates.invokers import trusted_executable

__all__ = ["trusted_executable"]

TRUST_REPO_HARMONY_ENV = "DARKOS_TRUST_REPO_HARMONY"
TRUSTED_ROOTS_ENV = "DARKOS_TRUSTED_SUBSTRATE_ROOTS"  # os.pathsep-separated operator allowlist


def substrate_cache_dir() -> Path:
    """Returns the user-private (0700) substrate cache under DARKOS_CACHE_DIR."""
    d = darkos_paths().substrate_cache
    d.mkdir(mode=0o700, parents=True, exist_ok=True)
    return d


def within_ecosystem(path: Path) -> bool:
    return path.resolve().is_relative_to(darkos_paths().ecosystem_root.resolve())


def operator_trusted_root(path: Path) -> bool:
    """True if the operator opted in globally or `path` lies under a root listed in $DARKOS_TRUSTED_SUBSTRATE_ROOTS."""
    if os.environ.get(TRUST_REPO_HARMONY_ENV) == "1":
        return True
    real = path.resolve()
    roots = [r for r in os.environ.get(TRUSTED_ROOTS_ENV, "").split(os.pathsep) if r]
    return any(real.is_relative_to(Path(r).expanduser().resolve()) for r in roots)


def harmony_override_allowed(path: Path, warn: bool = True) -> bool:
    """A repo's config may only redirect a provider to an operator-trusted root (never to itself or a peer repo)."""
    if operator_trusted_root(path):
        return True
    if warn:
        print(f"⚠️ [DarkOS] Ignoring untrusted system_harmony path {path} (list it in {TRUSTED_ROOTS_ENV} to trust)", file=sys.stderr)
    return False


def build_allowed(provider: "object") -> bool:
    """Only registry-resolved default/operator-trusted checkouts may be compiled; custom and repo-chosen roots never."""
    return getattr(provider, "metadata", {}).get("trusted_root") is True
