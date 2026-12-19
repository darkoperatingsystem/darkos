# 6. Language profiles

[← Manual index](README.md) · Previous: [5. Intent and the anchor](05-intent-and-anchor.md) · Next: [7. Budgets](07-budgets.md)

A **language profile** holds everything darkos needs to know about one programming
language: how to lay out a project, how tests are written and named, how a failing test run
is read, which sandbox image runs the tests, and which programs workers may run. You pick
one with `--lang`; the rest of the pipeline is the same for every language.

## Contents

- [Which languages work](#which-languages-work)
- [Choosing a profile](#choosing-a-profile)
- [What each profile does](#what-each-profile-does)
- [Rust notes](#rust-notes)
- [Sandbox images](#sandbox-images)
- [Requirement-named tests](#requirement-named-tests)
- [Adding a language](#adding-a-language)

## Which languages work

| `--lang` | Status | Notes |
|---|---|---|
| `python` | available (default) | Tests run with `pytest`. Sandbox image `darkos/cvm:latest`. |
| `rust` | available | Tests run with `cargo test`. Sandbox image `darkos/cvm-rust:latest`. |
| `typescript` | placeholder | Registered so the id is known; stops with an error. |
| `go` | placeholder | Registered so the id is known; stops with an error. |

A placeholder fails before any model call and exits **2**:

```console
$ darkos make "..." --lang go --mock --plan-only
error: --lang 'go' profile not implemented yet; see docs/LANGUAGES.md
$ echo $?
2
```

(The message names `docs/LANGUAGES.md`; this chapter is the current documentation for it.)
An id that is not registered at all exits 2 and lists the known ids:

```console
$ darkos make "..." --lang cobol --mock --plan-only
error: unknown --lang 'cobol'. Known ids: ['go', 'python', 'rust', 'typescript']
```

## Choosing a profile

Both `make` and `build` resolve the language in this order; the first match wins:

1. `--lang ID` on the command line.
2. A `"language"` key in the project's `planning/factory.config.json`.
3. The `language` field in `.darkos/project.json`, which `darkos make` writes from the
   profile it used.
4. Detection: each available profile scores the project and `INTENT.md`, and the best score
   wins. The Rust profile scores 0.95 for a `Cargo.toml`, 0.85 for any `.rs` file, 0.8 for a
   backticked `src/*.rs` path in the intent, 0.4 for the words *rust* or *cargo*, and 0.05
   otherwise.
5. `python`.

The chosen language appears in the review (`Language : rust`) and is stored in
`.darkos/project.json`, so `darkos build` on the same project keeps using it.

```bash
darkos make --lang rust --from spec.md --name wordfreq --llm-cvm claude
darkos build ~/darkos-projects/wordfreq          # still rust: read from project.json
```

State the language in your prose as well as on the command line, and use file extensions in
your file layout (`` `src/main.rs` ``), because requirements are traced to files.

## What each profile does

| Aspect | Python | Rust |
|---|---|---|
| Source files | `*.py` | `*.rs` |
| Tests live in | `test/` (or `tests/`) | `tests/` |
| Test command | `pytest -q --tb=short [selectors]` | `cargo test [-- selectors]` |
| Red baseline | `pytest -q --tb=short <files>` | `cargo test` |
| Scaffold | `pytest.ini` with `pythonpath = src .` and `testpaths = tests test`, written only when the project has no pytest config | `Cargo.toml` (edition 2021), and `src/main.rs` or `src/lib.rs` |
| Default test timeout (override with `--test-timeout`) | 60 s | 180 s |
| Lint and format commands the profile declares (the `make`/`build` pipeline does not run them) | `flake8 src`, `black src` | `cargo clippy --all-targets -- -D warnings`, `cargo fmt --check` |
| `.gitignore` | `.darkos/`, `__pycache__/`, `*.pyc`, `.venv/`, `.pytest_cache/`, `node_modules/` | `.darkos/`, `/target/`, `Cargo.lock`, editor folders |

The **red baseline** is the point where darkos runs the freshly generated tests against the
empty implementation and checks that they fail for the right reason. A test that cannot run
(a collection or compile error) is classed as invalid rather than red, and stops the run
before any worker is paid for. The tests are then committed and locked by hash
(`Lock acceptance tests (Phase 3 red baseline)`); a worker that edits one gets
`gate_lock_violation`.

## Rust notes

- **Standard library only.** Code the factory writes for Rust must not add crates.io
  dependencies. The scaffold and the prompts forbid it.
- **No network in the sandbox.** Tests run offline (`--network none`). A project that needs
  third-party crates must check in a `vendor/` directory and a `.cargo/config.toml`. Offline
  fetch failures are reported as invalid red baselines with a "vendor or allow registry
  access" reason.
- **`--allow-network` exists only on `darkos boot`**, the repair loop. `make` and `build` have
  no flag that opens registry access, by design.
- **Read the red baseline from the output, not the exit code.** Compile errors and test
  failures both exit 101; darkos parses the output to tell them apart.
- **Build the image once:** `darkos bootstrap --apply --build-image --lang rust` (or
  `darkos image build --lang rust`).

## Sandbox images

| Image | Used for | Build |
|---|---|---|
| `darkos/cvm:latest` | Python projects; the default | `darkos bootstrap --apply --build-image` |
| `darkos/cvm-rust:latest` | Rust projects | `darkos bootstrap --apply --build-image --lang rust` |

The preflight checks that the right image exists before the build starts, so a missing
image stops the run before any model call ([chapter 4](04-make-and-build.md#preflight---check)).
Agents run in a separate `cvm` sandbox ([chapter 2](02-install-and-bootstrap.md)); the images
above are where tests and red baselines run.

## Requirement-named tests

Generated tests carry the requirement they cover in their name, so a worker can be verified
against only its own requirements while other tasks are still red
([chapter 8](08-plans-and-amendment.md)):

| Requirement | Python test | Rust test |
|---|---|---|
| `REQ-3` | `test_req_003_<slug>` | `fn req_003_<slug>` |

`REQ-1` never matches `REQ-10`. If a test cannot be selected by name exactly, the worker runs
the whole suite instead. Passing `--test-cmd` turns slicing off.

## Adding a language

A third party can register a profile through the `darkos.language_profiles` entry-point
group; a built-in profile means implementing the profile interface and registering it.
This is developer work, described in
[the architecture documentation](../architecture/04-language-profiles.md). Note the trust
model there: an installed profile runs in the darkos process with your privileges.
