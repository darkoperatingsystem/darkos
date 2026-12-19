"""
DarkOS Control Layer: Tier 4 Distributed Mesh Bus (`dsfo:DistributedMeshBusRole`)
& Cryptographic PKI (`dsfo:CryptographicPKIProviderRole`) Transport.
Implements Standard 47 & Inv-Onto-Bind-01 (pluggable, removable ontological role resolution).
"""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import queue
import secrets
import socket
import ssl
import time
from typing import Any, Dict, Optional, Tuple, Union

from ..control.mesh_frame import DAWPFrame, WireProtocolError
from .mgtls_pki import (
    get_bus_provider,
    get_mgtls_binary,
    get_pki_provider,
    load_postoffice_secret,
    provision_mgtls_certificates,
)
from ..control.provider_status import provider_list
from .postoffice_signing import ReplayGuard, sign_event, verify_event
from ..control.substrate_registry import SubstrateRole
from ..crypto.wire import DAWP2Frame

AnyFrame = Union[DAWPFrame, DAWP2Frame]


@dataclass
class MgTLSConfig:
    """Ontological `dsfo:CryptographicPKIProviderRole` X.509 Mutual TLS configuration and validator."""

    ca_cert: Optional[Path] = None
    client_cert: Optional[Path] = None
    client_key: Optional[Path] = None
    require_mtls: bool = True

    @classmethod
    def from_mgtls_store(
        cls,
        store_dir: Path,
        cert_name: str = "darkos-node",
    ) -> "MgTLSConfig":
        """Provisions a live X.509 CA + leaf mTLS certificate bundle via `dsfo:CryptographicPKIProviderRole`."""
        paths = provision_mgtls_certificates(store_dir, cert_name=cert_name)
        if not paths:
            return cls(require_mtls=True)
        return cls(
            ca_cert=paths["ca_cert"],
            client_cert=paths["client_cert"],
            client_key=paths["client_key"],
            require_mtls=True,
        )

    def verify(self) -> Tuple[bool, str]:
        """
        Verifies X.509 certificate and private key artifacts fail-closed (CWE-295).
        Rejects missing files, directories, untrusted symlinks, or non-PEM payloads.
        """
        if not self.require_mtls:
            return True, "mTLS enforcement disabled (plaintext/local loopback mode)"

        for label, path in (
            ("ca_cert", self.ca_cert),
            ("client_cert", self.client_cert),
            ("client_key", self.client_key),
        ):
            if path is None:
                return False, f"Missing mandatory mgtls X.509 artifact: {label}"
            p = Path(path)
            if p.is_symlink():
                return False, f"Untrusted symlink rejected for {label}: {p}"
            if not p.is_file():
                return False, f"Certificate artifact not found for {label}: {p}"
            try:
                content = p.read_text(encoding="utf-8")
            except OSError as exc:
                return False, f"Failed to read {label}: {exc}"
            if "-----BEGIN " not in content:
                return False, f"Invalid PEM header in {label}: {p}"

        return True, "mgtls X.509 mutual authentication configuration verified"

    def create_ssl_context(self, server_side: bool = False) -> ssl.SSLContext:
        """Builds a strict TLS 1.3 mutual-authentication SSLContext."""
        ok, reason = self.verify()
        if not ok:
            raise ssl.SSLError(reason)
        protocol = ssl.PROTOCOL_TLS_SERVER if server_side else ssl.PROTOCOL_TLS_CLIENT
        ctx = ssl.SSLContext(protocol)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.verify_mode = ssl.CERT_REQUIRED
        if self.ca_cert and self.client_cert and self.client_key:
            ctx.load_verify_locations(cafile=str(self.ca_cert))
            ctx.load_cert_chain(certfile=str(self.client_cert), keyfile=str(self.client_key))
        return ctx


class PostOfficeTransport:
    """
    Tier 4: Distributed Mesh Messaging Transport bound to `dsfo:DistributedMeshBusRole`
    and secured via `dsfo:CryptographicPKIProviderRole` X.509 mutual TLS (Standard 47).
    """

    tier: int = 4
    name: str = "postoffice_mtls"
    SUPPORTED_PROTOCOLS = ("mqtt5", "mqtt6", "amqp", "kafka")
    REPLAY_WINDOW_S: int = 300
    PLAINTEXT_ENV = "DARKOS_ALLOW_PLAINTEXT_POSTOFFICE"

    def __init__(
        self,
        protocol: str = "mqtt5",
        host: str = "127.0.0.1",
        port: int = 8883,
        mgtls_config: Optional[MgTLSConfig] = None,
        loopback_mode: bool = True,
        signing_kid: str = "darkos-k1",
        signing_secret: Optional[str] = None,
    ) -> None:
        if protocol not in self.SUPPORTED_PROTOCOLS:
            raise ValueError(f"Unsupported PostOffice protocol '{protocol}'. Expected one of {self.SUPPORTED_PROTOCOLS}")
        self.protocol = protocol
        self.host = host
        self.port = port
        self.mgtls_config = mgtls_config or MgTLSConfig(require_mtls=False)
        self.loopback_mode = loopback_mode
        self.signing_kid = signing_kid
        self._signing_secret = signing_secret  # resolved lazily: no keystore I/O at construction
        self._queue: queue.Queue = queue.Queue(maxsize=4096)
        self._replay = ReplayGuard(window_s=self.REPLAY_WINDOW_S)

    @property
    def signing_secret(self) -> str:
        if self._signing_secret is None:
            self._signing_secret = load_postoffice_secret()
        return self._signing_secret

    def format_envelope(self, frame: AnyFrame) -> bytes:
        """Encapsulates a DAWP-1/DAWP-2 binary frame into a signed wire envelope."""
        bus_prov = get_bus_provider()
        raw_bytes = frame.pack()
        body = {
            "bus": bus_prov.provider_id if bus_prov else "PostOffice",
            "role_iri": SubstrateRole.DISTRIBUTED_MESH_BUS,
            "protocol": self.protocol,
            "topic": frame.topic,
            "source_id": str(frame.source_id),
            "target_id": str(frame.target_id),
            "causality_token": str(frame.causality_token),
            "mtls_required": self.mgtls_config.require_mtls,
            "frame_hex": raw_bytes.hex(),
            "ts": int(time.time()),
            "nonce": secrets.token_hex(16),
        }
        payload_str = json.dumps(body, sort_keys=True)
        signed = sign_event(payload_str, self.signing_kid, self.signing_secret)
        body["postoffice_sig"] = signed["sig"]
        body["postoffice_kid"] = signed["kid"]
        return json.dumps(body, sort_keys=True).encode("utf-8")

    def verify_envelope(self, envelope_bytes: bytes) -> Optional[Dict[str, Any]]:
        """Fail-closed HMAC-SHA256 check: unsigned, wrong-kid, malformed, or tampered envelopes return None."""
        try:
            data = json.loads(envelope_bytes.decode("utf-8"))
            if not isinstance(data, dict):
                return None
            sig = data.pop("postoffice_sig", None)
            kid = data.pop("postoffice_kid", None)
            if not isinstance(sig, str) or not sig or kid != self.signing_kid:
                return None
            payload_str = json.dumps(data, sort_keys=True)
            if not verify_event({"kid": kid, "sig": sig, "payload": payload_str}, self.signing_kid, self.signing_secret):
                return None
            self._replay.window_s = self.REPLAY_WINDOW_S
            if not self._replay.accept(data.get("ts"), data.get("nonce")):
                return None
            return data
        except (ValueError, KeyError, TypeError, UnicodeDecodeError):
            return None

    def send(self, frame: AnyFrame) -> bool:
        """Validates PKI policy and transmits the DAWP frame across the bus."""
        valid_tls, _ = self.mgtls_config.verify()
        if not valid_tls:
            return False

        if not self.loopback_mode and not self.mgtls_config.require_mtls and os.environ.get(self.PLAINTEXT_ENV) != "1":
            return False  # fail closed: no plaintext non-loopback sends without explicit opt-in

        envelope_bytes = self.format_envelope(frame)
        if self.loopback_mode:
            try:
                self._queue.put_nowait(envelope_bytes)
                return True
            except queue.Full:
                return False

        try:
            with socket.create_connection((self.host, self.port), timeout=1.0) as raw_sock:
                if self.mgtls_config.require_mtls:
                    ctx = self.mgtls_config.create_ssl_context()
                    with ctx.wrap_socket(raw_sock, server_hostname=self.host) as tls_sock:
                        tls_sock.sendall(envelope_bytes)
                else:
                    raw_sock.sendall(envelope_bytes)
                return True
        except (OSError, ssl.SSLError, socket.error):
            return False

    def receive(self, timeout: float = 1.0) -> Optional[DAWPFrame]:
        """Receives, verifies event signature, and unpacks a DAWPFrame."""
        try:
            envelope_bytes = self._queue.get(timeout=timeout)
            data = self.verify_envelope(envelope_bytes)
            if not data:
                return None
            raw_frame = bytes.fromhex(data["frame_hex"])
            return DAWPFrame.unpack(raw_frame)
        except (queue.Empty, KeyError, ValueError, TypeError, WireProtocolError, RecursionError):
            return None

    def get_status(self) -> Dict[str, Any]:
        """Returns operational telemetry for `dsfo:DistributedMeshBusRole` and `dsfo:CryptographicPKIProviderRole`."""
        valid_tls, reason = self.mgtls_config.verify()
        bus_prov = get_bus_provider()
        pki_prov = get_pki_provider()
        mgtls_bin = get_mgtls_binary()
        return {
            "tier": self.tier,
            "name": self.name,
            "bus_role_iri": SubstrateRole.DISTRIBUTED_MESH_BUS,
            "pki_role_iri": SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER,
            "active_bus_provider": bus_prov.provider_id if bus_prov and bus_prov.is_available else None,
            "active_pki_provider": pki_prov.provider_id if pki_prov and pki_prov.is_available else None,
            "protocol": self.protocol,
            "endpoint": f"{self.host}:{self.port}",
            "providers": provider_list([(SubstrateRole.DISTRIBUTED_MESH_BUS, bus_prov), (SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER, pki_prov)]),
            # Deprecated legacy keys (use `providers`); removal planned in release N+1.
            "postoffice_checkout_present": bool(bus_prov and bus_prov.is_available),
            "mgtls_checkout_present": bool(pki_prov and pki_prov.is_available),
            "mgtls_binary": str(mgtls_bin) if mgtls_bin else None,
            "mtls_verified": valid_tls,
            "mtls_status": reason,
        }
