# CI receipts

A gate result counts only if the agent being judged could not have written it. `darkos approve` therefore refuses to merge a `factory/*` branch into DarkOS itself unless a signed receipt exists for that branch's exact tree.

## How it works

1. A dedicated OS user (the *CI user*) owns an SSH signing key. The factory's agents cannot read that key, and cannot write to the receipt directory or the signers file.
2. `scripts/ci_receipt.py issue <branch>` runs as the CI user. It exports the branch tree, replaces `scripts/local_ci.sh` with the copy on the target branch (default `main`), and runs the full gate. If it passes, it writes `<tree>.json` with a signature over `{commit, tree, local_ci_sha256, mode: full, result: passed}`.
3. `darkos approve` verifies the signature against the signers file, then checks that tree, result, mode and the target's `local_ci.sh` digest match.

A receipt for any other tree (including the same branch after one more commit) does not count.

## Setup (once, as an administrator)

```bash
sudo useradd --system --create-home darkos-ci
sudo -u darkos-ci ssh-keygen -t ed25519 -N '' -f ~darkos-ci/receipt_key
sudo install -d -o darkos-ci -m 755 /srv/darkos-receipts
echo "darkos-ci $(sudo cat ~darkos-ci/receipt_key.pub)" | sudo tee /srv/darkos-receipts.signers
sudo chown darkos-ci /srv/darkos-receipts.signers && sudo chmod 644 /srv/darkos-receipts.signers
```

The CI user needs read access to the repository, plus `uv` and the other tools `local_ci.sh` uses. Agents run as another user and see the directory and signers file read-only.

Where `darkos approve` runs, export:

```bash
export DARKOS_RECEIPT_DIR=/srv/darkos-receipts
export DARKOS_RECEIPT_SIGNERS=/srv/darkos-receipts.signers
```

## Use

```bash
sudo -u darkos-ci scripts/ci_receipt.py issue factory/x --key ~darkos-ci/receipt_key --receipt-dir /srv/darkos-receipts
scripts/ci_receipt.py check factory/x
darkos approve factory/x
```

## Settings

| Variable | Meaning |
|---|---|
| `DARKOS_RECEIPT_DIR`, `DARKOS_RECEIPT_SIGNERS` | Where receipts and the public signer live. Required when a receipt is required; otherwise `approve` refuses. |
| `DARKOS_REQUIRE_RECEIPT=1` | Require receipts in a repository that is not DarkOS itself. |
| `DARKOS_APPROVE_WITHOUT_RECEIPT=1` | Owner override. Prints a warning and merges anyway. Do not set it where agents choose the environment. |

## Limits

- The protection is the OS separation above. If an agent runs as the CI user or can write the signers file, a receipt means nothing.
- Receipts cover the branch tree. A merge into a diverged target (`--no-ff`) produces a tree nobody ran CI on; rebase the branch first.
- Only `approve` checks receipts. A direct `git merge` or `git push` by a user who can write `main` is not covered.
