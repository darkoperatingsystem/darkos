# 13. Configuration

[← Manual index](README.md) · Previous: [12. Command reference](12-command-reference.md) · Next: [14. Troubleshooting and FAQ](14-troubleshooting-and-faq.md)

darkos has no global settings file you must edit. Behaviour comes from command-line flags,
environment variables, a few per-project files and built-in defaults. This chapter lists them
all, so you can find where a value comes from.

## Contents

- [Where a value comes from](#where-a-value-comes-from)
- [Per-project files](#per-project-files)
- [planning/factory.config.json](#planningfactoryconfigjson)
- [Locations on your machine](#locations-on-your-machine)
- [Environment variables](#environment-variables)
- [Settings that are not configurable](#settings-that-are-not-configurable)

## Where a value comes from

For the settings of `make` and `build`, the first of these that is set wins:

1. a command-line flag;
2. an environment variable;
3. a per-project file (`planning/factory.config.json`, `.darkos/project.json`);
4. the built-in default.

The budget ceilings add one more step between 2 and 3, described in
[chapter 7](07-budgets.md#precedence). `darkos make --check` and the review print the
effective values of the budget and of the language, so you do not have to work them out.

## Per-project files

| File | Written by | Holds | Committed |
|---|---|---|---|
| `planning/PROMPT.md` | `make` | your prose, verbatim | yes |
| `planning/INTENT.md` | `make`, or you | the reviewed specification ([chapter 5](05-intent-and-anchor.md)) | yes |
| `planning/intent_anchor.json` | the seal step | the sealed intent | yes |
| `planning/red_thread.jsonl` | the pipeline | the phase ledger | yes (by the pipeline) |
| `.darkos/project.json` | `make` | `slug`, `created_by`, `language` | no (`.darkos/` is git-ignored) |
| `.darkos/runs/<id>/` | every run | run record ([chapter 10](10-reports-and-run-dirs.md)) | no |
| `planning/factory.config.json` | `darkos init`, or you | repository node manifest (below) | yes |

`darkos make` does not create `factory.config.json`; `darkos init` does.

## planning/factory.config.json

This JSON object describes a repository as a node in a DarkOS fleet. For the spec-to-ship
path only two parts matter, and the rest is read by the fleet, ontology and substrate
commands.

```json
{
  "name": "wordfreq",
  "slug": "wordfreq",
  "version": "0.1.0",
  "language": "rust",
  "isolation": {
    "executor": "docker",
    "image": "darkos/cvm:latest",
    "memory_limit": "2g",
    "cpu_limit": "2.0",
    "pids_limit": 256
  }
}
```

| Key | Read by | Meaning |
|---|---|---|
| `language` | `make`, `build` | Language profile for this project (second in the [selection order](06-language-profiles.md#choosing-a-profile), after `--lang`). |
| `isolation` | `darkos boot` (the repair loop) | Sandbox settings: `executor`, `image`, `memory_limit`, `cpu_limit`, `pids_limit`, `use_cow`, `cow_sync_on_success`, `user_mapping`. |
| `system_harmony` | substrate lookups | Overrides for where sibling providers live; honoured only for trusted paths. |
| `name`, `slug`, `version`, `stratum_tier`, `stratum_name` | fleet, workspace and ontology commands | Identity and position in the fleet. |

Two rules to know:

- **`make` and `build` do not read the `isolation` block.** They take the executor from
  `--executor` (default `auto`) and the sandbox image from the language profile
  (`darkos/cvm:latest` for Python, `darkos/cvm-rust:latest` for Rust).
- **A repository's own config cannot weaken its sandbox.** A repository config can tune
  resources and the image, but it can never select host execution, enable network access or
  relax hardening. Only explicit flags and environment variables can. This matters because
  you may run darkos on a repository you did not write. Host execution needs
  `DARKOS_ALLOW_HOST_EXEC=1`.

A config file that exists but is not valid JSON, or whose `isolation` is not an object, is an
error for the commands that read it; it is not silently ignored.

## Locations on your machine

| What | Default | Override |
|---|---|---|
| Projects created by `make` | `~/darkos-projects` | `DARKOS_PROJECTS_DIR`, or `--into` per project |
| darkos state (registry, raft log, identities, telemetry spool) | `~/.darkos` | `DARKOS_HOME` |
| Cache (quarantine, feed database, substrate builds) | `~/.cache/darkos` | `DARKOS_CACHE_DIR` |
| Sibling-repository fleet root | `~/ecosystem` | `DARKOS_ECOSYSTEM_ROOT` |
| Keystore (identities, signing secrets) | `~/.darkos/identities` | `DARKOS_KEYSTORE_DIR` (takes precedence) |
| Bootstrap state (`bootstrap.json`: default agent, last results) | `$XDG_CONFIG_HOME/darkos`, else `~/.config/darkos` | `DARKOS_CONFIG_DIR` (the directory that holds `bootstrap.json`) |
| Tool registry (where `cvm` and other tools are found) | `$XDG_DATA_HOME/swe-skills/tool-registry.json`, else `~/.local/share/swe-skills/tool-registry.json` | `DARKOS_TOOL_REGISTRY` (the file) |

An empty variable counts as unset.

## Environment variables

### Running make and build

| Variable | Meaning |
|---|---|
| `DARKOS_PROJECTS_DIR` | Root for new projects (default `~/darkos-projects`). |
| `DARKOS_MAX_TOKENS`, `DARKOS_MAX_SECONDS`, `DARKOS_MAX_LLM_CALLS` | Budget ceilings; see [chapter 7](07-budgets.md). |
| `DARKOS_MAKE_MAX_TOKENS`, `DARKOS_MAKE_MAX_SECONDS`, `DARKOS_MAKE_MAX_LLM_CALLS` | The same, for `make`/`build` only; a plain `DARKOS_MAX_*` wins when both are set. |
| `DARKOS_PLAN_MAX_TASKS` | Same as `--max-tasks`. |
| `DARKLANG_BIN` | Path to the DarkLang verifier binary. |
| `DARKOS_ANCHOR_HMAC_KEY`, `DARKOS_GATE_LOCK_KEY` | Key that signs the intent anchor ([chapter 5](05-intent-and-anchor.md#signing-the-anchor-with-a-key)). The first set wins. Keep it out of the repository. |
| `DARKOS_ALLOW_HOST_EXEC=1` | Allow tests to run on the host when no container runtime is available (`--executor auto` or `subprocess`). Without it, `auto` fails closed. |

### Agents and the sandbox

| Variable | Meaning |
|---|---|
| `DARKOS_LLM_PROVIDER` | `cli` selects a host coding CLI (with `DARKOS_CLI_AGENT`, default `claude`) when no `--llm-cli` is given. A value of `cvm` (with `DARKOS_CVM_AGENT`) is read by the client builder, but the `make`/`build` preflight accepts only `cli` from the environment; use `--llm-cvm` ([chapter 14](14-troubleshooting-and-faq.md#preflight-says-no-coding-agent-selected-but-i-set-the-environment)). |
| `DARKOS_CLI_AGENT` | `claude` or `agy`, with `DARKOS_LLM_PROVIDER=cli`. |
| `DARKOS_CVM_AGENT` | `claude`, `agy`, `cursor` or `codex`, with `DARKOS_LLM_PROVIDER=cvm`. |
| `CVM_BIN` | Path to the `cvm` executable, when it is not in the tool registry or on `PATH`. |
| `DARKOS_CLI_DEPTH` | Recursion guard set automatically for agents darkos starts. Do not set it. |
| `DARKOS_TOOL_REGISTRY`, `DARKOS_TOOL_REGISTRY_SCRIPT` | The tool registry file, and the script `bootstrap` runs to refresh it. |
| `DARKOS_CONFIG_DIR` | Where `bootstrap.json` lives. |

Agent credentials are not configured through darkos variables. Subscription logins are used
by default; with `--auth api-key` only the chosen agent's own key variable is passed on
([chapter 2](02-install-and-bootstrap.md#agent-logins-and---auth)).

### Approval

| Variable | Meaning |
|---|---|
| `DARKOS_RECEIPT_DIR`, `DARKOS_RECEIPT_SIGNERS` | Where CI receipts and their signers file live. |
| `DARKOS_REQUIRE_RECEIPT=1` | Require a receipt outside darkos itself. |
| `DARKOS_APPROVE_WITHOUT_RECEIPT=1` | Owner override. See [chapter 11](11-approve-and-ci-receipts.md#receipt-settings). |

### Locations

`DARKOS_HOME`, `DARKOS_CACHE_DIR`, `DARKOS_ECOSYSTEM_ROOT`, `DARKOS_KEYSTORE_DIR`,
`DARKOS_CONFIG_DIR`: see [above](#locations-on-your-machine). `DARKOS_ROOT` overrides how the
fleet commands find the DarkOS factory repository root (it wins over the search for a `.git`
directory or `factory.config.json`); you rarely need it.

### Wider toolkit (not used by make and build)

| Variable | Meaning |
|---|---|
| `DARKOS_LLM_API_KEY`, `DARKOS_LLM_BASE_URL`, `DARKOS_LLM_MODEL`, `DARKOS_LOCAL_LLM_URL`, `DARKOS_LOCAL_MODEL` | HTTP LLM client used by commands such as `darkos boot` when no coding-agent flag is given. `make` and `build` require a coding agent instead. |
| `DARKOS_DB_URI`, `DARKOS_SQLITE_PATH` | Checkpoint store for the repair loop (PostgreSQL, or a SQLite file); the default is in memory. |
| `DARKOS_TRUSTED_SUBSTRATE_ROOTS`, `DARKOS_TRUST_REPO_HARMONY` | Which provider locations the substrate lookup trusts (`doctor` shows them). |
| `DARKOS_SCANNER`, `DARKOS_STRICT` | Code scanner choice (`bandit`) and fail-closed mode for it. |
| `DARKOS_POSTOFFICE_SECRET`, `DARKOS_ALLOW_PLAINTEXT_POSTOFFICE` | Mesh message-signing secret (at least 32 characters; otherwise a per-install key file is created) and a plaintext opt-out. |
| `DARKOS_CONTAINER` | Marks that darkos runs inside a container, for URI resolution. |

Unrecognised variables are ignored. The coding agents darkos starts receive only a short
allow-list of environment variables (`PATH`, `HOME`, locale and `XDG_*`, plus the agent's own
credential variable in `--auth api-key` mode), so your other `DARKOS_*` settings and API keys
do not reach them; the one exception is the recursion guard `DARKOS_CLI_DEPTH`, which darkos
sets itself.

## Settings that are not configurable

Some limits are fixed on purpose and have no flag or file:

- the plan-amendment bounds ([chapter 8](08-plans-and-amendment.md#bounds));
- the 250-line ADaPT cap and the split depth;
- the number of draft repair rounds (two);
- the 55 % worker share of the token budget;
- the network policy of the test sandbox: tests and red baselines run with the network off.
  (The agent has its own policy, `--cvm-network`, default `allow-agent-only`.)
