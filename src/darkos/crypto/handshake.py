"""
DarkOS Authenticated Key Exchange (AKE) & Mutual Mesh Attestation Engine.
Implements 3-Way Zero-Trust Handshake, Stratum Validation, and Session Key Derivation.
"""

from __future__ import annotations

import hashlib
import os
import time
from typing import Optional, Tuple

from cryptography.hazmat.primitives.asymmetric import x25519

from .cipher import AEADCipher
from .handshake_models import (
    ClientAuth,
    ClientHello,
    HandshakeError,
    HandshakeState,
    ServerChallenge,
    SessionContext,
    StratumPrivilegeError,
)
from .identity import ComponentPKIEngine
from .models import ComponentIdentityDocument, TrustAnchor


class HandshakeClientSession:
    """Client-side state machine for 3-way handshake."""

    def __init__(
        self,
        client_cid: ComponentIdentityDocument,
        client_signing_priv: bytes,
        ephem_priv: x25519.X25519PrivateKey,
        nonce_a: bytes,
    ) -> None:
        self.client_cid = client_cid
        self.client_signing_priv = client_signing_priv
        self.ephem_priv = ephem_priv
        self.nonce_a = nonce_a
        self.state = HandshakeState.HELLO_SENT

    def process_server_challenge(
        self,
        challenge: ServerChallenge,
        trust_anchor: Optional[TrustAnchor] = None,
        max_stratum: Optional[int] = None,
    ) -> Tuple[ClientAuth, SessionContext]:
        if self.state != HandshakeState.HELLO_SENT:
            raise HandshakeError(f"Invalid client handshake state: {self.state}")

        # 1. Verify Server CID
        valid, errors = ComponentPKIEngine.verify_cid(challenge.server_cid, trust_anchor=trust_anchor)
        if not valid:
            self.state = HandshakeState.FAILED
            raise HandshakeError(f"Server CID verification failed: {', '.join(errors)}")

        # 2. Verify Stratum policy
        if max_stratum is not None and challenge.server_cid.stratum > max_stratum:
            self.state = HandshakeState.FAILED
            raise StratumPrivilegeError(
                f"Server stratum {challenge.server_cid.stratum} exceeds maximum allowed {max_stratum}"
            )

        # 3. Verify Server Signature
        server_pub = bytes.fromhex(challenge.server_cid.signing_public_key)
        nonce_b = bytes.fromhex(challenge.nonce_b)
        server_ephem_pub = bytes.fromhex(challenge.ephemeral_public_key)
        ephem_a_pub = self.ephem_priv.public_key().public_bytes_raw()

        expected_sig_data = self.nonce_a + nonce_b + ephem_a_pub + server_ephem_pub
        sig_bytes = bytes.fromhex(challenge.server_signature)
        if not ComponentPKIEngine.verify(server_pub, expected_sig_data, sig_bytes):
            self.state = HandshakeState.FAILED
            raise HandshakeError("Server challenge signature verification failed")

        # 4. Compute Client Auth Signature
        client_sig_data = nonce_b + self.nonce_a + server_ephem_pub + ephem_a_pub
        client_sig = ComponentPKIEngine.sign(self.client_signing_priv, client_sig_data)
        now_us = int(time.time() * 1_000_000)
        auth = ClientAuth(client_signature=client_sig.hex(), timestamp_us=now_us)

        # 5. Derive Shared Secret & Session Key
        peer_pub_obj = x25519.X25519PublicKey.from_public_bytes(server_ephem_pub)
        shared_secret = self.ephem_priv.exchange(peer_pub_obj)
        salt = self.nonce_a + nonce_b
        session_key = AEADCipher.derive_aead_key(shared_secret, salt=salt)

        session_id = hashlib.sha256(salt + shared_secret).hexdigest()[:32]
        session = SessionContext(
            session_id=session_id,
            local_component_id=self.client_cid.component_id,
            peer_cid=challenge.server_cid,
            session_key=session_key,
            established_at=time.time(),
        )
        self.state = HandshakeState.AUTHENTICATED
        return auth, session


class HandshakeServerSession:
    """Server-side state machine for 3-way handshake."""

    def __init__(
        self,
        server_cid: ComponentIdentityDocument,
        client_cid: ComponentIdentityDocument,
        shared_secret: bytes,
        session_key: bytes,
        session_id: str,
        nonce_a: bytes,
        nonce_b: bytes,
        server_ephem_pub: bytes,
        client_ephem_pub: bytes,
    ) -> None:
        self.server_cid = server_cid
        self.client_cid = client_cid
        self.shared_secret = shared_secret
        self.session_key = session_key
        self.session_id = session_id
        self.nonce_a = nonce_a
        self.nonce_b = nonce_b
        self.server_ephem_pub = server_ephem_pub
        self.client_ephem_pub = client_ephem_pub
        self.state = HandshakeState.CHALLENGE_SENT

    def complete(self, auth: ClientAuth) -> SessionContext:
        if self.state != HandshakeState.CHALLENGE_SENT:
            raise HandshakeError(f"Invalid server handshake state: {self.state}")

        client_pub = bytes.fromhex(self.client_cid.signing_public_key)
        expected_sig_data = self.nonce_b + self.nonce_a + self.server_ephem_pub + self.client_ephem_pub
        sig_bytes = bytes.fromhex(auth.client_signature)

        if not ComponentPKIEngine.verify(client_pub, expected_sig_data, sig_bytes):
            self.state = HandshakeState.FAILED
            raise HandshakeError("Client auth signature verification failed")

        self.state = HandshakeState.AUTHENTICATED
        return SessionContext(
            session_id=self.session_id,
            local_component_id=self.server_cid.component_id,
            peer_cid=self.client_cid,
            session_key=self.session_key,
            established_at=time.time(),
        )


class MutualAuthHandshake:
    """Orchestrates 3-way authenticated key exchange and mutual peer attestation."""

    @staticmethod
    def initiate_client(
        client_cid: ComponentIdentityDocument, client_signing_priv: bytes
    ) -> Tuple[ClientHello, HandshakeClientSession]:
        """Client step 1: initiate handshake."""
        ephem_priv = x25519.X25519PrivateKey.generate()
        ephem_pub_bytes = ephem_priv.public_key().public_bytes_raw()
        nonce_a = os.urandom(16)
        now_us = int(time.time() * 1_000_000)

        hello = ClientHello(
            ephemeral_public_key=ephem_pub_bytes.hex(),
            client_cid=client_cid,
            nonce_a=nonce_a.hex(),
            timestamp_us=now_us,
        )
        session = HandshakeClientSession(
            client_cid=client_cid,
            client_signing_priv=client_signing_priv,
            ephem_priv=ephem_priv,
            nonce_a=nonce_a,
        )
        return hello, session

    @staticmethod
    def process_client_hello(
        hello: ClientHello,
        server_cid: ComponentIdentityDocument,
        server_signing_priv: bytes,
        trust_anchor: Optional[TrustAnchor] = None,
        max_stratum: Optional[int] = None,
    ) -> Tuple[ServerChallenge, HandshakeServerSession]:
        """Server step 2: process hello and generate challenge."""
        # 1. Verify Client CID
        valid, errors = ComponentPKIEngine.verify_cid(hello.client_cid, trust_anchor=trust_anchor)
        if not valid:
            raise HandshakeError(f"Client CID verification failed: {', '.join(errors)}")

        # 2. Check Stratum Privilege
        if max_stratum is not None and hello.client_cid.stratum > max_stratum:
            raise StratumPrivilegeError(
                f"Client stratum {hello.client_cid.stratum} exceeds allowed threshold {max_stratum}"
            )

        # 3. Generate Server Ephemeral Key & Nonce
        server_ephem_priv = x25519.X25519PrivateKey.generate()
        server_ephem_pub = server_ephem_priv.public_key().public_bytes_raw()
        nonce_b = os.urandom(16)
        nonce_a = bytes.fromhex(hello.nonce_a)
        client_ephem_pub = bytes.fromhex(hello.ephemeral_public_key)

        # 4. Sign Challenge Data
        sig_data = nonce_a + nonce_b + client_ephem_pub + server_ephem_pub
        sig = ComponentPKIEngine.sign(server_signing_priv, sig_data)
        now_us = int(time.time() * 1_000_000)

        challenge = ServerChallenge(
            ephemeral_public_key=server_ephem_pub.hex(),
            server_cid=server_cid,
            nonce_b=nonce_b.hex(),
            timestamp_us=now_us,
            server_signature=sig.hex(),
        )

        # 5. Derive Shared Secret & Key
        peer_pub_obj = x25519.X25519PublicKey.from_public_bytes(client_ephem_pub)
        shared_secret = server_ephem_priv.exchange(peer_pub_obj)
        salt = nonce_a + nonce_b
        session_key = AEADCipher.derive_aead_key(shared_secret, salt=salt)
        session_id = hashlib.sha256(salt + shared_secret).hexdigest()[:32]

        server_session = HandshakeServerSession(
            server_cid=server_cid,
            client_cid=hello.client_cid,
            shared_secret=shared_secret,
            session_key=session_key,
            session_id=session_id,
            nonce_a=nonce_a,
            nonce_b=nonce_b,
            server_ephem_pub=server_ephem_pub,
            client_ephem_pub=client_ephem_pub,
        )
        return challenge, server_session
