"""Unit and integration test suite for in-process darkos.seed motor engine."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from darkos.seed import (
    AnchorInjector,
    AnchorParser,
    CollectiveIndexer,
    CollectiveSyncEngine,
    InjectionAction,
    InjectionSpec,
)
from darkos.seed.shim import register_seed_brain_shim


def test_anchor_parser_code_fence_immunity():
    """Asserts anchor markers inside markdown code fences are masked and ignored."""
    content = """# Readme
Some intro text.

```markdown
<!-- SEED_BRAIN_GH_START: illustrative-example -->
Do not parse this as an active anchor!
<!-- SEED_BRAIN_GH_END: illustrative-example -->
```

<!-- SEED_BRAIN_GH_START: real-anchor -->
Real injected payload.
<!-- SEED_BRAIN_GH_END: real-anchor -->
"""
    starts, ends = AnchorParser.find_markers(content)
    assert len(starts) == 1
    assert len(ends) == 1
    assert starts[0].group(1) == "real-anchor"
    assert ends[0].group(1) == "real-anchor"

    is_valid, count, unbal, errs = AnchorParser.verify_anchors(content)
    assert is_valid is True
    assert count == 1
    assert len(unbal) == 0


def test_anchor_parser_unbalanced_detection():
    """Asserts unbalanced or misordered markers are caught by verification."""
    bad_content = """
<!-- SEED_BRAIN_GH_START: broken-block -->
No matching end marker here.
"""
    is_valid, count, unbal, errs = AnchorParser.verify_anchors(bad_content)
    assert is_valid is False
    assert "broken-block" in unbal
    assert len(errs) > 0


def test_anchor_injector_create_and_idempotency(tmp_path: Path):
    """Asserts atomic block injection, replacement, and strict idempotency f(f(x)) = f(x)."""
    target = tmp_path / "test_doc.md"

    # 1. Initial Injection (INSERTED)
    spec1 = InjectionSpec(target_file=target, block_id="synergy-1", content="Initial payload")
    res1 = AnchorInjector.inject(spec1, repo_root=tmp_path)
    assert res1.action == InjectionAction.INSERTED
    assert res1.success is True
    assert target.exists()

    # 2. Idempotent Second Injection (UNCHANGED)
    res2 = AnchorInjector.inject(spec1, repo_root=tmp_path)
    assert res2.action == InjectionAction.UNCHANGED
    assert res2.bytes_written == 0

    # 3. Content Update (REPLACED)
    spec3 = InjectionSpec(target_file=target, block_id="synergy-1", content="Updated payload")
    res3 = AnchorInjector.inject(spec3, repo_root=tmp_path)
    assert res3.action == InjectionAction.REPLACED
    assert "Updated payload" in target.read_text(encoding="utf-8")


def test_anchor_injector_crma_boundary_protection(tmp_path: Path):
    """Asserts attempting to inject outside designated repo root triggers CRMA violation."""
    repo_root = tmp_path / "target_repo"
    repo_root.mkdir()
    outside_file = tmp_path / "external_leak.md"

    spec = InjectionSpec(target_file=outside_file, block_id="crma-test", content="Malicious escape")
    res = AnchorInjector.inject(spec, repo_root=repo_root)

    assert res.success is False
    assert res.action == InjectionAction.SKIPPED
    assert "CRMA boundary violation" in (res.error or "")
    assert not outside_file.exists()


def test_collective_sync_engine_repository_injection(tmp_path: Path):
    """Asserts CollectiveSyncEngine injects into .planning/codebase/ECOSYSTEM.md."""
    repo = tmp_path / "my_project"
    repo.mkdir()
    (repo / ".planning").mkdir()
    (repo / ".planning" / "PROJECT.md").write_text("# Project Plan\n", encoding="utf-8")

    engine = CollectiveSyncEngine()
    results = engine.inject_repository(repo, block_id="eco")

    assert len(results) >= 1
    assert all(r.success for r in results)

    eco_file = repo / ".planning" / "codebase" / "ECOSYSTEM.md"
    assert eco_file.exists()
    assert "### 🌐 Ecosystem Capability & Poset Role: `my_project`" in eco_file.read_text(encoding="utf-8")


def test_seed_command_execution(capsys, tmp_path: Path):
    """Asserts SeedCommand CLI runs in-process with verification and JSON output."""
    from darkos.commands.seed import SeedCommand

    repo = tmp_path / "cli_repo"
    repo.mkdir()

    cmd = SeedCommand()
    args = argparse.Namespace(path=repo, block_id="cli-test", verify=False, index=False, json=True, target_dir=None)

    ret = cmd.execute(args)
    assert ret == 0

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert len(payload) >= 1
    assert payload[0]["block_id"] == "cli-test-codebase"


def test_seed_brain_backward_compat_shim():
    """Asserts legacy seed_brain_gh shim works and exposes expected interfaces."""
    register_seed_brain_shim()
    import seed_brain_gh
    import seed_brain_gh.injector

    assert hasattr(seed_brain_gh, "AnchorInjector")
    assert hasattr(seed_brain_gh.injector, "DocumentInjector")
