"""CLI tests for `darkos align` (Phase 69.4 T4b)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from darkos.cli import main
from darkos.commands import AlignCommand, CommandRegistry
from darkos.control.intent_anchor import save_anchor, seal_anchor
from darkos.control.red_thread import RedThreadLedger

INTENT = b"intent"


def _git(repo: Path, *a: str) -> str:
    return subprocess.run(["git", *a], cwd=str(repo), check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.delenv("DARKOS_HMAC_KEY", raising=False)
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@e.com")
    _git(tmp_path, "config", "user.name", "T")
    (tmp_path / "planning").mkdir()
    (tmp_path / "planning" / "INTENT.md").write_bytes(INTENT)
    spec = SimpleNamespace(domain="foundational", ambiguity_score=0.1, acceptance_criteria=["REQ-001: must create src/a/b.py"],
                           non_goals=["NG-001: no edits to docs/x.md"], target_paths=["src/a"])
    anchor = seal_anchor(spec, source_intent_sha=hashlib.sha256(INTENT).hexdigest(), spec_hash="b" * 64)
    save_anchor(tmp_path, anchor)
    RedThreadLedger(tmp_path, "r").append(anchor_id=anchor.anchor_id, spec_hash=anchor.spec_hash, stage="spec_gate", status="aligned", req_ids=["REQ-001"])
    RedThreadLedger(tmp_path, "r").append(anchor_id=anchor.anchor_id, spec_hash=anchor.spec_hash, stage="worktree_wave", status="aligned", req_ids=["REQ-001"])
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "init")
    return tmp_path


def run(capsys, *argv):
    code = main(["align", *argv])
    return code, capsys.readouterr().out


def test_registered():
    assert isinstance(CommandRegistry().get("align"), AlignCommand)


def test_status_aligned_json_schema(repo, capsys):
    code, out = run(capsys, "status", "--repo", str(repo), "--json")
    data = json.loads(out)
    assert code == 0
    assert {"ok", "verdict", "score", "signals", "coverage", "anchor_id", "ledger_tip", "chain_verified", "errors"} <= set(data)
    assert data["verdict"] == "aligned" and data["chain_verified"] is True


def test_status_drifting_exit_2(repo, capsys):
    (repo / "src").mkdir()
    (repo / "src" / "rogue.py").write_text("x=1\n")
    (repo / "docs").mkdir()
    (repo / "docs" / "x.md").write_text("n\n")
    code, out = run(capsys, "status", "--repo", str(repo), "--json")
    assert code == 2 and json.loads(out)["verdict"] in ("drifting", "off_course")


def test_status_missing_anchor_exit_1(tmp_path, capsys):
    code, out = run(capsys, "status", "--repo", str(tmp_path), "--json")
    assert code == 1 and json.loads(out)["ok"] is False


def test_status_anchor_tamper_exit_1(repo, capsys):
    p = repo / "planning" / "intent_anchor.json"
    d = json.loads(p.read_text())
    d["domain"] = "tampered-domain"
    p.write_text(json.dumps(d))
    code, _ = run(capsys, "status", "--repo", str(repo))
    assert code == 1


def test_status_ledger_tamper_exit_1(repo, capsys):
    p = repo / "planning" / "red_thread.jsonl"
    p.write_text(p.read_text().replace("spec_gate", "planner_dag"))
    code, out = run(capsys, "status", "--repo", str(repo), "--json")
    assert code == 1 and any("ledger" in e for e in json.loads(out)["errors"])


def test_trace_filters_by_req(repo, capsys):
    code, out = run(capsys, "trace", "--repo", str(repo), "--req", "REQ-001", "--json")
    data = json.loads(out)
    assert code == 0 and len(data["events"]) == 2 and data["events"][0]["stage"] == "spec_gate"
    _, out = run(capsys, "trace", "--repo", str(repo), "--req", "REQ-999", "--json")
    assert json.loads(out)["events"] == []


def test_align_reconcile_dry_run_and_dirty_tree_safety(repo, capsys):
    (repo / "src").mkdir()
    (repo / "src" / "human.py").write_text("wip\n")  # untracked human work
    (repo / "planning" / "INTENT.md").write_bytes(INTENT)
    (repo / "README.md").write_text("dirty\n")
    _git(repo, "add", "README.md")
    (repo / "docs").mkdir()
    (repo / "docs" / "x.md").write_text("breach\n")
    ledger_before = (repo / "planning" / "red_thread.jsonl").read_bytes()
    status_before = _git(repo, "status", "--porcelain")
    for flags in (["--dry-run"], []):
        code, out = run(capsys, "reconcile", "--repo", str(repo), *flags, "--json")
        data = json.loads(out)
        assert code in (1, 2) and data["status"] != "converged"
        assert (repo / "src" / "human.py").read_text() == "wip\n"
        assert (repo / "docs" / "x.md").read_text() == "breach\n"
        assert [l for l in _git(repo, "status", "--porcelain").splitlines() if "red_thread" not in l] == status_before.splitlines()
        if flags:
            assert data["dry_run"] is True and data["status"] == "dry_run"
            assert (repo / "planning" / "red_thread.jsonl").read_bytes() == ledger_before


def test_reconcile_aligned_exit_0(repo, capsys):
    code, out = run(capsys, "reconcile", "--repo", str(repo), "--dry-run", "--json")
    assert code == 0 and json.loads(out)["final_verdict"] == "aligned"


def test_reconcile_bad_bounds_exit_1(repo, capsys):
    code, _ = run(capsys, "reconcile", "--repo", str(repo), "--max-steps", "99")
    assert code == 1


def test_no_forbidden_git_commands():
    src = (Path(__file__).parent.parent / "src" / "darkos" / "commands" / "align.py").read_text()
    for bad in ("reset", "checkout", "clean", "stash"):
        assert f'"{bad}"' not in src


def test_status_wave_less_ledger_reports_uncovered(tmp_path, repo, capsys):
    lines = (repo / "planning/red_thread.jsonl").read_text().splitlines()
    (repo / "planning/red_thread.jsonl").write_text(lines[0] + "\n")  # spec_gate only: planned, never executed
    code, out = run(capsys, "status", "--repo", str(repo), "--json")
    assert json.loads(out)["coverage"]["per_req_stages"]["REQ-001"] == ["spec_gate"] and json.loads(out)["signals"]["coverage_gap"] == 1.0
