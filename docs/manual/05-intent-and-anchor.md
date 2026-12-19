# 5. INTENT.md and the intent anchor

[← Manual index](README.md) · Previous: [4. make and build](04-make-and-build.md) · Next: [6. Language profiles](06-language-profiles.md)

`planning/INTENT.md` is the one document you review and edit. Everything downstream (the
plan, the tests, the workers) is checked against it. This chapter explains its format, what
the spec gate scores, what "sealing" means, and the `darkos align` and `darkos intent`
commands that inspect and refine it.

## Contents

- [The seven sections](#the-seven-sections)
- [Writing good requirements](#writing-good-requirements)
- [The spec gate](#the-spec-gate)
- [Sealing: the intent anchor](#sealing-the-intent-anchor)
- [Editing after a seal](#editing-after-a-seal)
- [The red thread ledger](#the-red-thread-ledger)
- [darkos align](#darkos-align)
- [darkos intent refine](#darkos-intent-refine)
- [Signing the anchor with a key](#signing-the-anchor-with-a-key)

## The seven sections

`darkos make` drafts this file; you can also write it by hand and use `darkos build`. The
drafter's instructions require exactly these sections, in this order:

```markdown
# Intent: wordfreq

## 1. Problem Statement
What and why, restating only what your prose says.

## 2. Context and Assumptions
- ASSUMPTION: anything not in your prose goes here, one line each.

## 3. Constraints
- Constraints stated in your prose.

## 4. Architecture and File Layout
- `src/wordfreq.py`

## 5. Quantitative Acceptance Criteria
- [ ] REQ-1: `wordfreq FILE` prints the ten most common words, most frequent first, and exits 0 `src/wordfreq.py`
- [ ] REQ-2: `wordfreq MISSING` exits 2 and writes an error to stderr `src/wordfreq.py`

## 6. Non-Goals
- No stop-word filtering, no Unicode normalisation.

## 7. Open Questions
- None.
```

| Section | Used for |
|---|---|
| 1 Problem Statement | The problem text that the spec gate and the planner read. Must not be empty. |
| 2 Context and Assumptions | Everything the drafter added beyond your prose, each as an `ASSUMPTION:` line. Review these first: they are decisions you did not make. |
| 3 Constraints | Rules the implementation must respect. |
| 4 Architecture and File Layout | Backticked relative paths with a file extension (`` `src/app.py` ``). These become the files the planner assigns to tasks. Do not list test files; tests are generated and locked separately. |
| 5 Quantitative Acceptance Criteria | One checkbox bullet per requirement. Each becomes a `REQ-n` that is planned, tested and traced. |
| 6 Non-Goals | What is out of scope. These are append-only once sealed and shown in the anchor. |
| 7 Open Questions | Genuinely unanswerable questions. A question your prose already answers belongs in the section where the answer applies. |

Never leave `TBD`, `TODO`, `FIXME` or `???` in the file; each is a blocker.

## Writing good requirements

A requirement line has the form

```text
- [ ] REQ-<n>: <measurable predicate> `<owning/relative/path.ext>`
```

- **Measurable.** The sentence must contain a number, a comparison, or a verb of observable
  behaviour such as *returns*, *exits*, *raises*, *rejects*, *emits*, *creates*, *passes*,
  *fails*, *must*, *halts*. "Handles errors gracefully" is not measurable; "exits 2 and
  prints an error to stderr when FILE does not exist" is.
- **Owned.** The line names the file that implements it in backticks. The planner uses the
  path to decide which task owns the requirement and which files that task may write.
- **Traceable.** The number is the identity. Tests are named after it (`test_req_003_...` in
  Python, `fn req_003_...` in Rust), commits carry a `DarkOS-Reqs:` trailer, and
  `darkos steer --req REQ-003` binds a constraint to it.
- **Faithful.** Every requirement must come from your prose, and every sentence of your
  prose should map to a `REQ` or an `ASSUMPTION:` line. After drafting, darkos warns when a
  backticked token, a `--flag` or an exit code in your prose does not appear in the file
  (`the spec mentions X but the drafted INTENT.md does not; check it was not dropped`).

## The spec gate

Phase 1 of the pipeline scores `INTENT.md` for ambiguity and refuses to build above the
threshold (default `0.25`, `--ambiguity-threshold`). The score is deterministic and is the
sum of these penalties, capped at 1.0:

| Finding | Severity | Adds |
|---|---|---|
| Problem statement is empty | blocker | 0.35 |
| No acceptance criteria | blocker | 0.35 |
| Some criterion lacks a measurable predicate (fewer than three words, or no number, comparison, listed verb or backticked path) | blocker | 0.35 |
| A `TBD`/`TODO`/`FIXME`/`???` marker in the problem or criteria | blocker | 0.35 |
| No file path referenced anywhere | warning | 0.15 |
| No non-goals | warning | 0.15 |
| Extra findings from an LLM critique, when one is attached | blocker 0.35 / warning 0.15 | |

Consequences you can rely on:

- Any single blocker (0.35) fails the gate.
- One warning (0.15) passes; **two warnings (0.30) fail**. In practice, always include at
  least one backticked path and one non-goal.
- A score of `0.00` is the normal result for a well-formed intent.

If the score is within the threshold, the gate then verifies the intent's logical invariants
with the DarkLang verifier (SMT). Without the verifier the gate fails closed, unless you pass
`--allow-mock-smt` (or `--mock`). See [chapter 2](02-install-and-bootstrap.md) for building
it.

During `darkos make`, the same gate validates each draft, and findings go back to the agent
for up to two repair rounds ([chapter 4](04-make-and-build.md#the-seven-steps-of-make)). A
run stopped by the gate has status `spec_ambiguous` and exit 1.

## Sealing: the intent anchor

When you confirm the review, darkos **seals** the intent. Sealing writes
`planning/intent_anchor.json` and commits it together with `INTENT.md` as `Seal intent
anchor`. The anchor records:

- `anchor_id` (`anc-` plus 16 hex digits) and `anchor_sha256`, a hash over the anchor's
  canonical content;
- `source_intent_sha`, the SHA-256 of the exact `INTENT.md` bytes that were sealed;
- `spec_hash`, a hash of the specification as the planner will see it;
- each requirement (`req_id`, text, whether it is `measurable`, its target paths) and each
  non-goal;
- the `target_paths`, `ambiguity_score`, `smt_verified`, and a creation time;
- `hmac_sha256`, `null` unless you set a signing key
  ([below](#signing-the-anchor-with-a-key)).

The anchor is the reference the rest of the run is measured against. Workers may narrow work
(through [steering](09-steering-and-observation.md)) but cannot override a sealed anchor.
Commits made during the run carry trailers that tie them back to it:
`DarkOS-Anchor-ID`, `DarkOS-Spec-Hash`, `DarkOS-Alignment`, `DarkOS-Ledger-Tip`, plus
`DarkOS-Reqs` and `DarkOS-Plan-Rev`.

A real example of the first lines of an anchor:

```json
{
  "ambiguity_score": 0.0,
  "anchor_id": "anc-7cf0dbd8d96c9620",
  "hmac_sha256": null,
  "requirements": [
    { "measurable": true, "req_id": "REQ-1", "target_paths": ["src/wordfreq_main.py"], "...": "..." }
  ],
  "smt_verified": true,
  "version": "1.0"
}
```

## Editing after a seal

You may edit `INTENT.md` at any time between runs. The old anchor then no longer matches
the file (`source_intent_sha_mismatch`). The next `darkos build` notices this and seals a
fresh anchor from your edited file before it runs, so there is no extra step.

```bash
$EDITOR planning/INTENT.md
darkos build .            # re-seals, reviews, asks for confirmation, runs
```

Do not edit `INTENT.md` during a run. To change direction mid-run, use
[`darkos steer`](09-steering-and-observation.md), which records your instruction instead
of changing the sealed file.

## The red thread ledger

Each pipeline phase appends one record to `planning/red_thread.jsonl`: the phase (`stage`),
the anchor and spec hashes, the requirement ids it covered, its status, and the hash of the
previous record. The result is a hash chain, so removing or editing a record breaks
verification. Statuses, from best to worst, are `aligned`, `reconciled`, `drifting`,
`escalated`, `off_course` and `halted`.

The ledger is tamper-evident, not tamper-proof: someone who can rewrite the whole file can
recompute the chain. See [the architecture notes](../architecture/03-control-layer.md) for
what the sentinel does with it during a run.

## darkos align

`darkos align` verifies that the repository is still on the sealed intent. All three
subcommands take `--repo DIR` (the repository root) and `--json`.

| Command | What it does |
|---|---|
| `darkos align status` | Verifies the anchor and the ledger chain and prints a verdict. |
| `darkos align trace [--req REQ-n]` | Prints the ledger lineage: one line per record with its stage, status and requirement ids. |
| `darkos align reconcile [--dry-run] [--max-steps N] [--max-seconds S]` | Bounded downward reconciliation toward the anchor. It never resets dirty files. `--dry-run` inspects only. |

Exit codes: `0` aligned, `1` error (for example a missing anchor or a mismatched hash), `2`
drifting.

```console
$ darkos align status --repo .
[DarkOS Align] DRIFTING score=0.200 anchor=anc-7cf0dbd8d96c9620 events=5 uncovered=[]
$ echo $?
2
```

```console
$ echo "- extra" >> planning/INTENT.md
$ darkos align status --repo .
Error: source_intent_sha_mismatch
$ echo $?
1
```

A halted or partial run legitimately reports `DRIFTING`: the ledger does not yet cover every
requirement. Requirements that no phase has covered are listed in `uncovered=[...]`.

## darkos intent refine

`darkos intent refine` is the standalone version of the refine-and-seal step that `make` and
`build` run for you. Use it to bring a hand-written `INTENT.md` to a sealed state without
running a build.

```bash
darkos intent refine --repo . --headless --allow-mock-smt            # check only
darkos intent refine --repo . --headless --allow-mock-smt --seal --accept-generated
```

| Flag | Meaning |
|---|---|
| `--repo DIR` | Repository root. |
| `--instruction TEXT` | Optional clarifying instruction. |
| `--threshold X` | Maximum ambiguity (default 0.25). |
| `--max-rounds N` | Refinement rounds, 1 to 5 (default 3). |
| `--headless` | Run without terminal prompts. |
| `--seal` | Write `planning/intent_anchor.json` when the intent converges. |
| `--accept-generated` | In headless mode, accept clauses the heuristic or an LLM generated. Refused otherwise, so unattended runs cannot silently rewrite your intent. |
| `--allow-mock-smt` | Allow mock SMT when the DarkLang verifier is absent. |
| `--json` | Structured report. |

A converged check prints `[DarkOS Intent Refiner] CONVERGED | ambiguity=0.00 | smt=True | rounds=0`.
Refinement never drops existing non-goals; they are append-only.

The other `darkos intent` subcommands (`compile`, `check`, `firedrill`) belong to the
DarkLang toolchain and are listed in the [command reference](reference/commands.md#darkos-intent).

## Signing the anchor with a key

By default the anchor is protected by hashes only. To make it tamper-evident against
someone who can rewrite the repository, set a key **before sealing**, and keep that key
outside the repository:

```bash
export DARKOS_ANCHOR_HMAC_KEY="<long random secret>"   # or DARKOS_GATE_LOCK_KEY
darkos build .
```

The anchor then carries `hmac_sha256`. From then on, verification needs the same key; an
anchor signed with a key fails with `hmac_key_required` when the key is missing and
`hmac_sha256_mismatch` when it is wrong. The anchor reads `DARKOS_ANCHOR_HMAC_KEY` first and
falls back to `DARKOS_GATE_LOCK_KEY`. Never commit the key.
