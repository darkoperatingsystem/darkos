"""
Unit tests for product-specific domain ontology authoring, post-build ontology hook,
'darkos ontology propose' CLI command, and 'darkos swarm run --with-ontology' hook.
"""

import argparse
import json
from pathlib import Path

from darkos.cli import main as cli_main
from darkos.commands.ontology import OntologyCommand
from darkos.commands.swarm import SwarmCommand
from darkos.ontology.product_ontology import (
    propose_product_ontology,
    run_post_build_ontology_hook,
)


def _create_sample_repo(root: Path) -> Path:
    """Creates a minimal synthetic repository with planning docs, pyproject.toml, and src/."""
    (root / "planning").mkdir(parents=True, exist_ok=True)
    (root / "planning" / "INTENT.md").write_text(
        "# Widget Factory\n\nBuild deterministic widgets with verifiable contracts.\n",
        encoding="utf-8",
    )
    (root / "planning" / "PROJECT.md").write_text(
        "# Widget Factory Project\n\nCore orchestration engine for widgets.\n",
        encoding="utf-8",
    )
    (root / "pyproject.toml").write_text(
        '[project]\nname = "widget-factory"\nversion = "1.2.3"\ndescription = "Deterministic widget engine"\n',
        encoding="utf-8",
    )
    src_dir = root / "src" / "widget"
    src_dir.mkdir(parents=True, exist_ok=True)
    (src_dir / "__init__.py").write_text("", encoding="utf-8")
    (src_dir / "engine.py").write_text(
        '"""Widget engine module."""\n\n'
        "class WidgetAgent:\n"
        "    pass\n\n"
        "class BuildCommand:\n"
        "    pass\n\n"
        "def build_widget(name: str) -> str:\n"
        "    return name\n",
        encoding="utf-8",
    )
    return root


def test_run_post_build_ontology_hook_dry_run_and_apply(tmp_path: Path):
    repo = _create_sample_repo(tmp_path / "sample_repo")

    dry = run_post_build_ontology_hook(repo, dry_run=True, lint=True)
    assert dry["mode"] == "dry_run"
    assert dry["repo"] == str(repo.resolve())
    assert dry["files_written"] == []
    assert dry["triples_count"] > 0
    assert dry["lint_ok"] is True
    assert dry["errors"] == []

    applied = run_post_build_ontology_hook(repo, dry_run=False, lint=True)
    assert applied["mode"] == "applied"
    assert applied["triples_count"] > 0
    assert applied["lint_ok"] is True
    assert applied["errors"] == []
    assert (repo / "ontology" / "component_schema.ttl").is_file()
    assert (repo / "ontology" / "component.logic").is_file()
    assert len(applied["files_written"]) == 3


def test_run_post_build_ontology_hook_missing_repo(tmp_path: Path):
    missing = tmp_path / "does_not_exist"
    res = run_post_build_ontology_hook(missing, dry_run=True, lint=True)
    assert res["lint_ok"] is False
    assert len(res["errors"]) == 1


def test_propose_product_ontology_extracts_and_emits(tmp_path: Path):
    repo = _create_sample_repo(tmp_path / "widget_repo")

    dry = propose_product_ontology(repo, write=False)
    assert dry["product_name"] == "widget-factory"
    assert dry["write"] is False
    assert dry["files_written"] == []
    assert dry["consistency"]["is_consistent"] is True
    assert not (repo / "ontology" / "product_domain.ttl").exists()

    written = propose_product_ontology(repo, write=True)
    assert written["write"] is True
    ttl_path = repo / "ontology" / "product_domain.ttl"
    logic_path = repo / "ontology" / "product_domain.logic"
    assert ttl_path.is_file()
    assert logic_path.is_file()
    assert written["consistency"]["is_consistent"] is True
    assert written["classes_count"] >= 6
    assert written["relations_count"] >= 4

    ttl_text = ttl_path.read_text(encoding="utf-8")
    assert "bfo:" in ttl_text
    assert "cco:" in ttl_text
    assert "dsf:" in ttl_text
    assert "prod:WidgetAgent" in ttl_text
    assert "prod:BuildCommand" in ttl_text

    logic_text = logic_path.read_text(encoding="utf-8")
    assert '(import "factory_domain.logic")' in logic_text
    assert "(def-concept prod:WidgetAgent" in logic_text
    assert "(def-relation prod:executes_build_widget" in logic_text


def test_cli_ontology_propose_dry_run_json(tmp_path: Path, capsys):
    repo = _create_sample_repo(tmp_path / "cli_repo")
    rc = cli_main(["ontology", "propose", "--target-dir", str(repo), "--dry-run", "--json"])
    assert rc == 0

    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["product_name"] == "widget-factory"
    assert payload["write"] is False
    assert payload["files_written"] == []
    assert payload["consistency"]["is_consistent"] is True
    assert not (repo / "ontology" / "product_domain.ttl").exists()


def test_ontology_command_propose_direct(tmp_path: Path, capsys):
    repo = _create_sample_repo(tmp_path / "direct_repo")
    cmd = OntologyCommand()
    args = argparse.Namespace(
        ontology_action="propose",
        target_dir=str(repo),
        dry_run=False,
        json=True,
    )
    rc = cmd.execute(args)
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert (repo / "ontology" / "product_domain.ttl").is_file()
    assert payload["consistency"]["is_consistent"] is True


def test_swarm_run_with_ontology_hook(tmp_path: Path, monkeypatch, capsys):
    repo = _create_sample_repo(tmp_path / "swarm_repo")
    monkeypatch.chdir(repo)

    cmd = SwarmCommand()
    args = argparse.Namespace(
        swarm_action="run",
        task="Synthesize widget helper",
        workers=2,
        timeout=5.0,
        causality_token="cau-onto-1",
        with_ontology=True,
        json=True,
    )
    rc = cmd.execute(args)
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["winner"] is not None
    assert "ontology_hook" in payload
    assert payload["ontology_hook"]["lint_ok"] is True
    assert payload["ontology_hook"]["triples_count"] > 0
