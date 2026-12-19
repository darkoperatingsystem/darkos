"""Address and URL policy for OCI registry HTTP traffic (CWE-918).

URLs are checked lexically when accepted (base URL, upload Location, redirect
target); hosts are percent-decoded, NFKC/IDNA-normalized and legacy IPv4
spellings parsed, the way urllib and the resolver read them.
The opener that applies this policy to every connection is in registry_egress.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import unicodedata
import urllib.parse
from typing import Optional, Union

IPAddress = Union[ipaddress.IPv4Address, ipaddress.IPv6Address]

BLOCKED_METADATA_HOSTS: frozenset[str] = frozenset({
    "metadata.google.internal",
    "metadata.packet.net",
})
BLOCKED_METADATA_IPS: frozenset[IPAddress] = frozenset({
    ipaddress.ip_address("169.254.169.254"),
    ipaddress.ip_address("100.100.100.200"),
    ipaddress.ip_address("fd00:ec2::254"),
})
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_HOST_CHARS = re.compile(r"[a-z0-9._:%-]+")
_DOTS = str.maketrans({"\u3002": ".", "\uff0e": ".", "\uff61": "."})


class RegistryClientError(Exception):
    """Base exception for registry client failures."""


class RegistryNotFoundError(RegistryClientError):
    """The registry answered: the requested manifest or blob does not exist."""


class RegistryHTTPError(RegistryClientError):
    """The registry answered with an HTTP error status."""

    def __init__(self, message: str, code: int) -> None:
        super().__init__(message)
        self.code = code


def parse_ip(host: str) -> Optional[IPAddress]:
    """Parse an IP literal, including decimal, hex and short IPv4 forms."""
    try:
        return ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        pass
    try:
        return ipaddress.ip_address(socket.inet_aton(host))
    except (OSError, ValueError):
        return None


def normalize_host(host: str) -> str:
    """Host as the resolver sees it: percent-decoded, NFKC, IDNA, lowercase, no trailing dot."""
    host = unicodedata.normalize("NFKC", urllib.parse.unquote(host).translate(_DOTS))
    if not host.isascii():
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError as e:
            raise RegistryClientError(f"Invalid host {host!r}") from e
    host = host.lower().rstrip(".")
    if host and not _HOST_CHARS.fullmatch(host):
        raise RegistryClientError(f"Invalid host {host!r}")
    return host


def _unwrap(ip: IPAddress) -> IPAddress:
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return ip.ipv4_mapped
        if ip in _NAT64:
            return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return ip


def is_internal_ip(ip: IPAddress) -> bool:
    """Loopback or private (RFC 1918, ULA, ...): reachable only from inside the host or LAN."""
    ip = _unwrap(ip)
    return ip.is_loopback or ip.is_private


def is_blocked_ip(ip: IPAddress) -> bool:
    """True for metadata, link-local, reserved, multicast and unspecified addresses."""
    ip = _unwrap(ip)
    if ip.is_loopback:  # ipaddress counts ::1 as reserved (::/8)
        return False
    return (
        ip in BLOCKED_METADATA_IPS
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def validate_registry_endpoint(raw_url: str) -> str:
    """Validate and sanitize an OCI registry URL.

    Enforces strict http/https scheme and blocks cloud metadata IP/host addresses.
    """
    url = raw_url.rstrip("/")
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise RegistryClientError(
            f"Invalid registry URL scheme {parsed.scheme!r}; only 'http' and 'https' are permitted"
        )
    hostname = normalize_host(parsed.hostname or "")
    if not hostname:
        raise RegistryClientError(f"Missing host in registry URL: {raw_url!r}")
    if hostname in BLOCKED_METADATA_HOSTS:
        raise RegistryClientError(f"Prohibited metadata registry endpoint: {hostname!r}")
    ip = parse_ip(hostname)
    if ip is not None and is_blocked_ip(ip):
        raise RegistryClientError(f"Prohibited IP address range: {hostname} ({ip})")
    try:
        parsed.port
    except ValueError as e:
        raise RegistryClientError(f"Invalid port in registry URL: {raw_url!r}") from e
    return url


_DEFAULT_PORTS = {"http": 80, "https": 443}


def url_origin(url: str) -> tuple[str, str, int]:
    """(scheme, host, effective port) used to compare two URLs' origins."""
    parsed = urllib.parse.urlparse(url)
    try:
        port = parsed.port
    except ValueError as e:
        raise RegistryClientError(f"Invalid port in URL: {url!r}") from e
    host = normalize_host(parsed.hostname or "")
    return parsed.scheme, host, port or _DEFAULT_PORTS.get(parsed.scheme, 0)
