# DarkOS Worked Examples

Concise, runnable walkthroughs for the core DarkOS workflows.

## Prerequisites

Install dependencies and the `darkos` CLI in the repository virtual environment:

```bash
uv sync
uv run darkos doctor
```

See [the main README](../README.md) and [the user guide](../docs/HOW_TO_USE.md) for full CLI reference.

## Examples

| Example | Focus | Key Commands |
| :--- | :--- | :--- |
| [01 — TDD Repair Loop](./01_tdd_repair_loop.md) | Offline mock loop, LLM budgets, `factory/*` branch shipping, human merge gate | `darkos boot --mock`, `darkos approve` |
| [02 — Product Ontology](./02_product_ontology.md) | 4-tier BFO/CCO/DSF-O inspection, dry-run domain proposal, OntoLogic lint, DL/SMT verification | `darkos ontology status`, `propose`, `lint`, `reasoner verify` |
| [03 — Compliance & Local CI](./03_compliance_and_local_ci.md) | Environment diagnostics, speculative swarm + ontology hook, 11-gate compliance audit, local CI | `darkos doctor`, `darkos swarm run`, `verify_factory_compliance.sh`, `local_ci.sh` |
