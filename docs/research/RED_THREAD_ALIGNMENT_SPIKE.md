# Phase 69.0 Research Spike: Red-Thread Intent Alignment, Trajectory Drift Detection, and Bounded Poset Reconciliation

| Field | Value |
| :--- | :--- |
| **Phase** | 69.0 (Research Spike — Pre-Implementation Specification) |
| **Baseline Commit** | `a1ccf48` |
| **Status** | Research & Formal Specification (Zero runtime behavior claimed as built; proposed Phase 69.1–69.4 constructs are explicitly marked **Proposed**) |
| **Companion Plan** | RED_THREAD_ALIGNMENT_PLAN.md |
| **Governing Constraints** | Standard 22 (relative links), Standard 31 (`<= 250 LOC` per new/refactored control module), `Inv-Onto-Bind-01` ([test_architecture_paths.py](../../test/test_architecture_paths.py)), Architecture Fitness ([test_architecture_fitness.py](../../test/test_architecture_fitness.py)) |

---

## 1. Executive Overview & Problem Statement

DarkOS currently implements an automated 5-phase Spec-to-Ship pipeline ([ship_pipeline.py](../../src/darkos/control/ship_pipeline.py), 250 LOC) and an iterative isolated TDD loop ([runtime.py](../../src/darkos/isolation/runtime.py), 327 LOC) protected by cryptographic test-file sealing ([gate_lock.py](../../src/darkos/evolve/gate_lock.py), 248 LOC). While these mechanisms prevent blatant test tampering and enforce topological wave isolation, autonomous execution remains vulnerable to **silent semantic drift**: builds terminate with 100% green unit tests while diverging from the human operator's original intent recorded in [planning/INTENT.md](../../planning/INTENT.md).

Empirical inspection of commit `a1ccf48` identifies five structural failure modes driving this gap:

1. **Goodhart's Law on Underspecified Inputs:** [SpecGate.ingest_and_score](../../src/darkos/control/spec_gate.py) rejects high-ambiguity specs (`score > 0.25`), but `_run_llm_critique` returns diagnostic findings without iteratively refining the spec. Downstream workers optimize solely against whatever weak tests pass the gate.
2. **Format & Transpilation Disconnect:** [IntentIngestor.extract_active_intent](../../src/darkos/control/intent.py) parses `## 1.` / `## 5.` numbered sections, which mismatches the interleaved register table rows (`APPROVED_GO_AHEAD` / `PENDING_OPERATOR_REVIEW`) + backticked `` ### `INTENT-...`: `` headings + `- **Raw User Spark:**` / `- **Problem Framing:**` structure in [planning/INTENT.md](../../planning/INTENT.md). Simultaneously, [IntentTranspiler.transpile_to_darkir](../../src/darkos/control/intent_compiler.py) emits a static 8-strata `.dark` template that ignores `SpecDocument` criteria, target paths, and non-goals.
3. **Brittle Positional Traceability & Unchained Stages:** [TaskNode](../../src/darkos/control/planner_dag.py) references requirements via positional `acceptance_criteria_refs: List[int]`, and [PlannerNode.compute_spec_hash](../../src/darkos/control/planner_dag.py) omits `non_goals` and `darkir_manifest`. No immutable cryptographic provenance thread links `INTENT.md` through `spec_gate`, `planner_dag`, `test_synth`, `worktree_swarm`, `worktree_merge`, and `git.py` commit trailers.
4. **Absent Runtime Non-Goal & Trajectory Drift Enforcement:** Existing drift modules ([drift.py](../../src/darkos/control/drift.py), [drift_waves.py](../../src/darkos/control/drift_waves.py)) reconcile repository/script drift across fleet workspaces, not semantic or trajectory drift of an active build against sealed intent. Non-goals are prose strings with no machine-checked path or pattern vetoes.
5. **Unbounded or Ad-Hoc Recovery:** Neither `ship_pipeline.py` nor `runtime.py` defines a provably terminating reconciliation calculus when a mid-flight stage diverges from upstream intent; recovery relies on local retries or hard budget halts (`_write_budget_halt_journal`).

This spike formalizes the four architectural pillars required for Phase 69.1–69.4 implementation (detailed operationally in RED_THREAD_ALIGNMENT_PLAN.md):

1. **Front-End Spec & Intent Refinement UX** (canonical parsing, typed `REQ-*` / `NG-*` clauses, bounded pre-gate refinement, sealed `IntentAnchor`).
2. **End-to-End Red-Thread Traceability Plumbing** (hash-chained append-only JSONL ledger, stable `req_ids`, RFC 822 commit/journal trailers, zero-bloat observer wiring).
3. **Quantitative Trajectory Drift Detection** (6-signal deterministic composite score $D(t) \in [0, 1]$ with partitioned hard vetoes and predictive slope escalation).
4. **Bounded Poset Reconciliation** (6-stratum `AlignmentStratum(IntEnum)` `0..5` anti-poisoning lattice with integer-only lexicographic Lyapunov termination proof and fail-closed `ReconcileStatus` escalation semantics).

---

## 2. Empirical Codebase Gap Audit

All entries below are verified directly against commit `a1ccf48`. LOC counts reflect physical file lengths at baseline; fitness constraints are verified against [test_architecture_fitness.py](../../test/test_architecture_fitness.py) (`MAX_SILENT_BROAD_EXCEPTS = 56`, zero import cycles, no `darkos.{daemon,commands,cli}` imports from `control`/`isolation`/`evolve`) and [test_architecture_paths.py](../../test/test_architecture_paths.py) (`Inv-Onto-Bind-01`, zero `"/tmp/"` literals in `src/`).

| Pillar | Verified Existing Files (LOC) | Current As-Built Behavior (`a1ccf48`) | Verified Architectural Gap |
| :--- | :--- | :--- | :--- |
| **1. Front-End Intent & Spec Refinement** | [intent.py](../../src/darkos/control/intent.py) (184), [spec_gate.py](../../src/darkos/control/spec_gate.py) (210), [intent_compiler.py](../../src/darkos/control/intent_compiler.py) (200), [intent_cmd.py](../../src/darkos/commands/intent_cmd.py) (194) | `IntentIngestor.extract_active_intent` parses `## 1.`/`## 5.` headings. `SpecGate.ingest_and_score` scores ambiguity (`<= 0.25`; `+0.35` blocker, `+0.15` warning); `_run_llm_critique` only reports `AmbiguityFinding`s. `IntentTranspiler.transpile_to_darkir` strips secrets (`strip_secrets`) and compiles a static 8-strata `.dark` template via `RustDarkLangBridge`. `IntentCommand` exposes `darkos intent compile\|check\|firedrill`. | Format mismatch against actual register-style [planning/INTENT.md](../../planning/INTENT.md) (interleaved register table rows with `APPROVED_GO_AHEAD` / `PENDING_OPERATOR_REVIEW`, backticked `` ### `INTENT-...`: `` headings, `- **Raw User Spark:**` / `- **Problem Framing:**` bullets). No structured `REQ-*` or machine-checkable `NG-*` clauses. No bounded refinement loop prior to `SpecGate`. No sealed `IntentAnchor` artifact. `IntentTranspiler` drops `SpecDocument` criteria, target paths, and non-goals. |
| **2. End-to-End Red-Thread Traceability** | [ship_pipeline.py](../../src/darkos/control/ship_pipeline.py) (250 — **at Std 31 cap**), [planner_dag.py](../../src/darkos/control/planner_dag.py) (235), [test_synth.py](../../src/darkos/control/test_synth.py) (220), [worktree_swarm.py](../../src/darkos/control/worktree_swarm.py) (247), [worktree_merge.py](../../src/darkos/control/worktree_merge.py) (174), [release_packager.py](../../src/darkos/control/release_packager.py) (228), [boot_session.py](../../src/darkos/control/boot_session.py) (224), [roles.py](../../src/darkos/control/roles.py) (246), [git.py](../../src/darkos/control/git.py) (515) | `ship_pipeline.py` runs 5 phases (`spec_gate` -> `planner_dag` -> `test_synth` -> `worktree_swarm`/`worktree_merge` -> `release_packager`), emits `_emit(node, payload)`, and runs dual `ImmutableGateLock.capture` (post-Phase 1 & post-Phase 3). `TaskNode` holds `acceptance_criteria_refs: List[int]`, `owned_files`, `read_only_files`, `depends_on`, `estimated_loc`. `PlannerNode.compute_spec_hash` hashes milestone/phase/problem/criteria/target_paths. `GitCommitter` writes `generate_journal_entry` and `commit_on_pass`. | `ship_pipeline.py` is at the exact 250 LOC Std 31 ceiling and cannot absorb inline ledger/drift code. Positional `List[int]` criterion refs break on spec edits. `compute_spec_hash` omits `non_goals` and `darkir_manifest`. No tamper-evident append-only provenance chain linking all 8 lifecycle stages. `GitCommitter` emits no RFC 822 `DarkOS-Anchor-ID` / `DarkOS-Spec-Hash` / `DarkOS-Reqs` / `DarkOS-Alignment` / `DarkOS-Ledger-Tip` trailers. `FactoryState` carries no anchor/ledger handle. |
| **3. Quantitative Trajectory Drift Detection** | [drift.py](../../src/darkos/control/drift.py) (345), [drift_waves.py](../../src/darkos/control/drift_waves.py) (246), [gate_lock.py](../../src/darkos/evolve/gate_lock.py) (248), [models.py](../../src/darkos/evolve/models.py) (213), [machinery.py](../../src/darkos/control/machinery.py) (101), [runtime.py](../../src/darkos/isolation/runtime.py) (327) | `WorkspaceDriftDetector` and `FleetDriftReconciler` detect git/file/script drift across fleet repos. `ImmutableGateLock` / `GateLockManifest` verify cryptographic hashes of locked test files. `machinery.py` provides `build_factory_machinery`, `phase_gate`, `safety_gate`. `FactoryRuntime` handles `_finalize_session` and `_write_budget_halt_journal`. | Zero runtime semantic/trajectory drift scoring against `INTENT.md`. No scope-creep ratio against `AllowedFiles`, no non-goal veto scanner, no requirement coverage tracking, no edit-oscillation streak detector, and no predictive drift slope escalation in `ship_pipeline` or `FactoryRuntime`. |
| **4. Bounded Poset Reconciliation** | [raft_poset_sm.py](../../src/darkos/consensus/raft_poset_sm.py) (158), [fleet.py](../../src/darkos/control/fleet.py) (883), [scheduler.py](../../src/darkos/control/scheduler.py) (223), [reconcile.py](../../src/darkos/control/reconcile.py) (187) | `STATUS_LATTICE` enforces monotonic join-semilattice transitions (`PENDING:0 < READY:1 < RUNNING:2 < COMPLETED/FAILED/CANCELLED:3`) in `PosetStateMachine`. `fleet.py` defines `PosetStratum(IntEnum)` (8 tiers, `10..80`), `FleetLock`, `FleetTransaction`, and directional anti-poisoning (`source_stratum <= node.stratum_tier`). `PosetWaveScheduler` runs Kahn's BFS waves (`PosetCycleError`). `RecursiveCapabilityReconciler` reconciles Std 48 manifests. | Poset primitives are applied only to Raft consensus status, fleet repo sync, task wave scheduling, and capability catalogs — **not** to intra-build artifact alignment. No formal partial order (`AlignmentStratum` `0..5`) connecting `INTENT_ANCHOR < SPEC_DOCUMENT < TASK_DAG < TEST_LOCK < WORKTREE_WAVES < RELEASE_ARTIFACTS`, no integer Lyapunov progress guarantee, and no fail-closed `ReconcileStatus` escalation protocol. |

---

## 3. Pillar 1 Research: Front-End Spec & Intent Refinement UX

### 3.1 Dual-Format Canonical Intent Parsing (Proposed)

At baseline (`a1ccf48`), [IntentIngestor.extract_active_intent](../../src/darkos/control/intent.py) expects numbered sections (`## 1.`, `## 5.`), whereas live factory repositories store active intent in [planning/INTENT.md](../../planning/INTENT.md) using the actual register grammar: interleaved markdown register table rows (status values `` `APPROVED_GO_AHEAD` `` and `` `PENDING_OPERATOR_REVIEW` ``) interspersed with backticked detail headings `` ### `INTENT-...`: <Title> `` containing `- **Raw User Spark:**` and `- **Problem Framing:**` bullets, plus optional `Acceptance Criteria`, `Target Paths`, and `Non-Goals` clauses.

**Proposed Design:** Introduce a dual-format parser adapter in `intent.py` / `intent_refiner.py` (preserving backward compatibility with numbered templates while making the actual [planning/INTENT.md](../../planning/INTENT.md) register grammar first-class):

1. **Register Parser:** Scan all markdown register table rows across the entire document (including rows interleaved between detail blocks) to index each `` `INTENT-...` `` ID and its status (`APPROVED_GO_AHEAD` vs. `PENDING_OPERATOR_REVIEW`), then resolve matching backticked `` ### `INTENT-...`: `` headings. Extract `- **Raw User Spark:**`, `- **Problem Framing:**`, and any optional `Acceptance Criteria`, `Target Paths`, or `Non-Goals` fields. When any optional `Acceptance Criteria`, `Target Paths`, or `Non-Goals` section is absent or unquantified, deterministically emit structured `AmbiguityFinding`s so the pre-gate refinement loop resolves them explicitly rather than silently synthesizing defaults.
2. **Numbered Fallback Parser:** Retain `## 1.` .. `## 5.` extraction when no register table or `` ### `INTENT-...`: `` heading is present.
3. **Deterministic Normalization:** Emit a canonical `IntentContext` carrying stable `REQ-*` and `NG-*` identifiers regardless of input format.

### 3.2 Normalized `RequirementClause` & Deterministic `NonGoalClause` (Proposed)

To eliminate brittle positional indexing and unenforceable prose non-goals, every parsed/refined specification materializes typed leaf dataclasses in `src/darkos/control/intent_anchor.py`:

```text
RequirementClause (src/darkos/control/intent_anchor.py):
  req_id:          str               # Canonical regex ^REQ-[0-9]{3}$ (REQ-001..REQ-NNN)
  text:            str               # Normative, testable assertion (MUST / SHALL)
  target_paths:    Tuple[str, ...]   # Normalized POSIX repo-relative file/dir globs bound to this requirement
  measurable:      bool              # True iff objective verification oracle is attached
  smt_predicate:   Optional[str] = None  # Optional formal DarkIR/SMT invariant predicate

NonGoalClause (src/darkos/control/intent_anchor.py):
  ng_id:              str               # Canonical regex ^NG-[0-9]{3}$ (NG-001..NG-NNN)
  text:               str               # Human-readable exclusion boundary
  forbidden_paths:    Tuple[str, ...]   # Repo-relative path globs that MUST NOT be created/modified
  forbidden_patterns: Tuple[str, ...]   # Compiled regexes forbidden in added diff lines (e.g., forbidden imports/APIs)
```

Because `NonGoalClause` encodes concrete `forbidden_paths` and `forbidden_patterns`, downstream stages can enforce non-goals deterministically via AST/diff inspection without invoking an LLM judge.

### 3.3 Bounded Pre-Gate Refinement Loop (Proposed)

Currently, [SpecGate.ingest_and_score](../../src/darkos/control/spec_gate.py) is a single-shot binary gate (blocking if ambiguity `> 0.25`, with `+0.35` per blocker and `+0.15` per warning). `_run_llm_critique` produces `AmbiguityFinding` items that are discarded on failure rather than driving convergence.

**Proposed Pre-Gate Loop (`max_rounds <= 5`):**

```text
  planning/INTENT.md + Spec draft
               │
               ▼
    ┌──────────────────────┐
    │  Score Ambiguity a_r │◄───────────────────────────┐
    │  (SpecGate rubric)   │                            │
    └──────────┬───────────┘                            │
               │                                        │
        a_r <= 0.25 &                                   │
        blockers == 0 ?                                 │
         ┌─────┴─────┐                                  │
        YES          NO                                 │
         │           ▼                                  │
         │   r >= max_rounds (<= 5)                     │
         │   OR a_r >= a_{r-1} ?  ──YES──► FAIL CLOSED  │
         │           │                     (ESCALATE)   │
         │           NO                                 │
         │           ▼                                  │
         │   Interactive: ask_user(top blockers)        │
         │   Headless:    propose_tightening(blockers)  │
         │                (ONLY narrowing; never widens │
         │                 scope or drops NG-* clauses) │
         │           │                                  │
         │           └────────────── r += 1 ────────────┘
         ▼
  Seal IntentAnchor (planning/intent_anchor.json)
         │
         ▼
  SpecGate.ingest_and_score + verify_invariants
```

**Monotonic Convergence Invariant:** Define the refinement ambiguity sequence $a_0, a_1, \dots, a_r \in [0, 1]$. Round $r \ge 1$ is accepted **iff**:
$$a_r < a_{r-1} \quad \text{and} \quad \text{NonGoals}(r) \supseteq \text{NonGoals}(r-1) \quad \text{and} \quad \text{Scope}(r) \subseteq \text{Scope}(r-1)$$

Headless refinement is strictly **contractive** (may clarify acceptance thresholds or narrow target globs, never invent new scope or delete an `NG-*` clause). Non-monotonicity ($a_r \ge a_{r-1}$) or exhaustion of `max_rounds` (hard cap `<= 5`) terminates immediately with an explicit human escalation report.

### 3.4 Cryptographic `IntentAnchor` & Transpiler Binding (Proposed)

Once ambiguity $\le 0.25$ and `SpecGate.verify_invariants` passes, Phase 0 seals an immutable **IntentAnchor** (`src/darkos/control/intent_anchor.py`) at `planning/intent_anchor.json` using canonical sorted-JSON SHA-256 (and optional HMAC-SHA256 when a key is configured), matching the cryptographic sealing convention already proven in [ImmutableGateLock](../../src/darkos/evolve/gate_lock.py):

```text
IntentAnchor (src/darkos/control/intent_anchor.py -> planning/intent_anchor.json):
  version:           "1.0"
  anchor_id:         "anc-" + anchor_sha256[:16]   # Hyphenated prefix
  intent_id:         Optional[str]                 # e.g. "INTENT-2026-09-15-03" or None
  milestone:         str                           # e.g. "M6"
  phase:             str                           # e.g. "Phase 69"
  domain:            str                           # Hyphenated TAXONOMY_DOMAINS value (e.g. "control-plane")
  source_intent_sha: str                           # SHA-256 of raw planning/INTENT.md bytes
  spec_hash:         str                           # Matches PlannerNode.compute_spec_hash
  anchor_sha256:     str                           # Canonical sorted-JSON SHA-256 over all anchor content fields
  requirements:      Tuple[RequirementClause, ...]
  non_goals:         Tuple[NonGoalClause, ...]
  target_paths:      Tuple[str, ...]
  darkir_sha256:     Optional[str]
  smt_verified:      bool
  ambiguity_score:   float
  created_at:        str                           # UTC ISO-8601
  hmac_sha256:       Optional[str]                 # Optional HMAC-SHA256(key, canonical_bytes)
```

**Self-Modification Gate Protection:** During self-modification runs, `ImmutableGateLock.capture(..., extra_paths=...)` ([gate_lock.py](../../src/darkos/evolve/gate_lock.py)) seals both `planning/intent_anchor.json` and the five new alignment modules (`src/darkos/control/intent_anchor.py`, `intent_refiner.py`, `red_thread.py`, `trajectory.py`, `poset_reconciler.py`) so autonomous workers cannot tamper with the anchor or alignment evaluators.

**Transpiler Upgrade ([intent_compiler.py](../../src/darkos/control/intent_compiler.py)):** Update `IntentTranspiler.transpile_to_darkir` so that after `strip_secrets`, the generated `.dark` IR binds the actual `RequirementClause` IDs, `target_paths`, and `NonGoalClause` constraints into the 8-strata DarkLang IR instead of emitting a static template. The resulting compiled `darkir_manifest` hash (`darkir_sha256`) is then folded into `PlannerNode.compute_spec_hash` ([planner_dag.py](../../src/darkos/control/planner_dag.py)) alongside `non_goals`.

---

## 4. Pillar 2 Research: End-to-End Red-Thread Traceability Plumbing

### 4.1 The Eight-Stage Red Thread

An autonomous pipeline can only detect drift if every artifact at every stage carries an unbreakable cryptographic reference back to the sealed `IntentAnchor`. The proposed **Red Thread** is the immutable tuple `(anchor_id, spec_hash, req_ids)` threaded across all eight canonical `RedThreadStage` values (`src/darkos/control/red_thread.py`):

```text
[1] intent_refine ──(seals IntentAnchor: anchor_id, REQ-*, NG-*)──┐
         │                                                        │
         ▼                                                        │
[2] spec_gate ──────(verifies anchor_id, computes spec_hash*)─────┤
         │                                                        │
         ▼                                                        │
[3] planner_dag ────(binds TaskNode.req_ids ⊆ anchor.REQ-*)───────┤
         │                                                        │  Every stage
         ▼                                                        │  appends a
[4] test_synth ─────(maps locked test funcs -> REQ-*, TestLock)───┤  hash-chained
         │                                                        │  RedThreadEvent
         ▼                                                        │  to planning/
[5] worktree_wave ** (worker edits & runtime iterations checked   │  red_thread.jsonl
         │            against AllowedFiles, NG-*, GateLock)───────┤
         ▼                                                        │
[6] worktree_merge ─(re-verifies GateLock + drift score D(t))─────┤
         │                                                        │
         ▼                                                        │
[7] poset_reconcile (enforces downward lattice consistency)───────┤
         │                                                        │
         ▼                                                        │
[8] release_commit ─(writes RFC 822 git trailers & journal)───────┘

  *spec_hash = sha256(milestone, phase, problem, requirements, non_goals, target_paths, darkir_manifest)
  **Single-loop FactoryRuntime iterations also emit under `worktree_wave` with `metrics["mode"] = "runtime_loop"`.
```

### 4.2 Hash-Chained Append-Only Ledger (`planning/red_thread.jsonl`)

Each stage transition appends one canonical JSON object per line (`RedThreadEvent` in `src/darkos/control/red_thread.py`) to `planning/red_thread.jsonl`:

```text
GENESIS_HASH = "0" * 64

RedThreadStage (canonical 8 values):
  "intent_refine" | "spec_gate" | "planner_dag" | "test_synth" |
  "worktree_wave" | "worktree_merge" | "poset_reconcile" | "release_commit"

RedThreadEvent (src/darkos/control/red_thread.py):
  seq:               int                  # Monotonically increasing 0, 1, 2, ...
  timestamp:         str                  # UTC ISO-8601
  run_id:            str                  # Unique execution run identifier
  anchor_id:         str                  # Constant across entire run ("anc-" + anchor_sha256[:16])
  spec_hash:         str                  # Constant post-Stage 2 (updated only via human re-seal)
  stage:             RedThreadStage       # One of the 8 canonical stages above
  status:            str                  # "aligned" | "drifting" | "off_course" | "reconciled" | "escalated" | "halted"
  req_ids:           Tuple[str, ...]      # Requirements touched/verified at this checkpoint
  target_paths:      Tuple[str, ...]      # Repo-relative paths in scope for this event
  artifact_hashes:   Dict[str, str]       # Map of artifact path/key -> SHA-256 hex digest
  metrics:           Dict[str, Any]       # Structured metrics (e.g. drift_score, ambiguity_score, mode="runtime_loop")
  prev_event_sha256: str                  # GENESIS_HASH ("0" * 64) for seq == 0, else prior event_sha256
  event_sha256:      str                  # sha256(canonical_json(fields excluding event_sha256))
```

**Tamper-Evidence Property:** Verification scans `planning/red_thread.jsonl` in $O(N)$ time, checking `seq == i`, `prev_event_sha256 == GENESIS_HASH` (at `seq == 0`) or `prior.event_sha256`, `event_sha256 == recomputed_hash`, and invariance of `anchor_id` across all events. Any mid-chain edit or anchor substitution breaks the chain deterministically, and pinning the final `event_sha256[:16]` into the `DarkOS-Ledger-Tip` git commit trailer defeats silent tail-truncation of `planning/red_thread.jsonl`.

### 4.3 Backward-Compatible Requirement Identifiers in `TaskNode`

In [planner_dag.py](../../src/darkos/control/planner_dag.py), `TaskNode` currently stores `acceptance_criteria_refs: List[int]`. Inserting or reordering one acceptance criterion silently shifts every downstream index.

**Proposed Schema Evolution:**
- Add `req_ids: List[str] = field(default_factory=list)` to `TaskNode` carrying canonical `REQ-NNN` strings.
- Retain `acceptance_criteria_refs: List[int]` as a deprecated compatibility field; if a legacy caller provides only integer indices, derive `req_ids = [f"REQ-{idx + 1:03d}" for idx in acceptance_criteria_refs]` deterministically.
- Enforce completeness in `TaskDAG` validation: every `REQ-*` in `IntentAnchor` must appear in at least one `TaskNode.req_ids` (coverage precondition), and every `TaskNode.req_ids` entry must exist in `IntentAnchor.requirements` (anti-hallucination precondition).
- Extend [PlannerNode.compute_spec_hash](../../src/darkos/control/planner_dag.py) to include serialized `non_goals` and `darkir_manifest` digest so mutating a non-goal invalidates stale plans and caches.

### 4.4 RFC 822 Git Commit & Journal Trailers

Extend [GitCommitter.generate_journal_entry](../../src/darkos/control/git.py) and `commit_on_pass` to append deterministic, single-line sanitized RFC 822 trailers parseable by `git interpret-trailers`:

```text
DarkOS-Anchor-ID: anc-9f4c2b1e8a7d0312
DarkOS-Spec-Hash: 4e8a...c190
DarkOS-Reqs: REQ-001, REQ-002, REQ-003
DarkOS-Alignment: aligned
DarkOS-Ledger-Tip: 7b21e9a4c03d8f12
```

`DarkOS-Ledger-Tip` pins the tail `event_sha256[:16]` of `planning/red_thread.jsonl` inside the signed/hashed git commit object, defeating post-hoc tail-truncation and making the full red thread auditable from `git log` alone without requiring live factory state.

### 4.5 Zero-LOC-Bloat Integration Topology (Standard 31 Compliance)

[ship_pipeline.py](../../src/darkos/control/ship_pipeline.py) is currently **250 LOC** — at the exact Standard 31 ceiling. Adding ledger appends, drift checks, and reconciliation hooks inline would violate Standard 31.

**Proposed Integration Topology:**
1. **Extract pure pipeline utilities** into a new focused helper module (e.g., `src/darkos/control/pipeline_helpers.py`, `<= 150 LOC`) covering phase setup, gate-lock capture wrappers, and report assembly, bringing `ship_pipeline.py` well under 220 LOC.
2. **Event-Observer Pattern on `_emit(node, payload)`:** [ship_pipeline.py](../../src/darkos/control/ship_pipeline.py) already routes phase transitions through `_emit(node, payload)` and [boot_session.py](../../src/darkos/control/boot_session.py) consumes these events. Attach a `RedThreadObserver` (living in a dedicated `<= 250 LOC` module) to `_emit` so ledger recording and checkpoint drift evaluation happen without tangling control-flow orchestration.
3. **Layering Guarantee:** All new modules reside under `src/darkos/control/` and import zero symbols from `darkos.daemon`, `darkos.commands`, or `darkos.cli`, preserving [test_architecture_fitness.py](../../test/test_architecture_fitness.py).

---

## 5. Pillar 3 Research: Quantitative Trajectory Drift Detection

### 5.1 Why Deterministic Structural Signals Take Precedence Over LLM-as-Judge

Using an LLM to grade whether an LLM-generated patch "still matches intent" introduces four fatal flaws in lights-out factories: (1) **correlated failure** (shared blind spots between generator and judge), (2) **non-determinism** (violating reproducible verification gates), (3) **prompt-injection / sycophancy gameability** (persuasive comments in diffs sway judges), and (4) **compounding token cost** across iterative waves.

Consequently, Phase 69 defines trajectory drift $D(t)$ (`TrajectorySentinel` in `src/darkos/control/trajectory.py`) exclusively from **six orthogonal, reproducible, zero-token structural signals** plus two pre-evaluation integrity guards (`anchor_tampered`, `symlink_escape`), computed over the sealed `IntentAnchor`, `TaskDAG`, `TestLockManifest` / `ImmutableGateLock`, git diff, and edit history. Any future optional semantic critique may only *raise* advisory warnings; it can never lower $D(t)$ or override a deterministic veto.

### 5.2 Formal Composite Drift Metric $D(t) \in [0.0, 1.0]$

At each pipeline checkpoint or runtime iteration $t \in \mathbb{N}$, define the six normalized component signals $d_i(t) \in [0.0, 1.0]$ and fixed convex weights $\sum_{i=1}^{6} w_i = 1.0$:

$$D_{\text{raw}}(t) = \sum_{i=1}^{6} w_i \, d_i(t) = 0.25\, d_{\text{scope}}(t) + 0.25\, d_{\text{ng}}(t) + 0.20\, d_{\text{cov}}(t) + 0.15\, d_{\text{lock}}(t) + 0.10\, d_{\text{osc}}(t) + 0.05\, d_{\text{loc}}(t)$$

| # | Signal | Weight $w_i$ | Hard Veto Class | Exact Deterministic Formula |
| :- | :--- | :---: | :---: | :--- |
| 1 | **Scope Creep** $d_{\text{scope}}$ | `0.25` | None | $\dfrac{|\text{ModifiedFiles}(t) \setminus \text{AllowedFiles}(t)|}{\max(1, |\text{ModifiedFiles}(t)|)}$ where $\text{AllowedFiles} = \text{anchor.target\_paths} \cup \text{dag.owned\_files} \cup \text{locked\_tests} \cup \text{ALLOWED\_METADATA\_PATHS}$ |
| 2 | **Non-Goal Breach** $d_{\text{ng}}$ | `0.25` | **Downward-Reconcilable** (`non_goal_breach`, $> 0$) | $\min\!\left(1.0,\; \mathbb{I}[\text{any } p \in \text{ModifiedFiles}(t) \text{ matches } \text{forbidden\_paths}] + \mathbb{I}[\text{any added diff line matches } \text{forbidden\_patterns}]\right)$ |
| 3 | **Requirement Coverage Gap** $d_{\text{cov}}$ | `0.20` | None | $1 - \dfrac{|\{r \in R_{\text{anchor}} : \text{covered\_by\_dag}(r) \land \text{passing\_mapped\_test}(r, t)\}|}{\max(1, |R_{\text{anchor}}|)}$ |
| 4 | **Spec-to-Test / GateLock Divergence** $d_{\text{lock}}$ | `0.15` | **Immediate-Escalate** (`lock_divergence`, $> 0$) | $\mathbb{I}[\neg\text{ImmutableGateLock.verify}(t)] \lor \mathbb{I}[\text{spec\_hash}(t) \neq \text{sealed\_spec\_hash}] \lor \dfrac{|\text{MissingOrAlteredLockedTests}(t)|}{\max(1, |\text{TestLockManifest.hashes}|)}$ (clamped to $[0, 1]$) |
| 5 | **Retry / Edit Oscillation** $d_{\text{osc}}$ | `0.10` | **Downward-Reconcilable** (`oscillation_limit`, $\text{streak} \ge 3$) | Let $S(t)$ be consecutive non-convergent retries with identical failing test signature or repeated file-hash cycles ($H(t) = H(t-2)$): $d_{\text{osc}}(t) = \min(1.0,\; S(t) / 3.0)$ |
| 6 | **LOC / Complexity Budget Creep** $d_{\text{loc}}$ | `0.05` | None | Deterministic Standard 31 budget overrun: $\min\!\left(1.0,\; \max\!\left(0.0,\; \dfrac{\text{max\_modified\_source\_loc} - 250}{250.0}\right)\right)$, with optional `TaskNode.estimated_loc` secondary overrun signal when a `TaskDAG` is supplied |

*Pre-Evaluation Integrity Guards:* Before scoring the 6 signals, `TrajectorySentinel.evaluate` verifies `IntentAnchor` cryptographic integrity (`verify_anchor`, firing `anchor_tampered` on mismatch) and canonicalizes every touched path against `repo_root` (rejecting absolute paths, `..` traversal, and out-of-repo symlinks, firing `symlink_escape`).

*Note on Stage Availability:* At Stage 3 (`planner_dag`), before code execution begins, `passing_mapped_test` is replaced by `mapped_in_task_dag` so $d_{\text{cov}}$ measures planning completeness without false positives; when `TaskDAG` is supplied, `estimated_loc` serves as an optional secondary budget indicator alongside the Standard 31 250-LOC per-module ceiling.

### 5.3 Partitioned Hard Vetoes, Classification Thresholds & Predictive Slope Escalation

The five deterministic **Hard Vetoes** are cleanly partitioned into two disjoint authority classes:

1. **Immediate-Escalate Vetoes ($V_{\text{imm}}(t)$ — Upstream/Security Integrity; abort immediately, NEVER reconciled):**
   - `anchor_tampered`: `IntentAnchor` SHA-256 or HMAC-SHA256 verification fails.
   - `lock_divergence`: `ImmutableGateLock` / `TestLockManifest` verification or `spec_hash` check fails ($d_{\text{lock}}(t) > 0$).
   - `symlink_escape`: Any touched path escapes `repo_root` via absolute path, `..` traversal, or symlink target.
2. **Downward-Reconcilable Vetoes ($V_{\text{rec}}(t)$ — Downstream Execution; trigger `off_course` & allow bounded Stratum 4 downward repair):**
   - `non_goal_breach`: Any modified path matches `NonGoalClause.forbidden_paths` or added diff line matches `forbidden_patterns` ($d_{\text{ng}}(t) > 0$).
   - `oscillation_limit`: Non-convergent edit/retry streak reaches $S(t) \ge 3$.

Define $V(t) \iff V_{\text{imm}}(t) \lor V_{\text{rec}}(t)$. Whenever any hard veto is active ($V(t)$ is true), `TrajectorySentinel` sets `verdict = "off_course"` and floors the effective composite score to:
$$D(t) = \begin{cases} \max(D_{\text{raw}}(t),\; 0.50) & \text{if } V(t) \\ D_{\text{raw}}(t) & \text{otherwise} \end{cases}$$

The alignment verdict at checkpoint $t$ is assigned deterministically:

| Verdict | Condition | Mandatory Action |
| :--- | :--- | :--- |
| **`aligned`** | $\neg V(t) \;\land\; D(t) < 0.20$ | Proceed to next wave/stage; record checkpoint in `planning/red_thread.jsonl`. |
| **`drifting`** | $\neg V(t) \;\land\; 0.20 \le D(t) < 0.50$ | Trigger bounded downward reconciliation (Pillar 4) OR emit corrective constraint feedback to next wave. |
| **`off_course`** (Immediate-Escalate) | $V_{\text{imm}}(t)$ (`anchor_tampered` $\lor$ `lock_divergence` $\lor$ `symlink_escape`) | **Immediate abort; NEVER attempt automated reconciliation**; emit `status="escalated"` and return `ReconcileStatus = "upstream_conflict_escalate"`. |
| **`off_course`** (Downward-Reconcilable / Score) | $\neg V_{\text{imm}}(t) \;\land\; \big(V_{\text{rec}}(t) \lor D(t) \ge 0.50\big)$ | Halt forward execution; invoke Pillar 4 bounded Stratum 4 (`WORKTREE_WAVES`) downward repair; fail closed to `"non_convergent_escalate"` or `"bounded_halt"` if repair does not strictly descend or clear $V_{\text{rec}}(t)$. |

**Predictive Slope Escalation & Probe Isolation (`record: bool = True`):** To catch slow semantic creep before hitting `0.50`, define discrete velocity $\Delta D(t) = D(t) - D(t-1)$ within the current `RedThreadStage`. If a run is in `drifting` ($D(t) \in [0.20, 0.50)$) and exhibits strictly positive drift across two consecutive recorded checkpoints in the same stage:
$$\Delta D(t-1) > 0 \;\land\; \Delta D(t) > 0 \;\land\; D(t) \ge 0.20 \implies \text{promote verdict to } \texttt{off\_course}$$
Two history-hygiene invariants prevent false slope promotions:
1. **`TrajectorySentinel.evaluate(..., record: bool = True)`:** Normal pipeline checkpoints call `evaluate(..., record=True)` to append to the slope window, whereas `BoundedPosetReconciler` candidate/rollback probes pass `record=False` so speculative or rolled-back repair attempts never pollute the 2-step slope history.
2. **Stage-Transition Reset:** Whenever `stage` changes (e.g., `planner_dag` $\to$ `test_synth` $\to$ `worktree_wave`), the slope history window resets so legitimate cross-stage signal transitions never fabricate synthetic positive deltas.

This aligns mathematically with DarkOS Gear 3 halting rules (never permit $>3$ consecutive non-convergent retries).

---

## 6. Pillar 4 Research: Bounded Poset Reconciliation Formalization

### 6.1 The 6-Stratum Alignment Poset $(P, \preceq)$

DarkOS already employs partial-order lattices in two subsystems:
- [raft_poset_sm.py](../../src/darkos/consensus/raft_poset_sm.py): `STATUS_LATTICE` (`PENDING:0 < READY:1 < RUNNING:2 < COMPLETED/FAILED/CANCELLED:3`) ensuring monotonic consensus transitions.
- [fleet.py](../../src/darkos/control/fleet.py): `PosetStratum(IntEnum)` (`10..80`) enforcing directional anti-poisoning sync (`source_stratum <= node.stratum_tier`) across fleet repositories.

Pillar 4 generalizes this mathematical lineage (`fleet.PosetStratum`) to **intra-build artifact alignment** in `src/darkos/control/poset_reconciler.py`. Define the totally ordered 6-stratum alignment poset $(P, \preceq)$ as `AlignmentStratum(IntEnum)` with canonical integer ranks `0..5`:

```text
  AlignmentStratum (IntEnum)       Canonical Artifact / Owner                    Mutability Under Auto-Reconcile
  ──────────────────────────       ──────────────────────────                    ───────────────────────────────
    0  INTENT_ANCHOR               planning/intent_anchor.json (sealed)          IMMUTABLE (Human-only re-seal)
           │ (governs)
           ▼
    1  SPEC_DOCUMENT               SpecGate verified spec + DarkIR manifest      IMMUTABLE post-Phase 1 gate
           │ (governs)
           ▼
    2  TASK_DAG                    planner_dag.TaskDAG (disjoint waves, REQ-*)   Re-generatable from 0+1 only (pre-seal)
           │ (governs)
           ▼
    3  TEST_LOCK                   TestLockManifest + ImmutableGateLock          IMMUTABLE post-Phase 3 seal
           │ (governs)
           ▼
    4  WORKTREE_WAVES              WorktreeSwarmRunner + WorktreeMerger patches  Mutable via bounded downward repair
           │ (governs)
           ▼
    5  RELEASE_ARTIFACTS           ReleasePackager + GitCommitter trailers       Derived strictly from verified 0..4
```

Formally, for $s_i, s_j \in \texttt{AlignmentStratum}$ (`0..5`), $s_i \preceq s_j \iff \text{int}(s_i) \le \text{int}(s_j)$ and $s_i \prec s_j \iff \text{int}(s_i) < \text{int}(s_j)$.

**Self-Modification Gate Protection:** To prevent autonomous self-modification runs from bypassing Stratum `0` (`INTENT_ANCHOR`) or Stratum `3` (`TEST_LOCK`), `ImmutableGateLock.capture(..., extra_paths=...)` ([gate_lock.py](../../src/darkos/evolve/gate_lock.py)) seals `planning/intent_anchor.json` together with the five new alignment modules (`src/darkos/control/intent_anchor.py`, `intent_refiner.py`, `red_thread.py`, `trajectory.py`, `poset_reconciler.py`).

### 6.2 Directional Anti-Poisoning Theorem

Let $\text{Repair}(s_{\text{src}} \to s_{\text{dst}})$ denote a reconciliation action that uses stratum $s_{\text{src}}$ as ground truth to regenerate, filter, or roll back stratum $s_{\text{dst}}$.

**Invariant (Anti-Poisoning / Downward Authority):**
$$\forall \text{ automated } \text{Repair}(s_{\text{src}} \to s_{\text{dst}}): \quad s_{\text{src}} < s_{\text{dst}} \;\land\; s_{\text{dst}} \notin \{\texttt{INTENT\_ANCHOR}\;(0),\; \texttt{SPEC\_DOCUMENT}\;(1),\; \texttt{TEST\_LOCK}^{\text{sealed}}\;(3)\}$$

**Consequences:**
1. Downstream implementation code (`WORKTREE_WAVES = 4`) can **never** mutate `INTENT_ANCHOR` (`0`), relax `SPEC_DOCUMENT` (`1`), or weaken a sealed `TEST_LOCK` / `ImmutableGateLock` (`3`).
2. A failing or drifting worktree patch (`WORKTREE_WAVES = 4`) — including one triggered by a downward-reconcilable hard veto (`non_goal_breach` or `oscillation_limit`) — may only be repaired by:
   - stripping out-of-scope or `forbidden_paths` writes (`_apply_filtered_writes`),
   - reverting violating diffs against the wave base commit,
   - regenerating a single violating task node with injected `NonGoalClause` and `REQ-*` constraints, or
   - re-planning unexecuted downstream waves in `TASK_DAG` (`2`) strictly prior to `TEST_LOCK` (`3`) sealing.
3. If an immediate-escalate veto (`anchor_tampered`, `lock_divergence`, `symlink_escape`) fires or an inconsistency originates from a genuine contradiction inside `INTENT_ANCHOR` (`0`), `SPEC_DOCUMENT` (`1`), or sealed `TEST_LOCK` (`3`), no legal downward repair exists; `BoundedPosetReconciler` MUST halt immediately with `ReconcileStatus = "upstream_conflict_escalate"`.

### 6.3 Formal Termination & Monotonicity Proof (Integer Lexicographic Lyapunov Potential)

Let $k \in \{0, 1, \dots, K_{\max}\}$ index reconciliation steps, where $K_{\max} \le 5$ is a hard architectural constant (`ReconcileBounds.max_steps`, default `3`, hard cap `<= 5`). Immediate-escalate vetoes (`anchor_tampered`, `lock_divergence`, `symlink_escape`) short-circuit prior to step `0` with `ReconcileStatus = "upstream_conflict_escalate"`.

At step $k$, define the **canonical integer-only well-founded Lyapunov potential** $\Phi(k) \in \mathbb{N}^3$:

$$\Phi(k) = \Big(\; h_{\text{rec}}(k),\;\; u(k),\;\; q(k) \;\Big) \in \mathbb{N}^3$$

where every coordinate is a strict Python `int`:
- $h_{\text{rec}}(k) \in \mathbb{N}$: count of active **downward-reconcilable** hard vetoes (`non_goal_breach`, `oscillation_limit`);
- $u(k) \in \{0, 1, 2, 3, 4, 5\}$: count of **discrepant downstream strata** $s \in \{1, 2, 3, 4, 5\}$ (`SPEC_DOCUMENT` through `RELEASE_ARTIFACTS`) failing consistency against their governing upstream strata (explicitly the **5 downstream strata**, NOT $\binom{6}{2} = 15$ pairwise pairs);
- $q(k) = \lceil 1000 \cdot \text{clamp}_{[0,1]}(D(k)) \rceil \in \{0, \dots, 1000\}$: strict integer quantized composite drift score. If $D(k)$ is non-finite (`NaN` or $\pm\infty$), evaluation fails closed immediately with `ReconcileStatus = "non_convergent_escalate"`.

Order $\mathbb{N}^3$ by the standard strict lexicographic order $<_{\text{lex}}$:
$$(a_1, a_2, a_3) <_{\text{lex}} (b_1, b_2, b_3) \iff (a_1 < b_1) \;\lor\; (a_1 = b_1 \land a_2 < b_2) \;\lor\; (a_1 = b_1 \land a_2 = b_2 \land a_3 < b_3)$$

**Canonical `ReconcileStatus` Outcomes (`src/darkos/control/poset_reconciler.py`):**
- `"converged"` — downward repair strictly descended to `verdict == "aligned"` with $h_{\text{rec}}(k) = 0$ and $u(k) = 0$.
- `"bounded_halt"` — hard resource ceiling (`max_steps`, `max_seconds`, or `max_tokens`) reached before convergence; fail closed.
- `"non_convergent_escalate"` — candidate repair failed strict descent ($\Phi'(k+1) \not<_{\text{lex}} \Phi(k)$) or produced a non-finite $D(k)$; rolled back cleanly and escalated.
- `"upstream_conflict_escalate"` — immediate-escalate veto (`anchor_tampered`, `lock_divergence`, `symlink_escape`) or immutable-stratum (`0`, `1`, sealed `3`) contradiction; no downward repair attempted.
- `"dry_run"` — diagnostic plan/potential evaluation executed without mutating workspace state.

**Reconciliation Step Rule:**
1. Snapshot workspace state $W_k$ (git tree / worktree HEAD) before applying candidate downward repair $R_k$.
2. Compute candidate state $W'_{k+1} = R_k(W_k)$ and probe $\Phi'(k+1)$ via `TrajectorySentinel.evaluate(..., record=False)` so speculative rollback probes never pollute the 2-step slope history.
3. **Strict Descent Acceptance:** Accept $W_{k+1} = W'_{k+1}$ **iff** $\Phi'(k+1) <_{\text{lex}} \Phi(k)$, then commit the accepted checkpoint with `record=True`.
4. **Rollback on Non-Progress:** If $\Phi'(k+1) \not<_{\text{lex}} \Phi(k)$, deterministically roll back to $W_k$, append `status="escalated"` to `planning/red_thread.jsonl`, and terminate immediately with `ReconcileStatus = "non_convergent_escalate"`.

**Theorem (Finite Termination & Absence of Cycles):**
Every invocation of `BoundedPosetReconciler` terminates in at most $K_{\max} \le 5$ steps, visits no state twice, and never degrades alignment.

*Proof:*
1. **Well-Foundedness:** $(\mathbb{N}^3, <_{\text{lex}})$ is strictly integer-valued and well-founded (every component is a non-negative integer bounded below by $0$; no floating-point Zeno sequences are possible). Any infinite strictly decreasing chain $\Phi(0) >_{\text{lex}} \Phi(1) >_{\text{lex}} \dots$ is impossible.
2. **Strict Descent & Acyclicity:** By Step Rules 3–4, every accepted transition satisfies $\Phi(k+1) <_{\text{lex}} \Phi(k)$, so no state with equal or worse potential can ever be revisited; oscillation cycles are structurally impossible.
3. **Hard Resource Ceilings:** Beyond well-foundedness, execution is guarded by three independent finite ceilings checked before each step $k$ (tripping any ceiling logs `status="halted"` and returns `"bounded_halt"`):
   - Step ceiling: $k < K_{\max}$ with hard upper bound $K_{\max} \le 5$;
   - Wall-clock ceiling: `elapsed_seconds < max_seconds` (finite positive timeout);
   - Token ceiling: shared `BudgetTracker` remaining tokens `> 0` (integrating directly with `FactoryRuntime`'s `_write_budget_halt_journal`).
4. **Fail-Closed Exit:** If termination occurs with $\Phi(k) \neq (0, 0, \cdot)$ or $D(k) \ge 0.20$ or any hard veto active, the reconciler returns the exact failing `ReconcileStatus` (`"upstream_conflict_escalate"`, `"non_convergent_escalate"`, or `"bounded_halt"`) with the offending `AlignmentStratum`, active `REQ-*`/`NG-*` IDs, and `planning/red_thread.jsonl` sequence range. It NEVER silently relaxes a gate, skips tests, or commits partial state. $\blacksquare$

---

## 7. Architectural Decision Records (ADRs 69-1 through 69-5)

| ADR | Decision | Alternatives Considered | Rationale & Evidence |
| :--- | :--- | :--- | :--- |
| **ADR-69-1** | **Append-only hash-chained JSONL ledger (`planning/red_thread.jsonl`) with `GENESIS_HASH = "0" * 64` and `DarkOS-Ledger-Tip` trailer** | SQLite database; in-memory event log only | Human-inspectable, git-diffable, zero schema migration overhead, tamper-evident via `prev_event_sha256`/`event_sha256`, tail-truncation proof via `DarkOS-Ledger-Tip`, zero external runtime dependency; preserves portable repo layout. |
| **ADR-69-2** | **Deterministic 6-signal composite drift score $D(t)$ with partitioned 5 hard vetoes (3 immediate-escalate, 2 downward-reconcilable)** | LLM-as-judge alignment scorer; test-pass-only gate | Zero token cost, 100% reproducible in CI, immune to prompt injection and generator/judge correlated blind spots; clean veto partitioning isolates security/integrity tampering from repairable Stratum 4 worker mistakes. |
| **ADR-69-3** | **Strict downward-only 6-stratum `AlignmentStratum(IntEnum)` `0..5` (`INTENT_ANCHOR=0` .. `RELEASE_ARTIFACTS=5`) + `ImmutableGateLock` sealing** | Bidirectional auto-reconciliation (allowing code to rewrite spec/tests) | Bidirectional reconciliation enables silent spec weakening and violates [ImmutableGateLock](../../src/darkos/evolve/gate_lock.py). Downward-only directly generalizes [fleet.py](../../src/darkos/control/fleet.py)'s anti-poisoning invariant (`source_stratum <= node.stratum_tier`), reinforced by `ImmutableGateLock.capture(..., extra_paths=...)` over `planning/intent_anchor.json` and the 5 new alignment modules. |
| **ADR-69-4** | **Extract `pipeline_helpers.py` + attach `RedThreadObserver` to `_emit`** | Inline alignment/drift/reconcile logic into `ship_pipeline.py` | [ship_pipeline.py](../../src/darkos/control/ship_pipeline.py) is already at **250 LOC** (exact Standard 31 limit). Extraction keeps all control modules `<= 250 LOC` and decouples telemetry/alignment from wave orchestration. |
| **ADR-69-5** | **Fail-closed `ReconcileStatus` (`upstream_conflict_escalate` / `non_convergent_escalate` / `bounded_halt`) on non-descent, ceiling hit, or sealed-stratum contradiction** | Auto-relax ambiguity/drift thresholds after retries; auto-commit with warning | Aligns with DarkOS Gear 3 safety guarantees and `safety_gate` ([machinery.py](../../src/darkos/control/machinery.py)); prevents silent semantic corruption from entering git history. |

---

## 8. Open Questions & Risks for Phase 69.1–69.4 Build

1. **Drift Weight & Threshold Calibration:** The initial weights $(0.25, 0.25, 0.20, 0.15, 0.10, 0.05)$ and verdict boundaries (`0.20`, `0.50`) are derived from first-principles risk dominance (scope + non-goals = 50% of score). Phase 69.3 must validate false-positive and false-negative rates against a deterministic fixture suite of historical/synthetic aligned, mildly drifting, and off-course runs.
2. **Requirement-to-Test Mapping Granularity (`d_cov`):** Computing `passing_mapped_test(r, t)` requires a lightweight, non-invasive convention linking synthesized pytest tests ([test_synth.py](../../src/darkos/control/test_synth.py)) to `REQ-NNN` IDs (e.g., `@pytest.mark.req("REQ-001")` or docstring/manifest mapping in `TestLockManifest`). Relying on fragile test-name regexes alone risks false coverage gaps.
3. **Interactive vs. Headless Refinement UX Parity:** `darkos intent refine` (interactive CLI) and `run_spec_to_ship(target_dir, milestone, phase, instruction, args, on_event=None)` ([boot_session.py](../../src/darkos/control/boot_session.py)) must share one canonical `IntentRefiner` engine so headless CI invocations never drift in validation strictness from interactive sessions.
4. **Non-Goal Regex False Positives (`d_ng`):** Overly broad `forbidden_patterns` in `NonGoalClause` can trigger false downward-reconcilable vetoes on comments or docstrings. The diff scanner must match against added code lines (or AST tokens where supported) and provide exact `file:line:ng_id` diagnostics on every veto.
5. **Dual Runtime Surface Coverage:** Both the multi-phase wave pipeline ([ship_pipeline.py](../../src/darkos/control/ship_pipeline.py)) and the single-loop isolated runtime ([runtime.py](../../src/darkos/isolation/runtime.py)) execute autonomous edits (with `FactoryRuntime` emitting under `RedThreadStage = "worktree_wave"` and `metrics["mode"] = "runtime_loop"`). Phase 69.2–69.4 must share the exact same `RedThreadLedger`, `TrajectorySentinel`, and `BoundedPosetReconciler` interfaces across both loops without creating circular imports or breaching `MAX_SILENT_BROAD_EXCEPTS = 56` in [test_architecture_fitness.py](../../test/test_architecture_fitness.py).
6. **Backward Compatibility for Existing Repos & Tests:** Repositories with legacy numbered `INTENT.md` files or `TaskNode` fixtures using integer `acceptance_criteria_refs` must remain 100% green under existing test suites during incremental Phase 69.1–69.4 rollout.
