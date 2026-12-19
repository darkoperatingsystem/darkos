# Contributing to DarkOS

Thanks for helping improve DarkOS. This guide covers the development loop, the
gate a change must pass, and the commit, changelog, and pull request conventions.

By participating you agree to abide by the [Code of Conduct](CODE_OF_CONDUCT.md).
For security problems, do **not** open a public issue. See [SECURITY.md](SECURITY.md).

## Before you start

- For a bug, check [existing issues](https://github.com/darkoperatingsystem/darkos/issues)
  first and use the bug form.
- For a larger change, open a feature request or discuss the approach in an
  issue before writing code. Small fixes and docs corrections can go straight to
  a pull request.
- Questions and usage help: see [SUPPORT.md](SUPPORT.md).

## Development setup

DarkOS uses [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer
(`requires-python = ">=3.12"` in `pyproject.toml`).

```bash
uv sync --locked            # create .venv from uv.lock (the gate uses --locked)
uv run darkos --help        # confirm the CLI runs
```

Plain `uv sync` also works for day-to-day development. The full gate always uses
`--locked`.

## The development loop

Run these from the repository root while you work.

```bash
uv run pytest test -q -p no:cacheprovider     # unit and integration tests
uv run python scripts/ci_ratchet.py           # ruff and mypy counts must not rise
PYTHONPATH=src uv run lint-imports --no-cache # import-layer contracts (.importlinter)
```

- The tests live in `test/`. The default run skips tests marked `live`, which
  need sibling ecosystem checkouts; run those with `-m live` only when you have
  them.
- The ratchet does not require zero warnings. It fails only if a rule's count
  rises above `ci/ratchet-baseline.json`. Do not raise the baseline to make a
  change pass; fix the new violation.
- Coverage floor: `fail_under` in `pyproject.toml` (currently 86%).

## The full gate

Before you push or open a pull request, run the full gate:

```bash
./scripts/local_ci.sh           # full gate; this is the merge check
./scripts/local_ci.sh --fast    # inner loop only; NOT valid for merge
```

The full gate runs, in order: locked sync; a build of the native `darklang`
binary with `cargo` (it needs `cargo`, or a prebuilt binary set through
`DARKLANG_BIN`); the ratchet; the import contracts; the test suite with coverage
and a randomized-order run (report-only); `scripts/verify_factory_compliance.sh`;
`uv run darkos capabilities --verify --run-commands`;
`uv run darkos changelog verify`; and `uv run darkos docs verify`.
`--matrix` also runs the tests on Python 3.12 to 3.15.

No hosted test workflow runs on pull requests; the local gate is the check that
counts. Paste the tail of its output (`local CI passed`) into the pull request.

## Commits

Use [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>): <concise subject>
```

Types used in this repository: `feat`, `fix`, `test`, `refactor`, `docs`, `ci`.
The scope is optional. Use the imperative mood and keep the subject short. Put
the reasoning in the body, and reference the issue or roadmap item (for example
`(B3.4)`) where one applies.

```
feat(steer): REQ-traced steering constraints as plan revisions and watch --plan (B3.4)
fix(security): sanitize shell process calls and cypher string literals
```

- Keep logic changes separate from mechanical formatting or generated-file
  updates.
- Do not commit secrets, credentials, private keys, or machine-specific absolute
  paths (for example `/home/<user>/...`). Use repository-relative paths.

## Branches

Use `feature/<name>`, `fix/<name>`, or `refactor/<name>` (see
`FACTORY_INSTRUCTIONS.md` section 6.1). Branches for stacked work may be based on
another feature branch; say so in the pull request.

## Changelog and documentation (Standard 44)

Every change that alters behavior, adds a capability, or fixes a defect updates
`docs/CHANGELOG.md` in the same pull request:

- Add a structured entry under `## [Unreleased]` (newest first). Name the
  feature or fix, the behavior change, and the test file that covers it.
- Update any living documentation that drifted: `README.md`,
  `docs/HOW_TO_USE.md`, `docs/ARCHITECTURE.md`, `docs/PRODUCT_BROCHURE.md`.
- If you add or change a capability, update `docs/capabilities.json` and
  `docs/CAPABILITIES.md` (Standard 45) and check them with
  `uv run darkos capabilities --verify`.
- Counts quoted in prose are generated. Run `uv run darkos docs verify`; it
  fails on stale counts and broken relative links.

## Pull requests

- Keep a pull request to one logical change. Large work should be split into a
  stack of small pull requests, each based on the previous branch.
- Fill in the pull request template. Its checklist includes the local gate, the
  changelog entry, and the security and portability review.
- Merge with a **merge commit** (`Merge pull request #N`). Merge commits keep
  stacked pull requests traceable. Do not squash or rebase-merge a stack.
- Update the branch with the base branch before merging. Resolve conflicts
  locally and re-run the full gate.

Reviews and merges are performed by a maintainer. A pull request is not merged
until the maintainer approves it and the local gate output is attached.

## Security and sensitive content

- Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).
- Never add credentials, tokens, private keys, or customer or personal data to
  fixtures, tests, logs, or docs. Use synthetic values and `mktemp`-style
  temporary files created by the test itself.
- Tests must not depend on dotfiles, keys, or other files in your home
  directory. Create fixtures inside the test (for example with pytest's
  `tmp_path`), so the suite passes on a clean CI runner.

## Agents and automated contributors

AI coding agents follow `AGENTS.md`, `CLAUDE.md`, and `FACTORY_INSTRUCTIONS.md`.
Those documents take precedence over this file where they are stricter. A human
maintainer always makes the merge decision.
