"""
Test Suite: Universal Fast Python Toolchain ('uv') Infrastructure Retrofit (Milestone 39).
Verifies that all operational shell scripts, archetype templates, scaffolding engines,
and control layer state loops prioritize Astral 'uv' while preserving robust fallback.
"""

from pathlib import Path
import subprocess
import pytest

from darkos.control.init import RepositoryScaffolder
from darkos.control.roles import line_lead_node
from darkos.control.toolchain import PythonToolchain

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_operational_scripts_contain_uv_probing():
    """Verifies that all core operational shell scripts dynamically probe for uv."""
    scripts_to_check = [
        "scripts/darkos",
        "scripts/bootstrap_repo.sh",
        "scripts/build_cvm_image.sh",
        "scripts/build_cvm_iso.sh",
        "scripts/build_kvm_image.sh",
        "scripts/factory_status.sh",
        "scripts/hookback.sh",
        "scripts/show_dos_logo.sh",
    ]
    for rel_path in scripts_to_check:
        script_file = REPO_ROOT / rel_path
        assert script_file.is_file(), f"Missing script: {rel_path}"
        content = script_file.read_text(encoding="utf-8")
        assert "command -v uv" in content, f"{rel_path} does not probe for 'uv'"
        assert "uv run" in content, f"{rel_path} does not invoke 'uv run'"


def test_archetype_templates_uv_support():
    """Verifies that prototypical node archetype templates integrate uv primacy."""
    boot_template = REPO_ROOT / "templates/archetypes/node/scripts/bootstrap_repo.sh.template"
    assert boot_template.is_file()
    content = boot_template.read_text(encoding="utf-8")
    assert "command -v uv" in content
    assert "uv run python3" in content

    agents_template = REPO_ROOT / "templates/archetypes/node/AGENTS.md.template"
    assert agents_template.is_file()
    agents_content = agents_template.read_text(encoding="utf-8")
    assert "uv run pytest" in agents_content

    claude_template = REPO_ROOT / "templates/archetypes/node/CLAUDE.md.template"
    assert claude_template.is_file()
    claude_content = claude_template.read_text(encoding="utf-8")
    assert "uv run pytest" in claude_content


def test_scaffolder_generates_uv_git_hooks(tmp_path: Path):
    """Verifies that RepositoryScaffolder writes pre-push hooks prioritizing uv run pytest."""
    git_dir = tmp_path / ".git"
    git_dir.mkdir(parents=True, exist_ok=True)

    res = RepositoryScaffolder.bootstrap_repository(
        target_path=tmp_path,
        name="test_node",
        stratum_tier=60,
    )
    assert res.compliance_passed is True

    pre_push = git_dir / "hooks" / "pre-push"
    assert pre_push.is_file()
    hook_content = pre_push.read_text(encoding="utf-8")
    assert "command -v uv" in hook_content
    assert "uv run pytest" in hook_content


def test_line_lead_node_dynamic_uv_command(monkeypatch):
    """Verifies that line_lead_node uses PythonToolchain to resolve test command."""
    # When uv is present
    monkeypatch.setattr(PythonToolchain, "find_uv_executable", lambda: "/mock/bin/uv")
    res_uv = line_lead_node({"iteration_count": 0, "max_iterations": 5})  # type: ignore
    assert "/mock/bin/uv run pytest -v" in res_uv["command_to_run"]

    # When uv is missing (fallback)
    monkeypatch.setattr(PythonToolchain, "find_uv_executable", lambda: None)
    res_fallback = line_lead_node({"iteration_count": 0, "max_iterations": 5})  # type: ignore
    assert res_fallback["command_to_run"] == "pytest -v"

    # When explicit command is given, it is preserved
    res_custom = line_lead_node({"iteration_count": 0, "max_iterations": 5, "command_to_run": "cargo test"})  # type: ignore
    assert res_custom["command_to_run"] == "cargo test"


def test_darkos_cli_script_execution():
    """Verifies that scripts/darkos executes cleanly and returns help output."""
    script = REPO_ROOT / "scripts" / "darkos"
    res = subprocess.run([str(script), "--help"], capture_output=True, text=True, cwd=str(REPO_ROOT))
    assert res.returncode == 0
    assert "Dark Software Factory OS" in res.stdout or "Usage:" in res.stdout or "darkos" in res.stdout
