# 4. Language profiles

[← Architecture index](README.md)

The pipeline is language-neutral. Everything that depends on the target language lives in a **language profile** (`src/darkos/langs/`): how to build, how to run tests, which sandbox image to use, which programs a command may run, and how to interpret results. Usage is in the manual and in [`docs/LANGUAGES.md`](../LANGUAGES.md); this page covers the design.

## The contract

`LanguageProfile` (`langs/base.py`) is a base class whose methods cover the whole language-dependent surface of the pipeline:

- **Detection and scaffolding**: `detect(project, intent_text)` returns a score; `scaffold`, `default_source_path`, `skeleton_prompt`, `validate_source`, `safe_skeleton_path` create and vet the initial source layout.
- **Tests**: `test_prompt`, `deterministic_tests`, `validate_tests`, `extract_criteria`, `req_coverage` (REQ to test mapping) and `slice_selectors` (per-REQ test selection, page 3).
- **Commands**: `test_cmd(selectors)`, `red_baseline_cmd(files)` and an optional `pre_baseline_check_cmd()`, a cheap compile-only step run before the red baseline so a syntax error is not mistaken for a failing test.
- **Interpreting results**: `parse_red(exit_code, stdout, stderr)` returns a `RedResult` that separates genuine test failures from compile and collection errors; `simulate_red_baseline` is the mock-only escape hatch (page 2); `missing_dependency_paths` turns a build error into `dependency_discovered` candidates.
- **Environment**: the sandbox image, the programs `command_policy` may run, and the network policy.
- **Supply chain**: `sbom(path)` for the release packager.

Methods a placeholder profile has not implemented raise `NotImplementedError`; they never silently return defaults.

## Available profiles

| Profile | Status | Test command | Pre-baseline | Image | Notes |
|---|---|---|---|---|---|
| `python` | available (default) | `pytest -q --tb=short` | none | `darkos/cvm:latest` | |
| `rust` | available | `cargo test` | `cargo test --no-run` | `darkos/cvm-rust:latest` | Allowed programs `cargo`, `rustc`, `rustfmt`, `clippy-driver`. Standard-library-only crates; offline |
| `typescript` | placeholder (`available=False`) | n/a | n/a | n/a | Selecting it fails with a clear message |
| `go` | placeholder (`available=False`) | n/a | n/a | n/a | Same |

## Selection

`resolve_selected_profile` (`langs/registry.py`) picks, in order: the explicit `--lang`; the `"language"` key of `planning/factory.config.json`; `.darkos/project.json`; scored detection; finally `python`. Detection asks each **available** profile to score the project and the intent text (`detect`), and the highest score wins. On the `make`/`build` path an unavailable profile is refused with an error that lists the available ids.

## Extension

Third-party profiles register through the entry-point group `darkos.language_profiles`. This is **in-process trust**: an installed package's profile runs in the DarkOS process with the user's privileges, exactly like any installed Python package. It is not sandboxed. Only install profiles you would install code from.

## Why a profile, not a plugin sandbox

Profiles are small and declarative on purpose, so adding a language is mostly data plus one test-output parser. Everything risky the profile asks for (running a compiler, running tests) still goes through the executor and command policy, so a profile cannot widen the sandbox beyond the allowlist it declares. See decision D-08 in [rationale](12-rationale.md).

## Gaps

- Only two languages are real. The profile interface was shaped by Python and Rust, and may need changes for a language with a package-manager network step that cannot run offline.
- The Rust profile restricts to std-only crates because the sandbox is offline; there is no vendored-dependency mode yet. This is `specified`, not `running`.
