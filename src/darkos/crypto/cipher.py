"""
DarkOS AEAD Envelope Cipher & Key Derivation Subsystem.
Implements X25519 ECDH, HKDF-SHA256, and ChaCha20-Poly1305 (RFC 8439 / Standard 47).
"""

from __future__ import annotations

import os
import struct
import time
from typing import Optional, Tuple

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import x25519
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .identity import CryptoError

AEAD_INFO_CONTEXT = b"darkos.mesh.v2.session.aead"


class AEADCipherError(CryptoError):
    """Raised when encryption, decryption, or key derivation fails."""


class AEADCipher:
    """Core cryptographic engine for X25519 ECDH and ChaCha20-Poly1305 AEAD."""

    @staticmethod
    def derive_aead_key(
        shared_secret: bytes, salt: bytes, info: bytes = AEAD_INFO_CONTEXT
    ) -> bytes:
        """Derive a 256-bit symmetric key using HKDF-SHA256."""
        try:
            hkdf = HKDF(
                algorithm=hashes.SHA256(),
                length=32,
                salt=salt,
                info=info,
            )
            return hkdf.derive(shared_secret)
        except Exception as e:
            raise AEADCipherError(f"HKDF key derivation failed: {e}") from e

    @staticmethod
    def compute_ecdh_shared_secret(
        private_key_bytes: bytes, peer_public_key_bytes: bytes
    ) -> bytes:
        """Compute X25519 ECDH raw 32-byte shared secret."""
        try:
            priv = x25519.X25519PrivateKey.from_private_bytes(private_key_bytes)
            peer_pub = x25519.X25519PublicKey.from_public_bytes(peer_public_key_bytes)
            return priv.exchange(peer_pub)
        except Exception as e:
            raise AEADCipherError(f"ECDH shared secret computation failed: {e}") from e

    @staticmethod
    def generate_nonce(seq: int = 0) -> bytes:
        """Generate a 12-byte (96-bit) nonce: 8-byte big-endian sequence/time + 4-byte random salt."""
        if seq == 0:
            seq = int(time.time() * 1_000_000)
        salt = os.urandom(4)
        return struct.pack(">Q", seq) + salt

    @classmethod
    def encrypt_payload(
        cls,
        plaintext: bytes,
        recipient_x25519_pub: bytes,
        aad: bytes,
        nonce: Optional[bytes] = None,
    ) -> Tuple[bytes, bytes, bytes]:
        """
        Encrypt plaintext using ephemeral X25519 ECDH and ChaCha20-Poly1305.
        Returns: (ciphertext_with_tag, ephemeral_public_key, nonce)
        """
        try:
            ephemeral_priv = x25519.X25519PrivateKey.generate()
            ephemeral_pub_bytes = ephemeral_priv.public_key().public_bytes_raw()

            peer_pub = x25519.X25519PublicKey.from_public_bytes(recipient_x25519_pub)
            shared_secret = ephemeral_priv.exchange(peer_pub)

            used_nonce = nonce if nonce is not None else cls.generate_nonce()
            if len(used_nonce) != 12:
                raise AEADCipherError(f"Nonce must be exactly 12 bytes, got {len(used_nonce)}")

            symmetric_key = cls.derive_aead_key(shared_secret, salt=used_nonce)
            cipher = ChaCha20Poly1305(symmetric_key)
            ciphertext = cipher.encrypt(used_nonce, plaintext, aad)

            return ciphertext, ephemeral_pub_bytes, used_nonce
        except AEADCipherError:
            raise
        except Exception as e:
            raise AEADCipherError(f"AEAD encryption failed: {e}") from e

    @classmethod
    def decrypt_payload(
        cls,
        ciphertext_with_tag: bytes,
        recipient_x25519_priv: bytes,
        ephemeral_x25519_pub: bytes,
        nonce: bytes,
        aad: bytes,
    ) -> bytes:
        """
        Decrypt ciphertext using recipient's private X25519 key and sender's ephemeral public key.
        Returns decrypted plaintext bytes. Raises AEADCipherError if tampered.
        """
        try:
            if len(nonce) != 12:
                raise AEADCipherError(f"Nonce must be exactly 12 bytes, got {len(nonce)}")

            shared_secret = cls.compute_ecdh_shared_secret(
                recipient_x25519_priv, ephemeral_x25519_pub
            )
            symmetric_key = cls.derive_aead_key(shared_secret, salt=nonce)
            cipher = ChaCha20Poly1305(symmetric_key)

            return cipher.decrypt(nonce, ciphertext_with_tag, aad)
        except InvalidTag as e:
            raise AEADCipherError("AEAD authentication tag mismatch: payload or AAD tampered") from e
        except Exception as e:
            raise AEADCipherError(f"AEAD decryption failed: {e}") from e
