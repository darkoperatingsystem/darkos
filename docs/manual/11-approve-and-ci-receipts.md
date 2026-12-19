# 11. Approving a branch, and CI receipts

[← Manual index](README.md) · Previous: [10. Reports and run directories](10-reports-and-run-dirs.md) · Next: [12. Command reference](12-command-reference.md)

A successful run ends on a branch, never on `main`. `darkos approve` is the one command that
moves a `factory/*` branch into your main branch, and it does so only after showing you what
it will merge and getting your confirmation. For repositories where an agent must not be able
to approve its own work, darkos can additionally require a **signed CI receipt**.

## Contents

- [The approval step](#the-approval-step)
- [Flags](#flags)
- [What approve checks](#what-approve-checks)
- [Exit codes and messages](#exit-codes-and-messages)
- [CI receipts](#ci-receipts)
- [Setting up receipts](#setting-up-receipts)
- [Receipt settings](#receipt-settings)
- [What receipts do not cover](#what-receipts-do-not-cover)

## The approval step

```bash
cd ~/darkos-projects/wordfreq
git log --oneline main..factory/M1-Phase-1     # read what will be merged
darkos approve --list --repo .                 # list factory/* branches
darkos approve --latest --repo .               # show the commits, ask, merge
```

```console
$ darkos approve --latest --repo .
Branch factory/M1-Phase-1 -> main
2c23d94 Implement b
Merge factory/M1-Phase-1 into main? [y/N] y
✅ Merged factory/M1-Phase-1 into main (2c23d94).
```

`approve` prints the branch, the commits that are not yet on the target, and, if the branch
touched `journal/`, the verdict lines from the journal entries. It then asks. Anything but
`y` or `yes` leaves everything untouched.

In scripts, pass `--yes`. Without a terminal and without `--yes` it prints
`⛔ Not confirmed (non-interactive; pass --yes to merge). Nothing merged.` and exits 2.

## Flags

| Flag | Meaning |
|---|---|
| `branch` (positional) | The `factory/*` branch to merge. |
| `--latest` | Use the most recently committed `factory/*` branch. |
| `--list` | Print `name`, short sha and subject of every `factory/*` branch, newest first. |
| `--target BRANCH` | Branch to merge into (default `main`). |
| `--yes`, `-y` | Confirm without prompting. |
| `--repo DIR` | Repository directory (default: the current directory). |

`approve` refuses any branch whose name does not start with `factory/`:
`❌ Refusing to merge non-factory branch 'main'.` (exit 2).

## What approve checks

In order, before it changes anything:

1. The directory is a git repository, and both the branch and the target exist.
2. You confirmed.
3. The working tree has no uncommitted changes to tracked files
   (`Working tree has uncommitted changes; refusing to merge.`).
4. If the repository is darkos itself, the **self-modification guard** audits the branch diff
   and refuses paths that agents may not change.
5. If a CI receipt is required, a valid one exists for this exact branch tree
   ([below](#ci-receipts)).

Then it merges. If the target has not moved, it is a fast-forward (`--ff-only`). If the
target has diverged, `approve` attempts a clean `--no-ff` merge and aborts it on conflict,
leaving the target unchanged: `❌ Merge refused (conflicts or non-ff); main unchanged.`
`approve` returns you to the branch you were on.

## Exit codes and messages

| Exit | When |
|---|---|
| `0` | Merged, or `--list` printed. |
| `1` | Not a git repository, no `factory/*` branch for `--latest`, a branch does not exist, dirty working tree, self-modification violation, a receipt is required but missing or invalid, or the merge was refused. |
| `2` | No branch given (`❌ Specify a branch, --latest, or --list.`), a non-`factory/` branch, or you did not confirm. |

## CI receipts

A gate result counts only if the agent being judged could not have written it. A **CI
receipt** is a small file, signed with an SSH key the agents cannot read, that says "the full
local CI gate passed on this exact tree". `darkos approve` then refuses to merge a branch
whose tree has no matching receipt.

When a receipt is required:

- **Always** when the repository you approve in is darkos itself.
- In any other repository when `DARKOS_REQUIRE_RECEIPT=1`.
- Never otherwise. For your own generated projects the default is the human confirmation
  alone.

How it works:

1. A dedicated OS user (the *CI user*) owns an SSH signing key. The agents run as a different
   user and cannot read the key, or write to the receipt directory or the signers file.
2. `scripts/ci_receipt.py issue <branch>`, run as the CI user, exports the branch tree,
   replaces `scripts/local_ci.sh` with the copy on the target branch, and runs the full gate.
   If it passes, it writes `<tree>.json` with a signature over the commit, the tree, the
   digest of `local_ci.sh`, mode `full` and result `passed`.
3. `darkos approve` verifies the signature against the signers file, then checks that tree,
   result, mode and the target's `local_ci.sh` digest all match.

A receipt for any other tree, including the same branch after one more commit, does not
count.

## Setting up receipts

Once, as an administrator:

```bash
sudo useradd --system --create-home darkos-ci
sudo -u darkos-ci ssh-keygen -t ed25519 -N '' -f ~darkos-ci/receipt_key
sudo install -d -o darkos-ci -m 755 /srv/darkos-receipts
echo "darkos-ci $(sudo cat ~darkos-ci/receipt_key.pub)" | sudo tee /srv/darkos-receipts.signers
sudo chown darkos-ci /srv/darkos-receipts.signers && sudo chmod 644 /srv/darkos-receipts.signers
```

The CI user needs read access to the repository, plus `uv` and whatever else
`scripts/local_ci.sh` uses. The agents' user sees the directory and the signers file
read-only. Where `darkos approve` runs, export:

```bash
export DARKOS_RECEIPT_DIR=/srv/darkos-receipts
export DARKOS_RECEIPT_SIGNERS=/srv/darkos-receipts.signers
```

Use, from a darkos source checkout (`scripts/ci_receipt.py` lives in the repository):

```bash
sudo -u darkos-ci scripts/ci_receipt.py issue factory/x --key ~darkos-ci/receipt_key --receipt-dir /srv/darkos-receipts
scripts/ci_receipt.py check factory/x
darkos approve factory/x
```

`bootstrap` reports whether the two receipt variables are set (the `ci-receipts` line,
a warning rather than a failure, [chapter 2](02-install-and-bootstrap.md)).

When a receipt is required but the variables are not set, `approve` stops:

```console
$ DARKOS_REQUIRE_RECEIPT=1 darkos approve factory/x --repo . --yes
Branch factory/x -> main
b93d63c c
❌ CI receipts are required but not configured (set DARKOS_RECEIPT_DIR and DARKOS_RECEIPT_SIGNERS).
$ echo $?
1
```

## Receipt settings

| Variable | Meaning |
|---|---|
| `DARKOS_RECEIPT_DIR`, `DARKOS_RECEIPT_SIGNERS` | Where receipts and the public signer file live. Required whenever a receipt is required; otherwise `approve` refuses. |
| `DARKOS_REQUIRE_RECEIPT=1` | Require receipts in a repository that is not darkos itself. |
| `DARKOS_APPROVE_WITHOUT_RECEIPT=1` | Owner override: prints a warning and merges anyway. Do not set it where agents choose the environment. |

## What receipts do not cover

- The protection is the **OS separation** above. If an agent runs as the CI user, or can
  write the signers file, a receipt means nothing.
- Receipts cover the branch tree. A merge into a diverged target (`--no-ff`) produces a
  tree nobody ran CI on; rebase the branch first.
- Only `approve` checks receipts. A direct `git merge` or `git push` by someone who can write
  `main` is not covered.

The mechanism's own reference is [CI receipts](../CI_RECEIPTS.md). Why approval is a human
gate: see the architecture note in
[the pipeline documentation](../architecture/02-pipeline.md#after-the-pipeline).
