"""
DarkOS Control Layer: Untrusted Command Policy
Turns command strings from untrusted sources (repository manifests, Kubernetes
custom resources) into argv lists, enforces a program allowlist, and runs them
without a shell. The allowlist limits which toolchain entrypoint may start; it
is not a sandbox. Pass an isolated executor (e.g. CVMExecutor) for containment.
"""

import os
from pathlib import Path
import shlex
import subprocess
from typing import TYPE_CHECKING, Any, Dict, FrozenSet, Iterable, List, Mapping, Optional, Tuple

if TYPE_CHECKING:
    from .executor import BaseExecutor

from ..langs.python_profile import PythonProfile as _PythonProfile
DEFAULT_ALLOWED_PROGRAMS: FrozenSet[str] = _PythonProfile().allowed_programs


def allowed_programs_for(profile: Any = None) -> FrozenSet[str]:
    """Return the command-policy allowlist for *profile* (Python default if omitted)."""
    if profile is None:
        return DEFAULT_ALLOWED_PROGRAMS
    progs = getattr(profile, "allowed_programs", None)
    return frozenset(progs) if progs is not None else DEFAULT_ALLOWED_PROGRAMS

SHELL_OPERATORS: FrozenSet[str] = frozenset({";", "&&", "||", "|", "&", ">", ">>", "<", "<<"})


# pytest options that load other code or swap the configuration that judges the run.
_PYTEST_DENIED_SHORT = frozenset("pco")
_PYTEST_VALUE_SHORT = frozenset("kmrWn")  # consume the rest of a short-option cluster
_PYTEST_DENIED_LONG: Tuple[str, ...] = ("--override-ini", "--rootdir", "--confcutdir", "--config-file")
_PYTEST_ALLOWED_PLUGIN_OPTS: FrozenSet[str] = frozenset({"no:cacheprovider", "no:randomly"})


class CommandPolicyError(ValueError):
    """Raised when a command string violates the untrusted command policy."""


def _denied_pytest_flag(args: List[str]) -> Optional[str]:
    """Return the first argument that could replace the verifier, else None."""
    for i, token in enumerate(args):
        if token.startswith("@"):  # argument file
            return token
        if token.startswith("--"):
            name = token.split("=", 1)[0]
            # argparse accepts unambiguous prefixes; "--co" is its own option.
            if name not in ("--", "--co") and any(d.startswith(name) for d in _PYTEST_DENIED_LONG):
                return token
        elif token.startswith("-"):
            for j, flag in enumerate(token[1:], start=1):
                if flag in _PYTEST_VALUE_SHORT:
                    break
                if flag in _PYTEST_DENIED_SHORT:
                    value = token[j + 1:] or (args[i + 1] if i + 1 < len(args) else "")
                    if flag == "p" and value in _PYTEST_ALLOWED_PLUGIN_OPTS:
                        break
                    return token
    return None


def parse_command(
    raw: str, allowed_programs: Iterable[str] = DEFAULT_ALLOWED_PROGRAMS, allow_any_program: bool = False
) -> List[str]:
    """Split ``raw`` into argv and enforce the program allowlist.

    Raises CommandPolicyError for empty or unparseable commands, for programs
    given as paths or missing from ``allowed_programs``, and for shell syntax
    tokens (which would only be literal arguments without a shell anyway).
    ``allow_any_program`` skips the allowlist and path rule (shell syntax is
    still rejected) for operator-supplied commands run by a host executor.
    """
    allowed = frozenset(allowed_programs)
    try:
        argv = shlex.split(raw)
    except ValueError as exc:
        raise CommandPolicyError(f"Unparseable command {raw!r}: {exc}") from exc
    if not argv:
        raise CommandPolicyError("Empty command")
    program = argv[0]
    if not allow_any_program and ("/" in program or program not in allowed):
        raise CommandPolicyError(f"Program {program!r} is not in the allowlist {sorted(allowed)}")
    for token in argv[1:]:
        if token in SHELL_OPERATORS or "`" in token or "$(" in token:
            raise CommandPolicyError(f"Shell syntax {token!r} is not permitted in {raw!r}")
    if not allow_any_program and program == "pytest":
        denied = _denied_pytest_flag(argv[1:])
        if denied is not None:
            raise CommandPolicyError(f"pytest option {denied!r} is not permitted in an untrusted command")
    return argv


def run_argv(
    argv: List[str],
    cwd: Optional[Path] = None,
    timeout: float = 30.0,
    executor: Optional["BaseExecutor"] = None,
    extra_env: Optional[Dict[str, str]] = None,
    env: Optional[Mapping[str, str]] = None,
) -> Tuple[int, str, str]:
    """Run ``argv`` without a shell and return ``(exit_code, stdout, stderr)``.

    With ``executor`` the command is delegated to it (quoted with shlex.join).
    Without one it runs on the host via subprocess with ``shell=False``.
    Exit code -1 means timeout; 127 means the program was not found.
    ``env``, when given, is the complete child environment (no ``os.environ``
    overlay, ``extra_env`` ignored); otherwise ``os.environ`` plus ``extra_env``.
    """
    if executor is not None:
        res = executor.run_command(shlex.join(argv), cwd=cwd or Path.cwd(), timeout_seconds=timeout)
        return int(res.get("exit_code", -1)), str(res.get("stdout", "")), str(res.get("stderr", ""))
    child_env = dict(env) if env is not None else {**os.environ, **(extra_env or {})}
    try:
        proc = subprocess.run(
            argv, shell=False, cwd=str(cwd) if cwd else None, env=child_env,
            capture_output=True, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return -1, "", f"Timed out after {timeout}s"
    except FileNotFoundError:
        return 127, "", f"Program not found: {argv[0]}"
    return proc.returncode, proc.stdout, proc.stderr
