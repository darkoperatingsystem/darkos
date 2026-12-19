"""Generic substrate invokers: a pinned trusted binary, or a child ``python -I`` interpreter speaking JSON.

Foreign code never runs inside the DarkOS interpreter and never sees its environment.
"""

import json
import logging
import os
from pathlib import Path
import re
import stat
import sys
from typing import Any, List, Mapping, Optional, Sequence, Tuple

from ..control.command_policy import run_argv
from .errors import SubstrateUnavailable

log = logging.getLogger("darkos.substrates")

MAX_REQUEST_BYTES = 100_000  # a single argv string is capped at 128 KiB by Linux
_DOTTED = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")
_BOOT_CODE = "import sys, json\nsys.path[:0] = [sys.argv[1]]\n"
_BOOT = (
    "import sys, json\n"
    "sys.path[:0] = [sys.argv[1]]\n"
    "import importlib\n"
    "fn = getattr(importlib.import_module(sys.argv[2]), sys.argv[3])\n"
    "print(json.dumps(fn(**json.loads(sys.argv[4]))))\n"
)


def minimal_env() -> dict:
    """The only environment substrates receive: no inherited secrets, no bytecode writes."""
    return {"PATH": "/usr/local/bin:/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1", "LC_ALL": "C.UTF-8"}


def trusted_executable(path: Path) -> bool:
    """True only for an executable that neither it nor its directory can be replaced by other users."""
    try:
        real = path.resolve(strict=True)  # judge the symlink target and its directory, not the link
        st, parent = real.stat(), real.parent.stat()
    except OSError:
        return False
    owners = (os.getuid(), 0)
    foreign_writable = (st.st_mode | parent.st_mode) & (stat.S_IWGRP | stat.S_IWOTH)
    return (
        stat.S_ISREG(st.st_mode) and st.st_uid in owners and parent.st_uid in owners
        and not foreign_writable and os.access(real, os.X_OK)
    )


def _fail(msg: str) -> SubstrateUnavailable:
    log.warning("substrate unavailable: %s", msg)
    return SubstrateUnavailable(msg)


class ProcessInvoker:
    """Runs a pinned, trusted substrate binary via ``run_argv`` with a minimal explicit environment."""

    def __init__(self, binary: Path, timeout: float = 10.0, env: Optional[Mapping[str, str]] = None) -> None:
        self.binary, self.timeout = Path(binary), timeout
        self.env = dict(env) if env is not None else minimal_env()

    def run(self, args: Sequence[str], timeout: Optional[float] = None) -> Tuple[int, str, str]:
        """Returns ``(exit_code, stdout, stderr)``; raises ``SubstrateUnavailable`` if untrusted, missing or timed out."""
        if not trusted_executable(self.binary):
            raise _fail(f"refusing untrusted or missing substrate binary {self.binary}")
        rc, out, err = run_argv([str(self.binary), *args], timeout=timeout or self.timeout, env=self.env)
        if rc in (-1, 127):
            raise _fail(f"{self.binary.name}: {err.strip()}")
        return rc, out, err

    def run_json(self, args: Sequence[str], timeout: Optional[float] = None) -> Any:
        """Runs and parses stdout as JSON; any non-zero exit or bad output raises ``SubstrateUnavailable``."""
        rc, out, err = self.run(args, timeout)
        if rc != 0:
            raise _fail(f"{self.binary.name} exited {rc}: {err.strip()[:200]}")
        try:
            return json.loads(out.strip())
        except json.JSONDecodeError as exc:
            raise _fail(f"{self.binary.name} returned invalid JSON: {exc}") from exc


class ChildPythonInvoker:
    """Calls ``module.function(**payload)`` inside ``python -I`` with ``src_dir`` on the child's path; JSON in/out."""

    def __init__(self, src_dir: Path, timeout: float = 30.0, env: Optional[Mapping[str, str]] = None) -> None:
        self.src_dir, self.timeout = Path(src_dir), timeout
        self.env = dict(env) if env is not None else minimal_env()

    def call(self, module: str, function: str, payload: Mapping[str, Any]) -> Any:
        """Calls ``module.function(**payload)`` in the child and returns its JSON result."""
        if not (_DOTTED.match(module) and _DOTTED.match(function)):
            raise _fail(f"invalid entrypoint {module}:{function}")
        return self._exec(_BOOT, [module, function], payload, f"{module}:{function}")

    def call_code(self, code: str, payload: Mapping[str, Any], label: str = "inline") -> Any:
        """Runs DarkOS-authored ``code`` that defines ``main(**payload)``; never pass untrusted code here."""
        return self._exec(_BOOT_CODE + code + "\nprint(json.dumps(main(**json.loads(sys.argv[3]))))\n", ["-"], payload, label)

    def _exec(self, boot: str, extra: List[str], payload: Mapping[str, Any], label: str) -> Any:
        if not self.src_dir.is_dir():
            raise _fail(f"substrate source directory missing: {self.src_dir}")
        request = json.dumps(dict(payload))
        if len(request.encode("utf-8")) > MAX_REQUEST_BYTES:
            raise _fail(f"{label} request exceeds {MAX_REQUEST_BYTES} bytes")
        argv = [sys.executable, "-I", "-c", boot, str(self.src_dir), *extra, request]
        rc, out, err = run_argv(argv, timeout=self.timeout, env=self.env)
        if rc != 0:
            raise _fail(f"{label} exited {rc}: {err.strip()[-300:]}")
        lines = [ln for ln in out.splitlines() if ln.strip()]
        try:
            return json.loads(lines[-1])
        except (IndexError, json.JSONDecodeError) as exc:
            raise _fail(f"{label} produced no JSON result") from exc
