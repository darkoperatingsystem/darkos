"""
DarkOS Control Layer: Ontological Cryptographic PKI (`dsfo:CryptographicPKIProviderRole`)
& Distributed Mesh Bus (`dsfo:DistributedMeshBusRole`) Provider Helpers.
Implements Standard 47 & Inv-Onto-Bind-01 (pluggable, removable ontological role resolution).
"""

import logging
import os
from pathlib import Path
import secrets
from typing import Dict, Mapping, Optional

from .postoffice_signing import sign_event, verify_event
from ..control.substrate_registry import SubstrateProvider, SubstrateRegistry, SubstrateRole, default_registry
from ..state_paths import darkos_paths
from ..substrates.build import locate_binary
from ..substrates.bus import NativePki
from ..substrates.errors import SubstrateUnavailable

log = logging.getLogger(__name__)


def get_bus_provider(registry: Optional[SubstrateRegistry] = None) -> Optional[SubstrateProvider]:
    """Resolves the active `dsfo:DistributedMeshBusRole` provider from the ontological registry."""
    return (registry or default_registry()).resolve_primary(SubstrateRole.DISTRIBUTED_MESH_BUS)


def get_pki_provider(registry: Optional[SubstrateRegistry] = None) -> Optional[SubstrateProvider]:
    """Resolves the active `dsfo:CryptographicPKIProviderRole` provider from the ontological registry."""
    return (registry or default_registry()).resolve_primary(SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER)


def get_mgtls_binary(registry: Optional[SubstrateRegistry] = None) -> Optional[Path]:
    """Locates an already built, trusted CLI binary for the active PKI provider. Never builds (`darkos substrate build pki`)."""
    return locate_binary(get_pki_provider(registry))


def provision_mgtls_certificates(
    store_dir: Path,
    cert_name: str = "darkos-node",
    registry: Optional[SubstrateRegistry] = None,
) -> Optional[Dict[str, Path]]:
    """
    Invokes the active `dsfo:CryptographicPKIProviderRole` provider to initialize a Root CA
    and issue an Ed25519 mTLS certificate inside `store_dir` (zero writes to sibling checkouts).
    """
    provider = get_pki_provider(registry)
    if provider and provider.adapter is not None:
        return provider.adapter(store_dir, cert_name=cert_name)

    pki_bin = locate_binary(provider)
    if not pki_bin:
        return None
    store_dir = Path(store_dir).resolve()
    store_dir.mkdir(parents=True, exist_ok=True)
    try:
        return NativePki(pki_bin).issue(store_dir, cert_name)
    except SubstrateUnavailable as exc:
        log.warning("mgtls PKI unavailable, no mTLS material provisioned: %s", exc)
        return None


POSTOFFICE_SECRET_ENV = "DARKOS_POSTOFFICE_SECRET"


def load_postoffice_secret() -> str:
    """PostOffice HMAC secret from $DARKOS_POSTOFFICE_SECRET, else a per-install 0600 keystore file. No built-in default."""
    env = os.environ.get(POSTOFFICE_SECRET_ENV)
    if env:
        if len(env) < 32:
            raise ValueError(f"{POSTOFFICE_SECRET_ENV} must be at least 32 characters")
        return env
    store = Path(os.environ.get("DARKOS_KEYSTORE_DIR") or darkos_paths().keystore)
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = store / "postoffice.secret"
    if not path.exists():  # publish atomically via link(): readers never see a partially written file
        tmp = store / f".postoffice.secret.{os.getpid()}.{secrets.token_hex(4)}"
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "w") as f:
            f.write(secrets.token_hex(32))
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(tmp, path)
        except FileExistsError:
            pass
        finally:
            tmp.unlink()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, encoding="utf-8") as f:
        st = os.fstat(fd)
        secret = f.read().strip()
    if st.st_uid != os.getuid() or st.st_mode & 0o077 or len(secret) < 32:
        raise PermissionError(f"Refusing insecure PostOffice secret {path} (need owner-only 0600 file, >=32 chars)")
    return secret


def sign_postoffice_event(payload: str, kid: str, secret: str) -> Dict[str, str]:
    """Compat wrapper: canonical signer lives in `postoffice_signing` (byte-equal to the provider's)."""
    return sign_event(payload, kid, secret)


def verify_postoffice_event(envelope: Mapping[str, str], kid: str, secret: str) -> bool:
    """Compat wrapper: canonical local verifier; no foreign import, no fallback."""
    return verify_event(envelope, kid, secret)
