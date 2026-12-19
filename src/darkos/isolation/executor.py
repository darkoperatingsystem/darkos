"""
DarkOS Control Layer: Execution Interfaces and Factory
Defines BaseExecutor abstract interface, SubprocessExecutor, and ExecutorFactory.
"""

from abc import ABC, abstractmethod
import os
from pathlib import Path
import shlex
import signal
import subprocess
import time
from typing import Any, Dict, List, Optional, Sequence, Union

from .executor_types import (  # noqa: F401
    ALLOW_HOST_EXEC_ENV,
    IsolationUnavailable,
    ExecResult,
    TrustedHostCommand,
    host_exec_allowed,
)


class BaseExecutor(ABC):
    """Abstract interface for all DarkOS command execution engines."""

    @abstractmethod
    def run_command(
        self,
        command: str,
        cwd: Union[Path, str],
        timeout_seconds: float = 30.0,
        env_overrides: Optional[Dict[str, str]] = None,
    ) -> Union[ExecResult, Dict[str, Any]]:
        """
        Executes a verification command and returns standard execution telemetry.

        Returns:
            Dict containing:
                - command: str
                - exit_code: int (-1 on timeout/failure)
                - stdout: str
                - stderr: str
                - duration_seconds: float
                - passed: bool
                - timed_out: bool
                - executor: str ("subprocess", "cvm", "docker")
        """
        raise NotImplementedError


class SubprocessExecutor(BaseExecutor):
    """Executes host commands safely inside the target repository context using process group isolation."""

    @classmethod
    def run_command(
        cls,
        command: Union[str, Sequence[str]],
        cwd: Union[Path, str],
        timeout_seconds: float = 30.0,
        env_overrides: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """
        Runs command with hard timeout killing entire POSIX process group.

        argv list/tuple and plain str run without a shell (str is parsed via
        command_policy.parse_command, ValueError if it needs shell features).
        Only TrustedHostCommand strings run through the host shell.

        Returns:
            Dict containing standard telemetry schema with executor='subprocess'.
        """
        shell = isinstance(command, TrustedHostCommand)
        if isinstance(command, (list, tuple)):
            popen_arg: Any = [str(a) for a in command]
            command = shlex.join(popen_arg)
        elif shell:
            popen_arg = str(command)
        else:
            from ..control.command_policy import parse_command  # lazy: avoids import cycle

            popen_arg = parse_command(command, allow_any_program=True)
        target_dir = Path(cwd).resolve()
        start_time = time.time()

        env = os.environ.copy()
        current_pythonpath = env.get("PYTHONPATH", "")
        if current_pythonpath:
            env["PYTHONPATH"] = f"{target_dir}:{current_pythonpath}"
        else:
            env["PYTHONPATH"] = str(target_dir)

        if env_overrides:
            env.update(env_overrides)

        try:
            proc = subprocess.Popen(  # nosec: B602
                popen_arg,
                shell=shell,  # True only for TrustedHostCommand
                cwd=str(target_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=env,
                start_new_session=True,  # Creates a new process group (setsid)
            )

            stdout, stderr = proc.communicate(timeout=timeout_seconds)
            duration = time.time() - start_time
            return ExecResult(proc.returncode, stdout, stderr, False, command, round(duration, 3))

        except FileNotFoundError:
            missing = popen_arg[0] if isinstance(popen_arg, list) else popen_arg
            return ExecResult(127, "", f"Program not found: {missing}", False, command,
                              round(time.time() - start_time, 3))
        except subprocess.TimeoutExpired:
            # Hard kill entire process group
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass

            duration = time.time() - start_time
            return ExecResult(-1, "", f"Execution timed out and was terminated after {timeout_seconds}s",
                              True, command, round(duration, 3))


class ExecutorFactory:
    """Factory for instantiating execution engines with automatic fallback."""

    @classmethod
    def get_executor(
        cls,
        kind: str = "docker",
        image: str = "darkos/cvm:latest",
        offline: bool = True,
        memory_limit: Optional[str] = "2g",
        cpu_limit: Optional[str] = "2.0",
        pids_limit: int = 256,
        read_only: bool = True,
        tmpfs_size: str = "64m",
        read_only_mounts: Optional[Dict[Union[Path, str], str]] = None,
        cap_drop: Optional[List[str]] = None,
        upstream_protection: bool = True,
        fallback_on_error: bool = False,
        fallback_executor: Optional[BaseExecutor] = None,
        use_cow: bool = False,
        cow_sync_on_success: bool = False,
        user_mapping: Optional[str] = "auto",
        allow_host: bool = False,
        profile: Any = None,
    ) -> BaseExecutor:
        """
        Instantiates the requested execution engine. Defaults to containerized 'docker'.

        Args:
            kind: "docker", "cvm", "subprocess", "auto", "local", "host", or "container".
            image: Docker/OCI image name for container execution.
            offline: If True, isolates network egress (--network none).
            memory_limit: Memory cap (e.g. "2g", "512m").
            cpu_limit: CPU core cap (e.g. "2.0", "1.5").
            pids_limit: Maximum process limit in container.
            read_only: If True, sets root filesystem to read-only.
            tmpfs_size: Size of writable /tmp tmpfs mount.
            read_only_mounts: Dict of host paths to container paths mounted strictly :ro.
            cap_drop: List of Linux capabilities to drop (e.g. ["ALL"]).
            upstream_protection: If True, strictly protects upstream root and host filesystems.
            fallback_on_error: If True, falls back to fallback_executor when container runtime fails.
            fallback_executor: Optional fallback executor instance (defaults to SubprocessExecutor).
            use_cow: If True, executes inside an ephemeral copy-on-write staging workspace.
            cow_sync_on_success: If True and execution passes, synchronizes modified files back to host.
            user_mapping: Container user identity mapping discipline ("auto", "none", "keep-id", or "UID:GID").
            allow_host: If True (or DARKOS_ALLOW_HOST_EXEC=1), "auto" may degrade to host execution
                when no sandbox is available; otherwise IsolationUnavailable is raised.

        Returns:
            BaseExecutor instance.
        """
        kind_norm = (kind or "docker").strip().lower()

        if kind_norm in ("subprocess", "local", "host"):
            return SubprocessExecutor()

        if kind_norm in ("docker", "cvm", "container", "auto"):
            from .cvm import CVMExecutor

            if kind_norm == "auto" and not CVMExecutor.is_available():
                if host_exec_allowed(allow_host):
                    return SubprocessExecutor()
                raise IsolationUnavailable(
                    "No container sandbox (docker/podman) is available and host execution is not allowed. "
                    f"Install a container runtime, or opt in explicitly with {ALLOW_HOST_EXEC_ENV}=1 / allow_host=True."
                )
            if profile is not None and image == "darkos/cvm:latest":
                img = getattr(profile, "sandbox_image", None) or image
            else:
                img = image
            return CVMExecutor(
                image=img,
                offline=offline,
                memory_limit=memory_limit,
                cpu_limit=cpu_limit,
                pids_limit=pids_limit,
                read_only=read_only,
                tmpfs_size=tmpfs_size,
                read_only_mounts=read_only_mounts,
                cap_drop=cap_drop,
                upstream_protection=upstream_protection,
                fallback_on_error=fallback_on_error,
                fallback_executor=fallback_executor,
                use_cow=use_cow,
                cow_sync_on_success=cow_sync_on_success,
                user_mapping=user_mapping,
                profile=profile,
            )

        if kind_norm in ("kvm", "qemu", "vm"):
            from ..control.kvm_executor import KVMExecutor

            mem_val = 2048
            if memory_limit:
                m_str = str(memory_limit).lower()
                if m_str.endswith("g"):
                    mem_val = int(float(m_str[:-1]) * 1024)
                elif m_str.endswith("m"):
                    mem_val = int(float(m_str[:-1]))
            cpu_val = int(float(cpu_limit)) if cpu_limit else 2
            return KVMExecutor(memory_mb=mem_val, cpus=cpu_val)

        raise ValueError(f"Unknown executor kind '{kind}'. Expected: docker, cvm, kvm, subprocess, auto")
