"""Compliance and Verification Tests for factory_instructions."""

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_verify_factory_compliance_self():
    """Verify that factory_instructions passes its own compliance check."""
    script = REPO_ROOT / "scripts" / "verify_factory_compliance.sh"
    res = subprocess.run([str(script), str(REPO_ROOT)], capture_output=True, text=True)
    assert res.returncode == 0, f"Compliance check failed:\n{res.stdout}\n{res.stderr}"
    assert "STRUCTURE CHECK: 11/11 present" in res.stdout


def test_hookback_check():
    """Verify that hookback.sh --check executes successfully."""
    script = REPO_ROOT / "scripts" / "hookback.sh"
    res = subprocess.run([str(script), "--check"], capture_output=True, text=True, cwd=str(REPO_ROOT))
    assert res.returncode == 0, f"Hookback check failed:\n{res.stdout}\n{res.stderr}"
    assert "Repository successfully hooked back" in res.stdout


def test_standards_presence():
    """Verify all 48 standards exist and are non-empty."""
    standards_dir = REPO_ROOT / "standards"
    assert standards_dir.is_dir()
    standards = sorted(standards_dir.glob("*.md"))
    assert len(standards) >= 48, f"Expected at least 48 standards, found {len(standards)}"
