# 9. Data model and file formats

[← Architecture index](README.md)

DarkOS keeps all state in files. Hash chains and canonical JSON (`sort_keys`, compact separators, UTF-8) make most of them tamper-evident. This page is a reference; the code that defines each format is named in its heading.

## TaskDAG (`control/planner_dag.py`)

```
TaskDAG
  spec_hash   sha256 of the canonical spec payload
  plan_rev    1 for the planner's plan, incremented by every amendment or steer
  parent_rev  revision this one amends (null for rev 1)
  reason      why this revision exists
  nodes       { task_id -> TaskNode }

TaskNode
  task_id, title
  acceptance_criteria_refs  [int]   indices into the spec's criteria
  owned_files               {path}  the only files this task may write
  read_only_files           {path}
  depends_on                [task_id]
  estimated_loc             int (default 120)
  req_ids                   [REQ-NNN]
  decomp_depth              how many times this lineage was split
  constraints               [text]  operator steers bound to its REQs
```

Waves are computed with Kahn's algorithm. `validate_disjoint_waves` requires that tasks in one wave have disjoint `owned_files`.

## Intent anchor: `planning/intent_anchor.json` (`control/intent_anchor.py`)

A frozen JSON object, schema `version` `"1.0"`:

| Field | Meaning |
|---|---|
| `anchor_id` | `anc-` plus the first 16 hex chars of `anchor_sha256` |
| `anchor_sha256` | sha256 of the canonical JSON of all other fields except the excluded hash keys |
| `hmac_sha256` | optional; keyed with `DARKOS_ANCHOR_HMAC_KEY` or `DARKOS_GATE_LOCK_KEY` |
| `milestone`, `phase`, `domain` | where in the plan this intent sits |
| `source_intent_sha`, `spec_hash`, `darkir_sha256` | hashes of the intent text, the spec and its DarkIR form |
| `requirements` | list of `RequirementClause`, ids `REQ-NNN` |
| `non_goals` | list of `NonGoalClause`, ids `NG-NNN` |
| `target_paths` | normalised relative paths the run may touch |
| `smt_verified`, `ambiguity_score` | spec-gate results |
| `created_at`, `intent_id` | provenance |

## Red-thread ledger: `planning/red_thread.jsonl` (`control/red_thread.py`)

One JSON object per line, canonical form, fsynced:

```json
{"seq": 3, "timestamp": "2026-12-01T10:00:00+00:00", "run_id": "...", "anchor_id": "anc-...",
 "spec_hash": "...", "stage": "worktree_wave", "status": "aligned",
 "req_ids": ["REQ-001"], "target_paths": ["src/x.py"],
 "artifact_hashes": {"...": "..."}, "metrics": {},
 "prev_event_sha256": "<previous event_sha256, or 64 zeros for seq 0>",
 "event_sha256": "<sha256 of this body>"}
```

`verify_chain(expected_tip)` checks `seq` continuity, each `prev_event_sha256` and each recomputed `event_sha256`. A malformed or torn line is reported, never truncated; appends to a corrupt ledger raise.

## Test lock

Two parts:

- `TestLockManifest(hashes, red_failed_count, red_command, req_coverage)` (`control/test_synth.py`): per-file sha256 of the acceptance tests, the number of genuine failures in the red baseline, the exact command, and `{REQ: (test selectors)}`. It exists **in memory** during a run.
- The persistent record is a git commit with the message "Lock acceptance tests (Phase 3 red baseline)" and `state["test_lock_hashes"]`. The gate lock then covers those files (page 7).

## Gate lock manifest (`evolve/gate_lock.py`)

`GateLockManifest`: version, repository root, `{relative path: sha256}`, manifest digest, optional HMAC seal. Saved only by `darkos evolve lock --output PATH`; JSON.

## Run directory (`steer/run.py`)

`events.jsonl`: `{"seq": n, "ts": "...", "kind": "...", "actor": "...", "payload": {...}}`. Kinds emitted in code include `draft`, `review`, `spec_gate`, `planner_dag`, `test_synth`, `worktree_swarm`, `release_packager`, `dependency_discovered`, `plan_amend`, `plan_graph`, `task_invalidated`, `steer`, `steer_rejected`, `paused`, `resumed`, `llm_call_start`, `llm_call_progress`, `llm_call_end` and `run_finished`.

`steer.jsonl`: `{"seq": n, "ts": "...", "action": "guide|constrain|pause|resume|halt", "message": "...", "author": "...", "id": "s-xxxx", "req": "REQ-N"}` (`req` only for `constrain`).

`status.json`: `{"state": "running|shipped|halted|failed|aborted", "run_id", "started_at", "finished_at", "summary"}`.

## Capabilities: `docs/capabilities.json`

70 capabilities, each with an id (`CAP-...`), a maturity grade (`OPERATIONAL`, `MECHANISM_VERIFIED`, `PROTOTYPE`, `SIMULATION`, `WITHDRAWN`), an evidence level and the commands that verify it (`darkos capabilities --verify --run-commands`).

## Release artifacts

`artifacts/sbom.json` (CycloneDX 1.5) and `artifacts/release.sig` (Ed25519 signature with the embedded public key; integrity only, see page 2).

## Git conventions

Branches: `darkos/task-<id>` (workers) and `factory/<milestone>-<phase>` (release). Commit trailers: `DarkOS-Reqs:` and `DarkOS-Plan-Rev:`, plus red-thread trailers when an anchor exists.

## Versioning and compatibility

Only the anchor carries an explicit schema version (`"1.0"`; an unknown version is rejected as malformed). The other formats have no version field and no migration code: they are defined by the DarkOS release that wrote them. Read the changelog before upgrading, and do not assume a run directory written by an older release is readable by a newer one.
