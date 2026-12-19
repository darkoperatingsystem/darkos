"""
Tests for DarkOS Fleet Self-Replication & Autonomous Bootstrap Engine (Milestone 42).
Validates archetype projection, live node cloning, anti-recursion, and destination safety.
"""

import argparse
import json
from pathlib import Path
import pytest

from darkos.commands.fleet import FleetCommand
from darkos.control.fleet import PosetStratum
from darkos.control.replicator import (
    FleetReplicator,
    ReplicationConfig,
    ReplicationResult,
)


def test_archetype_replication(tmp_path: Path):
    """Validates minting new node from archetype template."""
    target = tmp_path / "new_node"
    config = ReplicationConfig(
        target_path=target,
        project_name="alpha_node",
        stratum_tier=PosetStratum.AGENT_SWARMS,
    )
    result = FleetReplicator.replicate(config)

    assert isinstance(result, ReplicationResult)
    assert result.success is True
    assert result.mode == "archetype"
    assert result.stratum_tier == 50
    assert result.files_replicated > 0
    assert result.compliance_passed is True

    # Validate essential files
    assert (target / "planning" / "factory.config.json").is_file()
    assert (target / "README.md").is_file()
    genesis_files = list((target / "journal").glob("*-genesis.md"))
    assert len(genesis_files) == 1


def test_live_node_cloning(tmp_path: Path):
    """Validates cloning an existing node while filtering ephemeral files."""
    source = tmp_path / "source_node"
    source.mkdir()
    (source / "src").mkdir()
    (source / "src" / "main.py").write_text("print('hello')", encoding="utf-8")
    (source / "planning").mkdir()
    (source / "planning" / "factory.config.json").write_text("{}", encoding="utf-8")
    (source / "README.md").write_text("# Source", encoding="utf-8")

    # Ephemeral files that must be omitted
    (source / ".git").mkdir()
    (source / ".git" / "config").write_text("git config", encoding="utf-8")
    (source / ".venv").mkdir()
    (source / ".venv" / "pyvenv.cfg").write_text("venv", encoding="utf-8")
    (source / "__pycache__").mkdir()
    (source / "__pycache__" / "cache.pyc").write_text("pyc", encoding="utf-8")

    target = tmp_path / "cloned_node"
    config = ReplicationConfig(
        target_path=target,
        source_path=source,
        project_name="cloned_node",
        stratum_tier=PosetStratum.DEVELOPER_TOOLING,
    )
    result = FleetReplicator.replicate(config)

    assert result.success is True
    assert result.mode == "clone"
    assert (target / "src" / "main.py").is_file()
    assert (target / "README.md").is_file()

    # Omitted ephemeral checks
    assert not (target / ".git").exists()
    assert not (target / ".venv").exists()
    assert not (target / "__pycache__").exists()


def test_destination_collision_guard(tmp_path: Path):
    """Validates destination safety collision check and force override."""
    target = tmp_path / "existing_dir"
    target.mkdir()
    (target / "important_work.txt").write_text("critical data", encoding="utf-8")

    # 1. Non-force should fail
    config_fail = ReplicationConfig(target_path=target, force=False)
    res_fail = FleetReplicator.replicate(config_fail)
    assert res_fail.success is False
    assert any("Specify force=True" in err for err in res_fail.errors)
    assert (target / "important_work.txt").read_text(encoding="utf-8") == "critical data"

    # 2. Force should succeed
    config_force = ReplicationConfig(target_path=target, force=True)
    res_force = FleetReplicator.replicate(config_force)
    assert res_force.success is True


def test_anti_recursion_guard(tmp_path: Path):
    """Validates anti-recursion check prevents nested cloning loops."""
    source = tmp_path / "parent_node"
    source.mkdir()
    (source / "README.md").write_text("# Parent", encoding="utf-8")

    # Target nested inside source
    nested_target = source / "sub_node"
    config = ReplicationConfig(target_path=nested_target, source_path=source)
    res = FleetReplicator.replicate(config)

    assert res.success is False
    assert any("Anti-recursion violation" in err for err in res.errors)
    assert not nested_target.exists()


def test_dry_run_guarantee(tmp_path: Path):
    """Validates dry-run mode simulates replication with zero filesystem writes."""
    target = tmp_path / "dry_run_target"
    config = ReplicationConfig(
        target_path=target,
        project_name="dry_proj",
        dry_run=True,
    )
    result = FleetReplicator.replicate(config)

    assert result.success is True
    assert result.files_replicated > 0
    assert not target.exists()


def test_cli_replicate_command(tmp_path: Path, capsys: pytest.CaptureFixture):
    """Validates darkos fleet replicate CLI execution and telemetry."""
    target = tmp_path / "cli_node"
    cmd = FleetCommand()
    args = argparse.Namespace(
        fleet_action="replicate",
        target_path=target,
        source=None,
        archetype="node",
        name="cli_node",
        tier=60,
        force=False,
        dry_run=False,
        json=True,
    )
    code = cmd.execute(args)
    assert code == 0
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["success"] is True
    assert payload["mode"] == "archetype"
    assert (target / "planning" / "factory.config.json").is_file()


def test_cli_replicate_collision_error(tmp_path: Path, capsys: pytest.CaptureFixture):
    """Validates CLI replicate failure on collision without force."""
    target = tmp_path / "existing_cli_dir"
    target.mkdir()
    (target / "dummy.txt").write_text("data", encoding="utf-8")
    cmd = FleetCommand()
    args = argparse.Namespace(
        fleet_action="replicate",
        target_path=target,
        source=None,
        archetype="node",
        name="err_node",
        tier=60,
        force=False,
        dry_run=False,
        json=False,
    )
    code = cmd.execute(args)
    assert code == 1
    err = capsys.readouterr().err
    assert "Specify force=True" in err

