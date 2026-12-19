"""Evidence grades for capabilities (uplift PLAN 0.3, Tenet 7, SC-08).

A capability may be OPERATIONAL only at E2 or better, with an evidence record
that exists, and only if its own proof command passes. Status labels outside the
vocabulary are rejected. Commands that need native binaries or the network run
only when that requirement is allowed.
"""

import json
import sys
from pathlib import Path

from darkos.control.capabilities import CapabilityRegistry

REPO_ROOT = Path(__file__).resolve().parent.parent


def _cap(cid, status="OPERATIONAL", grade="E2", ref="docs/run.md", cmd="", **extra):
    c = {"id": cid, "name": cid, "category": "X", "status": status, "description": "d",
         "entrypoints": {"cli": "darkos x"}, "verification_command": cmd,
         "evidence_grade": grade, "evidence_ref": ref}
    c.update(extra)
    return c


def _repo(tmp_path, caps):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "run.md").write_text("# a real run\n")
    counts = {s: sum(c["status"] == s for c in caps) for s in ("OPERATIONAL", "MECHANISM_VERIFIED")}
    data = {"capability_schema_version": 3,
            "summary": {"total_capabilities": len(caps), "operational": counts["OPERATIONAL"],
                        "mechanism_verified": counts["MECHANISM_VERIFIED"]},
            "capabilities": caps}
    (tmp_path / "docs" / "capabilities.json").write_text(json.dumps(data))
    body = "".join(f"#### `{c['id']}`: n\n- **Status:** `{c['status']}`\n\n" for c in caps)
    (tmp_path / "docs" / "CAPABILITIES.md").write_text(f"# M\n\n{body}")
    return tmp_path


def _fail_cmd() -> str:
    return f"{sys.executable} -c \"raise SystemExit(1)\""


def test_operational_with_failing_proof_command_fails_verification(tmp_path):
    ok, errs = CapabilityRegistry.verify_manifest(_repo(tmp_path, [_cap("CAP-A", cmd=_fail_cmd())]), run_commands=True)
    assert not ok and any("CAP-A" in e and "failed" in e for e in errs)


def test_unresolvable_api_entrypoint_fails_without_running_commands(tmp_path):
    cap = _cap("CAP-A", entrypoints={"api": "darkos.control.capabilities.NoSuchThing"})
    ok, errs = CapabilityRegistry.verify_manifest(_repo(tmp_path, [cap]))
    assert not ok and any("does not resolve" in e for e in errs)


def test_operational_requires_e2_or_better(tmp_path):
    ok, errs = CapabilityRegistry.verify_manifest(_repo(tmp_path, [_cap("CAP-A", grade="E1")]))
    assert not ok and any("CAP-A" in e and "E2" in e for e in errs)


def test_e2_evidence_ref_must_exist(tmp_path):
    ok, errs = CapabilityRegistry.verify_manifest(_repo(tmp_path, [_cap("CAP-A", ref="journal/missing.md")]))
    assert not ok and any("evidence_ref" in e and "missing.md" in e for e in errs)


def test_status_vocabulary_is_closed(tmp_path):
    ok, errs = CapabilityRegistry.verify_manifest(_repo(tmp_path, [_cap("CAP-A", status="PRODUCTION_READY")]))
    assert not ok and any("PRODUCTION_READY" in e for e in errs)


def test_grade_must_be_e0_to_e3(tmp_path):
    ok, errs = CapabilityRegistry.verify_manifest(_repo(tmp_path, [_cap("CAP-A", status="MECHANISM_VERIFIED", grade="A")]))
    assert not ok and any("evidence_grade" in e for e in errs)


def test_mechanism_verified_is_e1_and_simulation_is_allowed(tmp_path):
    caps = [_cap("CAP-A", status="MECHANISM_VERIFIED", grade="E1", ref="pytest test/x.py"),
            _cap("CAP-B", status="SIMULATION", grade="E1", ref="pytest test/y.py"),
            _cap("CAP-C", status="WITHDRAWN", grade="E1", ref="")]
    ok, errs = CapabilityRegistry.verify_manifest(_repo(tmp_path, caps))
    assert ok, errs


def test_requires_native_is_skipped_unless_allowed(tmp_path):
    cap = _cap("CAP-A", cmd=_fail_cmd(), requires=["native"])
    root = _repo(tmp_path, [cap])
    ok, errs = CapabilityRegistry.verify_manifest(root, run_commands=True)
    assert ok, errs
    ok, errs = CapabilityRegistry.verify_manifest(root, run_commands=True, allow_requires={"native"})
    assert not ok and any("CAP-A" in e for e in errs)


def test_unknown_requirement_is_rejected(tmp_path):
    ok, errs = CapabilityRegistry.verify_manifest(_repo(tmp_path, [_cap("CAP-A", requires=["gpu"])]))
    assert not ok and any("requires" in e for e in errs)


def test_v2_manifests_without_grades_still_verify(tmp_path):
    (tmp_path / "docs").mkdir()
    cap = {"id": "CAP-A", "name": "a", "category": "X", "status": "OPERATIONAL", "description": "d",
           "entrypoints": {"cli": "x"}}
    (tmp_path / "docs" / "capabilities.json").write_text(json.dumps({"capabilities": [cap]}))
    (tmp_path / "docs" / "CAPABILITIES.md").write_text("#### `CAP-A`: a\n- **Status:** `OPERATIONAL`\n")
    ok, errs = CapabilityRegistry.verify_manifest(tmp_path)
    assert ok, errs


def test_darkos_manifest_has_grades_for_every_capability():
    data = json.loads((REPO_ROOT / "docs" / "capabilities.json").read_text(encoding="utf-8"))
    assert data.get("capability_schema_version") == 3
    missing = [c["id"] for c in data["capabilities"] if c.get("evidence_grade") not in ("E0", "E1", "E2", "E3")]
    assert not missing
