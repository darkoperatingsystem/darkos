"""Multi-tier integration tests for Rust DarkLang compiler bridge & CLI."""

import json
from pathlib import Path

import pytest
from darkos.cli import main
from darkos.lang.bridge import RustDarkLangBridge

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = REPO_ROOT / "templates" / "DARKLANG_MANIFEST_TEMPLATE.dark"


@pytest.mark.native("darklang")
def test_rust_bridge_availability():
    bridge = RustDarkLangBridge()
    assert bridge.is_available(), "Native darklang binary should be detected in workspace target"
    binary = bridge.get_binary()
    assert binary is not None
    assert binary.is_file()


@pytest.mark.native("darklang")
def test_rust_bridge_version():
    bridge = RustDarkLangBridge()
    version_str = bridge.version()
    assert version_str is not None
    assert "darklang v2.0.0" in version_str


@pytest.mark.native("darklang")
def test_rust_bridge_check_valid():
    bridge = RustDarkLangBridge()
    is_valid, report = bridge.check(TEMPLATE_PATH, json_mode=True)
    assert is_valid is True
    assert isinstance(report, dict)
    assert report["is_valid"] is True
    assert report["errors_count"] == 0
    assert len(report["passed_invariants"]) >= 4


@pytest.mark.native("darklang")
def test_rust_bridge_check_invalid(tmp_path):
    bad_manifest = tmp_path / "bad.dark"
    bad_manifest.write_text("""
        intent "bad_term" {
            tier: 60
            horizon: meso
        }
        workflow "spin" {
            timeout: 999999
            gear: 3
            phase "p" {
                step "s" {
                    exec "bad"
                }
            }
        }
    """)
    bridge = RustDarkLangBridge()
    is_valid, report = bridge.check(bad_manifest, json_mode=True)
    assert is_valid is False
    assert report["errors_count"] > 0
    assert any(d["code"] == "TERM-001" for d in report.get("diagnostics", []))


@pytest.mark.native("darklang")
def test_rust_bridge_inspect():
    bridge = RustDarkLangBridge()
    data = bridge.inspect(TEMPLATE_PATH, json_mode=True)
    assert isinstance(data, dict)
    assert data["intent"]["name"] == "AutonomousFeatureConstruction"
    assert data["intent"]["tier"] == 10
    assert len(data["workflows"]) == 1


@pytest.mark.native("darklang")
def test_rust_bridge_compile(tmp_path):
    bridge = RustDarkLangBridge()
    ok, compiled = bridge.compile(TEMPLATE_PATH)
    assert ok is True
    assert isinstance(compiled, dict)
    assert compiled["version"] == "1.0.0"

    # Test compilation to file
    out_file = tmp_path / "out_ir.json"
    ok_file, msg = bridge.compile(TEMPLATE_PATH, out_path=out_file)
    assert ok_file is True
    assert out_file.is_file()
    content = json.loads(out_file.read_text())
    assert content["version"] == "1.0.0"


def test_rust_bridge_fallback(tmp_path):
    fake_bin = tmp_path / "non_existent_darklang"
    bridge = RustDarkLangBridge(binary_path=fake_bin)
    assert not bridge.is_available()
    assert bridge.version() is None
    with pytest.raises(FileNotFoundError):
        bridge.check(TEMPLATE_PATH)


@pytest.mark.native("darklang")
def test_cli_lang_check_command(capsys):
    ret = main(["lang", "check", str(TEMPLATE_PATH)])
    assert ret == 0
    captured = capsys.readouterr()
    assert "Manifest is VALID" in captured.out


@pytest.mark.native("darklang")
def test_cli_lang_check_json_command(capsys):
    ret = main(["lang", "check", str(TEMPLATE_PATH), "--json"])
    assert ret == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["is_valid"] is True
    assert data["errors_count"] == 0
