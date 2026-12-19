"""
DarkOS Control Layer: Executor isolation types.
Fail-closed isolation primitives shared by the executor, CVM, runtime and roles.
"""

import os
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator


class IsolationUnavailable(RuntimeError):
    """Raised when a sandbox is required but unavailable and host execution was not opted into."""


class TrustedHostCommand(str):
    """Marks an operator-trusted shell string that may run via the host shell (shell=True)."""


ALLOW_HOST_EXEC_ENV = "DARKOS_ALLOW_HOST_EXEC"


def host_exec_allowed(allow_host: bool = False) -> bool:
    """True if host execution is explicitly allowed by argument or DARKOS_ALLOW_HOST_EXEC=1."""
    return bool(allow_host) or os.environ.get(ALLOW_HOST_EXEC_ENV) == "1"


@dataclass
class ExecResult:
    """Typed executor result; dict-compatible (``res["exit_code"]``, ``dict(res)``, ``==`` a dict)."""

    returncode: int = 0
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False
    command: Any = ""
    duration_seconds: float = 0.0
    executor: str = "subprocess"
    extra: Dict[str, Any] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return self.returncode == 0 and not self.timed_out

    def as_dict(self) -> Dict[str, Any]:
        data = {
            "command": self.command,
            "exit_code": self.returncode,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "duration_seconds": self.duration_seconds,
            "passed": self.passed,
            "timed_out": self.timed_out,
            "executor": self.executor,
        }
        data.update(self.extra)
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExecResult":
        known = {"command", "exit_code", "stdout", "stderr", "duration_seconds", "passed", "timed_out", "executor"}
        return cls(
            returncode=data.get("exit_code", 0), stdout=data.get("stdout", ""), stderr=data.get("stderr", ""),
            timed_out=data.get("timed_out", False), command=data.get("command", ""),
            duration_seconds=data.get("duration_seconds", 0.0), executor=data.get("executor", "subprocess"),
            extra={k: v for k, v in data.items() if k not in known},
        )

    def __getitem__(self, key: str) -> Any:
        return self.as_dict()[key]

    def __setitem__(self, key: str, value: Any) -> None:
        mapping = {"exit_code": "returncode"}
        attr = mapping.get(key, key)
        if attr in ("returncode", "stdout", "stderr", "timed_out", "command", "duration_seconds", "executor"):
            setattr(self, attr, value)
        elif key != "passed":
            self.extra[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        return self.as_dict().get(key, default)

    def keys(self):
        return self.as_dict().keys()

    def items(self):
        return self.as_dict().items()

    def __contains__(self, key: object) -> bool:
        return key in self.as_dict()

    def __iter__(self) -> Iterator[str]:
        return iter(self.as_dict())

    def __len__(self) -> int:
        return len(self.as_dict())

    def __eq__(self, other: object) -> bool:
        if isinstance(other, ExecResult):
            return self.as_dict() == other.as_dict()
        if isinstance(other, dict):
            return self.as_dict() == other
        return NotImplemented
