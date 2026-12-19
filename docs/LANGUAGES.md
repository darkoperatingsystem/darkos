# Language Profiles

The Dark Software Factory uses **language profiles** to route all language-specific
behaviour — skeleton prompts, test synthesis, red-baseline parsing, sandbox environment
variables, and more — through a single, swappable abstraction.

## Supported languages

| ID | Status | Notes |
|----|--------|-------|
| `python` | ✅ Available | Full support — this is the factory default |
| `rust` | ✅ Available | Cargo + clippy/fmt; sandbox image `darkos/cvm-rust:latest` |
| `typescript` | 🚧 Placeholder | Not yet implemented |
| `go` | 🚧 Placeholder | Not yet implemented |

Placeholder profiles are registered (so `--lang go` is a known ID) but raise
`NotImplementedError("... profile not implemented yet; see docs/LANGUAGES.md")` when any
method is called. Attempting to run a build with a placeholder profile will fail early with
a clear message.

### Rust notes

- Scaffold writes `Cargo.toml` (edition 2021), `src/lib.rs` and/or `src/main.rs` with `todo!()` stubs.
- Acceptance tests live under `tests/*.rs`; red baseline is `cargo test` (reads FAILED output, not exit code alone — compile errors and test failures both exit 101).
- Build the sandbox with `darkos bootstrap --apply --build-image --lang rust` (or `darkos image build --lang rust`).
- **Crate network policy (hermetic):** the runtime sandbox stays offline (`CVMExecutor.offline=True` → `--network none`). Factory-synthesized Rust is **std-only** (prompts and scaffolds must not add crates.io deps). Project crates need a checked-in `vendor/` (plus `.cargo/config.toml`) **and** an explicit `--allow-network` (or a future `--allow-crates`) to reach a registry; offline fetch failures are `invalid` red baselines with a “vendor or allow registry access” reason. Do not open registry egress by default (Inv-SEC-04).

---

## The `LanguageProfile` interface

All profiles implement `darkos.langs.base.LanguageProfile`. The key surface:

```python
class LanguageProfile:
    id: str                        # e.g. "python"
    available: bool                # False for placeholders
    fence_lang: str                # markdown fence tag, e.g. "python"
    source_exts: tuple[str, ...]   # e.g. (".py",)
    target_path_re: re.Pattern     # regex for `src/...` paths in INTENT.md
    gitignore: str                 # .gitignore contents
    test_dirs: frozenset[str]      # e.g. {"test", "tests"}
    test_globs: tuple[str, ...]    # e.g. ("test_*.py", "*_test.py", "conftest.py")
    copy_ignore_patterns: tuple    # dirs/globs to skip when staging the COW workspace
    sandbox_image: str             # OCI image for sandboxed execution
    sandbox_env: dict[str, str]    # env vars injected into the sandbox
    allowed_programs: frozenset    # programs the command policy allows
    lint_cmd: str
    fmt_cmd: str
    layout_rules: dict
    worker_prompt_fragment: str
    timeouts: dict[str, float]

    def detect(self, project, intent_text) -> float: ...
    def scaffold(self, project, intent_text) -> list[str]: ...
    def default_source_path(self, milestone, phase) -> str: ...
    def skeleton_prompt(self, targets, intent) -> tuple[str, str]: ...
    def validate_source(self, rel, content) -> str | None: ...
    def safe_skeleton_path(self, rel, allowed) -> bool: ...
    def extract_criteria(self, spec) -> list[str]: ...
    def test_prompt(self) -> str: ...
    def deterministic_tests(self, spec) -> tuple[str, str]: ...
    def validate_tests(self, rel, content) -> str | None: ...
    def extract_req_entries(self, spec) -> list[tuple[str, str]]: ...
    def req_coverage(self, repo, rel_paths, spec) -> dict[str, tuple[str, ...]]: ...
    def slice_selectors(self, symbols) -> tuple[str, ...] | None: ...
    def missing_dependency_paths(self, output) -> tuple[str, ...]: ...
    def test_cmd(self, selectors=()) -> str: ...
    def red_baseline_cmd(self, files) -> str: ...
    def parse_red(self, exit_code, stdout, stderr) -> RedResult: ...
    def sbom(self, path) -> Any: ...
```

`RedResult` is a dataclass: `kind` ∈ `{"red", "green", "invalid"}`, `failed_count: int`,
`reason: str`.

### Test names carry the requirement

Synthesized tests are named after the requirement they cover, so a task can be verified against
just its REQs: `REQ-003` becomes `test_req_003_<slug>` in Python and `fn req_003_<slug>` in Rust
(`req_token` in `darkos.langs.base`). `req_coverage` maps each REQ to the test symbols whose name
carries its token on an identifier boundary (`req_1` never matches `req_10`); the older
`acceptance_NN_` ordinal names still match. `slice_selectors` turns covered symbols into
`test_cmd` selectors: pytest node ids for Python, test-function name filters for Cargo. It returns
`None` when the symbols cannot be selected exactly (Rust: a file-only symbol, since an unmatched
cargo filter passes vacuously), and the worker then runs the whole suite.

`missing_dependency_paths` reads a failing test run for imports of files that do not exist yet
(Python `ModuleNotFoundError`/`ImportError`, Rust `unresolved import crate::x`) and returns the
candidate source paths; the worker reports them as a `DependencyDiscovered` (see `docs/MAKE.md`).

---

## Using `--lang`

Pass `--lang <id>` to `darkos make` or `darkos build` to select a language profile:

```bash
darkos make --lang python "Build a URL shortener in Python"   # default
darkos make --lang rust   "Build a word-frequency CLI in Rust"
```

Unknown IDs produce exit code 2 with the list of known ids:

```
error: unknown --lang 'cobol'. Known ids: ['go', 'python', 'rust', 'typescript']
```

The selected language is persisted in `.darkos/project.json` and shown in the
review/preflight output.

---

## Registering a third-party profile

**Entry-point (recommended)**

In your package's `pyproject.toml`:

```toml
[project.entry-points."darkos.language_profiles"]
mylang = "mypkg.mylang_profile:MyLangProfile"
```

The class is instantiated with no arguments and registered automatically at import time.

**Programmatic registration**

```python
from darkos.langs.registry import register
from darkos.langs.base import LanguageProfile

class MyLangProfile(LanguageProfile):
    id = "mylang"
    available = True
    # ... implement all methods ...

register(MyLangProfile())
```

---

## Implementing a new built-in profile

1. Create `src/darkos/langs/<lang>_profile.py` (keep < 300 lines).
2. Subclass `LanguageProfile` and set `available = True`.
3. Implement every method/attribute in the interface above.
4. Register it in `langs/registry.py::_bootstrap()`.
5. Remove the placeholder `_make_placeholder("<lang>")` call.
6. Add a golden test in `test/test_langs.py` proving the new profile returns
   the expected strings (pytest.ini equivalent, test command, red-baseline regexes).
7. Update this document and `docs/CHANGELOG.md`.
