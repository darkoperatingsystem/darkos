"""
DarkOS Verification Suite: KVM Virtual Disk Appliance & Hardware Virtualization Engine (Milestone 35)
Tests user-space ext4 population, qcow2 conversion, Cloud-Init generation, and toolchain checks.
"""

from pathlib import Path
import shutil
import tempfile
import pytest

from darkos.control.kvm import (
    CVMDiskImageBuilder,
    CloudInitConfig,
    CloudInitGenerator,
    DiskBuildResult,
)
from darkos.control.image import ToolchainMissingError

# Building real disk images needs the host toolchain; `darkos doctor` lists it as optional.
needs_disk_tools = pytest.mark.skipif(
    not (shutil.which("qemu-img") and shutil.which("mkfs.ext4")),
    reason="qemu-img and mkfs.ext4 (qemu-utils, e2fsprogs) not installed",
)


def test_cloud_init_generator_schemas() -> None:
    config = CloudInitConfig(
        instance_id="test-inst-42",
        hostname="test-host",
        username="testuser",
        auto_birth=True,
        tier=30,
    )
    meta = config.generate_meta_data()
    user = config.generate_user_data()

    assert "instance-id: test-inst-42" in meta
    assert "local-hostname: test-host" in meta
    assert "#cloud-config" in user
    assert "name: testuser" in user
    assert "darkos-birth.service" in user
    assert '"tier": 30' in user

    with tempfile.TemporaryDirectory() as td:
        meta_p, user_p = CloudInitGenerator.format_seed_directory(config, Path(td))
        assert meta_p.exists()
        assert user_p.exists()
        assert meta_p.read_text(encoding="utf-8") == meta
        assert user_p.read_text(encoding="utf-8") == user


def test_cvm_disk_image_builder_toolchain() -> None:
    tools = CVMDiskImageBuilder.check_toolchain(allow_stub=True)
    assert isinstance(tools, dict)
    assert "mke2fs" in tools
    assert "qemu-img" in tools


def test_cvm_disk_image_builder_dynamic_sizing() -> None:
    with tempfile.TemporaryDirectory() as td:
        rootfs = Path(td)
        # Empty rootfs should return requested size
        blocks_empty = CVMDiskImageBuilder.calculate_required_blocks(rootfs, requested_size_mb=100)
        # 100MB * 256 blocks/MB = 25600
        assert blocks_empty >= 25600

        # Create 10MB of data
        test_file = rootfs / "bigfile.bin"
        test_file.write_bytes(b"\x00" * (10 * 1024 * 1024))
        blocks_data = CVMDiskImageBuilder.calculate_required_blocks(rootfs, requested_size_mb=50)
        # Minimum should be (10 * 1.35 + 256) = 269.5 MB * 256 = ~69000
        assert blocks_data > blocks_empty


def test_cvm_disk_image_builder_ext4() -> None:
    with tempfile.TemporaryDirectory() as td:
        rootfs = Path(td) / "rootfs"
        rootfs.mkdir(parents=True)
        (rootfs / "etc").mkdir()
        (rootfs / "etc" / "hostname").write_text("darkos-kvm\n", encoding="utf-8")
        (rootfs / "bin").mkdir()
        (rootfs / "bin" / "hello").write_text("#!/bin/sh\necho hello\n", encoding="utf-8")

        raw_img = Path(td) / "disk.raw"
        cmd = CVMDiskImageBuilder.build_ext4_partition(rootfs, raw_img, size_mb=64)
        assert raw_img.exists()
        assert raw_img.stat().st_size >= 64 * 1024 * 1024
        assert "mke2fs" in cmd[0]


@needs_disk_tools
def test_cvm_disk_image_builder_qcow2() -> None:
    with tempfile.TemporaryDirectory() as td:
        rootfs = Path(td) / "rootfs"
        rootfs.mkdir(parents=True)
        (rootfs / "file.txt").write_text("darkos virtual appliance test\n", encoding="utf-8")

        raw_img = Path(td) / "disk.raw"
        qcow2_img = Path(td) / "disk.qcow2"
        CVMDiskImageBuilder.build_ext4_partition(rootfs, raw_img, size_mb=64)
        cmd = CVMDiskImageBuilder.convert_to_qcow2(raw_img, qcow2_img, compress=True)

        assert qcow2_img.exists()
        assert "qemu-img" in cmd[0]
        # Compressed qcow2 should be substantially smaller than the 64MB raw image
        raw_size = raw_img.stat().st_size
        qcow2_size = qcow2_img.stat().st_size
        assert qcow2_size < raw_size
        assert qcow2_size < (5 * 1024 * 1024)  # Less than 5MB


@needs_disk_tools
def test_cvm_disk_image_builder_full_pipeline() -> None:
    with tempfile.TemporaryDirectory() as td:
        rootfs = Path(td) / "rootfs"
        rootfs.mkdir(parents=True)
        (rootfs / "app.json").write_text('{"name": "darkos"}', encoding="utf-8")

        output_img = Path(td) / "dist" / "appliance.qcow2"
        ci_cfg = CloudInitConfig(hostname="test-node")
        result = CVMDiskImageBuilder.build_disk_image(
            rootfs_dir=rootfs,
            output_path=output_img,
            format="qcow2",
            size_mb=64,
            cloud_init=ci_cfg,
        )

        assert result.success is True
        assert result.output_path.exists()
        assert result.format == "qcow2"
        assert result.cloud_init_included is True
        assert result.size_bytes > 0

        # Check that Cloud-Init seed directory was created
        ci_dir = Path(td) / "dist" / "appliance-cidata"
        assert ci_dir.exists()
        assert (ci_dir / "meta-data").exists()
        assert (ci_dir / "user-data").exists()


def test_kvm_executor_argument_formulation() -> None:
    from darkos.control.kvm import KVMExecutor

    executor = KVMExecutor(image_path="test.qcow2", memory_mb=1024, cpus=1)
    args = executor.format_qemu_args("echo 1", Path.cwd())

    assert "qemu-system-x86_64" in args[0]
    assert "-m" in args and "1024" in args
    assert "-smp" in args and "1" in args
    assert "-drive" in args
    assert "file=test.qcow2,if=virtio,format=qcow2" in args

    # Verify acceleration flag
    if executor.has_kvm:
        assert "-enable-kvm" in args
        assert "-cpu" in args and "host" in args
    else:
        assert "-accel" in args and "tcg,thread=multi" in args


def test_executor_factory_kvm() -> None:
    from darkos.control.executor import ExecutorFactory
    from darkos.control.kvm import KVMExecutor

    exec_kvm = ExecutorFactory.get_executor(kind="kvm", memory_limit="1g", cpu_limit="1.0")
    assert isinstance(exec_kvm, KVMExecutor)
    assert exec_kvm.memory_mb == 1024
    assert exec_kvm.cpus == 1


def test_darkos_kvm_cli_probe(capsys: pytest.CaptureFixture) -> None:
    import argparse
    from darkos.commands.kvm import KvmCommand

    cmd = KvmCommand()
    args = argparse.Namespace(kvm_action="probe", json=True)
    ret = cmd.execute(args)
    assert ret == 0

    captured = capsys.readouterr()
    assert "kvm_hardware_acceleration" in captured.out
    assert "status" in captured.out


@needs_disk_tools
def test_darkos_kvm_cli_build(capsys: pytest.CaptureFixture) -> None:
    import argparse
    from darkos.commands.kvm import KvmCommand

    with tempfile.TemporaryDirectory() as td:
        rootfs = Path(td) / "rootfs"
        rootfs.mkdir()
        (rootfs / "test.txt").write_text("hello", encoding="utf-8")
        out_disk = Path(td) / "disk.raw"

        cmd = KvmCommand()
        args = argparse.Namespace(
            kvm_action="build",
            format="raw",
            size=32,
            output=str(out_disk),
            rootfs=str(rootfs),
            no_cloud_init=False,
            allow_stub=False,
            json=True,
        )
        ret = cmd.execute(args)
        assert ret == 0
        assert out_disk.exists()

        captured = capsys.readouterr()
        assert "success" in captured.out


def test_kvm_executor_timeout_kill() -> None:
    import subprocess
    from unittest.mock import MagicMock, patch
    from darkos.control.kvm import KVMExecutor

    mock_proc = MagicMock()
    mock_proc.pid = 9876
    mock_proc.communicate.side_effect = subprocess.TimeoutExpired(
        cmd=["qemu-system-x86_64"], timeout=5.0
    )

    with patch("subprocess.Popen", return_value=mock_proc), \
         patch("os.getpgid", return_value=9876), \
         patch("os.killpg") as mock_killpg:
        executor = KVMExecutor(image_path="test.qcow2")
        res = executor.run_command("test", cwd=Path.cwd(), timeout_seconds=5.0)

        assert res["passed"] is False
        assert res["exit_code"] == -1
        assert res["timed_out"] is True
        assert res["executor"] == "kvm"
        assert "Execution timed out" in res["stderr"]
        assert mock_killpg.call_count >= 1


