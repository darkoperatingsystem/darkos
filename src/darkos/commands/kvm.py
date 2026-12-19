"""
DarkOS CLI: KVM Hardware Virtual Machine Appliance & QEMU Engine Command.
Implements Standard 46 (KVM Virtual Disk Appliance & Hardware Virtualization).
"""

import argparse
import json
from pathlib import Path
import shutil
import sys
from typing import Any, List, Optional

from .base import BaseCommand
from ..control.kvm import (
    CVMDiskImageBuilder,
    CloudInitConfig,
    KVMExecutor,
)


class KvmCommand(BaseCommand):
    """Command for building KVM virtual disk appliances and probing hardware virtualization."""

    @property
    def name(self) -> str:
        return "kvm"

    @property
    def help(self) -> str:
        return "Build KVM virtual disk appliances (qcow2, raw) and probe hardware virtualization"

    @property
    def aliases(self) -> List[str]:
        return ["vm"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(
            self.name,
            parents=[parent_parser],
            help=self.help,
            aliases=self.aliases,
        )

        sub_actions = parser.add_subparsers(
            dest="kvm_action",
            help="KVM action to execute (build, probe)",
        )

        # 1. build (Virtual Disk Appliance)
        build_p = sub_actions.add_parser("build", help="Build KVM virtual disk appliance (qcow2/raw)")
        build_p.add_argument("--format", choices=["qcow2", "raw"], default="qcow2", help="Disk format")
        build_p.add_argument("--size", type=int, default=2048, help="Disk size in Megabytes")
        build_p.add_argument("--output", default="dist/darkos-cvm.qcow2", help="Output disk path")
        build_p.add_argument("--rootfs", default=None, help="Root filesystem directory to package")
        build_p.add_argument("--no-cloud-init", action="store_true", help="Omit Cloud-Init seed configuration")
        build_p.add_argument("--allow-stub", action="store_true", help="Permit build when tools are simulated")
        build_p.add_argument("--json", action="store_true", help="Output telemetry as JSON")

        # 2. probe (Hardware Virtualization Prober)
        probe_p = sub_actions.add_parser("probe", help="Probe host KVM and QEMU acceleration availability")
        probe_p.add_argument("--json", action="store_true", help="Output probe results as JSON")

        return parser

    def execute(self, args: argparse.Namespace, orchestrator: Any = None) -> int:
        action = getattr(args, "kvm_action", None) or "probe"

        if action == "probe":
            return self._execute_probe(args)
        elif action == "build":
            return self._execute_build(args)
        else:
            print(f"❌ Unknown kvm action: {action}")
            return 1

    def _execute_probe(self, args: argparse.Namespace) -> int:
        kvm_accessible = KVMExecutor._check_kvm_available()
        qemu_bin = shutil.which("qemu-system-x86_64")
        qemu_img = shutil.which("qemu-img")
        mke2fs_bin = shutil.which("mke2fs")

        probe_data = {
            "kvm_hardware_acceleration": kvm_accessible,
            "kvm_device": "/dev/kvm",
            "qemu_system_x86_64": qemu_bin or "MISSING",
            "qemu_img": qemu_img or "MISSING",
            "mke2fs": mke2fs_bin or "MISSING",
            "status": "ACCELERATED" if kvm_accessible else "TCG_FALLBACK",
        }

        if getattr(args, "json", False):
            print(json.dumps(probe_data, indent=2))
            return 0

        print("\n🖥️  [DarkOS] Hardware Virtualization & Toolchain Probe (Standard 46)")
        print("------------------------------------------------------------------")
        print(f"  • KVM Device (/dev/kvm)     : {'✅ ACCESSIBLE' if kvm_accessible else '⚠️  UNAVAILABLE (TCG Fallback)'}")
        print(f"  • QEMU Engine Binary        : {'✅ ' + qemu_bin if qemu_bin else '❌ MISSING'}")
        print(f"  • QEMU Image Tool (qemu-img): {'✅ ' + qemu_img if qemu_img else '❌ MISSING'}")
        print(f"  • User-Space ext4 (mke2fs)  : {'✅ ' + mke2fs_bin if mke2fs_bin else '❌ MISSING'}")
        print(f"  • Execution Mode Target     : {'⚡ Hardware KVM Accelerated' if kvm_accessible else '🐢 Software TCG Emulation'}")
        print("------------------------------------------------------------------")
        return 0

    def _execute_build(self, args: argparse.Namespace) -> int:
        out_path = Path(args.output)
        fmt = getattr(args, "format", "qcow2")
        size_mb = getattr(args, "size", 2048)
        rootfs_dir = Path(args.rootfs) if args.rootfs else (Path.cwd() / "docker" / "rootfs")
        allow_stub = getattr(args, "allow_stub", False)

        ci_cfg = None if getattr(args, "no_cloud_init", False) else CloudInitConfig()

        if not rootfs_dir.exists():
            # If no rootfs provided, create an ephemeral minimal directory structure for appliance
            rootfs_dir.mkdir(parents=True, exist_ok=True)
            (rootfs_dir / "etc").mkdir(exist_ok=True)
            (rootfs_dir / "etc" / "hostname").write_text("darkos-appliance\n", encoding="utf-8")

        res = CVMDiskImageBuilder.build_disk_image(
            rootfs_dir=rootfs_dir,
            output_path=out_path,
            format=fmt,
            size_mb=size_mb,
            cloud_init=ci_cfg,
            allow_stub=allow_stub,
        )

        if getattr(args, "json", False):
            print(json.dumps({
                "output_path": str(res.output_path),
                "format": res.format,
                "size_bytes": res.size_bytes,
                "success": res.success,
                "cloud_init_included": res.cloud_init_included,
                "error": res.error,
            }, indent=2))
            return 0 if res.success else 1

        if res.success:
            print(f"\n📦 [DarkOS] KVM Disk Appliance Built: {res.output_path}")
            print(f"  • Format              : {res.format}")
            print(f"  • Size                : {res.size_bytes:,} bytes")
            print(f"  • Cloud-Init Seed     : {'Yes (CIDATA)' if res.cloud_init_included else 'No'}")
            return 0
        else:
            print(f"\n❌ [DarkOS] Disk Appliance Build Failed: {res.error}")
            return 1
