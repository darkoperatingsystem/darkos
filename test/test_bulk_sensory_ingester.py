"""Tests for BulkSensoryIngester and darkos feed ingest-fleet."""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from darkos.commands.feed import FeedCommand
from darkos.feed.bulk_ingester import BulkSensoryIngester
from darkos.feed.models import BulkIngestRecord, BulkIngestSummary


def test_bulk_ingest_models_serialization():
    """Asserts BulkIngestRecord and BulkIngestSummary serialization to dict and JSON."""
    rec = BulkIngestRecord(
        repo_name="pkg-core",
        domain="software-engineering",
        source_path="/tmp/pkg-core",
        status="INGESTED",
        symbols_count=12,
        dependencies_count=3,
        languages={"Python": 5},
        build_systems=["PYTHON_PYPROJECT"],
        capabilities=["DEVELOPER_TOOLING"],
    )
    summary = BulkIngestSummary(
        manifest_path="/tmp/manifest.json",
        db_path="/tmp/graph.db",
        total_repos=1,
        ingested_repos=1,
        failed_repos=0,
        skipped_repos=0,
        total_symbols=12,
        total_dependencies=3,
        records=[rec],
        duration_seconds=1.23,
    )

    data = summary.to_dict()
    assert data["total_repos"] == 1
    assert data["ingested_repos"] == 1
    assert data["total_symbols"] == 12
    assert len(data["records"]) == 1
    assert data["records"][0]["repo_name"] == "pkg-core"

    json_str = summary.to_json()
    roundtrip = json.loads(json_str)
    assert roundtrip["total_repos"] == 1
    assert roundtrip["records"][0]["status"] == "INGESTED"


def _create_mock_repo(base_dir: Path, name: str, code: str) -> Path:
    repo_dir = base_dir / name
    repo_dir.mkdir(parents=True, exist_ok=True)
    src_dir = repo_dir / "src"
    src_dir.mkdir(exist_ok=True)
    (src_dir / "__init__.py").write_text("# init\n", encoding="utf-8")
    (src_dir / "core.py").write_text(code, encoding="utf-8")
    (repo_dir / "pyproject.toml").write_text(
        f'[project]\nname = "{name}"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )
    (repo_dir / "README.md").write_text(f"# {name}\nSample documentation.", encoding="utf-8")
    return repo_dir


def test_bulk_sensory_ingester_basic(tmp_path: Path):
    """Asserts bulk indexing of mock fleet into SQLite sensory knowledge graph."""
    repo1 = _create_mock_repo(
        tmp_path, "lib-alpha", "def calculate_alpha(x: int) -> int:\n    return x * 2\n"
    )
    repo2 = _create_mock_repo(
        tmp_path, "svc-beta", "class BetaService:\n    def run(self) -> None:\n        pass\n"
    )

    manifest_path = tmp_path / "admitted_fleet.json"
    manifest_data = {
        "manifest_version": "1.0",
        "records": [
            {
                "name": "lib-alpha",
                "domain": "software-engineering",
                "staged_path": str(repo1),
                "score": 85.0,
                "grade": "B",
            },
            {
                "name": "svc-beta",
                "domain": "infrastructure-devops",
                "staged_path": str(repo2),
                "score": 92.0,
                "grade": "A",
            },
        ],
    }
    manifest_path.write_text(json.dumps(manifest_data, indent=2), encoding="utf-8")

    db_path = tmp_path / "sensory_graph.db"
    ingester = BulkSensoryIngester(db_path=db_path)
    summary = ingester.ingest_from_manifest(manifest_path)

    assert summary.total_repos == 2
    assert summary.ingested_repos == 2
    assert summary.failed_repos == 0
    assert summary.total_symbols >= 2

    # Verify SQLite graph database content
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()

    cur.execute("SELECT id, label FROM nodes WHERE label = 'Repository'")
    repos = cur.fetchall()
    assert len(repos) == 2

    cur.execute("SELECT id, label FROM nodes WHERE label = 'TaxonomyDomain'")
    domains = cur.fetchall()
    domain_ids = [d[0] for d in domains]
    assert "domain:software-engineering" in domain_ids
    assert "domain:infrastructure-devops" in domain_ids

    cur.execute("SELECT rel_type FROM edges WHERE rel_type = 'BELONGS_TO_DOMAIN'")
    domain_edges = cur.fetchall()
    assert len(domain_edges) == 2

    cur.execute("SELECT rel_type FROM edges WHERE rel_type = 'EXPORTS_SYMBOL'")
    symbol_edges = cur.fetchall()
    assert len(symbol_edges) >= 2
    conn.close()


def test_bulk_sensory_ingester_idempotency(tmp_path: Path):
    """Asserts multiple ingestion passes do not duplicate graph nodes or edges."""
    repo = _create_mock_repo(tmp_path, "idem-pkg", "def idempotent_func():\n    return 42\n")
    manifest_path = tmp_path / "admitted_fleet.json"
    manifest_data = {
        "records": [
            {
                "name": "idem-pkg",
                "domain": "systems-programming",
                "staged_path": str(repo),
                "score": 90.0,
                "grade": "A",
            }
        ]
    }
    manifest_path.write_text(json.dumps(manifest_data), encoding="utf-8")

    db_path = tmp_path / "idem_graph.db"
    ingester = BulkSensoryIngester(db_path=db_path)

    # First pass
    sum1 = ingester.ingest_from_manifest(manifest_path)
    assert sum1.ingested_repos == 1

    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM nodes")
    node_count_1 = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM edges")
    edge_count_1 = cur.fetchone()[0]
    conn.close()

    # Second pass
    sum2 = ingester.ingest_from_manifest(manifest_path)
    assert sum2.ingested_repos == 1

    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM nodes")
    node_count_2 = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM edges")
    edge_count_2 = cur.fetchone()[0]
    conn.close()

    assert node_count_1 == node_count_2
    assert edge_count_1 == edge_count_2


def test_bulk_sensory_ingester_resilience(tmp_path: Path):
    """Asserts broken/missing repositories do not halt fleet ingestion batch."""
    valid_repo = _create_mock_repo(tmp_path, "valid-pkg", "def ok(): pass\n")
    missing_path = tmp_path / "non_existent_dir"

    manifest_path = tmp_path / "admitted_fleet.json"
    manifest_data = {
        "records": [
            {
                "name": "valid-pkg",
                "domain": "software-engineering",
                "staged_path": str(valid_repo),
            },
            {
                "name": "ghost-pkg",
                "domain": "software-engineering",
                "staged_path": str(missing_path),
            },
        ]
    }
    manifest_path.write_text(json.dumps(manifest_data), encoding="utf-8")

    db_path = tmp_path / "resilient.db"
    ingester = BulkSensoryIngester(db_path=db_path)
    summary = ingester.ingest_from_manifest(manifest_path)

    assert summary.total_repos == 2
    assert summary.ingested_repos == 1
    assert summary.failed_repos == 1
    assert summary.records[1].status == "FAILED"
    assert "Repository path not found" in summary.records[1].error


def test_bulk_sensory_ingester_dry_run(tmp_path: Path):
    """Asserts dry-run skips ingestion and does not create database."""
    repo = _create_mock_repo(tmp_path, "dry-pkg", "def dry(): pass\n")
    manifest_path = tmp_path / "admitted_fleet.json"
    manifest_data = {
        "records": [
            {
                "name": "dry-pkg",
                "domain": "software-engineering",
                "staged_path": str(repo),
            }
        ]
    }
    manifest_path.write_text(json.dumps(manifest_data), encoding="utf-8")

    db_path = tmp_path / "dry_run.db"
    ingester = BulkSensoryIngester(db_path=db_path)
    summary = ingester.ingest_from_manifest(manifest_path, dry_run=True)

    assert summary.total_repos == 1
    assert summary.ingested_repos == 0
    assert summary.skipped_repos == 1
    assert summary.records[0].status == "SKIPPED"
    assert not db_path.exists()


def test_cli_feed_ingest_fleet_dispatch(tmp_path: Path, capsys):
    """Asserts FeedCommand CLI dispatches ingest-fleet action properly."""
    repo = _create_mock_repo(tmp_path, "cli-pkg", "def cli_fn(): pass\n")
    manifest_path = tmp_path / "admitted_fleet.json"
    manifest_data = {
        "records": [
            {
                "name": "cli-pkg",
                "domain": "software-engineering",
                "staged_path": str(repo),
            }
        ]
    }
    manifest_path.write_text(json.dumps(manifest_data), encoding="utf-8")

    cmd = FeedCommand()
    args = argparse.Namespace(
        path="ingest-fleet",
        ingest_fleet=True,
        manifest=manifest_path,
        db=tmp_path / "cli_graph.db",
        dry_run=False,
        output_dir=None,
        json=True,
    )

    ret = cmd.execute(args)
    assert ret == 0

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["total_repos"] == 1
    assert payload["ingested_repos"] == 1
