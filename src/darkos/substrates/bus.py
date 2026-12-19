"""Cryptographic PKI (`dsfo:CryptographicPKIProviderRole`) adapter: root CA and mTLS leaf issuance."""

from pathlib import Path
from typing import Dict, Protocol

from .errors import SubstrateUnavailable
from .invokers import ProcessInvoker


class PkiProvider(Protocol):
    def issue(self, store_dir: Path, cert_name: str) -> Dict[str, Path]: ...


class NativePki:
    """Drives the mgtls CLI through a pinned, trusted binary."""

    def __init__(self, binary: Path, timeout: float = 15.0) -> None:
        self._invoker = ProcessInvoker(binary, timeout)

    def issue(self, store_dir: Path, cert_name: str) -> Dict[str, Path]:
        store = ["--store-dir", str(store_dir)]
        steps = (
            [*store, "init", "--with-root-ca", "--non-interactive", "--quiet"],
            [*store, "cert", "issue", "--name", cert_name, "--cn", "localhost", "--dns", "localhost",
             "--ip", "127.0.0.1", "--role", "mtls"],
        )
        for args in steps:
            rc, _, err = self._invoker.run(args)
            if rc != 0:
                raise SubstrateUnavailable(f"mgtls {args[2]} failed (exit {rc}): {err.strip()[:200]}")
        paths = {
            "ca_cert": store_dir / "ca" / "root-ca" / "cert.pem",
            "client_cert": store_dir / "certs" / cert_name / "cert.pem",
            "client_key": store_dir / "certs" / cert_name / "key.pem",
        }
        missing = [k for k, p in paths.items() if not p.is_file()]
        if missing:
            raise SubstrateUnavailable(f"mgtls did not produce {', '.join(missing)}")
        return paths
