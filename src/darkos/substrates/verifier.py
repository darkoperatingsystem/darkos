"""Formal-logic verifier (`dsfo:FormalLogicVerifierRole`) adapter."""

from pathlib import Path
from typing import Protocol, Tuple

from .invokers import ProcessInvoker


class FormalLogicVerifier(Protocol):
    def check(self, source: Path) -> Tuple[int, str]: ...


class NativeVerifier:
    """Runs ``<bin> check <file>`` through a pinned, trusted binary."""

    def __init__(self, binary: Path, timeout: float = 10.0) -> None:
        self._invoker = ProcessInvoker(binary, timeout)

    def check(self, source: Path) -> Tuple[int, str]:
        rc, out, err = self._invoker.run(["check", str(source)])
        return rc, (out + err).strip()
