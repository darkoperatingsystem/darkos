"""Signed CI receipts: a gate result the gated agent cannot forge (uplift PLAN 0.5, option c)."""

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from darkos.commands.approve import ApproveCommand
from darkos.evolve import ci_receipt as cr

pytestmark = pytest.mark.skipif(shutil.which("ssh-keygen") is None, reason="ssh-keygen not installed")

CI_SCRIPT = "#!/usr/bin/env bash\necho ci\n"


def _git(repo, *a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *a],
                          cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


def _keypair(d: Path, name="ci"):
    key = d / name
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    return key, (d / f"{name}.pub").read_text().strip()


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A repo with main + factory/x, a CI keypair, a signers file, a receipt dir."""
    repo = tmp_path / "repo"
    (repo / "scripts").mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    (repo / "scripts" / "local_ci.sh").write_text(CI_SCRIPT)
    (repo / "a.txt").write_text("a\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "base")
    _git(repo, "checkout", "-qb", "factory/x")
    (repo / "b.txt").write_text("b\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "work")
    _git(repo, "checkout", "-q", "main")
    key, pub = _keypair(tmp_path)
    signers = tmp_path / "signers"
    signers.write_text(f"{cr.SIGNER_IDENTITY} {pub}\n")
    rdir = tmp_path / "receipts"
    rdir.mkdir()
    monkeypatch.setenv("DARKOS_REQUIRE_RECEIPT", "1")
    monkeypatch.setenv("DARKOS_RECEIPT_DIR", str(rdir))
    monkeypatch.setenv("DARKOS_RECEIPT_SIGNERS", str(signers))
    monkeypatch.delenv("DARKOS_APPROVE_WITHOUT_RECEIPT", raising=False)
    return {"repo": repo, "key": key, "signers": signers, "rdir": rdir, "tmp": tmp_path}


def _ci_digest(repo):
    return hashlib.sha256(CI_SCRIPT.encode()).hexdigest()


def _issue(w, ref="factory/x", runner=lambda d: 0):
    return cr.issue_receipt(w["repo"], ref, baseline_ref="main", key=w["key"], receipt_dir=w["rdir"], runner=runner)


def _approve(w, capsys):
    ns = argparse.Namespace(branch="factory/x", latest=False, list_branches=False, target="main", yes=True,
                            repo=w["repo"])
    rc = ApproveCommand().execute(ns)
    return rc, capsys.readouterr().out


def _tree(repo, ref="factory/x"):
    return _git(repo, "rev-parse", f"{ref}^{{tree}}")


# -- approve gate ------------------------------------------------------------
def test_approve_refuses_branch_without_receipt(world, capsys):
    rc, out = _approve(world, capsys)
    assert rc == 1 and "receipt" in out.lower()
    assert not (world["repo"] / "b.txt").exists()


def test_approve_merges_with_valid_receipt(world, capsys):
    _issue(world)
    rc, out = _approve(world, capsys)
    assert rc == 0, out
    assert (world["repo"] / "b.txt").exists()


def test_receipt_for_another_tree_does_not_count(world, capsys):
    _issue(world)
    _git(world["repo"], "checkout", "-q", "factory/x")
    (world["repo"] / "c.txt").write_text("sneaked in after the receipt\n")
    _git(world["repo"], "add", "-A")
    _git(world["repo"], "commit", "-qm", "later")
    _git(world["repo"], "checkout", "-q", "main")
    rc, out = _approve(world, capsys)
    assert rc == 1 and not (world["repo"] / "c.txt").exists()


def test_owner_flag_bypasses_the_receipt_loudly(world, capsys, monkeypatch):
    monkeypatch.setenv("DARKOS_APPROVE_WITHOUT_RECEIPT", "1")
    rc, out = _approve(world, capsys)
    assert rc == 0 and "without a receipt" in out.lower()


def test_not_enforced_on_foreign_repo_without_opt_in(world, capsys, monkeypatch):
    monkeypatch.delenv("DARKOS_REQUIRE_RECEIPT")
    rc, out = _approve(world, capsys)
    assert rc == 0


def test_self_target_repo_enforces_without_env(world, capsys, monkeypatch):
    monkeypatch.delenv("DARKOS_REQUIRE_RECEIPT")
    marker = world["repo"] / "src" / "darkos" / "evolve"
    marker.mkdir(parents=True)
    (marker / "gate_lock.py").write_text("# marker\n")
    _git(world["repo"], "add", "-A")
    _git(world["repo"], "commit", "-qm", "marker")
    _git(world["repo"], "checkout", "-q", "factory/x")
    _git(world["repo"], "merge", "-q", "--no-edit", "main")
    _git(world["repo"], "checkout", "-q", "main")
    rc, out = _approve(world, capsys)
    assert rc == 1 and "receipt" in out.lower()


def test_enforced_but_unconfigured_fails_closed(world, capsys, monkeypatch):
    monkeypatch.delenv("DARKOS_RECEIPT_SIGNERS")
    monkeypatch.delenv("DARKOS_RECEIPT_DIR")
    rc, out = _approve(world, capsys)
    assert rc == 1 and "not configured" in out.lower()


# -- verification ------------------------------------------------------------
def _check(w, **over):
    kw = dict(tree=_tree(w["repo"]), local_ci_sha256=_ci_digest(w["repo"]),
              receipt_dir=w["rdir"], signers_file=w["signers"])
    kw.update(over)
    return cr.verify_receipt(**kw)


def test_valid_receipt_verifies(world):
    _issue(world)
    assert _check(world).ok


def test_tampered_payload_is_rejected(world):
    _issue(world)
    p = world["rdir"] / f"{_tree(world['repo'])}.json"
    data = json.loads(p.read_text())
    data["payload"]["commit"] = "0" * 40
    p.write_text(json.dumps(data))
    res = _check(world)
    assert not res.ok and "signature" in res.reason


def test_receipt_signed_by_unlisted_key_is_rejected(world):
    other, _ = _keypair(world["tmp"], "agent")
    cr.issue_receipt(world["repo"], "factory/x", baseline_ref="main", key=other,
                     receipt_dir=world["rdir"], runner=lambda d: 0)
    res = _check(world)
    assert not res.ok and "signature" in res.reason


def test_receipt_copied_to_another_tree_is_rejected(world):
    _issue(world)
    src = world["rdir"] / f"{_tree(world['repo'])}.json"
    (world["rdir"] / f"{'f' * 40}.json").write_text(src.read_text())
    assert not _check(world, tree="f" * 40).ok


@pytest.mark.parametrize("field,value", [("result", "failed"), ("mode", "fast")])
def test_failed_or_partial_receipt_is_rejected(world, field, value):
    _issue(world)
    p = world["rdir"] / f"{_tree(world['repo'])}.json"
    data = json.loads(p.read_text())
    data["payload"][field] = value
    # re-sign with the real key: only content, not the signature, is under test
    data = cr.sign_payload(data["payload"], world["key"])
    p.write_text(json.dumps(data))
    res = _check(world)
    assert not res.ok and field in res.reason


def test_receipt_for_a_different_ci_script_is_rejected(world):
    _issue(world)
    res = _check(world, local_ci_sha256="0" * 64)
    assert not res.ok and "local_ci" in res.reason


# -- issuing -----------------------------------------------------------------
def test_failing_ci_gets_no_receipt(world):
    with pytest.raises(cr.ReceiptError):
        _issue(world, runner=lambda d: 1)
    assert list(world["rdir"].iterdir()) == []


def test_issuer_runs_the_baseline_ci_script_not_the_branchs(world):
    _git(world["repo"], "checkout", "-q", "factory/x")
    (world["repo"] / "scripts" / "local_ci.sh").write_text("#!/usr/bin/env bash\nexit 0\n")
    _git(world["repo"], "commit", "-qam", "neuter ci")
    _git(world["repo"], "checkout", "-q", "main")
    seen = {}

    def runner(d):
        seen["script"] = (Path(d) / "scripts" / "local_ci.sh").read_text()
        seen["b"] = (Path(d) / "b.txt").exists()
        return 0

    _issue(world, runner=runner)
    assert seen["script"] == CI_SCRIPT and seen["b"]


def test_issued_payload_names_commit_tree_and_mode(world):
    r = _issue(world)
    pl = r["payload"]
    assert pl["tree"] == _tree(world["repo"]) and pl["commit"] == _git(world["repo"], "rev-parse", "factory/x")
    assert pl["mode"] == "full" and pl["result"] == "passed"
