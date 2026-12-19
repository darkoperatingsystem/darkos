"""
Unit & Integration Tests for DarkOS CVM ISO Builder: Toolchain Probing, Strict Enforcement & Stubs.
Covers:
- test_iso_builder_toolchain_probing
- test_iso_builder_strict_missing_toolchain
- test_iso_builder_allow_stub_fallback
- test_cli_iso_build_options
"""

import argparse
from pathlib import Path
from unittest.mock import patch

import pytest

from darkos.commands.registry import CommandRegistry
from darkos.control.image import (
    CVMISOBuilder,
    ISOBuildResult,
    ToolchainMissingError,
)


def test_iso_builder_toolchain_probing():
    """CVMISOBuilder.check_toolchain returns dictionary with tool availability."""
    tools = CVMISOBuilder.check_toolchain()
    assert isinstance(tools, dict)
    assert "xorriso" in tools
    assert "grub-mkrescue" in tools
    assert "mke2fs" in tools
    assert "qemu-img" in tools


def test_iso_builder_strict_missing_toolchain(tmp_path: Path):
    """build_iso in strict mode or allow_stub=False fails with ToolchainMissingError message."""
    out_iso = tmp_path / "strict.iso"
    with patch("shutil.which", return_value=None):
        res = CVMISOBuilder.build_iso(
            output_path=out_iso,
            dry_run=False,
            strict=True,
            allow_stub=False,
        )
        assert isinstance(res, ISOBuildResult)
        assert res.success is False
        assert "ToolchainMissingError" in res.error
        assert "'xorriso' or 'grub-mkrescue' is required" in res.error
        assert not out_iso.exists()


def test_iso_builder_allow_stub_fallback(tmp_path: Path):
    """build_iso with allow_stub=True creates fallback stub with explicit notice."""
    out_iso = tmp_path / "stub.iso"
    with patch("shutil.which", return_value=None):
        res = CVMISOBuilder.build_iso(
            output_path=out_iso,
            dry_run=False,
            strict=False,
            allow_stub=True,
        )
        assert isinstance(res, ISOBuildResult)
        assert res.success is True
        assert "stub / toolchain fallback" in res.output
        assert out_iso.is_file()
        assert out_iso.stat().st_size >= 1024


def test_cli_iso_build_options():
    """ImageCommand register_parser parses strict and allow-stub flags for ISO."""
    reg = CommandRegistry()
    image_cmd = reg.get("image")
    assert image_cmd is not None

    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers()
    image_cmd.register_parser(subparsers, argparse.ArgumentParser(add_help=False))

    parsed = parser.parse_args(["image", "iso", "--strict", "--allow-stub"])
    assert parsed.strict is True
    assert parsed.allow_stub is True
