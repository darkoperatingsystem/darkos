"""
Unit and integration tests for DarkOS Consolidated Changelog & Documentation Synchronization.
Validates Tenet 44 and Standard 42.
"""

import argparse
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import MagicMock, patch

from darkos.commands.changelog import ChangelogCommand
from darkos.commands.registry import CommandRegistry
from darkos.control.changelog import ChangelogManager, ChangelogStatus


class TestChangelogManager(unittest.TestCase):
    """Tests for ChangelogManager control layer."""

    def test_resolve_changelog_defaults(self, tmp_path_factory=None):
        # When docs/CHANGELOG.md exists in repository
        cl = ChangelogManager.resolve_changelog()
        self.assertTrue(cl.name == "CHANGELOG.md")

    def test_generate_entry_formatting(self):
        entry = ChangelogManager.generate_entry(
            version="v1.33.0",
            title="Pre-Commit Changelog and Docs Synchronization",
            added=["Tenet 44 and Standard 42", "ChangelogManager in darkos.control"],
            changed=["Updated hookback.sh for pre-commit verification"],
            security=["Enforced non-destructive anchor checks"],
            fixed=["Fixed broken path resolution in CLI"],
        )
        self.assertIn("## [v1.33.0]", entry)
        self.assertIn("### Summary", entry)
        self.assertIn("### Added", entry)
        self.assertIn("- Tenet 44 and Standard 42", entry)
        self.assertIn("### Changed", entry)
        self.assertIn("### Security", entry)
        self.assertIn("### Fixed", entry)
        self.assertIn("### Verification Evidence", entry)
        self.assertIn("./scripts/local_ci.sh", entry)

    def test_append_entry_to_new_and_existing_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            docs_dir = tmp_root / "docs"
            docs_dir.mkdir()
            cl_path = docs_dir / "CHANGELOG.md"

            entry1 = ChangelogManager.generate_entry(version="v1.0.0", added=["Initial release"])
            ChangelogManager.append_entry(entry1, repo_root=tmp_root)
            self.assertTrue(cl_path.is_file())
            content1 = cl_path.read_text(encoding="utf-8")
            self.assertIn("## [v1.0.0]", content1)

            entry2 = ChangelogManager.generate_entry(version="v1.1.0", added=["Second release"])
            ChangelogManager.append_entry(entry2, repo_root=tmp_root)
            content2 = cl_path.read_text(encoding="utf-8")
            self.assertIn("## [v1.1.0]", content2)
            self.assertIn("## [v1.0.0]", content2)
            # Ensure v1.1.0 appears before v1.0.0 (reverse chronological)
            idx_v11 = content2.index("## [v1.1.0]")
            idx_v10 = content2.index("## [v1.0.0]")
            self.assertLess(idx_v11, idx_v10)

    @patch("subprocess.run")
    def test_verify_pre_commit_drift_detection(self, mock_run):
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_root = Path(tmpdir)
            docs_dir = tmp_root / "docs"
            docs_dir.mkdir()
            cl_path = docs_dir / "CHANGELOG.md"
            cl_path.write_text("# Changelog\n", encoding="utf-8")

            # Case 1: Substantive modified, docs NOT modified -> Drift detected
            mock_run.return_value = MagicMock(
                stdout="src/darkos/control/runtime.py\nstandards/42_TEST.md\n",
                returncode=0,
            )
            status = ChangelogManager.verify_pre_commit(repo_root=tmp_root)
            self.assertTrue(status.drift_detected)
            self.assertFalse(status.is_fresh)
            self.assertEqual(len(status.staged_substantive_files), 2)
            self.assertEqual(len(status.staged_docs_files), 0)

            # Case 2: Substantive modified AND docs modified -> Synchronized
            mock_run.return_value = MagicMock(
                stdout="src/darkos/control/runtime.py\ndocs/CHANGELOG.md\n",
                returncode=0,
            )
            status = ChangelogManager.verify_pre_commit(repo_root=tmp_root)
            self.assertFalse(status.drift_detected)
            self.assertTrue(status.is_fresh)
            self.assertEqual(len(status.staged_substantive_files), 1)
            self.assertEqual(len(status.staged_docs_files), 1)

            # Case 3: Missing changelog -> Drift detected
            cl_path.unlink()
            status = ChangelogManager.verify_pre_commit(repo_root=tmp_root)
            self.assertTrue(status.drift_detected)
            self.assertFalse(status.exists)


class TestChangelogCommand(unittest.TestCase):
    """Tests for ChangelogCommand CLI dispatch."""

    def setUp(self):
        self.cmd = ChangelogCommand()
        self.registry = CommandRegistry()
        self.registry.register(self.cmd)

    def test_registry_registration(self):
        cmd = self.registry.get_command("changelog")
        self.assertIsNotNone(cmd)
        alias_cmd = self.registry.get_command("cl")
        self.assertEqual(cmd, alias_cmd)

    @patch("darkos.control.changelog.ChangelogManager.verify_pre_commit")
    def test_cli_status_and_verify(self, mock_verify):
        mock_verify.return_value = ChangelogStatus(
            changelog_path=Path("docs/CHANGELOG.md"),
            exists=True,
            is_fresh=True,
            staged_substantive_files=[],
            staged_docs_files=[],
            drift_detected=False,
            message="Changelog synchronized",
        )

        args = argparse.Namespace(changelog_action="status", json=False, strict=False)
        ret = self.cmd.execute(args)
        self.assertEqual(ret, 0)

        # JSON output
        args_json = argparse.Namespace(changelog_action="status", json=True, strict=False)
        ret_json = self.cmd.execute(args_json)
        self.assertEqual(ret_json, 0)

        # Verify action when drift detected -> exit code 1
        mock_verify.return_value.drift_detected = True
        mock_verify.return_value.is_fresh = False
        args_verify = argparse.Namespace(changelog_action="verify", json=False, strict=True)
        ret_verify = self.cmd.execute(args_verify)
        self.assertEqual(ret_verify, 1)

    @patch("darkos.control.changelog.ChangelogManager.append_entry")
    def test_cli_generate_action(self, mock_append):
        args = argparse.Namespace(
            changelog_action="generate",
            version="v1.33.0",
            title="Test Release",
            added=["New test feature"],
            changed=None,
            security=None,
            fixed=None,
            append=True,
        )
        ret = self.cmd.execute(args)
        self.assertEqual(ret, 0)
        mock_append.assert_called_once()


if __name__ == "__main__":
    unittest.main()
