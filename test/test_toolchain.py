"""
Test Suite: Universal Fast Python Toolchain & uv Primacy Engine (Standard 49 / Tenet 48).
Verifies Astral uv command generation and graceful fallback to virtualenv/venv.
"""

from pathlib import Path
import pytest

from darkos.control.toolchain import PythonToolchain, ToolchainResolution


def test_toolchain_find_uv():
    """Verifies that uv executable resolution operates correctly."""
    uv_path = PythonToolchain.find_uv_executable()
    has_uv = PythonToolchain.has_uv()
    if uv_path:
        assert has_uv is True
        assert "uv" in uv_path
    else:
        assert has_uv is False


def test_toolchain_venv_command_with_uv(monkeypatch):
    """Verifies that uv venv is prioritized when uv is available."""
    monkeypatch.setattr(PythonToolchain, "find_uv_executable", lambda: "/mock/bin/uv")

    res = PythonToolchain.get_venv_command(".venv")
    assert isinstance(res, ToolchainResolution)
    assert res.mode == "uv"
    assert res.has_uv is True
    assert res.fallback_used is False
    assert res.command == ["/mock/bin/uv", "venv", ".venv"]


def test_toolchain_venv_command_fallback(monkeypatch):
    """Verifies graceful fallback to virtualenv or python3 -m venv when uv is missing."""
    monkeypatch.setattr(PythonToolchain, "find_uv_executable", lambda: None)
    monkeypatch.setattr(PythonToolchain, "has_virtualenv", lambda: False)

    res = PythonToolchain.get_venv_command(".venv")
    assert isinstance(res, ToolchainResolution)
    assert res.mode == "venv"
    assert res.has_uv is False
    assert res.fallback_used is True
    assert res.command[1:] == ["-m", "venv", ".venv"]


def test_toolchain_pip_install_command(monkeypatch):
    """Verifies that uv pip install is used when uv is available."""
    monkeypatch.setattr(PythonToolchain, "find_uv_executable", lambda: "/mock/bin/uv")

    res = PythonToolchain.get_pip_install_command(packages=["pytest", "black"], requirements_file="requirements.txt")
    assert res.mode == "uv"
    assert res.command == ["/mock/bin/uv", "pip", "install", "-r", "requirements.txt", "pytest", "black"]

    # Test fallback
    monkeypatch.setattr(PythonToolchain, "find_uv_executable", lambda: None)
    fallback_res = PythonToolchain.get_pip_install_command(packages=["pytest"])
    assert fallback_res.mode == "pip"
    assert fallback_res.fallback_used is True
    assert fallback_res.command[1:] == ["-m", "pip", "install", "pytest"]


def test_toolchain_runner_and_test_command(monkeypatch):
    """Verifies that uv run wraps test commands when uv is available."""
    monkeypatch.setattr(PythonToolchain, "find_uv_executable", lambda: "/mock/bin/uv")

    cmd = PythonToolchain.get_test_command(["-v", "-k", "test_foo"])
    assert cmd == ["/mock/bin/uv", "run", "pytest", "-v", "-k", "test_foo"]

    monkeypatch.setattr(PythonToolchain, "find_uv_executable", lambda: None)
    fallback_cmd = PythonToolchain.get_test_command(["-q"])
    assert fallback_cmd == ["pytest", "-q"]
