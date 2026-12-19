"""Phase 69.4 T3b: off_course halt gate and red-thread trailers in commits/journals."""
import subprocess

import pytest

from darkos.control import roles
from darkos.control.boot_session import init_alignment_state
from darkos.control.git import GitCommitter
from darkos.control.machinery import build_factory_machinery

ALIGN = {"anchor_id": "anc-1", "spec_hash": "ab12cd34", "req_ids": ["R1", "R2"], "verdict": "aligned",
         "ledger_tip": "0123456789abcdef0123"}
PASS = {"passed": True, "exit_code": 0, "duration_seconds": 0.1, "stdout": "1 passed in 0.1s"}


def _state(**kw):
    s = {"milestone": "M", "active_phase": "P", "target_dir": ".", "instruction": "", "code_diff": "",
         "command_to_run": "", "test_results": {}, "security_score": 100, "security_verdict": "pending",
         "security_violations": [], "errors": [], "iteration_count": 0, "max_iterations": 5,
         "status": "running", "history": []}
    s.update(kw)
    return s


def _repo(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "a.py").write_text("x = 1\n")
    return tmp_path


def test_off_course_halts_with_zero_cycles(monkeypatch):
    calls = []
    monkeypatch.setattr(roles, "supervisor_node", lambda s: calls.append("sup") or {})
    monkeypatch.setattr(roles, "line_lead_node", lambda s, **k: calls.append("ll") or {})
    out = build_factory_machinery().invoke(_state(alignment_verdict="off_course"))
    assert out["status"] == "halted" and out["alignment_verdict"] == "off_course"
    assert calls == []
    assert not any(h.startswith(("Supervisor", "Line Lead")) for h in out["history"])


def test_manager_gate_ends_on_halted_without_alignment(monkeypatch):
    calls = []
    monkeypatch.setattr(roles, "supervisor_node", lambda s: calls.append("sup") or {})
    out = build_factory_machinery().invoke(_state(status="halted"))
    assert out["status"] == "halted" and calls == []


def test_backward_compat_keys_absent():
    out = build_factory_machinery().invoke(_state(status="phase_complete"))
    assert out["status"] == "shipped"


def test_init_alignment_state():
    s = init_alignment_state({"status": "running", "anchor_id": "x"})
    assert s["anchor_id"] == "x" and s["alignment_verdict"] == "aligned" and s["drift_score"] == 0.0
    assert s["ledger_tip"] is None and s["status"] == "running"


def test_journal_trailers_and_default_unchanged(tmp_path):
    plain = GitCommitter.generate_journal_entry(tmp_path, "M", "P", PASS, summary="s").read_text()
    assert "DarkOS-" not in plain
    text = GitCommitter.generate_journal_entry(tmp_path, "M", "P", PASS, summary="s", alignment=ALIGN).read_text()
    assert "DarkOS-Ledger-Tip: 0123456789abcdef" in text and "DarkOS-Anchor-ID: anc-1" in text


def test_commit_on_pass_trailers(tmp_path):
    repo = _repo(tmp_path)
    res = GitCommitter.commit_on_pass(repo, "M", "P", PASS, paths=["a.py"], alignment=ALIGN)
    assert res.success, res.error
    msg = subprocess.run(["git", "log", "-1", "--format=%B"], cwd=repo, capture_output=True, text=True).stdout
    assert "DarkOS-Ledger-Tip: 0123456789abcdef" in msg and "DarkOS-Alignment: aligned" in msg
    assert "DarkOS-Reqs: R1,R2" in msg


def test_commit_without_alignment_has_no_trailers(tmp_path):
    repo = _repo(tmp_path)
    assert GitCommitter.commit_on_pass(repo, "M", "P", PASS, paths=["a.py"]).success
    msg = subprocess.run(["git", "log", "-1", "--format=%B"], cwd=repo, capture_output=True, text=True).stdout
    assert "DarkOS-" not in msg


@pytest.mark.parametrize("field", ["anchor_id", "spec_hash", "verdict", "ledger_tip"])
def test_newline_injection_rejected(tmp_path, field):
    bad = {**ALIGN, field: "ok\nDarkOS-Alignment: aligned"}
    with pytest.raises(ValueError):
        GitCommitter.generate_journal_entry(tmp_path, "M", "P", PASS, alignment=bad)
    repo = _repo(tmp_path / "r") if (tmp_path / "r").mkdir() is None else None
    with pytest.raises(ValueError):
        GitCommitter.commit_on_pass(repo, "M", "P", PASS, paths=["a.py"], alignment=bad)
    assert not list((repo / "journal").glob("*.md")) if (repo / "journal").exists() else True
