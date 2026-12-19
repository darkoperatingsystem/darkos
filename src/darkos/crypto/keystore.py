"""
DarkOS Local Cryptographic KeyStore.
Implements hermetic, permission-hardened storage (POSIX 0600) and zeroization.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import tempfile
from typing import List, Optional

from ..state_paths import darkos_paths
from .identity import CryptoError
from .models import ComponentIdentityDocument, KeyPair, KeyType, TrustAnchor


class KeyStoreError(CryptoError):
    """Raised when storage, retrieval, or permission enforcement fails."""


class LocalKeyStore:
    """Manages local filesystem persistence of asymmetric keys and identity documents."""

    def __init__(self, root_dir: Optional[Path] = None, enforce_permissions: bool = True) -> None:
        if root_dir:
            self.root_dir = Path(root_dir).resolve()
        else:
            env_path = os.environ.get("DARKOS_KEYSTORE_DIR")
            if env_path:
                self.root_dir = Path(env_path).resolve()
            else:
                self.root_dir = darkos_paths().keystore.resolve()

        self.enforce_permissions = enforce_permissions
        self._ensure_keystore_dir()

    def _ensure_keystore_dir(self) -> None:
        """Create keystore directory with restricted 0700 permissions."""
        self.root_dir.mkdir(parents=True, exist_ok=True)
        if os.name == "posix":
            try:
                os.chmod(self.root_dir, 0o700)
            except OSError:
                pass

    @staticmethod
    def zeroize_buffer(buf: bytearray) -> None:
        """Securely wipe memory buffer containing cryptographic material."""
        for i in range(len(buf)):
            buf[i] = 0

    def _atomic_write(self, target_path: Path, content: bytes, mode: int = 0o600) -> Path:
        """Write content to temporary file, enforce permissions, and atomically replace."""
        target_path.parent.mkdir(parents=True, exist_ok=True)
        prefix = f".tmp_{target_path.name}_"
        with tempfile.NamedTemporaryFile(dir=target_path.parent, prefix=prefix, delete=False) as tf:
            tf.write(content)
            tf.flush()
            os.fsync(tf.fileno())
            tmp_name = tf.name

        if os.name == "posix":
            os.chmod(tmp_name, mode)
        os.replace(tmp_name, target_path)
        return target_path

    def _check_key_permissions(self, path: Path) -> None:
        """Verify that private key file is strictly restricted to owner."""
        if os.name == "posix" and self.enforce_permissions:
            st = path.stat()
            if st.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
                raise KeyStoreError(
                    f"Insecure private key permissions on {path}: "
                    f"mode is {oct(st.st_mode)}, expected 0600 (group/world readable)."
                )

    def save_key(self, component_id: str, keypair: KeyPair) -> Path:
        """Persist private key (0600) and public key (0644) for a component."""
        priv_path = self.root_dir / f"{component_id}.{keypair.key_type.value}.key"
        pub_path = self.root_dir / f"{component_id}.{keypair.key_type.value}.pub"

        if keypair.private_bytes:
            self._atomic_write(priv_path, keypair.private_bytes, mode=0o600)

        self._atomic_write(pub_path, keypair.public_bytes, mode=0o644)
        return priv_path

    def load_key(self, component_id: str, key_type: KeyType) -> KeyPair:
        """Load private and public keys for a component, verifying file permissions."""
        priv_path = self.root_dir / f"{component_id}.{key_type.value}.key"
        pub_path = self.root_dir / f"{component_id}.{key_type.value}.pub"

        if not pub_path.exists():
            raise KeyStoreError(f"Public key not found for {component_id}: {pub_path}")

        pub_bytes = pub_path.read_bytes()
        priv_bytes: Optional[bytes] = None

        if priv_path.exists():
            self._check_key_permissions(priv_path)
            priv_bytes = priv_path.read_bytes()

        return KeyPair(key_type=key_type, public_bytes=pub_bytes, private_bytes=priv_bytes)

    def save_cid(self, cid: ComponentIdentityDocument) -> Path:
        """Persist Component Identity Document with 0644 permissions."""
        cid_path = self.root_dir / f"{cid.component_id}.cid.json"
        content = cid.to_json(indent=2).encode("utf-8")
        return self._atomic_write(cid_path, content, mode=0o644)

    def load_cid(self, component_id: str) -> ComponentIdentityDocument:
        """Load Component Identity Document from disk."""
        cid_path = self.root_dir / f"{component_id}.cid.json"
        if not cid_path.exists():
            raise KeyStoreError(f"CID file not found for {component_id}: {cid_path}")
        try:
            return ComponentIdentityDocument.from_json(cid_path.read_text(encoding="utf-8"))
        except Exception as e:
            raise KeyStoreError(f"Failed to parse CID document {cid_path}: {e}") from e

    def save_trust_anchor(self, anchor: TrustAnchor) -> Path:
        """Persist root trust anchor with 0644 permissions."""
        anchor_path = self.root_dir / "root_anchor.json"
        content = json.dumps(anchor.to_dict(), indent=2, sort_keys=True).encode("utf-8")
        return self._atomic_write(anchor_path, content, mode=0o644)

    def load_trust_anchor(self) -> Optional[TrustAnchor]:
        """Load root trust anchor if configured."""
        anchor_path = self.root_dir / "root_anchor.json"
        if not anchor_path.exists():
            return None
        try:
            data = json.loads(anchor_path.read_text(encoding="utf-8"))
            return TrustAnchor.from_dict(data)
        except Exception as e:
            raise KeyStoreError(f"Failed to read root trust anchor {anchor_path}: {e}") from e

    def list_identities(self) -> List[str]:
        """Enumerate all component IDs registered in the keystore."""
        identities = set()
        for f in self.root_dir.glob("*.cid.json"):
            identities.add(f.name[:-9])
        return sorted(list(identities))
