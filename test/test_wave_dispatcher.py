"""Multi-Tier Verification Suite for Poset Wave Task Dispatcher (Phase 45.2).

Validates topological task dispatch, intra-wave concurrency, inter-wave barriers,
fail-fast circuit breakers, template parameter substitutions, and dry-run execution.
"""

import sys
import tempfile
from pathlib import Path
import pytest

from darkos.control import (
    PosetWave,
    PosetWaveScheduler,
    RepoTaskResult,
    TaskDefinition,
    WaveExecutionReport,
    WaveTaskExecutor,
    WorkspaceTopologyMapper,
)


@pytest.fixture
def mock_ecosystem(tmp_path):
    """Creates a mock ecosystem with a few repos across different domains."""
    eco_root = tmp_path / "ecosystem"
    repos = [
        ("autonomous-ai", "factory_instructions"),
        ("software-engineering", "feed-brain-gh"),
        ("ontologies-semantics", "OntoLogic"),
        ("cybersecurity", "RiskGraph"),
        ("data-science", "ApEn4PM"),
    ]
    for domain, repo in repos:
        repo_dir = eco_root / domain / repo
        repo_dir.mkdir(parents=True, exist_ok=True)
        # Add a dummy file
        (repo_dir / "README.md").write_text(f"# {repo}\n")

    return eco_root


def test_dry_run_dispatch(mock_ecosystem):
    """Verifies that dry-run mode returns success without spawning subprocesses."""
    executor = WaveTaskExecutor(ecosystem_root=mock_ecosystem)
    task_def = TaskDefinition(
        name="test_dry_run",
        command="pytest",
        description="Dry run test",
    )
    report = executor.dispatch_wave_task(
        task_def,
        repo_filter=["factory_instructions", "feed-brain-gh"],
        dry_run=True,
    )
    assert report.total_repos == 2
    assert report.succeeded_count == 2
    assert report.failed_count == 0
    assert report.skipped_count == 0
    assert not report.aborted_early
    assert "[DRY RUN]" in report.results[0].stdout


def test_single_repo_task_execution(mock_ecosystem):
    """Tests executing a real command in an existing repository folder."""
    executor = WaveTaskExecutor(ecosystem_root=mock_ecosystem)
    task_def = TaskDefinition(
        name="echo_test",
        command=f"{sys.executable} -c 'import os; print(\"REPO:\" + os.environ.get(\"TEST_VAR\", \"unset\"))'",
        env={"TEST_VAR": "darkos_active"},
        timeout_seconds=10,
    )
    res = executor.execute_repo_task("factory_instructions", "autonomous-ai", 0, task_def)
    assert res.success is True
    assert res.return_code == 0
    assert "REPO:darkos_active" in res.stdout


def test_template_substitution(mock_ecosystem):
    """Verifies template variables {repo_name}, {domain}, {repo_path} are replaced."""
    executor = WaveTaskExecutor(ecosystem_root=mock_ecosystem)
    task_def = TaskDefinition(
        name="template_test",
        command=f"{sys.executable} -c 'print(\"NAME={{repo_name}}|DOMAIN={{domain}}\")'",
    )
    res = executor.execute_repo_task("feed-brain-gh", "software-engineering", 1, task_def)
    assert res.success is True
    assert "NAME=feed-brain-gh|DOMAIN=software-engineering" in res.stdout


def test_missing_repo_directory(mock_ecosystem):
    """Verifies graceful handling when repository directory does not exist."""
    executor = WaveTaskExecutor(ecosystem_root=mock_ecosystem)
    task_def = TaskDefinition(name="fail_test", command="echo 1")
    res = executor.execute_repo_task("non_existent_repo", "systems-programming", 0, task_def)
    assert res.success is False
    assert res.return_code == -1
    assert "Repository directory does not exist" in res.error_message


def test_task_timeout(mock_ecosystem):
    """Verifies that hung tasks are aborted when exceeding timeout_seconds."""
    executor = WaveTaskExecutor(ecosystem_root=mock_ecosystem)
    task_def = TaskDefinition(
        name="sleep_timeout",
        command=f"{sys.executable} -c 'import time; time.sleep(5)'",
        timeout_seconds=1,
    )
    res = executor.execute_repo_task("factory_instructions", "autonomous-ai", 0, task_def)
    assert res.success is False
    assert res.return_code == -1
    assert "timed out" in res.error_message


def test_fail_fast_circuit_breaker(mock_ecosystem):
    """Verifies that upstream wave failure aborts downstream waves immediately."""
    executor = WaveTaskExecutor(ecosystem_root=mock_ecosystem)
    # factory_instructions is Wave 0, feed-brain-gh is Wave 1
    task_def = TaskDefinition(
        name="failing_pipeline",
        command=f"{sys.executable} -c 'import sys; sys.exit(1)'",
    )
    report = executor.dispatch_wave_task(
        task_def,
        repo_filter=["factory_instructions", "feed-brain-gh", "OntoLogic"],
        fail_fast=True,
    )
    assert report.aborted_early is True
    assert "Circuit Breaker" in (report.abort_reason or "") or "Wave 0 failed" in (report.abort_reason or "")
    assert report.waves_executed == 1
    assert report.failed_count == 1
    assert report.skipped_count == 2
    # Check downstream repos are marked skipped
    skipped_repos = [r.repo_name for r in report.results if r.skipped]
    assert "feed-brain-gh" in skipped_repos
    assert "OntoLogic" in skipped_repos


def test_continue_on_error(mock_ecosystem):
    """Verifies that continue_on_error=True proceeds through all waves despite failures."""
    executor = WaveTaskExecutor(ecosystem_root=mock_ecosystem)
    task_def = TaskDefinition(
        name="resilient_pipeline",
        command=f"{sys.executable} -c 'import sys; sys.exit(1)'",
        continue_on_error=True,
    )
    report = executor.dispatch_wave_task(
        task_def,
        repo_filter=["factory_instructions", "feed-brain-gh"],
        fail_fast=True,
    )
    assert report.aborted_early is False
    assert report.waves_executed == 2
    assert report.failed_count == 2
    assert report.skipped_count == 0


def test_concurrent_wave_execution(mock_ecosystem):
    """Verifies multiple repos in the same wave execute concurrently."""
    executor = WaveTaskExecutor(ecosystem_root=mock_ecosystem)
    # Wave with 2 repos
    wave = PosetWave(
        wave_index=0,
        tier_range=(10, 10),
        repo_names=["factory_instructions", "feed-brain-gh"],
    )
    task_def = TaskDefinition(
        name="concurrent_test",
        command=f"{sys.executable} -c 'import time; time.sleep(0.1); print(\"OK\")'",
        max_concurrency=2,
    )
    results = executor.execute_wave(wave, task_def)
    assert len(results) == 2
    assert all(r.success for r in results)


def test_report_formatting_and_dict(mock_ecosystem):
    """Verifies report table generation and dictionary export."""
    executor = WaveTaskExecutor(ecosystem_root=mock_ecosystem)
    task_def = TaskDefinition(name="table_test", command="echo hello")
    report = executor.dispatch_wave_task(
        task_def,
        repo_filter=["factory_instructions"],
        dry_run=True,
    )
    d = report.to_dict()
    assert d["task_name"] == "table_test"
    assert d["total_repos"] == 1
    assert len(d["results"]) == 1

    table = executor.render_report_table(report)
    assert "POSET TASK EXECUTION: TABLE_TEST" in table
    assert "factory_instructions" in table
    assert "PASS" in table
