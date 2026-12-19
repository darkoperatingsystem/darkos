"""
Tests for DarkOS Unified Ecosystem Inventory & Refresh CLI Suite (Milestone 40).
Validates read-only check guarantees, multi-plane inspection, two-phase refresh, and CLI dispatch.
"""

import argparse
import json
from pathlib import Path
import pytest
from unittest.mock import MagicMock, patch

from darkos.commands.inventory import InventoryCommand
from darkos.commands.refresh import RefreshCommand
from darkos.control.inventory import InventoryReport, InventoryScanner, PlaneReport
from darkos.control.refresh import EcosystemRefresher, RefreshReport


def test_inventory_scanner_readonly_guarantee(tmp_path: Path):
    """Verifies that InventoryScanner performs zero file mutations during a full scan."""
    sample_file = tmp_path / "test.txt"
    sample_file.write_text("pristine content", encoding="utf-8")
    mtime_before = sample_file.stat().st_mtime

    report = InventoryScanner.scan(roots=[tmp_path], check_anchors=False, plane="all")

    assert isinstance(report, InventoryReport)
    assert report.scan_timestamp is not None
    assert sample_file.read_text(encoding="utf-8") == "pristine content"
    assert sample_file.stat().st_mtime == mtime_before


def test_inventory_scanner_planes():
    """Tests that individual plane audits return valid PlaneReport objects."""
    # 1. Ontology Plane
    report_onto = InventoryScanner.scan(plane="ontology")
    assert "ontology" in report_onto.planes
    onto_plane = report_onto.planes["ontology"]
    assert isinstance(onto_plane, PlaneReport)
    assert onto_plane.plane_name == "ontology"
    assert onto_plane.status in ("PASS", "WARNING")
    assert "tiers" in onto_plane.details

    # 2. Hookback Plane
    report_hook = InventoryScanner.scan(plane="hookback")
    assert "hookback" in report_hook.planes
    hook_plane = report_hook.planes["hookback"]
    assert hook_plane.plane_name == "hookback"
    assert "connectivity" in hook_plane.details

    # 3. Skills Plane
    report_skills = InventoryScanner.scan(plane="skills")
    assert "skills" in report_skills.planes
    skills_plane = report_skills.planes["skills"]
    assert skills_plane.plane_name == "skills"
    assert skills_plane.items_scanned >= 0


def test_inventory_report_to_dict_and_health():
    """Tests serialization and health calculation on InventoryReport."""
    p_pass = PlaneReport(plane_name="p1", status="PASS", items_scanned=5, drift_count=0)
    p_drift = PlaneReport(plane_name="p2", status="DRIFT", items_scanned=2, drift_count=1)

    rep = InventoryReport(scan_timestamp="2026-09-17T12:00:00Z", root_paths=["/tmp"], planes={"p1": p_pass, "p2": p_drift})
    assert rep.has_drift is True
    assert rep.is_healthy is False

    data = rep.to_dict()
    assert data["scan_timestamp"] == "2026-09-17T12:00:00Z"
    assert "p1" in data["planes"]
    assert data["planes"]["p1"]["status"] == "PASS"
    assert data["planes"]["p2"]["status"] == "DRIFT"


def test_inventory_cli_dispatch_and_json(capsys):
    """Tests InventoryCommand CLI execution with formatted and JSON output modes."""
    cmd = InventoryCommand()
    assert cmd.name == "inventory"
    assert "scan" in cmd.aliases
    assert "check" in cmd.aliases

    # 1. Tabular format
    args = argparse.Namespace(root=None, plane="ontology", no_anchors=True, json=False, strict=False)
    exit_code = cmd.execute(args)
    captured = capsys.readouterr().out
    assert exit_code == 0
    assert "[DARKOS INVENTORY]" in captured
    assert "4-Tier Ontology" in captured

    # 2. JSON format
    args_json = argparse.Namespace(root=None, plane="ontology", no_anchors=True, json=True, strict=False)
    exit_code_json = cmd.execute(args_json)
    captured_json = capsys.readouterr().out
    assert exit_code_json == 0
    parsed = json.loads(captured_json)
    assert "scan_timestamp" in parsed
    assert "ontology" in parsed["planes"]


def test_inventory_cli_strict_exit():
    """Tests that --strict returns exit code 1 when drift or errors exist."""
    cmd = InventoryCommand()
    with patch.object(InventoryScanner, "scan") as mock_scan:
        mock_scan.return_value = InventoryReport(
            scan_timestamp="2026-09-17T12:00:00Z",
            root_paths=["/tmp"],
            planes={"drift": PlaneReport(plane_name="drift", status="DRIFT", drift_count=2)},
        )
        args_strict = argparse.Namespace(root=None, plane="all", no_anchors=True, json=False, strict=True)
        assert cmd.execute(args_strict) == 1

        args_lenient = argparse.Namespace(root=None, plane="all", no_anchors=True, json=False, strict=False)
        assert cmd.execute(args_lenient) == 0


def test_ecosystem_refresher_dry_run():
    """Tests that EcosystemRefresher executes in dry-run mode without side effects."""
    report = EcosystemRefresher.refresh(plane="fleet", dry_run=True)
    assert isinstance(report, RefreshReport)
    assert report.dry_run is True
    assert "fleet" in report.phases_executed
    assert report.fleet_result.get("dry_run") is True


def test_refresh_cli_dispatch(capsys):
    """Tests RefreshCommand CLI execution with --dry-run and JSON flags."""
    cmd = RefreshCommand()
    assert cmd.name == "refresh"
    assert "sync-all" in cmd.aliases
    assert "ref" in cmd.aliases

    # 1. Standard text output
    args = argparse.Namespace(
        root=None, plane="fleet", dry_run=True, skip_dirty=True, require_clean=False,
        use_locks=False, lock_timeout=1.0, json=False
    )
    exit_code = cmd.execute(args)
    captured = capsys.readouterr().out
    assert exit_code == 0
    assert "[DARKOS REFRESH] (DRY-RUN)" in captured
    assert "Plane 1: Fleet Synchronization" in captured

    # 2. JSON output
    args_json = argparse.Namespace(
        root=None, plane="fleet", dry_run=True, skip_dirty=True, require_clean=False,
        use_locks=False, lock_timeout=1.0, json=True
    )
    exit_code_json = cmd.execute(args_json)
    captured_json = capsys.readouterr().out
    assert exit_code_json == 0
    parsed = json.loads(captured_json)
    assert parsed["dry_run"] is True
    assert "fleet" in parsed["phases_executed"]
