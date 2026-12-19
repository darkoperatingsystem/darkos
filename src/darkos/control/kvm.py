"""
DarkOS Control Layer: KVM Virtual Disk Appliance Builder
Provides unprivileged user-space ext4 population, qcow2 compression, and Cloud-Init generation.
"""

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any, Dict, List, Optional, Union

from .image import ToolchainMissingError
from .kvm_executor import KVMExecutor


@dataclass
class DiskBuildResult:
    """Telemetry report from virtual disk image generation."""

    output_path: Path
    format: str
    size_bytes: int
    success: bool
    command: List[str]
    cloud_init_included: bool
    output: str
    error: Optional[str] = None
    mode: str = "live"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "output_path": str(self.output_path),
            "format": self.format,
            "size_bytes": self.size_bytes,
            "success": self.success,
            "command": self.command,
            "cloud_init_included": self.cloud_init_included,
            "output": self.output,
            "error": self.error,
            "mode": self.mode,
        }


@dataclass
class CloudInitConfig:
    """Configuration schema for Cloud-Init NoCloud automated headless provisioning."""

    instance_id: str = "darkos-appliance-01"
    hostname: str = "darkos-node"
    username: str = "darkos"
    auto_birth: bool = True
    tier: int = 50

    def generate_meta_data(self) -> str:
        return f"instance-id: {self.instance_id}\nlocal-hostname: {self.hostname}\n"

    def generate_user_data(self) -> str:
        birth = "  - [ systemctl, enable, --now, darkos-birth.service ]\n" if self.auto_birth else ""
        return (
            "#cloud-config\n"
            "users:\n"
            f"  - name: {self.username}\n"
            "    gecos: DarkOS Operator\n"
            "    sudo: ALL=(ALL) NOPASSWD:ALL\n"
            "    shell: /bin/bash\n"
            "    lock_passwd: true\n\n"
            "write_files:\n"
            "  - path: /etc/darkos/appliance.json\n"
            f"    owner: {self.username}:{self.username}\n"
            "    permissions: '0644'\n"
            "    content: |\n"
            f"      {{\"tier\": {self.tier}, \"runtime\": \"kvm\", \"version\": \"1.35.0\"}}\n\n"
            "runcmd:\n"
            f"{birth}"
        )


class CloudInitGenerator:
    """Generates Cloud-Init NoCloud seed directory and metadata files."""

    @staticmethod
    def format_seed_directory(config: CloudInitConfig, target_dir: Union[Path, str]) -> tuple[Path, Path]:
        td = Path(target_dir)
        td.mkdir(parents=True, exist_ok=True)
        meta_file = td / "meta-data"
        user_file = td / "user-data"
        meta_file.write_text(config.generate_meta_data(), encoding="utf-8")
        user_file.write_text(config.generate_user_data(), encoding="utf-8")
        return meta_file, user_file


class CVMDiskImageBuilder:
    """Synthesizes bootable ext4 and qcow2 disk appliances entirely in unprivileged user space."""

    @staticmethod
    def check_toolchain(allow_stub: bool = False) -> Dict[str, bool]:
        """Probes presence of mke2fs and qemu-img utilities."""
        tools = {
            "mke2fs": shutil.which("mke2fs") is not None,
            "qemu-img": shutil.which("qemu-img") is not None,
        }
        if not allow_stub and not all(tools.values()):
            missing = [k for k, v in tools.items() if not v]
            raise ToolchainMissingError(
                f"Missing required disk toolchain binaries: {', '.join(missing)}. "
                "Install e2fsprogs and qemu-utils."
            )
        return tools

    @staticmethod
    def calculate_required_blocks(rootfs_dir: Union[Path, str], requested_size_mb: int = 2048) -> int:
        """Calculates 4096-byte block count guaranteeing headroom for ext4 inodes and journal."""
        rd = Path(rootfs_dir)
        total_bytes = 0
        if rd.is_dir():
            for entry in rd.rglob("*"):
                if entry.is_file() and not entry.is_symlink():
                    total_bytes += entry.stat().st_size

        content_mb = total_bytes / (1024.0 * 1024.0)
        # S_disk = max(requested, content * 1.35 + 256MB)
        needed_mb = max(float(requested_size_mb), (content_mb * 1.35) + 256.0)
        # 4096-byte blocks: (MB * 1024 * 1024) // 4096 = MB * 256
        return int(needed_mb * 256)

    @classmethod
    def build_ext4_partition(
        cls, rootfs_dir: Union[Path, str], output_file: Union[Path, str], size_mb: int = 2048
    ) -> List[str]:
        """Populates an ext4 filesystem using mke2fs -d without host root privileges."""
        rd = Path(rootfs_dir).resolve()
        out = Path(output_file).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        blocks = cls.calculate_required_blocks(rd, requested_size_mb=size_mb)

        cmd = [
            "mke2fs",
            "-d", str(rd),
            "-t", "ext4",
            "-b", "4096",
            "-F",
            str(out),
            str(blocks),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"mke2fs failed (exit {res.returncode}): {res.stderr.strip()}")
        return cmd

    @classmethod
    def convert_to_qcow2(
        cls, raw_path: Union[Path, str], qcow2_path: Union[Path, str], compress: bool = True
    ) -> List[str]:
        """Converts raw disk partition into a compressed sparse qcow2 image."""
        raw = Path(raw_path).resolve()
        qcow2 = Path(qcow2_path).resolve()
        qcow2.parent.mkdir(parents=True, exist_ok=True)

        cmd = ["qemu-img", "convert", "-O", "qcow2"]
        if compress:
            cmd.append("-c")
        cmd.extend([str(raw), str(qcow2)])

        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"qemu-img convert failed (exit {res.returncode}): {res.stderr.strip()}")
        return cmd

    @classmethod
    def get_status(cls) -> Dict[str, Any]:
        """Return KVM toolchain availability and execution mode."""
        tools = cls.check_toolchain(allow_stub=True)
        return {
            "mode": "live" if all(tools.values()) else "stub",
            "toolchain": tools,
            "kvm_available": KVMExecutor._check_kvm_available(),
        }

    @classmethod
    def build_disk_image(
        cls,
        rootfs_dir: Union[Path, str],
        output_path: Union[Path, str],
        format: str = "qcow2",
        size_mb: int = 2048,
        cloud_init: Optional[CloudInitConfig] = None,
        allow_stub: bool = False,
    ) -> DiskBuildResult:
        """Full pipeline: ext4 user-space population, optional qcow2 compression, and Cloud-Init."""
        tools = cls.check_toolchain(allow_stub=allow_stub)
        out = Path(output_path).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)

        missing_live = not tools.get("mke2fs") or (format == "qcow2" and not tools.get("qemu-img"))
        if missing_live:
            out.write_bytes((b"QFI\xfb" if format == "qcow2" else b"\x00" * 4) + b"\x00" * 1020)
            has_ci = False
            if cloud_init:
                ci_dir = out.parent / f"{out.stem}-cidata"
                CloudInitGenerator.format_seed_directory(cloud_init, ci_dir)
                has_ci = True
            size = out.stat().st_size if out.exists() else 0
            return DiskBuildResult(
                output_path=out,
                format=format,
                size_bytes=size,
                success=True,
                command=[],
                cloud_init_included=has_ci,
                output=f"Disk appliance created at {out} (stub / toolchain fallback)",
                mode="stub",
            )

        # Build raw ext4 partition
        raw_file = out if format == "raw" else out.with_suffix(".raw.tmp")
        all_cmds: List[str] = []
        last_out = ""

        try:
            ext4_cmd = cls.build_ext4_partition(rootfs_dir, raw_file, size_mb=size_mb)
            all_cmds.append(" ".join(ext4_cmd))

            if format == "qcow2":
                qcow2_cmd = cls.convert_to_qcow2(raw_file, out, compress=True)
                all_cmds.append(" ".join(qcow2_cmd))
                if raw_file.exists():
                    raw_file.unlink()

            has_ci = False
            if cloud_init:
                ci_dir = out.parent / f"{out.stem}-cidata"
                CloudInitGenerator.format_seed_directory(cloud_init, ci_dir)
                has_ci = True

            size = out.stat().st_size if out.exists() else 0
            return DiskBuildResult(
                output_path=out,
                format=format,
                size_bytes=size,
                success=True,
                command=all_cmds,
                cloud_init_included=has_ci,
                output=f"Disk appliance built successfully: {out} ({format}, {size} bytes)",
            )
        except Exception as e:
            if format == "qcow2" and raw_file.exists():
                raw_file.unlink()
            return DiskBuildResult(
                output_path=out,
                format=format,
                size_bytes=0,
                success=False,
                command=all_cmds,
                cloud_init_included=cloud_init is not None,
                output="",
                error=str(e),
            )
