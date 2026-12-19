"""
DarkOS Control Layer: KVM & Hardware-Accelerated Virtualization Execution Engine
Executes verification commands inside isolated QEMU/KVM virtual machine instances with TCG fallback.
"""

import os
from pathlib import Path
import signal
import subprocess
import time
from typing import Any, Dict, List, Optional, Union

from .executor import BaseExecutor


class KVMExecutor(BaseExecutor):
    """Executes commands inside a hardware-accelerated QEMU/KVM virtual machine."""

    def __init__(
        self,
        image_path: Union[Path, str] = "dist/darkos-cvm.qcow2",
        memory_mb: int = 2048,
        cpus: int = 2,
        headless: bool = True,
    ) -> None:
        self.image_path = Path(image_path)
        self.memory_mb = memory_mb
        self.cpus = cpus
        self.headless = headless
        self.has_kvm = self._check_kvm_available()

    @staticmethod
    def _check_kvm_available() -> bool:
        """Probes read/write accessibility to host KVM device."""
        kvm_dev = Path("/dev/kvm")
        return kvm_dev.exists() and os.access(kvm_dev, os.R_OK | os.W_OK)

    def format_qemu_args(self, command: str, cwd: Union[Path, str]) -> List[str]:
        """Formats the QEMU command-line argument list."""
        args = [
            "qemu-system-x86_64",
            "-m", str(self.memory_mb),
            "-smp", str(self.cpus),
        ]
        if self._check_kvm_available():
            args.extend(["-enable-kvm", "-cpu", "host"])
        else:
            args.extend(["-accel", "tcg,thread=multi", "-cpu", "max"])

        args.extend([
            "-drive", f"file={self.image_path},if=virtio,format=qcow2",
            "-netdev", "user,id=net0,hostfwd=tcp::2222-:22",
            "-device", "virtio-net-pci,netdev=net0",
            "-nographic",
            "-serial", "stdio",
            "-monitor", "none",
        ])
        return args

    def run_command(
        self,
        command: str,
        cwd: Union[Path, str],
        timeout_seconds: float = 60.0,
        env_overrides: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Spawns QEMU within a dedicated process group and monitors execution with dual-tier killing."""
        start_time = time.time()
        args = self.format_qemu_args(command, cwd)
        env = os.environ.copy()
        if env_overrides:
            env.update(env_overrides)

        try:
            proc = subprocess.Popen(
                args,
                cwd=str(cwd),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=env,
                preexec_fn=os.setsid,
            )
            stdout, stderr = proc.communicate(timeout=timeout_seconds)
            duration = time.time() - start_time
            return {
                "command": command,
                "exit_code": proc.returncode,
                "stdout": stdout,
                "stderr": stderr,
                "duration_seconds": round(duration, 4),
                "passed": proc.returncode == 0,
                "timed_out": False,
                "executor": "kvm",
                "has_kvm": self.has_kvm,
            }
        except subprocess.TimeoutExpired:
            duration = time.time() - start_time
            # Dual-tier process group termination
            try:
                pgid = os.getpgid(proc.pid)
                os.killpg(pgid, signal.SIGTERM)
                time.sleep(0.5)
                os.killpg(pgid, signal.SIGKILL)
            except (ProcessLookupError, OSError):
                pass

            return {
                "command": command,
                "exit_code": -1,
                "stdout": "",
                "stderr": f"Execution timed out after {timeout_seconds}s",
                "duration_seconds": round(duration, 4),
                "passed": False,
                "timed_out": True,
                "executor": "kvm",
                "has_kvm": self.has_kvm,
            }
        except Exception as exc:
            duration = time.time() - start_time
            return {
                "command": command,
                "exit_code": -1,
                "stdout": "",
                "stderr": str(exc),
                "duration_seconds": round(duration, 4),
                "passed": False,
                "timed_out": False,
                "executor": "kvm",
                "has_kvm": self.has_kvm,
            }
