# darkos bootstrap

Prepares a machine for `darkos make` and `darkos build`: it checks the toolchain, the sandbox, the agent logins and the tool registry, and (with `--apply`) performs only safe, local, reversible fixes.

```bash
darkos bootstrap                 # same as --check: report only, writes nothing
darkos bootstrap --apply         # create the projects dir, refresh the tool registry, write the state file
darkos bootstrap --json          # machine-readable report (schema darkos.bootstrap/v1)
```

Exit status is 1 if any check is `fail`, otherwise 0. Warnings never fail the run.

## Options

| Flag | Meaning |
|---|---|
| `--check` / `--apply` | Report only (default) / perform the safe fixes below, then re-check |
| `--json` | JSON report: `schema`, `mode`, `ok`, `summary`, `steps[]` (`name`, `status`, `detail`, `fix_hint`, `fixable`), `actions[]`, `state_path` |
| `--projects-dir DIR` | Projects directory (default `$DARKOS_PROJECTS_DIR`, else `~/darkos-projects`) |
| `--agents claude,agy,cursor,codex` | Scope the agent checks |
| `--build-darklang` | With `--apply`: `cargo build --release` of `src/darklang` (target dir is repo-relative; off by default) |
| `--update-registry` / `--no-update-registry` | With `--apply`: refresh the tool registry (default on) |
| `--set-default-agent AGENT` | With `--apply`: record the agent `darkos make` uses by default |

## Checks

| Step | fail when | warn when |
|---|---|---|
| `python`, `uv` | Python < 3.10, or no `uv` | |
| `git` | no `git` | no `user.name`/`user.email` |
| `gh` | never | missing or not authenticated |
| `container-runtime` | neither docker nor podman answers `info` within 10 s | |
| `cvm` | not found (env `CVM_BIN`, tool registry, PATH) or `--version` fails | |
| `agent:<name>` | never | CLI missing, or no subscription login |
| `agents-usable` | no selected agent has both CLI and subscription login | |
| `darklang` | never | binary not found (needed by the native tier) |
| `tool-registry` | never | file missing, older than 7 days, or lacks `darkos`/`cvm` |
| `projects-dir` | exists but is not writable | does not exist |
| `ci-receipts` | never | `DARKOS_RECEIPT_DIR` / `DARKOS_RECEIPT_SIGNERS` not set (see [CI_RECEIPTS.md](CI_RECEIPTS.md)) |

Agent logins are detected by file existence only (`~/.claude/.credentials.json` or `CLAUDE_CODE_OAUTH_TOKEN`; `~/.gemini/antigravity-cli/antigravity-oauth-token`; `~/.config/cursor/auth.json`; `~/.codex/auth.json`). Contents are never read, printed or copied. An API-key variable alone is reported as "not a subscription login".

## What `--apply` does and does not do

Does: create the projects directory; run the registry update; write `~/.config/darkos/bootstrap.json` (override the directory with `DARKOS_CONFIG_DIR`); optionally build darklang.

Never: install system packages, log in to anything, touch credentials, create users or keys. For everything else it prints the command for you to run.

## State file

`darkos.bootstrap.state.load()` returns `{schema, last_run, versions, projects_dir, agents_checked, agents_usable, default_agent}`. `default_agent` is the explicit `--set-default-agent` value, else the first usable agent on first run; later runs never overwrite it.

## Registry sync

darkos lives outside the default `~/src` scan root, so `--apply` runs `tool-registry.py update --root ~/src --root ~/darkos` and then verifies that `darkos` and `cvm` are present and available. The script is found via `DARKOS_TOOL_REGISTRY_SCRIPT`, else `~/src/swe-skills-2/scripts/tool-registry.py`. The registry file is `~/.local/share/swe-skills/tool-registry.json` (override `DARKOS_TOOL_REGISTRY`; the same path is passed to the script).
