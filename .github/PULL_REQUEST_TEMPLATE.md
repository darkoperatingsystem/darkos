## Summary

<!-- What changes, and why. One paragraph is enough. Link the issue or roadmap item (for example "Closes #123" or "(B3.4)"). -->

Closes #

Base branch: <!-- main, or the feature branch this stacks on -->

Type: <!-- feat | fix | test | refactor | docs | ci -->

## Behavior change

<!-- Describe any change to CLI output, file formats, run-directory layout, or exit codes. Write "None" if there is none. -->

## Verification

Paste the tail of the output of the full gate. A `--fast` run is not valid for merge.

```text
./scripts/local_ci.sh
...
local CI passed
```

- [ ] `./scripts/local_ci.sh` passes on this branch (full gate, not `--fast`)
- [ ] New or changed behavior has tests (name the test files): 
- [ ] `uv run python scripts/ci_ratchet.py` does not raise any count (no baseline edits to hide a violation)

## Changelog and docs (Standard 44)

- [ ] `docs/CHANGELOG.md` has a new entry under `[Unreleased]`, with the test evidence
- [ ] Living docs checked for drift (`README.md`, `docs/HOW_TO_USE.md`, `docs/ARCHITECTURE.md`, `docs/PRODUCT_BROCHURE.md`)
- [ ] If a capability changed: `docs/capabilities.json` and `docs/CAPABILITIES.md` updated, and `uv run darkos capabilities --verify` passes
- [ ] `uv run darkos docs verify` passes (generated counts and links)

## Security and portability

- [ ] No secrets, credentials, keys, or personal data in the diff, fixtures, or logs
- [ ] No machine-specific absolute paths (for example `/home/<user>/...`) in code, tests, or docs
- [ ] Tests do not depend on dotfiles or keys in the home directory
- [ ] Changes to isolation, sandboxing, command execution, or input handling were reviewed for injection and privilege impact (describe below, or write "Not applicable")

Security notes:

<!-- Not for vulnerabilities. Report those privately under SECURITY.md, not in this pull request. -->

## Review notes

<!-- Anything a reviewer should look at first, known limits, or follow-up work. -->
