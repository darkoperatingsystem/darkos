"""
Unit and integration tests for DarkOS Capabilities Registry and Inquiries Engine.
Validates Tenet 45 and Standard 43.
"""

import argparse
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from darkos.commands.capabilities import CapabilitiesCommand
from darkos.commands.registry import CommandRegistry
from darkos.control.capabilities import CapabilityRecord, CapabilityRegistry


class TestCapabilities(unittest.TestCase):
    """Tests for CapabilityRegistry, CapabilityRecord, and CapabilitiesCommand."""

    def test_capabilities_manifest_schema_and_integrity(self):
        """Verifies that the repository manifests docs/capabilities.json and docs/CAPABILITIES.md are valid."""
        ok, errors = CapabilityRegistry.verify_manifest()
        self.assertTrue(ok, f"Manifest verification failed with errors: {errors}")
        self.assertEqual(len(errors), 0)

    def test_quick_answers_inquiries(self):
        """Validates that explicit user inquiries (Docker, ISO, KVM/CVM) are answered affirmatively."""
        answers = CapabilityRegistry.get_quick_answers()
        self.assertIn("can_create_working_docker_image", answers)
        self.assertIn("can_create_working_iso", answers)
        self.assertIn("can_execute_kvm_cvm_sandbox", answers)

        docker_ans = answers["can_create_working_docker_image"]
        self.assertTrue(docker_ans["supported"])
        self.assertEqual(docker_ans["capability_id"], "CAP-IMAGE-DOCKER")
        self.assertTrue(len(docker_ans["command"]) > 0)

        iso_ans = answers["can_create_working_iso"]
        self.assertTrue(iso_ans["supported"])
        self.assertEqual(iso_ans["capability_id"], "CAP-IMAGE-ISO")
        self.assertTrue(len(iso_ans["command"]) > 0)

        cvm_ans = answers["can_execute_kvm_cvm_sandbox"]
        self.assertTrue(cvm_ans["supported"])
        self.assertEqual(cvm_ans["capability_id"], "CAP-EXEC-CVM")
        self.assertTrue(len(cvm_ans["command"]) > 0)

    def test_capability_record_matches(self):
        rec = CapabilityRecord(
            id="CAP-TEST-01",
            name="Test Builder",
            category="Appliances & Virtualization",
            status="OPERATIONAL",
            description="Builds container images",
            tags=["docker", "test"],
        )
        self.assertTrue(rec.matches())
        self.assertTrue(rec.matches(query="builder"))
        self.assertTrue(rec.matches(query="docker"))
        self.assertTrue(rec.matches(category="Virtualization"))
        self.assertTrue(rec.matches(status="OPERATIONAL"))
        self.assertFalse(rec.matches(query="nonexistent"))
        self.assertFalse(rec.matches(category="Documentation"))
        self.assertFalse(rec.matches(status="DEPRECATED"))

    def test_capability_registry_queries(self):
        caps = CapabilityRegistry.list_capabilities()
        self.assertGreaterEqual(len(caps), 18)

        # Query by keyword
        docker_caps = CapabilityRegistry.query(query_str="docker")
        self.assertTrue(any(c.id == "CAP-IMAGE-DOCKER" for c in docker_caps))

        # Query by category
        virt_caps = CapabilityRegistry.query(category="Appliances & Virtualization")
        self.assertGreater(len(virt_caps), 0)
        for c in virt_caps:
            self.assertEqual(c.category, "Appliances & Virtualization")

        # Query by status
        op_caps = CapabilityRegistry.query(status="OPERATIONAL")
        self.assertTrue(all(c.status == "OPERATIONAL" for c in op_caps))
        self.assertGreater(len(op_caps), 0)
        for c in op_caps:
            self.assertEqual(c.status, "OPERATIONAL")

        planned_caps = CapabilityRegistry.query(status="PLANNED")
        self.assertGreaterEqual(len(planned_caps), 0)
        for c in planned_caps:
            self.assertEqual(c.status, "PLANNED")

    def test_cli_command_registration(self):
        registry = CommandRegistry()
        cmd = registry.get_command("capabilities")
        self.assertIsNotNone(cmd)
        self.assertIsInstance(cmd, CapabilitiesCommand)
        self.assertEqual(registry.get_command("caps"), cmd)

    def test_cli_execution_verify(self):
        cmd = CapabilitiesCommand()
        parent_parser = argparse.ArgumentParser(add_help=False)
        parser = argparse.ArgumentParser(parents=[parent_parser])
        subparsers = parser.add_subparsers(dest="command")
        cmd.register_parser(subparsers, parent_parser)

        args = parser.parse_args(["capabilities", "--verify"])
        ret = cmd.execute(args)
        self.assertEqual(ret, 0)

    def test_cli_execution_answers(self):
        cmd = CapabilitiesCommand()
        parent_parser = argparse.ArgumentParser(add_help=False)
        parser = argparse.ArgumentParser(parents=[parent_parser])
        subparsers = parser.add_subparsers(dest="command")
        cmd.register_parser(subparsers, parent_parser)

        # Text mode
        args = parser.parse_args(["capabilities", "--answers"])
        with patch("sys.stdout", new_callable=io.StringIO) as mock_stdout:
            ret = cmd.execute(args)
            self.assertEqual(ret, 0)
            out = mock_stdout.getvalue()
            self.assertIn("Can Create Working Docker Image -> YES", out)
            self.assertIn("Can Create Working Iso -> YES", out)
            self.assertIn("Can Execute Kvm Cvm Sandbox -> YES", out)

        # JSON mode
        args_json = parser.parse_args(["capabilities", "--answers"])
        setattr(args_json, "json", True)
        with patch("sys.stdout", new_callable=io.StringIO) as mock_stdout:
            ret = cmd.execute(args_json)
            self.assertEqual(ret, 0)
            data = json.loads(mock_stdout.getvalue())
            self.assertTrue(data["can_create_working_docker_image"]["supported"])

    def test_cli_execution_query_and_detail(self):
        cmd = CapabilitiesCommand()
        parent_parser = argparse.ArgumentParser(add_help=False)
        parser = argparse.ArgumentParser(parents=[parent_parser])
        subparsers = parser.add_subparsers(dest="command")
        cmd.register_parser(subparsers, parent_parser)

        args = parser.parse_args(["capabilities", "--query", "ISO", "--detail"])
        with patch("sys.stdout", new_callable=io.StringIO) as mock_stdout:
            ret = cmd.execute(args)
            self.assertEqual(ret, 0)
            out = mock_stdout.getvalue()
            self.assertIn("CAP-IMAGE-ISO", out)
            self.assertIn("Entrypoints", out)

    def test_reconcile_subordinates(self):
        """Tests that reconcile_subordinates generates valid capabilities manifests for subordinate repositories."""
        import tempfile
        import shutil

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir) / "factory_root"
            sub_repo = Path(tmpdir) / "sub_repo"
            root.mkdir()
            sub_repo.mkdir()
            (sub_repo / "planning").mkdir()

            config_path = root / "planning" / "factory.config.json"
            config_path.parent.mkdir(parents=True)
            config_path.write_text(json.dumps({
                "ecosystem_nodes": {
                    "sub_repo": {"relative_path": "../sub_repo"}
                }
            }), encoding="utf-8")

            results = CapabilityRegistry.reconcile_subordinates(repo_root=root)
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["repository"], "sub_repo")
            self.assertTrue(results[0]["reconciled"])
            self.assertTrue(results[0]["manifest_exists"])

            sub_json = sub_repo / "docs" / "capabilities.json"
            sub_md = sub_repo / "docs" / "CAPABILITIES.md"
            self.assertTrue(sub_json.is_file())
            self.assertTrue(sub_md.is_file())

            # Verify manifest schema
            ok, errors = CapabilityRegistry.verify_manifest(repo_root=sub_repo)
            self.assertTrue(ok, f"Generated subordinate manifest failed verification: {errors}")

            # Second run should report not reconciled (up to date)
            results_second = CapabilityRegistry.reconcile_subordinates(repo_root=root)
            self.assertEqual(len(results_second), 1)
            self.assertFalse(results_second[0]["reconciled"])

    def test_cli_execution_sync_subordinates(self):
        """Tests darkos capabilities --sync-subordinates in human and json modes."""
        cmd = CapabilitiesCommand()
        parent_parser = argparse.ArgumentParser(add_help=False)
        parser = argparse.ArgumentParser(parents=[parent_parser])
        subparsers = parser.add_subparsers(dest="command")
        cmd.register_parser(subparsers, parent_parser)

        # Human mode
        args = parser.parse_args(["capabilities", "--sync-subordinates"])
        with patch("sys.stdout", new_callable=io.StringIO) as mock_stdout:
            ret = cmd.execute(args)
            self.assertEqual(ret, 0)
            out = mock_stdout.getvalue()
            self.assertIn("Recursive Capability Propagation", out)

        # JSON mode
        args_json = parser.parse_args(["capabilities", "--sync-subordinates"])
        setattr(args_json, "json", True)
        with patch("sys.stdout", new_callable=io.StringIO) as mock_stdout:
            ret = cmd.execute(args_json)
            self.assertEqual(ret, 0)
            data = json.loads(mock_stdout.getvalue())
            self.assertIsInstance(data, list)


if __name__ == "__main__":
    unittest.main()
