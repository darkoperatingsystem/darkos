"""
DarkOS Control Layer: Universal Python Toolchain & uv Primacy Engine.
Implements Standard 49 (Universal Fast Python Toolchain & uv Primacy) & Tenet 48.
"""

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess
import sys
from typing import List, Optional, Union


@dataclass
class ToolchainResolution:
    """Telemetry report for resolved Python environment toolchain."""
    mode: str  # "uv", "virtualenv", "venv"
    executable_path: str
    command: List[str]
    has_uv: bool
    fallback_used: bool


class PythonToolchain:
    """
    Directs Python environment provisioning and command execution.
    Prioritizes Astral 'uv' wherever available, gracefully falling back to virtualenv or venv.
    """

    @classmethod
    def find_uv_executable(cls) -> Optional[str]:
        """Resolves path to 'uv' executable if installed in PATH or common user locations."""
        uv_in_path = shutil.which("uv")
        if uv_in_path:
            return uv_in_path
        # Common fallback locations
        home = Path.home()
        candidates = [
            home / ".local" / "bin" / "uv",
            home / ".cargo" / "bin" / "uv",
            Path("/usr/local/bin/uv"),
            Path("/bin/uv"),
        ]
        for c in candidates:
            if c.is_file() and os.access(c, os.X_OK):
                return str(c)
        return None

    @classmethod
    def has_uv(cls) -> bool:
        """Returns True if Astral uv is present and executable."""
        return cls.find_uv_executable() is not None

    @classmethod
    def has_virtualenv(cls) -> bool:
        """Returns True if legacy virtualenv CLI is present."""
        return shutil.which("virtualenv") is not None

    @classmethod
    def resolve_mode(cls) -> str:
        """Determines active toolchain mode: 'uv' (preferred), 'virtualenv', or 'venv'."""
        if cls.has_uv():
            return "uv"
        if cls.has_virtualenv():
            return "virtualenv"
        return "venv"

    @classmethod
    def get_venv_command(cls, target_path: Union[str, Path]) -> ToolchainResolution:
        """
        Formulates virtualenv provisioning command.
        Uses 'uv venv <target>' if uv is available, falling back to 'virtualenv' or 'python3 -m venv'.
        """
        target_str = str(target_path)
        uv_bin = cls.find_uv_executable()
        if uv_bin:
            cmd = [uv_bin, "venv", target_str]
            return ToolchainResolution(
                mode="uv",
                executable_path=uv_bin,
                command=cmd,
                has_uv=True,
                fallback_used=False,
            )

        if cls.has_virtualenv():
            ve_bin = shutil.which("virtualenv") or "virtualenv"
            cmd = [ve_bin, target_str]
            return ToolchainResolution(
                mode="virtualenv",
                executable_path=ve_bin,
                command=cmd,
                has_uv=False,
                fallback_used=True,
            )

        cmd = [sys.executable, "-m", "venv", target_str]
        return ToolchainResolution(
            mode="venv",
            executable_path=sys.executable,
            command=cmd,
            has_uv=False,
            fallback_used=True,
        )

    @classmethod
    def get_pip_install_command(
        cls,
        packages: Optional[List[str]] = None,
        requirements_file: Optional[Union[str, Path]] = None,
    ) -> ToolchainResolution:
        """
        Formulates package installation command.
        Uses 'uv pip install' when available, falling back to 'python3 -m pip install'.
        """
        uv_bin = cls.find_uv_executable()
        args: List[str] = []
        if requirements_file:
            args.extend(["-r", str(requirements_file)])
        if packages:
            args.extend(packages)

        if uv_bin:
            cmd = [uv_bin, "pip", "install"] + args
            return ToolchainResolution(
                mode="uv",
                executable_path=uv_bin,
                command=cmd,
                has_uv=True,
                fallback_used=False,
            )

        cmd = [sys.executable, "-m", "pip", "install"] + args
        return ToolchainResolution(
            mode="pip",
            executable_path=sys.executable,
            command=cmd,
            has_uv=False,
            fallback_used=True,
        )

    @classmethod
    def get_runner_command(cls, subcommands: List[str]) -> ToolchainResolution:
        """
        Formulates command execution wrapper.
        Uses 'uv run <command>' if available, else executes directly.
        """
        uv_bin = cls.find_uv_executable()
        if uv_bin:
            cmd = [uv_bin, "run"] + subcommands
            return ToolchainResolution(
                mode="uv",
                executable_path=uv_bin,
                command=cmd,
                has_uv=True,
                fallback_used=False,
            )

        return ToolchainResolution(
            mode="direct",
            executable_path=subcommands[0] if subcommands else "",
            command=list(subcommands),
            has_uv=False,
            fallback_used=True,
        )

    @classmethod
    def get_test_command(cls, pytest_args: Optional[List[str]] = None) -> List[str]:
        """Returns standard pytest execution command with uv run when available."""
        args = pytest_args or ["-v"]
        res = cls.get_runner_command(["pytest"] + args)
        return res.command
