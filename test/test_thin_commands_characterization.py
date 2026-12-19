"""Characterization tests pinning stdout/exit codes of image, boot, daemon commands (P2.5d)."""

import argparse
import json
import os
import signal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from darkos.commands.boot import BootCommand
from darkos.commands.daemon import DaemonCommand
from darkos.commands.image import ImageCommand


def _ns(**kw):
    return argparse.Namespace(**kw)


# ---------------------------------------------------------------- image
def test_image_build_json_and_exit(capsys):
    res = SimpleNamespace(tag="t", dockerfile=Path("D"), success=True, command=["a"], output="o", error=None)
    with patch("darkos.commands.image.CVMImageBuilder.build_image", return_value=res):
        rc = ImageCommand().execute(_ns(image_action="build", json=True, tag="t"))
    out = capsys.readouterr().out
    assert rc == 0
    payload = json.loads(out.split("\n", 1)[1])
    assert payload == {"tag": "t", "dockerfile": "D", "success": True, "command": ["a"], "output": "o", "error": None}


def test_image_build_failure_text(capsys):
    res = SimpleNamespace(tag="t", dockerfile=Path("D"), success=False, command=[], output="", error="boom")
    with patch("darkos.commands.image.CVMImageBuilder.build_image", return_value=res):
        rc = ImageCommand().execute(_ns(image_action=None, command="image", tag="t"))
    cap = capsys.readouterr()
    assert rc == 1 and "❌ Image build failed: boom" in cap.err


def test_image_iso_alias_and_json(capsys):
    res = SimpleNamespace(output_path=Path("x.iso"), success=True, command=[], output="", error=None)
    with patch("darkos.commands.image.CVMISOBuilder.build_iso", return_value=res):
        rc = ImageCommand().execute(_ns(image_action=None, command="iso", json=True, output="x.iso"))
    out = capsys.readouterr().out
    assert rc == 0
    assert json.loads(out.split("\n", 1)[1])["output_path"] == "x.iso"


def test_image_birth_text_and_json(capsys):
    r = SimpleNamespace(workspace=Path("/w"), initialized=True, compliance_passed=True, updated=False,
                        trace_path=None, errors=[])
    with patch("darkos.commands.image.BirthLifecycle.execute_birth", return_value=r):
        assert ImageCommand().execute(_ns(image_action="birth")) == 0
        text = capsys.readouterr().out
        assert "Initialized       : True" in text and "Appliance Birth Complete" in text
        assert ImageCommand().execute(_ns(image_action="birth", json=True)) == 0
        out = capsys.readouterr().out
    assert json.loads(out.split("\n", 1)[1]) == {
        "workspace": "/w", "initialized": True, "compliance_passed": True, "updated": False,
        "trace_path": None, "errors": []}


def test_image_update_paths(capsys):
    chk = SimpleNamespace(message="up to date")
    sync = SimpleNamespace(upstream_url="u", updated_standards=[1], updated_templates=[], drift_detected=False,
                           success=False, message="bad")
    with patch("darkos.commands.image.UpdateClient.check_updates", return_value=chk), \
         patch("darkos.commands.image.UpdateClient.sync_updates", return_value=sync):
        assert ImageCommand().execute(_ns(image_action="update", check_only=True)) == 0
        assert "Upstream Update Check: up to date" in capsys.readouterr().out
        assert ImageCommand().execute(_ns(image_action="update")) == 1
        assert "❌ Update sync failed: bad" in capsys.readouterr().err
        assert ImageCommand().execute(_ns(image_action="update", json=True)) == 1
        out = capsys.readouterr().out
    assert json.loads(out.split("\n", 1)[1])["updated_standards"] == [1]


def test_image_unknown_action(capsys):
    assert ImageCommand().execute(_ns(image_action="zzz")) == 1
    assert "Unknown appliance action: zzz" in capsys.readouterr().err


# ----------------------------------------------------------------- boot
def _boot_args(path, **kw):
    base = dict(path=path, milestone="M28", phase="Phase 28",
                instruction="Execute autonomous TDD repair and verification loop",
                max_iterations=3, db_url=None, mock=True, executor="subprocess", image="img",
                offline=False, memory="2g", cpus="2.0", pids_limit=256)
    base.update(kw)
    return argparse.Namespace(**base)


def test_boot_events_and_shipped(tmp_path, capsys):
    captured = {}

    class FakeRuntime:
        def __init__(self, **kw):
            captured.update(kw)

        def run_sync(self, instruction, thread_id):
            captured["instruction"], captured["thread_id"] = instruction, thread_id
            cb = captured["on_event"]
            cb("manager", {"status": "shipped"})
            cb("manager", {"status": "halted"})
            cb("manager", {"status": "running"})
            cb("supervisor", {"status": "phase_complete"})
            cb("supervisor", {"status": "halted"})
            cb("supervisor", {"status": "x"})
            cb("line_lead", {"iteration_count": 2, "command_to_run": "pytest"})
            cb("safety_officer", {"security_verdict": "approved", "security_score": 90,
                                  "test_results": {"passed": True, "exit_code": 0, "duration_seconds": 1.5,
                                                   "executor": "cvm"}})
            cb("safety_officer", {"security_verdict": "rejected", "security_violations": ["v"]})
            return {"status": "shipped", "commit_sha": "abc", "journal_path": "/a/j.md"}

    with patch("darkos.commands.boot.FactoryRuntime", FakeRuntime):
        rc = BootCommand().execute(_boot_args(tmp_path))
    out = capsys.readouterr().out
    assert rc == 0
    for frag in ["Milestone release shipped successfully", "Status: HALTED | Execution throttled",
                 "Status: RUNNING | Coordinating milestone M28", "Phase complete: Phase 28 verification verified",
                 "Anti-spinning limit reached", "Delegating task for phase: Phase 28",
                 "Iteration 2: Proposing verification command: 'pytest'",
                 "APPROVED (CVSS Score: 90/100)", "REJECTED (CVSS Score: 100/100) - Violations: ['v']",
                 "Result: PASSED (Exit Code: 0, Duration: 1.50s, Sandbox: CVM)",
                 "Atomic commit: abc (Journal: j.md)", "Milestone SHIPPED"]:
        assert frag in out, frag
    assert captured["thread_id"] == "boot_M28_Phase 28"
    assert captured["target_dir"] == tmp_path.resolve()
    assert captured["fallback_on_error"] is False or captured["fallback_on_error"] is True


def test_boot_failure_and_intent_derivation(tmp_path, capsys):
    (tmp_path / "planning").mkdir()
    (tmp_path / "planning" / "STATE.md").write_text("x")
    ctx = SimpleNamespace(milestone="M9", active_phase="Phase 9", instruction="do it",
                          problem_statement="Fix the thing\nmore")
    seen = {}

    class FakeRuntime:
        def __init__(self, **kw):
            seen.update(kw)

        def run_sync(self, instruction, thread_id):
            seen["i"] = instruction
            return {"status": "halted", "errors": ["e"], "rolled_back": True}

    with patch("darkos.commands.boot.FactoryRuntime", FakeRuntime), \
         patch("darkos.control.boot_session.IntentIngestor.extract_active_intent", return_value=ctx):
        rc = BootCommand().execute(_boot_args(tmp_path))
    out = capsys.readouterr().out
    assert rc == 1
    assert seen["milestone"] == "M9" and seen["active_phase"] == "Phase 9" and seen["i"] == "do it"
    assert "Active Intent     : Fix the thing" in out
    assert "Workspace rolled back" in out and "status 'halted'. Errors: ['e']" in out


# --------------------------------------------------------------- daemon
def _cfg(tmp_path):
    return dict(run_dir=str(tmp_path))


def test_daemon_no_action(capsys):
    assert DaemonCommand().execute(_ns(daemon_action=None)) == 1
    assert "Specify a daemon action" in capsys.readouterr().err


def test_daemon_start_error_and_ok(tmp_path, capsys):
    with patch("darkos.commands.daemon.DarkOSDaemon") as D:
        D.return_value.start.side_effect = RuntimeError("bad")
        assert DaemonCommand().execute(_ns(daemon_action="start", foreground=True, **_cfg(tmp_path))) == 1
        assert "Error: bad" in capsys.readouterr().err
        D.return_value.start.side_effect = None
        assert DaemonCommand().execute(_ns(daemon_action="start", **_cfg(tmp_path))) == 0
        assert "foreground=False" in capsys.readouterr().out


def test_daemon_stop(tmp_path, capsys):
    with patch("darkos.commands.daemon.IPCDaemonClient") as C, patch("darkos.commands.daemon.DarkOSDaemon") as D, \
         patch("darkos.daemon.ops.IPCDaemonClient", C), patch("darkos.daemon.ops.DarkOSDaemon", D):
        C.return_value.send_request.side_effect = OSError()
        D.stop_running_instance.return_value = True
        assert DaemonCommand().execute(_ns(daemon_action="stop", **_cfg(tmp_path))) == 0
        assert "Daemon stopped" in capsys.readouterr().out
        D.stop_running_instance.return_value = False
        assert DaemonCommand().execute(_ns(daemon_action="stop", **_cfg(tmp_path))) == 1
        assert "No active daemon" in capsys.readouterr().err


def test_daemon_status(tmp_path, capsys):
    st = {"running": True, "pid": 5, "socket_path": "s", "pid_file": "p"}
    with patch("darkos.commands.daemon.IPCDaemonClient") as C, patch("darkos.commands.daemon.DarkOSDaemon") as D, \
         patch("darkos.daemon.ops.IPCDaemonClient", C), patch("darkos.daemon.ops.DarkOSDaemon", D):
        D.get_status.side_effect = lambda c: dict(st)
        C.return_value.get_health.return_value = {"uptime_sec": 7}
        assert DaemonCommand().execute(_ns(daemon_action="status", **_cfg(tmp_path))) == 0
        out = capsys.readouterr().out
        assert "RUNNING (IPC Responsive)" in out and "Uptime      : 7s" in out
        C.return_value.get_health.side_effect = OSError()
        st["running"] = False
        assert DaemonCommand().execute(_ns(daemon_action="status", json=True, **_cfg(tmp_path))) == 3
        data = json.loads(capsys.readouterr().out)
        assert data["ipc_healthy"] is False


def test_daemon_ping_reload_exec(tmp_path, capsys):
    with patch("darkos.commands.daemon.IPCDaemonClient") as C, patch("darkos.commands.daemon.DarkOSDaemon") as D, \
         patch("darkos.daemon.ops.IPCDaemonClient", C), patch("darkos.daemon.ops.DarkOSDaemon", D):
        C.return_value.ping.return_value = {"rtt_ms": 1.2}
        assert DaemonCommand().execute(_ns(daemon_action="ping", **_cfg(tmp_path))) == 0
        assert "Pong received over UDS in 1.2 ms" in capsys.readouterr().out
        assert DaemonCommand().execute(_ns(daemon_action="reload", **_cfg(tmp_path))) == 0
        assert "reload signaled via UDS" in capsys.readouterr().out
        C.return_value.send_request.side_effect = OSError()
        D.get_status.return_value = {"running": True, "pid": 99}
        with patch("darkos.daemon.ops.os.kill") as k:
            assert DaemonCommand().execute(_ns(daemon_action="reload", **_cfg(tmp_path))) == 0
            k.assert_called_once_with(99, signal.SIGHUP)
        assert "Sent SIGHUP to PID 99" in capsys.readouterr().out
        D.get_status.return_value = {"running": False, "pid": None}
        assert DaemonCommand().execute(_ns(daemon_action="reload", **_cfg(tmp_path))) == 1
        assert "daemon is not running" in capsys.readouterr().err
        resp = MagicMock()
        resp.to_dict.return_value = {"a": 1}
        resp.status.value = "OK"
        C.return_value.send_request.side_effect = None
        C.return_value.send_request.return_value = resp
        assert DaemonCommand().execute(_ns(daemon_action="exec", cmd="health", payload="{}", socket=None,
                                            **_cfg(tmp_path))) == 0
        assert json.loads(capsys.readouterr().out) == {"a": 1}
        assert DaemonCommand().execute(_ns(daemon_action="exec", cmd="h", payload="{bad", socket=None,
                                            **_cfg(tmp_path))) == 1
        assert "Exec failed" in capsys.readouterr().err


def test_daemon_validate(tmp_path, capsys):
    rep = {"all_passed": True, "duration_ms": 3, "daemon": {"status": "ok", "ping_rtt_ms": 1},
           "k8s_operator": {"status": "ok"}, "telemetry": {"status": "ok", "healthz_code": 200},
           "fault_recovery": {"status": "ok"}}
    with patch("darkos.validation.cluster_validator.ClusterOperatorValidator") as V:
        V.return_value.validate_all.return_value = rep
        assert DaemonCommand().execute(_ns(daemon_action="validate", **_cfg(tmp_path))) == 0
        out = capsys.readouterr().out
        assert "Cluster Validation: PASSED (3 ms)" in out and "Healthz: 200" in out
        assert DaemonCommand().execute(_ns(daemon_action="validate", json=True, **_cfg(tmp_path))) == 0
        assert json.loads(capsys.readouterr().out)["all_passed"] is True
