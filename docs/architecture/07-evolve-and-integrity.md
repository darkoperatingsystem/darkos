# 7. Evolve, the gate lock, and CI receipts

[← Architecture index](README.md)

`src/darkos/evolve/` answers one question: **what stops the factory from changing the rules it is judged by?** An autonomous system that can edit its own tests, gates or CI script can always pass them. Three mechanisms close that gap: the gate lock, the self-modification guard and signed CI receipts. A fourth, telemetry-driven policy adaptation, lets the factory tune itself within hard clamps. This page ties to [ADR-0002](../adr/0002-human-authority-and-autonomy-by-domain.md) (human authority) and Tenet 50 / Standard 51 (autonomy promotion).

## Gate lock (`evolve/gate_lock.py`)

`ImmutableGateLock` records the sha256 of every file that defines a gate, and later verifies that none has changed.

- **What is locked.** The files named in `ontology/normative/gate_set.json` (37 files), `ontology/shapes/*` and `*.shacl.ttl`, plus protected test paths. The pipeline adds the locked acceptance tests after phase 3 and the alignment files (`ALIGNMENT_GATE_PATHS`) when an anchor exists.
- **Manifest.** A `GateLockManifest` holds per-file hashes and a manifest digest. The digest can be sealed with HMAC-SHA256.
- **Verification** reports specific violations: `unexpected_gate_file`, `sha256_mismatch`, `hmac_mismatch`, `missing_hmac_seal` and `hmac_key_required`.
- **Path rules.** `is_immutable_gate_path` and `normalize_relative_path` reject traversal and symlink components, so a path cannot be disguised to escape the root.

Where it is enforced: the worktree writer refuses writes to immutable gate paths; the merger verifies the lock before and after each wave and resets the wave on a mismatch (page 2).

> **Limit.** Inside `ShipPipeline` the lock is captured with an HMAC key from `secrets.token_bytes(32)` that lives only in memory for the run. This stops a worker from altering gate files during the run (it cannot forge the seal), but it is not a persistent, externally anchored lock. The manifest is saved to disk only by `darkos evolve lock --output`. For a lock that survives the process, hold the key outside the repository (`DARKOS_GATE_LOCK_KEY`) and keep the saved manifest outside the agent's write reach.

## Self-modification guard (`evolve/self_mod_guard.py`)

`SelfModificationGuard` protects DarkOS when DarkOS is the *target* of a run (`is_self_target` recognises the DarkOS repository by marker files and by `name = "darkos"` in `pyproject.toml`).

| Check | When | Rejects |
|---|---|---|
| `validate_dag_for_self_mod` | Phase 2 | A plan whose tasks would write immutable gate files |
| `validate_proposed_writes` | Phase 4 | A worker write to an immutable gate path |
| `audit_branch_diff` | `darkos approve` | A branch that changes gate files. Reads `git diff --no-renames --raw -z`, fails closed on malformed output, and inspects committed symlinks (mode 120000) so a symlink cannot smuggle a write |

When a run targets any other repository the guard is inert and costs nothing.

## Signed CI receipts (`evolve/ci_receipt.py`)

The gap the first two mechanisms leave: they run *in the environment the agent controls*. A receipt moves the final judgement outside it. Full details: [`docs/CI_RECEIPTS.md`](../CI_RECEIPTS.md).

1. A **dedicated OS user** (the CI runner) holds an SSH signing key the agent's account cannot read.
2. The runner exports the branch's tree and runs the **target branch's** `scripts/local_ci.sh` (so the branch cannot weaken its own CI) in full mode.
3. If it passes, the runner signs a receipt `{commit, tree, local_ci_sha256, mode: "full", result: "passed"}` with `ssh-keygen -Y sign`, namespace `darkos-ci-receipt`, signer identity `darkos-ci`.
4. `darkos approve` computes the branch's tree hash and the target's `local_ci.sh` digest and verifies the receipt against a **signers file** the agent cannot edit. A receipt for a different tree, or for a different CI script, does not verify.

| Variable | Meaning |
|---|---|
| `DARKOS_RECEIPT_DIR` | Where receipts are written and read |
| `DARKOS_RECEIPT_SIGNERS` | The allowed-signers file |
| `DARKOS_REQUIRE_RECEIPT=1` | Require a receipt for any repository (always on for DarkOS itself) |
| `DARKOS_APPROVE_WITHOUT_RECEIPT=1` | Owner override; prints a warning |

No new dependency: signing and verification use `ssh-keygen`. **Trust rests on OS-level separation** between the agent's account and the CI user; the module cannot create that separation, and the documentation says so. On a single-user laptop with no separate CI user, receipts add no protection, and the human review step in `darkos approve` is the control.

## `darkos approve` in full

Order of checks (`commands/approve.py`): working tree clean; self-modification audit (DarkOS target only); CI receipt (required for DarkOS, opt-in otherwise); interactive confirmation or `--yes`; then `merge --ff-only` if the target has not moved, otherwise a clean `--no-ff` merge. There is no other command that merges a `factory/*` branch.

## Telemetry-driven adaptation

`evolve/telemetry_miner.py` reads past runs from `planning/telemetry_runs.jsonl`; `PolicyAdapter` proposes parameter changes and writes `planning/adaptive_policy.json`, which `ShipPipeline` loads at start. Every parameter is clamped:

| Parameter | Range |
|---|---|
| Ambiguity threshold | 0.10 to 0.35 |
| Worker concurrency | 1 to 8 |
| Target LOC per module | 120 to 250 |

The clamps mean adaptation can tighten or loosen a limit inside a pre-approved band but cannot remove it. The 250-line cap and the gate files themselves are never adapted.

## `darkos evolve`

Subcommands: `telemetry` (mine runs), `adapt` (propose policy), `ontology` and `standards` (check the normative sets), `lock` (capture a gate lock, `--output` to save it), `audit-selfmod` (run the branch-diff audit by hand).
