"""
Multi-Tier Verification Suite for DarkOS CVM Copy-on-Write (COW) Sandboxing and User Mapping.
Covers:
- test_cvm_user_mapping_modes
- test_cvm_user_mapping_platform_adaptation
- test_cvm_cow_workspace_creation_and_cleanup
- test_cvm_cow_destructive_guest_protection
- test_cvm_cow_sync_on_success
- test_executor_factory_with_cow_and_user_mapping
- test_boot_cli_cow_and_user_mapping_options
"""

from pathlib import Path
import subprocess
from unittest.mock import MagicMock, patch

import pytest

from darkos.cli import build_parser
from darkos.commands.boot import BootCommand
from darkos.control import (
    CVMExecutor,
    ExecutorFactory,
)


def test_cvm_user_mapping_modes(tmp_path: Path):
    """Tests CVMExecutor container arguments under different user_mapping disciplines."""
    cvm_none = CVMExecutor(user_mapping="none")
    args_none = cvm_none._build_container_args("pytest", tmp_path, "c1")
    assert "--user" not in args_none
    assert "--userns=keep-id" not in args_none

    cvm_keep = CVMExecutor(user_mapping="keep-id")
    args_keep = cvm_keep._build_container_args("pytest", tmp_path, "c2")
    assert "--userns=keep-id" in args_keep

    cvm_custom = CVMExecutor(user_mapping="1005:1005")
    args_custom = cvm_custom._build_container_args("pytest", tmp_path, "c3")
    assert "--user" in args_custom
    assert args_custom[args_custom.index("--user") + 1] == "1005:1005"


def test_cvm_user_mapping_platform_adaptation(tmp_path: Path):
    """Tests automatic user mapping adaptation on macOS/Windows vs Linux Podman."""
    cvm_podman = CVMExecutor(container_runtime="podman", user_mapping="auto")
    args_podman = cvm_podman._build_container_args("pytest", tmp_path, "c_pod")
    assert "--userns=keep-id" in args_podman

    with patch("sys.platform", "darwin"):
        cvm_mac = CVMExecutor(container_runtime="docker", user_mapping="auto")
        args_mac = cvm_mac._build_container_args("pytest", tmp_path, "c_mac")
        assert "--user" not in args_mac


def test_cvm_cow_workspace_creation_and_cleanup(tmp_path: Path):
    """Verifies COW mode clones workspace into ephemeral directory and cleans it up after run."""
    src_file = tmp_path / "hello.py"
    src_file.write_text("print('hello')\n", encoding="utf-8")

    cvm = CVMExecutor(use_cow=True)
    captured_target_dir = None

    def mock_popen(args, **kwargs):
        nonlocal captured_target_dir
        v_idx = args.index("-v")
        captured_target_dir = args[v_idx + 1].split(":")[0]
        proc = MagicMock()
        proc.communicate.return_value = ("ok", "")
        proc.returncode = 0
        return proc

    with patch("subprocess.Popen", side_effect=mock_popen):
        res = cvm.run_command("pytest", cwd=tmp_path)

    assert res["passed"] is True
    assert res["cow_workspace"] is True
    assert captured_target_dir is not None
    assert captured_target_dir != str(tmp_path)
    assert "darkos-cvm-cow-" in captured_target_dir
    assert not Path(captured_target_dir).exists()


def test_cvm_cow_destructive_guest_protection(tmp_path: Path):
    """Verifies destructive guest commands (rm -rf /workspace/*) cannot destroy host repository in COW mode."""
    target_file = tmp_path / "critical_source.py"
    target_file.write_text("VERY_IMPORTANT_DATA = 42\n", encoding="utf-8")

    cvm = CVMExecutor(use_cow=True)

    def mock_destructive_guest(args, **kwargs):
        v_idx = args.index("-v")
        mounted_dir = Path(args[v_idx + 1].split(":")[0])
        for p in mounted_dir.glob("*"):
            if p.is_file():
                p.unlink()
        proc = MagicMock()
        proc.communicate.return_value = ("", "wiped out")
        proc.returncode = 0
        return proc

    with patch("subprocess.Popen", side_effect=mock_destructive_guest):
        res = cvm.run_command("rm -rf /workspace/*", cwd=tmp_path)

    assert res["passed"] is True
    assert target_file.exists()
    assert target_file.read_text(encoding="utf-8") == "VERY_IMPORTANT_DATA = 42\n"


def test_cvm_cow_sync_on_success(tmp_path: Path):
    """Verifies cow_sync_on_success synchronizes generated artifacts back to host workspace on success."""
    cvm = CVMExecutor(use_cow=True, cow_sync_on_success=True)

    def mock_build_artifact(args, **kwargs):
        v_idx = args.index("-v")
        mounted_dir = Path(args[v_idx + 1].split(":")[0])
        gen_file = mounted_dir / "generated_artifact.json"
        gen_file.write_text('{"build": "success"}', encoding="utf-8")
        proc = MagicMock()
        proc.communicate.return_value = ("build success", "")
        proc.returncode = 0
        return proc

    with patch("subprocess.Popen", side_effect=mock_build_artifact):
        res = cvm.run_command("python build.py", cwd=tmp_path)

    assert res["passed"] is True
    assert res["cow_synced"] is True
    assert (tmp_path / "generated_artifact.json").exists()
    assert (tmp_path / "generated_artifact.json").read_text(encoding="utf-8") == '{"build": "success"}'


def test_executor_factory_with_cow_and_user_mapping():
    """Verifies ExecutorFactory correctly propagates COW and user_mapping options to CVMExecutor."""
    cvm_exec = ExecutorFactory.get_executor(
        kind="docker",
        use_cow=True,
        cow_sync_on_success=True,
        user_mapping="keep-id",
    )
    assert isinstance(cvm_exec, CVMExecutor)
    assert cvm_exec.use_cow is True
    assert cvm_exec.cow_sync_on_success is True
    assert cvm_exec.user_mapping == "keep-id"


def test_boot_cli_cow_and_user_mapping_options():
    """Verifies darkos boot CLI parses --cow, --cow-sync, and --user-mapping flags."""
    parser = build_parser()
    args = parser.parse_args([
        "boot",
        "--cow",
        "--cow-sync",
        "--user-mapping",
        "keep-id",
    ])
    assert args.cow is True
    assert args.cow_sync is True
    assert args.user_mapping == "keep-id"
