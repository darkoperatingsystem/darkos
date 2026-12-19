# 7. Budgets

[← Manual index](README.md) · Previous: [6. Language profiles](06-language-profiles.md) · Next: [8. Plans and amendment](08-plans-and-amendment.md)

A run spends model tokens, wall-clock time and model calls. darkos gives every real run a
ceiling on all three and stops with exit code **3** when one is reached, so a runaway agent
cannot spend without limit. This chapter lists the defaults, how to change them, what
happens at the ceiling and how to read the spend.

## Contents

- [The three ceilings](#the-three-ceilings)
- [Setting a budget](#setting-a-budget)
- [Precedence](#precedence)
- [Unlimited budgets](#unlimited-budgets)
- [What happens at the ceiling](#what-happens-at-the-ceiling)
- [How the budget is shared](#how-the-budget-is-shared)
- [Measured and estimated tokens](#measured-and-estimated-tokens)
- [Choosing numbers](#choosing-numbers)

## The three ceilings

| Ceiling | Default (real runs) | Flags | Environment |
|---|---|---|---|
| Tokens | 2,000,000 | `--budget-tokens AMOUNT`, `--max-tokens N` | `DARKOS_MAX_TOKENS`, `DARKOS_MAKE_MAX_TOKENS` |
| Wall-clock seconds | 3,600 | `--budget-time DURATION`, `--max-seconds N` | `DARKOS_MAX_SECONDS`, `DARKOS_MAKE_MAX_SECONDS` |
| LLM calls | 200 | `--max-llm-calls N` | `DARKOS_MAX_LLM_CALLS`, `DARKOS_MAKE_MAX_LLM_CALLS` |

`--budget-time` and `--budget-tokens` are the friendly forms; they are aliases for
`--max-seconds` and `--max-tokens` and accept units:

| Flag | Accepted values | Examples |
|---|---|---|
| `--budget-time` | seconds, or a number with `s`, `m` or `h` | `90`, `90s`, `5m`, `1.5h` |
| `--budget-tokens` | a count, or a number with `k` or `M` (case-insensitive) | `100000`, `500k`, `3M` |

A malformed value is rejected by the argument parser with exit 2:

```console
$ darkos build . --budget-time abc
darkos build: error: argument --budget-time: invalid time budget 'abc': use e.g. 90s, 5m, 1.5h
```

## Setting a budget

```bash
darkos build ~/darkos-projects/wordfreq --llm-cvm claude --budget-time 45m --budget-tokens 3M
darkos build . --llm-cvm claude --max-llm-calls 80
DARKOS_MAKE_MAX_TOKENS=500000 darkos make --from spec.md --llm-cvm claude
```

The effective values, with where each one came from, are printed by `--check`, in the
review, and in `REPORT.md`:

```text
  [ok] budget: max_tokens=2000000 (default), max_seconds=3600 (default), max_llm_calls=200 (default)
```

The source is `flag`, `env` or `default`.

## Precedence

For each ceiling, the first of these that is set wins:

1. the flag (`--max-*`; the alias flag applies only when the matching `--max-*` is absent);
2. the plain environment variable (`DARKOS_MAX_TOKENS`, `DARKOS_MAX_SECONDS`, `DARKOS_MAX_LLM_CALLS`);
3. the `make` environment variable (`DARKOS_MAKE_MAX_*`);
4. the default.

## Unlimited budgets

A value of `0` (or a negative number) means unlimited for that ceiling. A real run where
**all three** are unlimited is refused by preflight (`[FAIL] budget: no token/time/call
budget`) unless you pass `--yes-unbounded`. Setting just one ceiling to 0 is allowed and
leaves the other two in force.

`--mock` runs have no defaults at all; only the budgets you pass explicitly apply. That makes
mock runs a convenient way to test the stop behaviour without spending anything:

```console
$ darkos build . --mock --yes --budget-tokens 10
...
Status: budget_exceeded
  ! Budget exceeded: max_tokens (limit 10, used 241)
Report: .../.darkos/runs/20261219T141520Z-68b1/REPORT.md
$ echo $?
3
```

## What happens at the ceiling

- The budget is checked before every model call and between every pipeline phase. When a
  ceiling is reached, the run stops cleanly: status `budget_exceeded`, **exit 3**, and a
  partial `REPORT.md` that names the tripped ceiling and the phase reached.
- Subprocess timeouts (test runs, merges) are capped at the time you have left, so a test
  run cannot outlive the wall-clock budget.
- Nothing is merged into `main`; only `darkos approve` does that.
- To continue, raise the ceiling and run `darkos build PATH`. The pipeline starts again from
  the spec gate, so the new run spends again on the early phases
  ([chapter 4](04-make-and-build.md#resuming-and-re-running)).

The report text for this status reads: *The run was stopped because the wall-clock or token
budget was exhausted. Some phases may have completed; see the phase and spend summary above.
Raise `--max-seconds`/`--budget-time`, `--max-tokens`/`--budget-tokens`, or
`--max-llm-calls` and rebuild.*

Exit code 3 is reserved for this case, so a script can tell "ran out of budget" from "failed"
(1) and "usage error" (2).

## How the budget is shared

One budget covers the whole run. Planning, test synthesis and every worker draw from the same
counters and the same clock. When the worker phase starts, workers are given a **soft token
ceiling of 55 % of the tokens remaining at that point**, so that earlier phases cannot leave
the workers with nothing and the workers cannot consume the whole budget before the release
phase. The global ceilings above remain hard limits.

When a plan is revised during a run ([chapter 8](08-plans-and-amendment.md)), darkos also
checks time: the revision is refused if 1.5 times the unfinished tasks on its longest
dependency path, at the mean measured worker time (120 s until a worker has finished), would
not fit in the seconds left. Without a time budget this check is skipped.

## Measured and estimated tokens

`REPORT.md` prints token use as `241 tokens (estimated)` or `... (measured)`:

- **measured**: taken from usage numbers the provider returned;
- **estimated**: counted by darkos from prompt and reply length (roughly four characters per
  token) when the provider returned none.

The token ceiling is enforced on estimated counts as well, as a conservative safety limit.
The tag only tells you how far to trust the number when you compare it with your invoice or
your subscription's usage page.

Subscription logins are billed by your provider's own rules; the budget caps what darkos will
ask for, not what a plan charges.

## Choosing numbers

Starting points, not measurements: a one-file CLI like `wordfreq` is a handful of tasks and a
small fraction of the default token budget; a multi-module project can use most of it. Start
with the defaults, read the `LLM use:` line of the first `REPORT.md`, and set the next budget
to about twice what a comparable run used. Put a time budget on every unattended run
(`--budget-time 1h`), because waiting costs you even when tokens are free.
