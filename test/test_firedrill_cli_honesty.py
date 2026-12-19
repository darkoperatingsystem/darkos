"""Fire-drill CLI must fail closed without --mock (no traceback) and honour --mock; compliance timeout is a FAILED stage."""
import pytest
import argparse
import subprocess
from pathlib import Path

from darkos.commands.intent_cmd import IntentCommand
from darkos.validation.fire_drill import FireDrillOrchestrator

pytestmark = pytest.mark.drill


REPO_ROOT = Path(__file__).resolve().parents[1]


def _parse(argv):
    cmd = IntentCommand()
    parser = argparse.ArgumentParser()
    subs = parser.add_subparsers(dest="command")
    cmd.register_parser(subs, argparse.ArgumentParser(add_help=False))
    return cmd, parser.parse_args(argv)


def test_firedrill_without_mock_fails_closed_cleanly(capsys):
    cmd, args = _parse(["intent", "firedrill", "do a thing"])
    assert cmd.execute(args) == 1
    err = capsys.readouterr().err
    assert "--mock" in err and "Traceback" not in err


@pytest.mark.native("darklang")
def test_firedrill_with_mock_flag_runs(capsys):
    cmd, args = _parse(["intent", "firedrill", "do a thing", "--mock", "--json"])
    assert cmd.execute(args) in (0, 1)  # runs to a report either way (no ValueError)
    assert '"mode": "mock"' in capsys.readouterr().out


def test_compliance_timeout_is_failed_stage(monkeypatch):
    def boom(*a, **k):
        raise subprocess.TimeoutExpired(cmd="bash", timeout=60)

    monkeypatch.setattr("darkos.validation.fire_drill.subprocess.run", boom)
    res = FireDrillOrchestrator(repo_root=REPO_ROOT, mock=True)._run_compliance_check()
    assert res["status"] == "FAILED" and "timed out" in res["error"]
