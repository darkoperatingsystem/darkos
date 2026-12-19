"""Explicit substrate build and binary lookup. Building happens only via ``darkos substrate build``."""

import logging
from pathlib import Path
import shutil
from typing import Any, List, Optional

from ..control.command_policy import run_argv
from ..state_paths import darkos_paths
from .errors import SubstrateUnavailable
from .invokers import trusted_executable

log = logging.getLogger("darkos.substrates")
BUILD_TIMEOUT_S = 600.0


def cached_binary_path(provider: Any) -> Path:
    return darkos_paths().substrate_cache / "bin" / provider.provider_id


def locate_binary(provider: Any) -> Optional[Path]:
    """Pure lookup: a trusted entrypoint, else a trusted previously built cache binary. Never builds."""
    if provider is None:
        return None
    if provider.entrypoint_bin and trusted_executable(provider.entrypoint_bin):
        return provider.entrypoint_bin
    cached = cached_binary_path(provider)
    return cached.resolve() if trusted_executable(cached) else None


def build_kind(provider: Any) -> Optional[str]:
    root = provider.root_path
    if (root / "Cargo.toml").is_file():
        return "cargo"
    if (root / "go.mod").is_file():
        return "go"
    return None


def build(provider: Any) -> Path:
    """Builds a registry-trusted checkout out-of-tree into the user-private cache; raises ``SubstrateUnavailable``."""
    if getattr(provider, "metadata", {}).get("trusted_root") is not True:
        raise SubstrateUnavailable(f"{provider.provider_id}: only registry-trusted checkouts may be built")
    kind = build_kind(provider)
    if kind is None or not shutil.which("cargo" if kind == "cargo" else "go"):
        raise SubstrateUnavailable(f"{provider.provider_id}: no Cargo.toml/go.mod or toolchain not installed")
    cache = darkos_paths().substrate_cache
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    out = cached_binary_path(provider)
    out.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    root, pid = provider.root_path, provider.provider_id
    if kind == "cargo":
        target = cache / f"{pid}-target"
        argv: List[str] = ["cargo", "build", "--manifest-path", str(root / "Cargo.toml"),
                           "--target-dir", str(target), "--locked", "-q"]
        built: Optional[Path] = target / "debug" / pid
    else:
        argv, built = ["go", "build", "-C", str(root), "-o", str(out), f"./src/cmd/{pid}"], None
    rc, _, err = run_argv(argv, timeout=BUILD_TIMEOUT_S)
    if rc != 0:
        log.warning("substrate build failed for %s: %s", pid, err.strip()[-300:])
        raise SubstrateUnavailable(f"{pid}: {kind} build failed (exit {rc})")
    if built is not None:
        if not built.is_file():
            raise SubstrateUnavailable(f"{pid}: build produced no binary at {built}")
        shutil.copy2(built, out)
    out.chmod(0o755)  # drop umask group-write so trusted_executable accepts it
    if not trusted_executable(out):
        raise SubstrateUnavailable(f"{pid}: built binary at {out} is not a trusted executable")
    return out.resolve()
