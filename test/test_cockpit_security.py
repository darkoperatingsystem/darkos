"""Security and Path Traversal Containment tests for CockpitRenderer (CWE-022)."""

import os
from pathlib import Path
import pytest

from darkos.cockpit import CockpitRenderer
from darkos.discovery import EcosystemNodes


def test_safe_read_text_contained_file(tmp_path: Path) -> None:
    """Verifies legitimate files inside base directory can be read."""
    plan_dir = tmp_path / "planning"
    plan_dir.mkdir()
    intent_file = plan_dir / "INTENT.md"
    intent_file.write_text("[ APPROVED_FOR_AUTONOMOUS_EXECUTION ]\nGoal: Test", encoding="utf-8")

    content = CockpitRenderer._safe_read_text(tmp_path, "planning", "INTENT.md")
    assert content is not None
    assert "[ APPROVED_FOR_AUTONOMOUS_EXECUTION ]" in content


def test_safe_read_text_traversal_attempt(tmp_path: Path) -> None:
    """Verifies path traversal attempts via .. escaping base are rejected."""
    outside_file = tmp_path / "outside.txt"
    outside_file.write_text("sensitive data", encoding="utf-8")

    sub_dir = tmp_path / "sub"
    sub_dir.mkdir()

    # Attempt to traverse up out of sub_dir to outside_file
    result = CockpitRenderer._safe_read_text(sub_dir, "..", "outside.txt")
    assert result is None


def test_safe_read_text_follows_symlink(tmp_path: Path) -> None:
    """Finding 13: symlinks are followed; containment is lexical, not resolved."""
    outside_file = tmp_path / "secret.txt"
    outside_file.write_text("secret", encoding="utf-8")

    jail_dir = tmp_path / "jail"
    jail_dir.mkdir()
    symlink_file = jail_dir / "link_to_secret.txt"
    symlink_file.symlink_to(outside_file)

    result = CockpitRenderer._safe_read_text(jail_dir, "link_to_secret.txt")
    assert result == "secret"


def test_safe_read_text_none_or_missing(tmp_path: Path) -> None:
    """Verifies None base or non-existent files safely return None."""
    assert CockpitRenderer._safe_read_text(None, "foo.txt") is None
    assert CockpitRenderer._safe_read_text(tmp_path, "nonexistent.md") is None


def test_cockpit_render_with_contained_intent_and_state(tmp_path: Path) -> None:
    """Verifies CockpitRenderer.render handles safe intent and state files correctly."""
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    planning_dir = repo_dir / "planning"
    planning_dir.mkdir()
    (planning_dir / "INTENT.md").write_text("[ APPROVED_FOR_AUTONOMOUS_EXECUTION ]", encoding="utf-8")
    (planning_dir / "STATE.md").write_text("**Current Status:** All systems nominal\n", encoding="utf-8")

    nodes = EcosystemNodes(
        factory_instructions=None,
        feed_brain=None,
        seed_brain=None,
        target_repo=repo_dir,
    )
    rendered = CockpitRenderer.render(nodes)
    assert "APPROVED (Autonomous Enabled)" in rendered
    assert "All systems nominal" in rendered


def test_cockpit_reads_symlinked_planning_dir(tmp_path: Path) -> None:
    """Finding 13: a planning dir symlinked from a shared location must still render."""
    shared = tmp_path / "shared_planning"
    shared.mkdir()
    (shared / "INTENT.md").write_text("[ APPROVED_FOR_AUTONOMOUS_EXECUTION ]", encoding="utf-8")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "planning").symlink_to(shared)
    nodes = EcosystemNodes(factory_instructions=None, feed_brain=None, seed_brain=None, target_repo=repo)
    assert "APPROVED (Autonomous Enabled)" in CockpitRenderer.render(nodes)


@pytest.mark.parametrize("parts", [("..", "x"), ("a/b",), ("",), (".",)])
def test_safe_read_text_rejects_non_component_parts(tmp_path: Path, parts) -> None:
    assert CockpitRenderer._safe_read_text(tmp_path, *parts) is None
