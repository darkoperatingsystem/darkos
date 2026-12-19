"""Tests for Phase 55.1: Non-Sibling External Repository Lifecycle Validation."""

from pathlib import Path
import shutil
import pytest

from darkos.control.external_lifecycle import (
    CRMAIsolationError,
    ExternalLifecycleRunner,
    LifecycleExecutionError,
)

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "enterprise_target"


def test_external_repo_assimilation():
    """Verify repository context is assimilated in under 30 seconds (Standard 09)."""
    runner = ExternalLifecycleRunner()
    res = runner.assimilate(FIXTURE_DIR)
    assert res["status"] == "ASSIMILATED"
    assert res["has_planning"] is True
    assert res["has_intent"] is True
    assert res["has_project"] is True
    assert res["source_files_count"] >= 2
    assert res["test_files_count"] >= 1
    assert res["latency_seconds"] < 1.0


@pytest.mark.native("darklang")
def test_external_darklang_manifest_validation():
    """Verify SMT invariant solver statically proves manifest invariants (Standard 32)."""
    runner = ExternalLifecycleRunner()
    manifest_path = FIXTURE_DIR / "darkir.intent"
    res = runner.compile_and_verify_manifest(manifest_path)
    assert res["is_valid"] is True
    assert res["errors_count"] == 0
    passed = res["passed_invariants"]
    assert any("CodeRepository" in str(p) for p in passed)
    assert any("SwarmWorker" in str(p) for p in passed)
    assert any("max_retries" in str(p) for p in passed)
    assert any("no_absolute_paths" in str(p) for p in passed)


def test_external_poset_wave_execution():
    """Verify wave task dispatcher executes build/test operations inside target boundary."""
    runner = ExternalLifecycleRunner(allow_host_execution=True)
    manifest_path = FIXTURE_DIR / "darkir.intent"
    res = runner.execute_waves(FIXTURE_DIR, manifest_path)
    assert res["total_steps"] >= 1
    assert res["failed_steps"] == 0
    assert res["succeeded_steps"] == res["total_steps"]
    assert res["step_results"][0]["status"] == "PASSED"


def test_external_ast_lifting_and_sparql():
    """Verify AST-to-RDF lifting and SPARQL query evaluation against external target (Standard 17)."""
    runner = ExternalLifecycleRunner()
    graph, summary = runner.lift_and_query_semantics(FIXTURE_DIR)
    assert summary["total_triples"] > 10
    type_inst = summary["type_instances"]
    # Verify DSF-O classes were lifted
    assert any("ClassDefinition" in k for k in type_inst)
    assert any("FunctionDefinition" in k for k in type_inst)
    assert any("SourceFile" in k for k in type_inst)


@pytest.mark.native("darklang")
def test_crma_boundary_isolation_clean(tmp_path):
    """Verify full lifecycle runs with zero lateral writes outside target directory (Standard 29)."""
    # Create isolated workspace inside tmp_path / "sandbox" / "target"
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    target_copy = sandbox / "enterprise_target"
    shutil.copytree(FIXTURE_DIR, target_copy)

    runner = ExternalLifecycleRunner(allow_host_execution=True)
    report = runner.run_full_lifecycle(target_copy)
    assert report.is_success()
    assert report.crma_isolated is True
    assert len(report.violations) == 0
    assert report.duration_seconds > 0.0

    # Assert no files were created in parent sandbox outside target_copy
    sandbox_files = [p for p in sandbox.iterdir() if p.name != "enterprise_target"]
    assert len(sandbox_files) == 0, f"Lateral writes detected in parent: {sandbox_files}"


def test_crma_boundary_violation_detection(tmp_path):
    """Verify CRMA lateral write violations are strictly detected and rejected."""
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()
    target_copy = sandbox / "enterprise_target"
    shutil.copytree(FIXTURE_DIR, target_copy)

    runner = ExternalLifecycleRunner()
    pre_snapshot = set(sandbox.glob("**/*"))

    # Intentionally inject lateral escape into parent directory
    escaped_file = sandbox / "unauthorized_leakage.txt"
    escaped_file.write_text("lateral write violation")

    ok, violations = runner.verify_crma_isolation(target_copy, pre_snapshot)
    assert ok is False
    assert any("unauthorized_leakage.txt" in str(v) for v in violations)


def test_complexity_budget_phase_55_1():
    """Verify Standard 31 complexity budget (<= 250 LOC) for all Phase 55.1 files."""
    files = [
        "src/darkos/control/external_lifecycle.py",
        "test/test_external_repo_lifecycle.py",
    ]
    repo_root = Path(__file__).resolve().parents[1]
    for rel in files:
        f = repo_root / rel
        assert f.is_file(), f"Missing file: {rel}"
        lines = len(f.read_text(encoding="utf-8").splitlines())
        assert lines <= 250, f"{rel} exceeds 250 LOC limit: {lines}"
