"""
Tests for DarkOS Image & ISO Builder, Birth Lifecycle, and Update Client (Standard 41).
"""

import argparse
import json
from pathlib import Path
import subprocess
import sys

from darkos.commands.registry import CommandRegistry
from darkos.control.image import (
    CVMImageBuilder,
    CVMISOBuilder,
    BirthLifecycle,
    UpdateClient,
    ImageBuildResult,
    ISOBuildResult,
    BirthResult,
    UpdateResult,
)


def test_cvm_image_builder_dry_run():
    """Test CVMImageBuilder dry-run command formulation."""
    res = CVMImageBuilder.build_image(
        tag="darkos/custom:test",
        dry_run=True,
        no_cache=True,
    )
    assert isinstance(res, ImageBuildResult)
    assert res.success is True
    assert res.tag == "darkos/custom:test"
    assert "build" in res.command
    assert "-t" in res.command
    assert "darkos/custom:test" in res.command
    assert "--no-cache" in res.command
    assert "[DRY-RUN]" in res.output


def test_cvm_image_builder_dockerfile_resolution():
    """Test Dockerfile resolution in CVMImageBuilder."""
    df = CVMImageBuilder.resolve_dockerfile()
    assert df.is_file()
    assert df.name in ("Dockerfile.cvm", "Dockerfile.appliance", "Dockerfile")

    appliance_df = CVMImageBuilder.generate_appliance_dockerfile()
    assert "FROM docker.io/library/python:3.11-slim" in appliance_df
    assert "ENTRYPOINT [\"darkos\", \"birth\"]" in appliance_df


def test_cvm_iso_builder_dry_run(tmp_path: Path):
    """Test CVMISOBuilder dry-run and config generators."""
    out_iso = tmp_path / "test-darkos.iso"
    iso_res = CVMISOBuilder.build_iso(
        output_path=out_iso,
        label="DARKOS_TEST",
        dry_run=True,
    )
    assert isinstance(iso_res, ISOBuildResult)
    assert iso_res.success is True
    assert iso_res.output_path == out_iso
    assert "mkisofs" in iso_res.command or "xorriso" in iso_res.command[0]
    assert "[DRY-RUN]" in iso_res.output

    # Test GRUB and Systemd Generators
    grub_cfg = CVMISOBuilder.generate_grub_config("DARKOS_TEST")
    assert "menuentry" in grub_cfg
    assert "darkos.birth=1" in grub_cfg

    sysd_srv = CVMISOBuilder.generate_systemd_birth_service()
    assert "Description=DarkOS Autonomous Factory Birth" in sysd_srv
    assert "ExecStart=/usr/local/bin/darkos birth --workspace /workspace --auto-update" in sysd_srv


def test_birth_lifecycle_execution(tmp_path: Path):
    """Test BirthLifecycle zero-touch first-boot workspace initialization."""
    workspace = tmp_path / "birth_workspace"
    
    # Execute birth on uninitialized workspace
    birth_res = BirthLifecycle.execute_birth(
        workspace_path=workspace,
        project_name="Birthed Node",
        tier=60,
        executor="docker",
        auto_update=False,
    )
    assert isinstance(birth_res, BirthResult)
    assert birth_res.workspace == workspace
    assert birth_res.initialized is True
    assert birth_res.compliance_passed is True

    # Verify generated topology and replay trace
    assert (workspace / "planning" / "factory.config.json").is_file()
    assert (workspace / "planning" / "replays" / "bootstrap_trace.json").is_file()
    assert (workspace / "AGENTS.md").is_file()
    assert (workspace / "src" / "birthed_node" / "core.py").is_file()


def test_update_client_check_and_sync(tmp_path: Path):
    """Test UpdateClient check and synchronization."""
    target = tmp_path / "update_node"
    target.mkdir(parents=True, exist_ok=True)
    (target / "planning").mkdir(parents=True, exist_ok=True)
    (target / "planning" / "factory.config.json").write_text('{"name": "test"}', encoding="utf-8")

    # 1. Check updates
    check = UpdateClient.check_updates()
    assert isinstance(check, UpdateResult)
    assert check.success is True
    assert len(check.updated_standards) > 0

    # 2. Dry-run sync
    sync_dry = UpdateClient.sync_updates(target_path=target, dry_run=True)
    assert sync_dry.success is True
    assert "[DRY-RUN]" in sync_dry.message


def test_cli_image_command_subcommands(tmp_path: Path, capsys):
    """Test image CLI subcommands (build, iso, birth, update) via registry."""
    registry = CommandRegistry()
    cmds = registry.list_commands()
    assert "image" in cmds
    assert "iso" in cmds
    assert "birth" in cmds
    assert "update" in cmds

    # 1. darkos image build --dry-run
    args_build = argparse.Namespace(
        command="image",
        image_action="build",
        tag="darkos/test:v1",
        dockerfile=None,
        context=None,
        push=False,
        no_cache=False,
        dry_run=True,
        json=False,
    )
    ret_build = registry.dispatch(args_build)
    assert ret_build == 0
    captured_build = capsys.readouterr()
    assert "Building Container Image" in captured_build.out

    # 2. darkos iso build --dry-run
    args_iso = argparse.Namespace(
        command="iso",
        image_action="iso",
        output=str(tmp_path / "appliance.iso"),
        label="DARKOS_ISO",
        dry_run=True,
        json=False,
    )
    ret_iso = registry.dispatch(args_iso)
    assert ret_iso == 0
    captured_iso = capsys.readouterr()
    assert "Building Live Bootable ISO" in captured_iso.out

    # 3. darkos birth
    target_birth = tmp_path / "cli_birth_ws"
    args_birth = argparse.Namespace(
        command="birth",
        image_action="birth",
        workspace=str(target_birth),
        name="CLI Birthed Node",
        tier=50,
        executor="docker",
        auto_update=False,
        json=False,
    )
    ret_birth = registry.dispatch(args_birth)
    assert ret_birth == 0
    captured_birth = capsys.readouterr()
    assert "Autonomous Appliance Birth" in captured_birth.out
    assert (target_birth / "planning" / "factory.config.json").is_file()

    # 4. darkos update --check-only
    args_update = argparse.Namespace(
        command="update",
        image_action="update",
        upstream=None,
        target=str(target_birth),
        check_only=True,
        dry_run=False,
        json=False,
    )
    ret_update = registry.dispatch(args_update)
    assert ret_update == 0
    captured_update = capsys.readouterr()
    assert "Upstream Update Check" in captured_update.out
