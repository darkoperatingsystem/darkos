"""Integration verification suite for DarkLang v3 and Poset Wave Task Dispatcher (Phase 47.5)."""

import json
from pathlib import Path

import pytest
from darkos.cli import main
from darkos.control.dispatcher import WaveTaskExecutor


@pytest.fixture
def valid_darklang_manifest(tmp_path: Path) -> Path:
    manifest_path = tmp_path / "workflow_test.dark"
    content = """intent "mesh_dispatch_pipeline" {
    epoch: "2026-Q3"
    horizon: meso
    tier: 10
    targets {
        domain: "autonomous-ai"
        repos: ["local"]
    }
    invariants {
        assert crma_authority == sovereign
        assert wave_order(phase) == monotonic_increasing
        assert gear <= 3
    }
}

workflow "mesh_eval" {
    gear: 3
    timeout: 300

    phase "preflight" {
        wave: 0
        step "step_check" {
            exec "echo 'phase 0 check'"
        }
    }

    phase "build" {
        wave: 1
        step "step_test" {
            exec "echo 'phase 1 test'"
        }
    }
}
"""
    manifest_path.write_text(content)
    return manifest_path


@pytest.fixture
def invalid_smt_manifest(tmp_path: Path) -> Path:
    manifest_path = tmp_path / "invalid_smt.dark"
    content = """intent "kvm_fail" {
    epoch: "2026-Q3"
    horizon: meso
    tier: 10
    targets {
        domain: "autonomous-ai"
        repos: ["local"]
    }
    invariants {
        assert crma_authority == sovereign
        assert wave_order(phase) == monotonic_increasing
        assert kvm_has_image == true
    }
}

workflow "run" {
    gear: 3
    timeout: 300
    sandbox {
        isolation: kvm
    }
    phase "p0" {
        wave: 0
        step "s0" {
            exec "echo 1"
        }
    }
}
"""
    manifest_path.write_text(content)
    return manifest_path


@pytest.mark.native("darklang")
def test_dispatch_darklang_manifest_dry_run(valid_darklang_manifest: Path):
    executor = WaveTaskExecutor()
    report = executor.dispatch_darklang_manifest(valid_darklang_manifest, dry_run=True)

    assert report.task_name == "mesh_eval"
    assert report.total_waves == 2
    assert report.waves_executed == 2
    assert report.succeeded_count == 2
    assert report.failed_count == 0
    assert not report.aborted_early
    assert len(report.results) == 2
    assert report.results[0].wave_index == 0
    assert report.results[1].wave_index == 1


@pytest.mark.native("darklang")
def test_dispatch_darklang_manifest_smt_failure(invalid_smt_manifest: Path):
    executor = WaveTaskExecutor()
    report = executor.dispatch_darklang_manifest(invalid_smt_manifest, dry_run=True)

    assert report.aborted_early is True
    assert "Pre-flight verification failed" in (report.abort_reason or "")
    assert report.failed_count == 1


@pytest.mark.native("darklang")
def test_dispatch_darklang_cli_manifest(valid_darklang_manifest: Path, capsys):
    ret = main(["dispatch", "manifest", str(valid_darklang_manifest), "--dry-run"])
    assert ret == 0
    captured = capsys.readouterr()
    assert "POSET WAVE TASK DISPATCH REPORT" in captured.out
    assert "mesh_eval" in captured.out
    assert "Passed: 2" in captured.out
    assert "W0" in captured.out
    assert "W1" in captured.out


@pytest.mark.native("darklang")
def test_dispatch_darklang_cli_manifest_json(valid_darklang_manifest: Path, capsys):
    ret = main(["dispatch", "manifest", str(valid_darklang_manifest), "--dry-run", "--json"])
    assert ret == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["task_name"] == "mesh_eval"
    assert data["total_waves"] == 2
    assert data["succeeded_count"] == 2
    assert data["failed_count"] == 0
    assert not data["aborted_early"]
    assert len(data["results"]) == 2


@pytest.mark.native("darklang")
def test_dispatch_darklang_cli_run_lang(valid_darklang_manifest: Path, capsys):
    ret = main(["dispatch", "run", "--lang", str(valid_darklang_manifest), "--dry-run"])
    assert ret == 0
    captured = capsys.readouterr()
    assert "POSET WAVE TASK DISPATCH REPORT" in captured.out
    assert "mesh_eval" in captured.out


def test_dispatch_darklang_cli_file_not_found(tmp_path: Path, capsys):
    missing_file = tmp_path / "nonexistent.dark"
    ret = main(["dispatch", "manifest", str(missing_file)])
    assert ret == 1
    captured = capsys.readouterr()
    assert "Manifest file not found" in captured.err


@pytest.mark.native("darklang")
def test_dispatch_darklang_real_execution(valid_darklang_manifest: Path):
    executor = WaveTaskExecutor()
    report = executor.dispatch_darklang_manifest(valid_darklang_manifest, dry_run=False)

    assert report.task_name == "mesh_eval"
    assert report.total_waves == 2
    assert report.succeeded_count == 2
    assert report.failed_count == 0
    assert not report.aborted_early


@pytest.mark.native("darklang")
def test_dispatch_darklang_fail_fast(tmp_path: Path):
    manifest_path = tmp_path / "fail_fast.dark"
    content = """intent "failing_pipeline" {
    epoch: "2026-Q3"
    horizon: meso
    tier: 10
    targets {
        domain: "autonomous-ai"
        repos: ["local"]
    }
    invariants {
        assert crma_authority == sovereign
        assert wave_order(phase) == monotonic_increasing
    }
}

workflow "failing_workflow" {
    gear: 3
    timeout: 300

    phase "fail_phase" {
        wave: 0
        step "step_fail" {
            exec "false"
        }
    }

    phase "never_reached" {
        wave: 1
        step "step_ok" {
            exec "echo 'should not run'"
        }
    }
}
"""
    manifest_path.write_text(content)

    executor = WaveTaskExecutor()
    report = executor.dispatch_darklang_manifest(
        manifest_path, dry_run=False, fail_fast=True, continue_on_error=False
    )

    assert report.failed_count == 1
    assert report.aborted_early is True
    assert report.waves_executed == 1
