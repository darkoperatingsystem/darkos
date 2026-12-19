"""Unit tests for `darkos doctor` command and diagnostics."""

import importlib.util
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from darkos.cli import main
from darkos.commands import CommandRegistry, DoctorCommand
from darkos.commands import doctor as doctor_mod


def _fake_which_map(available: dict[str, str]):
    return lambda name: available.get(name)


def test_doctor_command_registered() -> None:
    registry = CommandRegistry()
    cmd = registry.get_command("doctor")
    assert cmd is not None
    assert isinstance(cmd, DoctorCommand)


def test_doctor_passes_when_core_ok_and_optional_missing(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    monkeypatch.delenv("DARKLANG_BIN", raising=False)
    monkeypatch.delenv("DARKOS_TRUSTED_SUBSTRATE_ROOTS", raising=False)
    monkeypatch.delenv("DARKOS_TRUST_REPO_HARMONY", raising=False)

    with (
        patch.object(doctor_mod.shutil, "which", side_effect=_fake_which_map({"uv": "/usr/bin/uv"})),
        patch.object(doctor_mod, "_probe_version", return_value="uv 0.5.0"),
        patch.object(importlib.util, "find_spec", return_value=None),
    ):
        report = doctor_mod.run_doctor_checks(repo_root=tmp_path, strict=False)

    assert report["ok"] is True
    assert report["summary"]["core_ok"] is True
    assert report["summary"]["optional_ok"] is False

    by_name = {c["name"]: c for c in report["checks"]}
    assert by_name["python"]["ok"] is True
    assert by_name["uv"]["ok"] is True
    assert by_name["cargo"]["ok"] is False
    assert by_name["rustc"]["ok"] is False
    assert by_name["darklang"]["ok"] is False
    assert by_name["pyoxigraph"]["ok"] is False
    assert by_name["xorriso"]["ok"] is False
    assert by_name["qemu-img"]["ok"] is False
    assert by_name["DARKOS_TRUSTED_SUBSTRATE_ROOTS"]["status"] == "unset"


def test_doctor_strict_fails_when_optional_missing(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("DARKLANG_BIN", raising=False)
    monkeypatch.delenv("DARKOS_TRUSTED_SUBSTRATE_ROOTS", raising=False)

    with (
        patch.object(doctor_mod.shutil, "which", side_effect=_fake_which_map({"uv": "/usr/bin/uv"})),
        patch.object(doctor_mod, "_probe_version", return_value="0.1.0"),
        patch.object(importlib.util, "find_spec", return_value=None),
    ):
        report = doctor_mod.run_doctor_checks(repo_root=tmp_path, strict=True)

    assert report["ok"] is False
    assert report["summary"]["core_ok"] is True
    assert report["summary"]["optional_ok"] is False


def test_doctor_fails_when_uv_missing(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("DARKLANG_BIN", raising=False)
    with (
        patch.object(doctor_mod.shutil, "which", side_effect=_fake_which_map({})),
        patch.object(importlib.util, "find_spec", return_value=None),
    ):
        report = doctor_mod.run_doctor_checks(repo_root=tmp_path, strict=False)

    assert report["ok"] is False
    assert report["summary"]["core_ok"] is False


def test_doctor_fails_on_old_python(tmp_path: Path) -> None:
    old_ver = SimpleNamespace(major=3, minor=9, micro=18)
    with (
        patch.object(doctor_mod.sys, "version_info", old_ver),
        patch.object(doctor_mod.shutil, "which", side_effect=_fake_which_map({"uv": "/usr/bin/uv"})),
        patch.object(doctor_mod, "_probe_version", return_value="uv 0.5.0"),
        patch.object(importlib.util, "find_spec", return_value=None),
    ):
        report = doctor_mod.run_doctor_checks(repo_root=tmp_path, strict=False)

    assert report["ok"] is False
    assert report["summary"]["core_ok"] is False
    py_check = next(c for c in report["checks"] if c["name"] == "python")
    assert py_check["status"] == "unsupported"


def test_doctor_detects_darklang_release_and_env_override(tmp_path: Path, monkeypatch) -> None:
    rel_bin = tmp_path / "src" / "darklang" / "target" / "release" / "darklang"
    rel_bin.parent.mkdir(parents=True)
    rel_bin.write_text("#!/bin/sh\necho darklang 0.1.0\n", encoding="utf-8")
    rel_bin.chmod(0o755)

    monkeypatch.delenv("DARKLANG_BIN", raising=False)
    with patch.object(doctor_mod, "_probe_version", return_value="darklang 0.1.0"):
        res_rel = doctor_mod._check_darklang(tmp_path)
    assert res_rel["ok"] is True
    assert res_rel["path"] == str(rel_bin)

    custom_bin = tmp_path / "custom-darklang"
    custom_bin.write_text("#!/bin/sh\necho darklang 0.2.0\n", encoding="utf-8")
    custom_bin.chmod(0o755)
    monkeypatch.setenv("DARKLANG_BIN", str(custom_bin))
    with patch.object(doctor_mod, "_probe_version", return_value="darklang 0.2.0"):
        res_env = doctor_mod._check_darklang(tmp_path)
    assert res_env["ok"] is True
    assert res_env["path"] == str(custom_bin)
    assert "DARKLANG_BIN" in res_env["detail"]


def test_doctor_substrate_roots_validation(tmp_path: Path, monkeypatch) -> None:
    existing = tmp_path / "trusted"
    existing.mkdir()
    missing = tmp_path / "does_not_exist"

    monkeypatch.setenv("DARKOS_TRUSTED_SUBSTRATE_ROOTS", str(existing))
    ok_res = doctor_mod._check_substrate_roots()
    assert ok_res["ok"] is True
    assert ok_res["status"] == "ok"

    monkeypatch.setenv("DARKOS_TRUSTED_SUBSTRATE_ROOTS", f"{existing}{os.pathsep}{missing}")
    bad_res = doctor_mod._check_substrate_roots()
    assert bad_res["ok"] is False
    assert bad_res["status"] == "warn"
    assert str(missing) in bad_res["missing_roots"]


def test_doctor_cli_json_and_text_output(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.delenv("DARKLANG_BIN", raising=False)
    monkeypatch.delenv("DARKOS_TRUSTED_SUBSTRATE_ROOTS", raising=False)

    tools = {
        "uv": "/usr/bin/uv",
        "cargo": "/usr/bin/cargo",
        "rustc": "/usr/bin/rustc",
        "xorriso": "/usr/bin/xorriso",
        "qemu-img": "/usr/bin/qemu-img",
    }
    rel_bin = tmp_path / "src" / "darklang" / "target" / "release" / "darklang"
    rel_bin.parent.mkdir(parents=True)
    rel_bin.write_text("#!/bin/sh\n", encoding="utf-8")
    rel_bin.chmod(0o755)

    fake_spec = SimpleNamespace(origin="/fake/pyoxigraph.so")
    with (
        patch.object(doctor_mod.shutil, "which", side_effect=_fake_which_map(tools)),
        patch.object(doctor_mod, "_probe_version", return_value="1.0.0"),
        patch.object(importlib.util, "find_spec", return_value=fake_spec),
        patch.object(doctor_mod.importlib.metadata, "version", return_value="0.4.0"),
    ):
        rc_json = main(["--target-dir", str(tmp_path), "doctor", "--json", "--strict"])
        payload = json.loads(capsys.readouterr().out)
        assert rc_json == 0
        assert payload["ok"] is True
        assert payload["strict"] is True
        assert payload["summary"]["passed"] == payload["summary"]["total"]

        rc_text = main(["--target-dir", str(tmp_path), "doctor"])
        out_text = capsys.readouterr().out
        assert rc_text == 0
        assert "DarkOS Environment Doctor:" in out_text
        assert "Verdict: READY" in out_text
