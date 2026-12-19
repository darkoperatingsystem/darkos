"""Unit and integration test suite for in-process darkos.feed sensory engine."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from darkos.feed import (
    ArchitectureDigest,
    BuildSystemType,
    CapabilityType,
    DossierSynthesizer,
    PythonASTParser,
    RepoExtractor,
    SensoryGraphEngine,
    SQLiteGraphStore,
)
from darkos.feed.shim import register_feed_brain_shim


SAMPLE_PYTHON_CODE = '''"""Sample module for AST testing."""

from dataclasses import dataclass
import sqlite3

@dataclass
class UserEntity:
    """Represents a registered user entity."""
    user_id: str
    username: str

class QueryService:
    """Executes database queries."""

    def fetch_user(self, user_id: str) -> UserEntity:
        """Fetch user by id."""
        return UserEntity(user_id, "test")

async def stream_events(topic: str) -> None:
    """Stream async events from topic."""
    pass
'''


def test_ast_parser_classes_functions_and_schemas(tmp_path: Path):
    """Asserts AST parser extracts symbols, signatures, and schema classifications."""
    test_file = tmp_path / "sample.py"
    test_file.write_text(SAMPLE_PYTHON_CODE, encoding="utf-8")

    symbols, schemas, datastores = PythonASTParser.parse_file(test_file, tmp_path)

    sym_names = {s.name for s in symbols}
    assert "UserEntity" in sym_names
    assert "QueryService" in sym_names
    assert "fetch_user" in sym_names
    assert "stream_events" in sym_names

    # Schema detection
    assert "UserEntity" in schemas

    # Datastore keyword detection
    assert "sqlite" in datastores


def test_repo_extractor_on_mock_repository(tmp_path: Path):
    """Asserts RepoExtractor detects build systems, planning files, and languages."""
    repo = tmp_path / "mock_repo"
    repo.mkdir()
    (repo / "pyproject.toml").write_text('[project]\nname = "mock_repo"', encoding="utf-8")
    (repo / "requirements.txt").write_text("pytest>=8.0.0\npydantic\n", encoding="utf-8")
    
    p_dir = repo / ".planning"
    p_dir.mkdir()
    (p_dir / "PROJECT.md").write_text("# Project Spec\n", encoding="utf-8")
    (p_dir / "ROADMAP.md").write_text("# Roadmap\n", encoding="utf-8")

    src_dir = repo / "src"
    src_dir.mkdir()
    (src_dir / "app.py").write_text(SAMPLE_PYTHON_CODE, encoding="utf-8")

    extractor = RepoExtractor(repo)
    digest = extractor.extract()

    assert digest.repo_name == "mock_repo"
    assert digest.primary_language == "Python"
    assert BuildSystemType.PYTHON_PYPROJECT in digest.build_systems
    assert BuildSystemType.PYTHON_REQUIREMENTS in digest.build_systems
    assert digest.planning.has_planning_dir is True
    assert digest.planning.has_project_md is True
    assert digest.planning.has_roadmap_md is True
    assert len(digest.dependencies) >= 2


def test_sqlite_graph_store_operations(tmp_path: Path):
    """Asserts SQLiteGraphStore correctly ingests digest and supports queries."""
    store = SQLiteGraphStore(":memory:")
    digest = ArchitectureDigest(
        repo_name="demo_repo",
        primary_language="Python",
        capabilities=[CapabilityType.AI_AGENT_ORCHESTRATION, CapabilityType.KNOWLEDGE_GRAPH],
        languages={"Python": 12, "Shell": 2},
        build_systems=[BuildSystemType.PYTHON_PYPROJECT],
    )

    store.ingest_digest(digest)

    assert store.count_nodes() >= 5
    assert store.count_edges() >= 4

    repo_nodes = store.get_nodes(label="Repository")
    assert len(repo_nodes) == 1
    assert repo_nodes[0].properties["name"] == "demo_repo"

    cap_nodes = store.get_nodes(label="Capability")
    assert len(cap_nodes) == 2

    uses_lang_edges = store.get_edges(rel_type="USES_LANGUAGE")
    assert len(uses_lang_edges) == 2
    store.close()


def test_dossier_synthesizer_output(tmp_path: Path):
    """Asserts DossierSynthesizer writes valid Markdown and JSON files."""
    digest = ArchitectureDigest(
        repo_name="test_dossier_repo",
        tagline="A test repository for dossier generation",
        primary_language="Python",
        capabilities=[CapabilityType.DEVELOPER_TOOLING],
        languages={"Python": 5},
    )

    out_dir = tmp_path / "dossier_out"
    synth = DossierSynthesizer(digest)
    md_file, json_file = synth.write_dossier(out_dir)

    assert md_file.is_file()
    assert json_file.is_file()

    md_content = md_file.read_text(encoding="utf-8")
    assert "# Repository Dossier: test_dossier_repo" in md_content
    assert "A test repository for dossier generation" in md_content

    data = json.loads(json_file.read_text(encoding="utf-8"))
    assert data["repo_name"] == "test_dossier_repo"
    assert data["primary_language"] == "Python"


def test_sensory_graph_engine_facade(tmp_path: Path):
    """Asserts SensoryGraphEngine runs in-process extraction and dossier writing."""
    engine = SensoryGraphEngine()
    out_dir = tmp_path / "feed_dossiers"
    repo_name = Path.cwd().name

    digest = engine.index_repository(Path.cwd(), output_dir=out_dir)

    assert digest.repo_name == repo_name
    assert digest.primary_language in ("Python", "Rust", "Shell")
    assert (out_dir / f"{repo_name}.md").is_file()
    assert (out_dir / f"{repo_name}.json").is_file()


def test_feed_command_execution(capsys):
    """Asserts FeedCommand CLI runs in-process without spawning subprocesses."""
    from darkos.commands.feed import FeedCommand

    cmd = FeedCommand()
    args = argparse.Namespace(path=Path.cwd(), output_dir=None, db=None, json=True, target_dir=None)

    ret = cmd.execute(args)
    assert ret == 0

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["repo_name"] == Path.cwd().name


def test_feed_brain_backward_compat_shim():
    """Asserts legacy feed_brain_gh shim works and exposes expected interfaces."""
    register_feed_brain_shim()
    import feed_brain_gh
    import feed_brain_gh.extractor

    assert hasattr(feed_brain_gh, "RepoExtractor")
    assert hasattr(feed_brain_gh.extractor, "CodebaseExtractor")
