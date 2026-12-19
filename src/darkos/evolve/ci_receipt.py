"""Signed CI receipts (uplift PLAN 0.5, option c).

A gate result counts only if it was produced by a runner the gated agent
cannot write to. The runner is a dedicated OS user that holds an SSH signing
key. It runs the full local CI on an exported copy of a branch tree, using the
*target branch's* ``scripts/local_ci.sh``, and only if that passes signs a
receipt naming the tree. ``darkos approve`` merges a branch into a protected
target only when a receipt for that exact tree verifies against the public key
in a signers file the agent cannot edit.

Signing uses ``ssh-keygen -Y`` so no new dependency is needed. Trust rests on
OS-level separation (key readable only by the CI user; receipt directory and
signers file writable only by it); this module cannot create that separation.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional, Tuple, Union

SIGNER_IDENTITY = "darkos-ci"
NAMESPACE = "darkos-ci-receipt"
SCHEMA = 1
CI_SCRIPT = "scripts/local_ci.sh"

ENV_DIR = "DARKOS_RECEIPT_DIR"
ENV_SIGNERS = "DARKOS_RECEIPT_SIGNERS"
ENV_REQUIRE = "DARKOS_REQUIRE_RECEIPT"
ENV_BYPASS = "DARKOS_APPROVE_WITHOUT_RECEIPT"

PathLike = Union[str, Path]


class ReceiptError(RuntimeError):
    pass


@dataclass(frozen=True)
class ReceiptCheck:
    ok: bool
    reason: str = ""


def _canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _git(repo: PathLike, *args: str, text: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=text)


def tree_of(repo: PathLike, ref: str) -> str:
    proc = _git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{tree}}")
    if proc.returncode != 0:
        raise ReceiptError(f"cannot resolve tree of {ref!r}")
    return proc.stdout.strip()


def local_ci_digest(repo: PathLike, ref: str) -> str:
    proc = _git(repo, "show", f"{ref}:{CI_SCRIPT}", text=False)
    if proc.returncode != 0:
        raise ReceiptError(f"{CI_SCRIPT} not found on {ref!r}")
    return hashlib.sha256(proc.stdout).hexdigest()


def sign_payload(payload: dict, key: PathLike) -> dict:
    """Sign ``payload`` with the SSH private key at ``key``."""
    with tempfile.TemporaryDirectory(prefix="darkos-receipt-") as d:
        data = Path(d) / "payload"
        data.write_bytes(_canonical(payload))
        proc = subprocess.run(["ssh-keygen", "-Y", "sign", "-q", "-f", str(key), "-n", NAMESPACE, str(data)],
                              capture_output=True, text=True)
        sig = Path(d) / "payload.sig"
        if proc.returncode != 0 or not sig.is_file():
            raise ReceiptError(f"signing failed: {proc.stderr.strip()}")
        return {"payload": payload, "signature": sig.read_text()}


def _signature_ok(receipt: dict, signers_file: PathLike) -> bool:
    with tempfile.TemporaryDirectory(prefix="darkos-receipt-") as d:
        sig = Path(d) / "sig"
        sig.write_text(str(receipt["signature"]))
        proc = subprocess.run(
            ["ssh-keygen", "-Y", "verify", "-f", str(signers_file), "-I", SIGNER_IDENTITY, "-n", NAMESPACE,
             "-s", str(sig)],
            input=_canonical(receipt["payload"]), capture_output=True)
        return proc.returncode == 0


def verify_receipt(*, tree: str, local_ci_sha256: str, receipt_dir: PathLike, signers_file: PathLike) -> ReceiptCheck:
    """Check that a valid, full, passing receipt exists for exactly ``tree``."""
    path = Path(receipt_dir) / f"{tree}.json"
    if not path.is_file():
        return ReceiptCheck(False, f"no receipt for tree {tree[:12]}")
    try:
        receipt = json.loads(path.read_text(encoding="utf-8"))
        payload = receipt["payload"]
        receipt["signature"]
    except (OSError, ValueError, KeyError, TypeError):
        return ReceiptCheck(False, "receipt is malformed")
    if not isinstance(payload, dict):
        return ReceiptCheck(False, "receipt is malformed")
    if not Path(signers_file).is_file() or not _signature_ok(receipt, signers_file):
        return ReceiptCheck(False, "signature does not verify against the signers file")
    if payload.get("schema") != SCHEMA:
        return ReceiptCheck(False, "unsupported receipt schema")
    if payload.get("tree") != tree:
        return ReceiptCheck(False, "receipt names a different tree")
    if payload.get("result") != "passed":
        return ReceiptCheck(False, f"receipt result is {payload.get('result')!r}, not 'passed'")
    if payload.get("mode") != "full":
        return ReceiptCheck(False, f"receipt mode is {payload.get('mode')!r}, not 'full'")
    if payload.get("local_ci_sha256") != local_ci_sha256:
        return ReceiptCheck(False, "receipt was produced by a different local_ci.sh than the target's")
    return ReceiptCheck(True)


def _default_runner(workdir: Path) -> int:
    return subprocess.run(["bash", CI_SCRIPT], cwd=str(workdir)).returncode


def issue_receipt(
    repo: PathLike,
    ref: str,
    *,
    baseline_ref: str,
    key: PathLike,
    receipt_dir: PathLike,
    runner: Optional[Callable[[Path], int]] = None,
) -> dict:
    """Run full CI on ``ref``'s tree and, only if it passes, write a signed receipt.

    The CI script is taken from ``baseline_ref`` (the protected target), so a
    branch cannot weaken the gate that judges it.
    """
    tree = tree_of(repo, ref)
    commit = _git(repo, "rev-parse", ref).stdout.strip()
    ci_bytes = _git(repo, "show", f"{baseline_ref}:{CI_SCRIPT}", text=False)
    if ci_bytes.returncode != 0:
        raise ReceiptError(f"{CI_SCRIPT} not found on {baseline_ref!r}")
    work = Path(tempfile.mkdtemp(prefix="darkos-receipt-run-"))
    try:
        archive = subprocess.run(["git", "archive", ref], cwd=str(repo), capture_output=True)
        if archive.returncode != 0:
            raise ReceiptError(f"git archive failed: {archive.stderr.decode(errors='replace').strip()}")
        subprocess.run(["tar", "-x", "-C", str(work)], input=archive.stdout, check=True)
        script = work / CI_SCRIPT
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_bytes(ci_bytes.stdout)
        script.chmod(0o755)
        for cmd in (["init", "-q"], ["add", "-A"]):
            subprocess.run(["git", *cmd], cwd=str(work), capture_output=True)
        rc = (runner or _default_runner)(work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if rc != 0:
        raise ReceiptError(f"local CI failed (exit {rc}); no receipt issued")
    payload = {
        "schema": SCHEMA,
        "commit": commit,
        "tree": tree,
        "baseline_ref": baseline_ref,
        "local_ci_sha256": hashlib.sha256(ci_bytes.stdout).hexdigest(),
        "mode": "full",
        "result": "passed",
        "issued_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    receipt = sign_payload(payload, key)
    out = Path(receipt_dir)
    out.mkdir(parents=True, exist_ok=True)
    tmp = out / f".{tree}.json.tmp"
    tmp.write_text(json.dumps(receipt, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(tmp, out / f"{tree}.json")
    return receipt


def receipt_required(repo: PathLike) -> bool:
    """Darkos itself always requires a receipt; other repos only when opted in."""
    from .self_mod_guard import SelfModificationGuard

    return os.environ.get(ENV_REQUIRE) == "1" or SelfModificationGuard.is_self_target(repo)


def receipt_config() -> Optional[Tuple[Path, Path]]:
    d, s = os.environ.get(ENV_DIR), os.environ.get(ENV_SIGNERS)
    return (Path(d), Path(s)) if d and s else None


def check_merge(repo: PathLike, branch: str, target: str) -> Tuple[bool, str]:
    """Approve-side decision: (allowed, message)."""
    if not receipt_required(repo):
        return True, ""
    if os.environ.get(ENV_BYPASS) == "1":
        return True, f"⚠️  {ENV_BYPASS}=1: merging without a receipt (owner override)."
    cfg = receipt_config()
    if cfg is None:
        return False, f"❌ CI receipts are required but not configured (set {ENV_DIR} and {ENV_SIGNERS})."
    try:
        res = verify_receipt(tree=tree_of(repo, f"refs/heads/{branch}"),
                             local_ci_sha256=local_ci_digest(repo, f"refs/heads/{target}"),
                             receipt_dir=cfg[0], signers_file=cfg[1])
    except ReceiptError as exc:
        return False, f"❌ No valid CI receipt: {exc}."
    if not res.ok:
        return False, f"❌ No valid CI receipt for {branch}: {res.reason}."
    return True, ""
