# 01 — Autonomous TDD Repair Loop & Human Merge Gate

Demonstrates `darkos boot` as a bounded test-driven repair loop, shipping verified fixes to a `factory/<milestone>-<phase>` branch gated by `darkos approve`.

## 1. Deterministic Offline Dry Run (`--mock`)

Run `darkos boot --mock` to exercise the loop without network access or LLM API keys. `MockLLMClient` returns an empty patch list, so the loop exits non-zero when tests remain unfixed (honest non-convergence):

```bash
uv run darkos boot . \
  --mock \
  --milestone M1 \
  --phase P1 \
  --max-iterations 2 \
  --executor subprocess
```

Key flags (verified via `uv run darkos boot --help`):
- `--mock`: Deterministic offline LLM client (no network calls).
- `--milestone`, `-m` / `--phase`, `-p`: Milestone and phase identifiers used to name the shipped branch.
- `--instruction`, `-i`: Task instruction passed to the loop.
- `--max-iterations`: Maximum repair iterations (default: `5`).
- `--executor`, `-e {docker,cvm,subprocess,auto}`: Test sandbox engine (default: `docker`). Host `subprocess` execution requires `DARKOS_ALLOW_HOST_EXEC=1`.
- `--allow-network`: Explicit opt-in to container egress (default is `--network none` / offline).

## 2. Bounding Token & Call Budgets

Cap LLM spend per boot session via CLI flags or environment variables:

```bash
uv run darkos boot /path/to/target-repo \
  --milestone M1 \
  --phase P1 \
  --instruction "Fix failing unit tests" \
  --max-tokens 8000 \
  --max-llm-calls 4 \
  --max-seconds 120
```

Corresponding environment variables: `DARKOS_MAX_TOKENS`, `DARKOS_MAX_LLM_CALLS`, `DARKOS_MAX_SECONDS` (explicit CLI flags override env vars). When a limit is reached, `BudgetExceededError` halts the run cleanly without modifying the checked-out branch.

## 3. `factory/<milestone>-<phase>` Branch Shipping

When tests pass on a candidate patch (and pass the AST/secret safety gate and unmodified-test check):
1. DarkOS writes a journal entry under `journal/`.
2. It commits only the patched source files plus the journal entry to a new branch named `factory/<milestone>-<phase>` (appending `-2`, `-3`, ... if that branch already exists).
3. Your original checkout (e.g., `main`) is restored and stays untouched.
4. Pass `--push` to push only that `factory/*` branch to `origin` after shipping.

## 4. Explicit Human Merge Gate (`darkos approve`)

Inspect and merge shipped factory branches into your target branch (defaults to `main`):

```bash
# List available factory/* branches
uv run darkos approve --list --repo .

# Review diff/journal and interactively confirm merge of the newest factory/* branch
uv run darkos approve --latest --target main --repo .

# Or specify a branch explicitly (add --yes / -y for non-interactive merge)
uv run darkos approve factory/M1-P1 --target main --repo .
```

`darkos approve` refuses non-`factory/*` branch names, dirty working trees, and non-interactive runs without `--yes`.

See also: [02 — Product Ontology](./02_product_ontology.md) | [Examples Index](./README.md)
