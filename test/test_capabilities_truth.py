"""Truthfulness gates for `capabilities --verify`: md/json cross-check and opt-in command execution."""
import json
import sys

from darkos.control.capabilities import CapabilityRegistry


def _cap(cid, status="OPERATIONAL", cmd=""):
    return {"id": cid, "name": cid, "category": "X", "status": status,
            "description": "d", "entrypoints": {"cli": "darkos x"}, "verification_command": cmd}


def _repo(tmp_path, caps, md=None, summary=None):
    (tmp_path / "docs").mkdir()
    op = sum(c["status"] == "OPERATIONAL" for c in caps)
    mv = sum(c["status"] == "MECHANISM_VERIFIED" for c in caps)
    data = {"summary": summary or {"total_capabilities": len(caps), "operational": op, "mechanism_verified": mv},
            "capabilities": caps}
    (tmp_path / "docs" / "capabilities.json").write_text(json.dumps(data))
    if md is None:
        body = "".join(f"#### `{c['id']}`: n\n- **Status:** `{c['status']}`\n\n" for c in caps)
        md = f"# M\n\n**Counts:** {len(caps)} capabilities ({op} operational, {mv} mechanism verified)\n\n{body}"
    (tmp_path / "docs" / "CAPABILITIES.md").write_text(md)
    return tmp_path


def test_consistent_repo_passes(tmp_path):
    ok, errs = CapabilityRegistry.verify_manifest(_repo(tmp_path, [_cap("CAP-A"), _cap("CAP-B")]))
    assert ok, errs


def test_md_missing_id_flagged(tmp_path):
    caps = [_cap("CAP-A"), _cap("CAP-B")]
    md = "**Counts:** 2 capabilities (2 operational, 0 mechanism verified)\n#### `CAP-A`\n- **Status:** `OPERATIONAL`\n"
    ok, errs = CapabilityRegistry.verify_manifest(_repo(tmp_path, caps, md=md))
    assert not ok and any("CAP-B" in e and "CAPABILITIES.md" in e for e in errs)


def test_md_count_mismatch_flagged(tmp_path):
    caps = [_cap("CAP-A")]
    md = "**Counts:** 9 capabilities (9 operational, 0 mechanism verified)\n#### `CAP-A`\n- **Status:** `OPERATIONAL`\n"
    ok, errs = CapabilityRegistry.verify_manifest(_repo(tmp_path, caps, md=md))
    assert not ok and any("CAPABILITIES.md claims 9" in e for e in errs)


def test_md_status_mismatch_flagged(tmp_path):
    caps = [_cap("CAP-A", "MECHANISM_VERIFIED")]
    md = ("**Counts:** 1 capabilities (0 operational, 1 mechanism verified)\n"
          "#### `CAP-A`\n- **Status:** `OPERATIONAL`\n")
    ok, errs = CapabilityRegistry.verify_manifest(_repo(tmp_path, caps, md=md))
    assert not ok and any("CAP-A" in e and "status" in e for e in errs)


def test_commands_not_run_by_default(tmp_path):
    marker = tmp_path / "ran"
    cmd = f"{sys.executable} -c \"open('{marker}','w')\""
    ok, errs = CapabilityRegistry.verify_manifest(_repo(tmp_path, [_cap("CAP-A", cmd=cmd)]))
    assert ok, errs
    assert not marker.exists()


def test_run_commands_pass_and_fail_reported(tmp_path):
    good = f"{sys.executable} -c \"raise SystemExit(0)\""
    bad = f"{sys.executable} -c \"raise SystemExit(3)\""
    root = _repo(tmp_path, [_cap("CAP-GOOD", cmd=good), _cap("CAP-BAD", cmd=bad)])
    ok, errs = CapabilityRegistry.verify_manifest(root, run_commands=True)
    assert not ok
    assert any("CAP-BAD" in e for e in errs) and not any("CAP-GOOD" in e for e in errs)


def test_run_commands_no_shell(tmp_path):
    marker = tmp_path / "pwned"
    cmd = f"true ; touch {marker}"
    root = _repo(tmp_path, [_cap("CAP-A", cmd=cmd)])
    CapabilityRegistry.verify_manifest(root, run_commands=True)
    assert not marker.exists()


def test_run_commands_timeout(tmp_path):
    cmd = f"{sys.executable} -c \"import time; time.sleep(30)\""
    root = _repo(tmp_path, [_cap("CAP-SLOW", cmd=cmd)])
    ok, errs = CapabilityRegistry.verify_manifest(root, run_commands=True, command_timeout=1)
    assert not ok and any("CAP-SLOW" in e and "timeout" in e.lower() for e in errs)


def test_only_operational_commands_run(tmp_path):
    bad = f"{sys.executable} -c \"raise SystemExit(1)\""
    root = _repo(tmp_path, [_cap("CAP-P", "MECHANISM_VERIFIED", cmd=bad)])
    ok, errs = CapabilityRegistry.verify_manifest(root, run_commands=True)
    assert ok, errs


def test_missing_executable_reported(tmp_path):
    root = _repo(tmp_path, [_cap("CAP-A", cmd="definitely-not-a-binary-xyz --x")])
    ok, errs = CapabilityRegistry.verify_manifest(root, run_commands=True)
    assert not ok and any("CAP-A" in e for e in errs)


def test_and_chain_runs_sequentially_without_shell(tmp_path):
    ok = f"{sys.executable} -c \"raise SystemExit(0)\""
    bad = f"{sys.executable} -c \"raise SystemExit(2)\""
    root = _repo(tmp_path, [_cap("CAP-A", cmd=f"{ok} && {ok}"), _cap("CAP-B", cmd=f"{ok} && {bad}")])
    ok_, errs = CapabilityRegistry.verify_manifest(root, run_commands=True)
    assert not ok_ and any("CAP-B" in e for e in errs) and not any("CAP-A" in e for e in errs)
