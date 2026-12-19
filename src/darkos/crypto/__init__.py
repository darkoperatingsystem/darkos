"""
DarkOS Cryptographic Identity & Zero-Trust Mesh Subsystem.
Implements Standard 05, Standard 28, Standard 29, Standard 43, and Standard 47 for Component PKI & Wire Mesh.
"""

from .cipher import AEADCipher, AEADCipherError
from .gateway import GatewayAuthenticationError, SecurityGateway
from .handshake import (
    HandshakeClientSession,
    HandshakeServerSession,
    MutualAuthHandshake,
)
from .handshake_models import (
    ClientAuth,
    ClientHello,
    HandshakeError,
    HandshakeState,
    ServerChallenge,
    SessionContext,
    StratumPrivilegeError,
)
from .identity import (
    CIDValidationError,
    ComponentPKIEngine,
    CryptoError,
    SignatureVerificationError,
)
from .keystore import KeyStoreError, LocalKeyStore
from .models import ComponentIdentityDocument, KeyPair, KeyType, TrustAnchor
from .paseto import PasetoError, PasetoTokenEngine
from .replay import ReplayDetector, ReplayError
from .wire import DAWP2Frame, WireSecurityError

__all__ = [
    "KeyType",
    "KeyPair",
    "ComponentIdentityDocument",
    "TrustAnchor",
    "ComponentPKIEngine",
    "CryptoError",
    "SignatureVerificationError",
    "CIDValidationError",
    "LocalKeyStore",
    "KeyStoreError",
    "AEADCipher",
    "AEADCipherError",
    "DAWP2Frame",
    "WireSecurityError",
    "HandshakeError",
    "StratumPrivilegeError",
    "HandshakeState",
    "ClientHello",
    "ServerChallenge",
    "ClientAuth",
    "SessionContext",
    "HandshakeClientSession",
    "HandshakeServerSession",
    "MutualAuthHandshake",
    "ReplayDetector",
    "ReplayError",
    "PasetoTokenEngine",
    "PasetoError",
    "SecurityGateway",
    "GatewayAuthenticationError",
]
