"""
DarkOS Control Layer: CVM (Container Virtualization Sandbox) Executor
Executes verification commands inside ephemeral, isolated Docker/Podman containers.
"""

import logging
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional, Union
import uuid

from .executor import BaseExecutor, SubprocessExecutor

logger = logging.getLogger(__name__)


class IsolationBoundaryError(Exception):
    """Raised when execution attempts to breach sandbox boundaries."""
    pass


class CVMExecutionError(RuntimeError):
    """Raised when the CVM executor cannot prepare or run its isolated workspace."""
    pass


class UpstreamPoisoningProtectionError(IsolationBoundaryError):
    """Raised when container execution or mount configuration risks mutating upstream intelligence."""
    pass


_CONTAINER_TMP = os.sep + "tmp"


class CVMExecutor(BaseExecutor):
    """Executes commands inside ephemeral, hardened OCI/Docker container sandboxes."""

    FORBIDDEN_WORKSPACE_PATHS = {
        Path("/"),
        Path("/etc"),
        Path("/usr"),
        Path("/var"),
        Path("/bin"),
        Path("/sbin"),
        Path("/lib"),
        Path("/root"),
        Path.home(),
    }

    def __init__(
        self,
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
        container_runtime: Optional[str] = None,
        fallback_on_error: bool = False,
        fallback_executor: Optional[BaseExecutor] = None,
        use_cow: bool = False,
        cow_sync_on_success: bool = False,
        user_mapping: Optional[str] = "auto",
        profile: Any = None,
    ):
        self.image = image
        self.offline = offline
        self.memory_limit = self._validate_memory(memory_limit)
        self.cpu_limit = self._validate_cpu(cpu_limit)
        self.pids_limit = pids_limit
        self.read_only = read_only
        self.tmpfs_size = tmpfs_size
        self.read_only_mounts = read_only_mounts or {}
        self.cap_drop = cap_drop or ["ALL"]
        self.upstream_protection = upstream_protection
        self.container_runtime = container_runtime or self._detect_runtime()
        self.fallback_on_error = fallback_on_error
        self.fallback_executor = fallback_executor or SubprocessExecutor()
        self.use_cow = use_cow
        self.cow_sync_on_success = cow_sync_on_success
        self.user_mapping = user_mapping or "auto"
        if profile is None:
            from ..langs.registry import get_default_profile
            profile = get_default_profile()
        self.profile = profile
        # Prefer the profile's sandbox image when the caller left the default.
        if image == "darkos/cvm:latest" and getattr(profile, "sandbox_image", None):
            self.image = profile.sandbox_image

    @staticmethod
    def _detect_runtime() -> str:
        """Detects available container runtime binary (docker or podman)."""
        if shutil.which("docker"):
            return "docker"
        if shutil.which("podman"):
            return "podman"
        return "docker"

    @classmethod
    def is_available(cls, runtime: Optional[str] = None) -> bool:
        """Probes container runtime and daemon connectivity with a fast timeout."""
        rt = runtime or cls._detect_runtime()
        if not shutil.which(rt):
            return False
        try:
            res = subprocess.run(
                [rt, "version"],
                capture_output=True,
                text=True,
                timeout=1.5,
            )
            return res.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    @staticmethod
    def _validate_memory(limit: Optional[str]) -> Optional[str]:
        if limit is None:
            return None
        limit_str = str(limit).strip()
        if not limit_str:
            return None
        if not re.match(r"^[0-9]+[kmgKMG]?$", limit_str):
            raise ValueError(f"Invalid memory limit format: {limit}")
        return limit_str

    @staticmethod
    def _validate_cpu(limit: Optional[str]) -> Optional[str]:
        if limit is None:
            return None
        limit_str = str(limit).strip()
        if not limit_str:
            return None
        if not re.match(r"^[0-9]+(\.[0-9]+)?$", limit_str):
            raise ValueError(f"Invalid CPU limit format: {limit}")
        return limit_str

    def _build_container_args(
        self,
        command: str,
        target_dir: Path,
        container_name: str,
        env_overrides: Optional[Dict[str, str]] = None,
    ) -> List[str]:
        target_dir = Path(target_dir).resolve()
        if self.upstream_protection:
            home = Path.home().resolve()
            if target_dir == Path("/") or target_dir == home or target_dir == Path("/home"):
                raise UpstreamPoisoningProtectionError(
                    f"Target workspace '{target_dir}' breaches protected host system boundaries."
                )
            try:
                if home.is_relative_to(target_dir):
                    raise UpstreamPoisoningProtectionError(
                        f"Target workspace '{target_dir}' breaches protected host system boundaries."
                    )
            except AttributeError:
                pass

            for forbidden in self.FORBIDDEN_WORKSPACE_PATHS:
                fb = forbidden.resolve()
                if fb == Path("/") or fb == home:
                    continue
                try:
                    if target_dir == fb or target_dir.is_relative_to(fb) or fb.is_relative_to(target_dir):
                        raise UpstreamPoisoningProtectionError(
                            f"Target workspace '{target_dir}' breaches protected host boundary '{fb}'."
                        )
                except AttributeError:
                    if str(target_dir).startswith(str(fb)) or str(fb).startswith(str(target_dir)):
                        raise UpstreamPoisoningProtectionError(
                            f"Target workspace '{target_dir}' breaches protected host boundary '{fb}'."
                        )
            # Prevent mounting user configuration directories (.ssh, .config, etc.)
            if target_dir.is_relative_to(home):
                rel_parts = target_dir.relative_to(home).parts
                if rel_parts and rel_parts[0].startswith("."):
                    raise UpstreamPoisoningProtectionError(
                        f"Target workspace '{target_dir}' is inside protected user configuration directory."
                    )

        args = [
            self.container_runtime,
            "run",
            "--rm",
            # Sandbox images are built locally (`darkos image build`); never fetch a same-named
            # image from a registry, and fail fast with "image not known" when it is missing.
            "--pull=never",
            "--name",
            container_name,
            "-v",
            f"{target_dir}:/workspace",
            "-w",
            "/workspace",
        ]

        # Read-Only Upstream & Intelligence Mounts (Enforced :ro)
        if self.read_only_mounts:
            for host_path, container_dest in self.read_only_mounts.items():
                hp = Path(host_path).resolve()
                if not hp.exists():
                    raise FileNotFoundError(f"Upstream mount path does not exist: {hp}")
                if self.upstream_protection and container_dest in ("/workspace", _CONTAINER_TMP):
                    raise UpstreamPoisoningProtectionError(
                        f"Cannot mount upstream intelligence '{hp}' over critical writable destination '{container_dest}'"
                    )
                # Hard invariant: ALWAYS mount upstream with :ro (read-only)
                args.extend(["-v", f"{hp}:{container_dest}:ro"])

        # Non-root User Mapping & Namespace Handling
        effective_mapping = str(self.user_mapping or "auto").strip()
        if effective_mapping == "none":
            pass
        elif effective_mapping == "keep-id":
            args.append("--userns=keep-id")
        elif effective_mapping == "auto":
            if self.container_runtime == "podman":
                args.append("--userns=keep-id")
            elif sys.platform in ("win32", "darwin"):
                pass
            else:
                try:
                    uid = os.getuid()
                    gid = os.getgid()
                    args.extend(["--user", f"{uid}:{gid}"])
                except AttributeError:
                    args.extend(["--user", "1000:1000"])
        else:
            args.extend(["--user", effective_mapping])

        # Resource Constraints
        if self.memory_limit:
            args.extend(["--memory", self.memory_limit])
        if self.cpu_limit:
            args.extend(["--cpus", self.cpu_limit])
        args.extend(["--pids-limit", str(self.pids_limit)])

        # Network Isolation
        if self.offline:
            args.extend(["--network", "none"])
        else:
            args.extend(["--network", "bridge"])

        # Filesystem Hardening
        if self.read_only:
            args.append("--read-only")
        args.extend(["--tmpfs", f"{_CONTAINER_TMP}:rw,noexec,nosuid,size={self.tmpfs_size}"])

        # Security Options & Capabilities Dropping
        args.extend(["--security-opt", "no-new-privileges:true"])
        if self.cap_drop:
            for cap in self.cap_drop:
                args.extend(["--cap-drop", cap])

        # Environment Variables (language-specific vars from the active profile)
        for k, v in self.profile.sandbox_env.items():
            args.extend(["-e", f"{k}={v}"])
        args.extend(["-e", "HOME=/tmp"])
        args.extend(["-e", "TMPDIR=/tmp"])

        if env_overrides:
            for k, v in env_overrides.items():
                args.extend(["-e", f"{k}={v}"])

        # Target Image & Command
        args.append(self.image)
        args.extend(["sh", "-c", command])
        return args

    def _image_present(self) -> bool:
        """Host-side check that a container could have started (runtime answers, image exists).

        This alone decides whether host fallback is allowed: exit codes and stderr come
        from the gated command and could be forged to escape the sandbox.
        """
        try:
            res = subprocess.run(
                [self.container_runtime, "image", "inspect", self.image], capture_output=True, timeout=20,
            )
        except subprocess.TimeoutExpired:
            return True  # unknown: stay in the sandbox
        except (OSError, subprocess.SubprocessError):
            return False
        return res.returncode == 0

    def _stage_cow_workspace(self, target_dir: Path) -> Path:
        cow_dir = Path(tempfile.mkdtemp(prefix="darkos-cvm-cow-"))
        try:
            shutil.copytree(
                target_dir,
                cow_dir,
                dirs_exist_ok=True,
                symlinks=True,
                ignore=shutil.ignore_patterns(".git", *self.profile.copy_ignore_patterns),
            )
        except Exception as e:
            shutil.rmtree(cow_dir, ignore_errors=True)
            raise CVMExecutionError(f"Failed to prepare copy-on-write workspace staging: {e}") from e
        return cow_dir

    @staticmethod
    def _sync_cow_back(cow_dir: Path, target_dir: Path) -> bool:
        """Copies changed regular files from the COW dir back to the host workspace."""
        try:
            for root, dirs, files in os.walk(str(cow_dir), followlinks=False):
                rel_root = Path(root).relative_to(cow_dir)
                for fname in files:
                    src_p = Path(root) / fname
                    if src_p.is_symlink():
                        continue
                    dest_p = (target_dir / rel_root / fname).resolve()
                    try:
                        if not dest_p.is_relative_to(target_dir):
                            continue
                    except AttributeError:
                        if not str(dest_p).startswith(str(target_dir)):
                            continue
                    if dest_p.is_symlink():
                        dest_p.unlink()
                    dest_p.parent.mkdir(parents=True, exist_ok=True)
                    if not dest_p.exists() or dest_p.read_bytes() != src_p.read_bytes():
                        shutil.copy2(src_p, dest_p, follow_symlinks=False)
            return True
        except Exception as exc:
            logger.warning("COW sync-back to %s failed; host workspace left unchanged: %s", target_dir, exc)
            return False

    def _result(
        self,
        command: str,
        start_time: float,
        exit_code: int,
        stdout: str,
        stderr: str,
        timed_out: bool = False,
        cow_synced: bool = False,
    ) -> Dict[str, Any]:
        result: Dict[str, Any] = {
            "command": command,
            "exit_code": exit_code,
            "stdout": stdout,
            "stderr": stderr,
            "duration_seconds": round(time.time() - start_time, 3),
            "passed": exit_code == 0,
            "timed_out": timed_out,
            "executor": "cvm",
        }
        if self.use_cow:
            result["cow_workspace"] = True
            result["cow_synced"] = cow_synced
        return result

    def _terminate(self, proc: Any, container_name: str) -> None:
        """Dual-tier termination: 1. Kill container by name; 2. Kill local process group."""
        try:
            subprocess.run([self.container_runtime, "kill", container_name], capture_output=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            pass  # best effort; the process-group kill below is the fallback
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            try:
                proc.kill()
            except ProcessLookupError:
                pass

    def run_command(
        self,
        command: str,
        cwd: Union[Path, str],
        timeout_seconds: float = 30.0,
        env_overrides: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        target_dir = Path(cwd).resolve()
        container_name = f"darkos-cvm-{uuid.uuid4().hex[:8]}"
        start_time = time.time()

        cow_dir = self._stage_cow_workspace(target_dir) if self.use_cow else None
        args = self._build_container_args(
            command=command,
            target_dir=cow_dir if cow_dir is not None else target_dir,
            container_name=container_name,
            env_overrides=env_overrides,
        )

        def fallback() -> Dict[str, Any]:
            return self.fallback_executor.run_command(
                command=command,
                cwd=target_dir,
                timeout_seconds=timeout_seconds,
                env_overrides=env_overrides,
            )

        try:
            proc = subprocess.Popen(
                args,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                start_new_session=True,  # Process group isolation
            )
            stdout, stderr = proc.communicate(timeout=timeout_seconds)

            if proc.returncode != 0 and self.fallback_on_error and not self._image_present():
                print(
                    "⚠️ [CVM] Docker daemon offline or container launch failed. Gracefully falling back to SubprocessExecutor.",
                    file=sys.stderr,
                )
                return fallback()

            cow_synced = False
            if cow_dir is not None and proc.returncode == 0 and self.cow_sync_on_success:
                cow_synced = self._sync_cow_back(cow_dir, target_dir)
            return self._result(command, start_time, proc.returncode, stdout, stderr, cow_synced=cow_synced)

        except FileNotFoundError:
            if self.fallback_on_error:
                print(
                    f"⚠️ [CVM] Container runtime '{self.container_runtime}' not found. Falling back to SubprocessExecutor.",
                    file=sys.stderr,
                )
                return fallback()
            return self._result(
                command, start_time, -1, "", f"Container runtime '{self.container_runtime}' not found."
            )

        except subprocess.TimeoutExpired:
            self._terminate(proc, container_name)
            return self._result(
                command,
                start_time,
                -1,
                "",
                f"Container execution timed out and was terminated after {timeout_seconds}s",
                timed_out=True,
            )
        finally:
            if cow_dir is not None and cow_dir.exists():
                shutil.rmtree(cow_dir, ignore_errors=True)
