# 02 — Product Ontology Inspection & Verification

Demonstrates inspecting the 4-tier realist ontology stack (BFO 2020, CCO, DSF-O, and normative corpus), simulating a product domain proposal, linting `.logic` axioms, and running the DL + SMT reasoner.

## 1. Check 4-Tier Ontology Status

```bash
uv run darkos ontology status
```

Observed output in this repo:
- **Core Files**: `14`, **Normative Modules**: `12`
- **Tier Verification**: `tier1_bfo`, `tier2_cco`, `tier3_dsf`, `normative_corpus` all `READY`
- Add `--json` for machine-readable telemetry.

## 2. Propose a Product Domain Ontology (Dry Run)

Simulate generating `ontology/product_domain.ttl` and `ontology/product_domain.logic` without writing files:

```bash
uv run darkos ontology propose --dry-run --json
```

Key flags (verified via `uv run darkos ontology propose --help`):
- `--target-dir`: Target repository directory (default: `.`).
- `--dry-run`: Simulate proposal without writing files.
- `--json`: Output results as JSON.

Observed dry-run result:
- `write: false`, `files_written: []`
- `classes_count: 28`, `relations_count: 19`
- `consistency`: `is_consistent: true`, `total_classes: 36`, `violations: []`

Omit `--dry-run` when you are ready to write `ontology/product_domain.ttl` and `ontology/product_domain.logic`.

## 3. Lint `.logic` Axioms with OntoLogic

Validate the factory domain `.logic` file (or pass `--file PATH` for another `.logic` file):

```bash
uv run darkos ontology lint
# Or target a specific file:
uv run darkos ontology lint --file ontology/factory_domain.logic
```

Observed output:
- `Validation passed for: ontology/factory_domain.logic`

## 4. Verify DL Consistency & SMT Invariants

Run the Description Logic reasoner and SMT co-solver:

```bash
uv run darkos ontology reasoner verify
```

Observed output:
- `Axioms Ingested: 61 class statements` (`61` satisfiable, `0` unsatisfiable)
- `INVARIANT-ONTO-001`: All 61 classes satisfiable (`C !≡ ⊥`)
- `INVARIANT-CYCLE-001`: Strict DAG (`0` cycles)
- `INVARIANT-DISJOINT-001`: Zero pairwise disjointness collisions
- Pass `--json` for structured verification output.

See also: [03 — Compliance & Local CI](./03_compliance_and_local_ci.md) | [Examples Index](./README.md)
