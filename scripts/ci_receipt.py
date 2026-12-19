#!/usr/bin/env python3
"""Issue or check a signed CI receipt (uplift PLAN 0.5).

Run ``issue`` only as the dedicated CI user that owns the signing key:

    scripts/ci_receipt.py issue factory/x --key ~/.darkos-ci/id_ed25519 --receipt-dir /srv/darkos-receipts
    scripts/ci_receipt.py check factory/x

``check`` reads DARKOS_RECEIPT_DIR and DARKOS_RECEIPT_SIGNERS (or --receipt-dir / --signers).
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from darkos.evolve import ci_receipt as cr  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("issue", "check"):
        p = sub.add_parser(name)
        p.add_argument("ref", help="branch or ref whose tree is judged")
        p.add_argument("--repo", type=Path, default=Path.cwd())
        p.add_argument("--baseline", default="main", help="protected branch whose local_ci.sh is the gate")
        p.add_argument("--receipt-dir", type=Path, default=None)
        if name == "issue":
            p.add_argument("--key", type=Path, required=True)
        else:
            p.add_argument("--signers", type=Path, default=None)
    a = ap.parse_args(argv)
    cfg = cr.receipt_config()
    rdir = a.receipt_dir or (cfg[0] if cfg else None)
    if rdir is None:
        print(f"error: pass --receipt-dir or set {cr.ENV_DIR}", file=sys.stderr)
        return 2
    try:
        if a.cmd == "issue":
            r = cr.issue_receipt(a.repo, a.ref, baseline_ref=a.baseline, key=a.key, receipt_dir=rdir)
            print(f"receipt issued for tree {r['payload']['tree']}")
            return 0
        signers = a.signers or (cfg[1] if cfg else None)
        if signers is None:
            print(f"error: pass --signers or set {cr.ENV_SIGNERS}", file=sys.stderr)
            return 2
        res = cr.verify_receipt(tree=cr.tree_of(a.repo, a.ref),
                                local_ci_sha256=cr.local_ci_digest(a.repo, a.baseline),
                                receipt_dir=rdir, signers_file=signers)
    except cr.ReceiptError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print("receipt valid" if res.ok else f"receipt INVALID: {res.reason}")
    return 0 if res.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
