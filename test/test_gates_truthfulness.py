"""P0-5: gates must check truth (entrypoints resolve, counts match), not mere presence."""

import json
from pathlib import Path

from darkos.control.capabilities import CapabilityRegistry
from darkos.control.image import UpdateClient

ROOT = Path(__file__).resolve().parent.parent


def _make_repo(tmp_path, caps, summary=None, readme=""):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "CAPABILITIES.md").write_text("# caps\n\n#### `CAP-X`\n- **Status:** `OPERATIONAL`\n")
    ops = sum(1 for c in caps if c["status"] == "OPERATIONAL")
    summary = summary or {"total_capabilities": len(caps), "operational": ops,
                          "mechanism_verified": len(caps) - ops}
    (docs / "capabilities.json").write_text(json.dumps({"summary": summary, "capabilities": caps}))
    (tmp_path / "README.md").write_text(readme)
    return tmp_path


def _cap(**ep):
    return {"id": "CAP-X", "name": "x", "category": "c", "status": "OPERATIONAL",
            "description": "d", "entrypoints": ep}


def test_missing_api_entrypoint_fails(tmp_path):
    repo = _make_repo(tmp_path, [_cap(api="darkos.control.image.UpdateClient.no_such_method")])
    ok, errors = CapabilityRegistry.verify_manifest(repo)
    assert not ok and any("no_such_method" in e for e in errors)


def test_missing_script_entrypoint_fails(tmp_path):
    repo = _make_repo(tmp_path, [_cap(script="scripts/does_not_exist.sh")])
    ok, errors = CapabilityRegistry.verify_manifest(repo)
    assert not ok and any("does_not_exist.sh" in e for e in errors)


def test_summary_count_mismatch_fails(tmp_path):
    caps = [_cap(api="darkos.control.image.UpdateClient.sync_updates")]
    repo = _make_repo(tmp_path, caps, summary={"total_capabilities": 5, "operational": 5,
                                               "mechanism_verified": 0})
    ok, errors = CapabilityRegistry.verify_manifest(repo)
    assert not ok and any("total_capabilities" in e for e in errors)


def test_readme_count_mismatch_fails(tmp_path):
    caps = [_cap(api="darkos.control.image.UpdateClient.sync_updates")]
    repo = _make_repo(tmp_path, caps, readme="Full catalog of all 46 DarkOS capabilities (44 operational, 2 mechanism verified).")
    ok, errors = CapabilityRegistry.verify_manifest(repo)
    assert not ok and any("README" in e for e in errors)


def test_valid_repo_passes(tmp_path):
    caps = [_cap(api="darkos.control.image.UpdateClient.sync_updates")]
    repo = _make_repo(tmp_path, caps, readme="all 1 DarkOS capabilities (1 operational, 0 mechanism verified)")
    ok, errors = CapabilityRegistry.verify_manifest(repo)
    assert ok, errors


def test_real_manifest_is_truthful():
    ok, errors = CapabilityRegistry.verify_manifest(ROOT)
    assert ok, errors


def test_sync_updates_actually_works(tmp_path):
    target = tmp_path / "node"
    target.mkdir()
    res = UpdateClient.sync_updates(target_path=target, factory_dir=ROOT)
    assert "unexpected keyword" not in res.message, res.message
    assert res.success, res.message
