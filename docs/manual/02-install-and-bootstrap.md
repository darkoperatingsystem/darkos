# 2. Install and machine bootstrap

[← Manual index](README.md) · Previous: [1. What darkos is](01-what-is-darkos.md) · Next: [3. Quickstart](03-quickstart.md)

## Contents

- [Prerequisites](#prerequisites)
- [Install darkos](#install-darkos)
- [Verify the install](#verify-the-install)
- [darkos bootstrap: check this machine](#darkos-bootstrap-check-this-machine)
- [The checks, one by one](#the-checks-one-by-one)
- [bootstrap --apply: the safe fixes](#bootstrap---apply-the-safe-fixes)
- [The cvm sandbox and the docker images](#the-cvm-sandbox-and-the-docker-images)
- [Agent logins and --auth](#agent-logins-and---auth)
- [The DarkLang verifier](#the-darklang-verifier)
- [Next steps and troubleshooting](#next-steps-and-troubleshooting)

## Prerequisites

| Need | Why | Check with |
|---|---|---|
| Python 3.12 or newer | runs darkos | `python3 --version` |
| [`uv`](https://docs.astral.sh/uv/) | installs and runs darkos | `uv --version` |
| `git`, with `user.name` and `user.email` set | every project is a git repo; darkos commits for you | `git --version`, `git config user.name` |
| `docker` or `podman` | the sandbox that runs generated tests | `docker info` (or `podman info`) |
| `cvm` | runs the coding agent and the tests inside a sandbox (`--llm-cvm`) | `cvm --version` |
| One coding agent CLI with a **subscription login**: `claude`, `agy`, `cursor-agent` or `codex` | writes the code | see [agent logins](#agent-logins-and---auth) |
| `gh` (optional) | only to open pull requests | `gh auth status` |
| A Rust toolchain (optional) | `--lang rust` projects, and building the DarkLang verifier | `cargo --version` |

`darkos bootstrap` (below) checks all of these in one command.

## Install darkos

darkos is a Python package that is used from a checkout of its repository. From a clone:

```bash
git clone <repository-url> darkos && cd darkos
uv sync                      # creates .venv with the dependencies
uv run darkos --version
```

To have `darkos` on your `PATH` in every directory (so `darkos make ...` works from
anywhere), install the checkout as an editable tool:

```bash
uv tool install --editable /path/to/darkos --force
darkos --version
```

That exact command is what `darkos bootstrap` suggests when it finds that `darkos` is not on
your `PATH` or is a stale install. The other examples in this manual write `darkos ...`;
inside the checkout without a tool install, write `uv run darkos ...`.

## Verify the install

```console
$ darkos --version
darkos <version>
$ darkos --help | head -3
usage: darkos [-h] [--target-dir TARGET_DIR] [--version]
              {status,init,create,boot,bootstrap,approve,make,build,steer,watch,runs,...
```

The version printed is the installed one; this manual does not quote it so that it cannot
go stale.

## darkos bootstrap: check this machine

```bash
darkos bootstrap            # same as --check: reports only, writes nothing
darkos bootstrap --json     # machine-readable (schema darkos.bootstrap/v1)
```

A run on a ready machine looks like this (abridged; paths on your machine will differ):

```text
darkos bootstrap (check)

[ok  ] python             python 3.13.7
[ok  ] uv                 uv 0.8.17
[ok  ] git                git version 2.53.0; identity set
[warn] gh                 gh not authenticated
                          fix: gh auth login
[ok  ] container-runtime  usable: docker, podman
[ok  ] sandbox-image      darkos/cvm:latest present (docker)
[ok  ] darkos-cli         <path>/darkos runs `make`
[ok  ] cvm                <path>/cvm: cvm 1.2.0
[ok  ] agent:claude       claude found; login file ~/.claude/.credentials.json
[ok  ] agent:agy          agy found; login file ~/.gemini/antigravity-cli/antigravity-oauth-token
[ok  ] agent:cursor       cursor-agent found; login file ~/.config/cursor/auth.json
[ok  ] agent:codex        codex found; login file ~/.codex/auth.json
[ok  ] agents-usable      ready: claude, agy, cursor, codex
[warn] darklang           darklang binary not found (native tier only)
                          fix: darkos bootstrap --apply --build-darklang
[ok  ] tool-registry      ~/.local/share/darkos/tool-registry.json (0.3 days old; darkos present)
[ok  ] projects-dir       ~/darkos-projects
[warn] ci-receipts        DARKOS_RECEIPT_DIR / DARKOS_RECEIPT_SIGNERS not configured (needed by `darkos approve` on darkos itself)
                          fix: see docs/CI_RECEIPTS.md (one-time administrator setup)

14 ok, 3 warn, 0 fail, 0 skipped
run `darkos bootstrap --apply` to perform the safe local fixes
```

The exit status is 1 if any check is `fail`, otherwise 0. Warnings never fail the run.

## The checks, one by one

| Step | `fail` when | `warn` when |
|---|---|---|
| `python` | Python is older than 3.12 | |
| `uv` | `uv` is not on `PATH` | |
| `git` | `git` is not on `PATH` | `user.name` or `user.email` unset |
| `gh` | never | missing or not authenticated |
| `container-runtime` | neither `docker` nor `podman` answers `info` within the probe timeout | |
| `sandbox-image` | never | `darkos/cvm:latest` is not built (generated tests run in it) |
| `darkos-cli` | never | `darkos` is not on `PATH`, or `darkos make --help` fails (stale install) |
| `cvm` | never | not found (env `CVM_BIN`, tool registry, `PATH`) or `--version` fails; optional, only `--llm-cvm` needs it |
| `agent:<name>` | never | CLI missing, or no subscription login |
| `agents-usable` | no selected agent has both its CLI and a subscription login | |
| `darklang` | never | verifier binary not found |
| `tool-registry` | never | file missing while a registry script is configured, older than 7 days, or lacks `darkos` (skipped when no registry is configured) |
| `projects-dir` | exists but is not writable | does not exist |
| `ci-receipts` | never | `DARKOS_RECEIPT_DIR` / `DARKOS_RECEIPT_SIGNERS` not set |

Scope the agent checks with `--agents claude,cursor`. Put the projects directory somewhere
else with `--projects-dir DIR` or `DARKOS_PROJECTS_DIR`.

A warning that matters for your first build: `sandbox-image` (build it, below) and
`darklang` (see [The DarkLang verifier](#the-darklang-verifier)). A warning you can ignore for
now: `gh` and `ci-receipts` (the latter only matters when merging into darkos itself,
[chapter 11](11-approve-and-ci-receipts.md)).

## bootstrap --apply: the safe fixes

```bash
darkos bootstrap --apply
darkos bootstrap --apply --build-image                 # also build the Python sandbox image
darkos bootstrap --apply --build-image --lang rust     # build the Rust sandbox image instead
darkos bootstrap --apply --build-darklang              # cargo-build the DarkLang verifier
darkos bootstrap --apply --set-default-agent claude
```

`--apply` creates the projects directory, refreshes the tool registry (`--no-update-registry`
skips it), writes the state file `~/.config/darkos/bootstrap.json` (the directory is
`DARKOS_CONFIG_DIR` if set, else `$XDG_CONFIG_HOME/darkos`), optionally builds the
image or the verifier, then re-runs every check so the report and exit status describe the
machine after the fixes.

It never installs system packages, logs in to anything, touches credentials, or creates
users or keys; for those it prints the command for you to run. The flags `--build-image`,
`--build-darklang` and `--set-default-agent` require `--apply` (otherwise the command prints
a message and exits 2).

> **Known limitation.** `--set-default-agent` records `default_agent` in the state file, but
> `darkos make` and `darkos build` do not read it yet: you still choose the agent on each run
> with `--llm-cvm` or `--llm-cli` (or `--mock`).

The registry step is optional. darkos can look tools such as `cvm` up in a tool registry
(`~/.local/share/darkos/tool-registry.json`, override with `DARKOS_TOOL_REGISTRY`; the
script that refreshes it is `DARKOS_TOOL_REGISTRY_SCRIPT` or a `tool-registry` command on `PATH`). With no script
configured the sync is skipped, and tools on your `PATH` or in `CVM_BIN` are used directly.
`cvm` itself is only needed for `--llm-cvm`; `--llm-cli` runs do not use it.

## The cvm sandbox and the docker images

Two different things are called "sandbox":

1. **`cvm`**, a separate tool, runs a coding agent *inside* a container for one request. darkos
   uses it when you pass `--llm-cvm <agent>`. It is invoked with an empty scratch directory (your
   project is not copied in), the prompt on stdin, and a network policy (`--cvm-network`,
   default `allow-agent-only`). Details and the credential exposure trade-off are in
   [`docs/AGENTS_IN_CVM.md`](../AGENTS_IN_CVM.md).
2. **The sandbox image** is the container in which generated tests and the red baseline run. The
   Python image is `darkos/cvm:latest`; the Rust image is `darkos/cvm-rust:latest`. Preflight
   fails with "sandbox image ... not built" when it is missing and a container executor is in use.

Build the images from a checkout:

```bash
darkos image build                  # darkos/cvm:latest
darkos image build --lang rust      # darkos/cvm-rust:latest
darkos image build --dry-run        # show what would be built
# or: darkos bootstrap --apply --build-image [--lang rust]
```

After a successful build, `darkos image build` starts the image once with the sandbox's run
flags, so a one-time cost (rootless Podman copies the image for `--userns=keep-id`, which can take
a minute or more) is paid here rather than inside the first run's test timeout.

`darkos image build` needs the repository's `docker/` directory (it uses
`docker/Dockerfile.cvm` and `docker/Dockerfile.cvm-rust`), so run it from a checkout.

`--executor {docker,cvm,subprocess,auto}` chooses where tests run. The `make`/`build` default is
`auto`: a container sandbox when docker/podman is available; if none is, the run stops with an
"isolation unavailable" error unless you opt into host execution with `DARKOS_ALLOW_HOST_EXEC=1`.
`--executor subprocess` runs tests directly on your machine with no isolation; use it only for
specs and agents you trust.

## Agent logins and --auth

darkos looks for a logged-in coding agent. Log in with the agent's own tool, outside darkos:

| Agent (`--llm-cvm` / `--llm-cli` name) | CLI | Log in with | Login file darkos looks for |
|---|---|---|---|
| `claude` | `claude` | `claude auth login` | `~/.claude/.credentials.json`, or env `CLAUDE_CODE_OAUTH_TOKEN` |
| `agy` | `agy` | run `agy` once and sign in | `~/.gemini/antigravity-cli/antigravity-oauth-token` |
| `cursor` | `cursor-agent` | `cursor-agent login` | `~/.config/cursor/auth.json` |
| `codex` | `codex` | `codex login` | `~/.codex/auth.json` |

Detection is by file existence (or the env var) only. darkos never reads, prints or copies the
contents of a credential file. If only an API-key variable is set, bootstrap reports "not a
subscription login".

The two ways to attach an agent:

- `--llm-cvm {claude,agy,cursor,codex}`: the agent runs inside `cvm`. `cursor` is the route to
  Cursor-hosted models (`--llm-cvm cursor --model <model>`). Use the flag: the
  environment form `DARKOS_LLM_PROVIDER=cvm DARKOS_CVM_AGENT=<agent>` is documented in
  `--help`, but the `make`/`build` preflight does not accept it (it reports "no coding agent
  selected").
- `--llm-cli {claude,agy}`: the agent's CLI runs on the host in propose-only mode with tools off
  (it can only return text). Also reachable with `DARKOS_LLM_PROVIDER=cli DARKOS_CLI_AGENT=<agent>`.

`--auth {auto,subscription,api-key}` (default `auto`) is the credential mode for
`--llm-cvm`. `auto` means the subscription login. API keys are used only with `--auth api-key`,
and then only the chosen agent's own key passes into the sandbox (for example
`ANTHROPIC_API_KEY` for `claude`). In subscription mode the API-key variables are removed from
the environment given to `cvm`.

Two honest caveats:

- The agent inside the sandbox must hold a working credential, so anything running there can
  read it. Keep `--cvm-network allow-agent-only` (the default), prefer a scoped, revocable
  credential for untrusted specs, and never open the network for them.
- On macOS, Claude needs `claude setup-token` and `CLAUDE_CODE_OAUTH_TOKEN`.

Related flags: `--cvm-backend` (default `auto`; docker, podman, ...), `--cvm-network`, `--model`.

## The DarkLang verifier

The spec gate runs an SMT check on your intent with a small Rust program called DarkLang. A real
(non-mock) run refuses to start without it unless you pass `--allow-mock-smt`:

```text
[FAIL] darklang: DarkLang verifier not found (needed for SMT verification). Build it with
`darkos bootstrap --apply --build-darklang`, set DARKLANG_BIN, or pass --allow-mock-smt to skip real SMT
```

darkos finds the binary through `DARKLANG_BIN`, then the checkout's `src/darklang/target`
build, then `PATH`. `--build-darklang` runs `cargo build --release` in `src/darklang` and
needs a source checkout and a Rust toolchain. `--allow-mock-smt` trades the real solver check
for a stub; the run still happens, but the logical-invariant check of your intent is not real.

## Next steps and troubleshooting

- Run your first build: [3. Quickstart](03-quickstart.md).
- A check failed or a warning is unclear: [14. Troubleshooting](14-troubleshooting-and-faq.md#bootstrap-and-preflight).
- Preflight without building anything: `darkos make "<spec>" --check` or
  `darkos build <project> --check` ([chapter 4](04-make-and-build.md#preflight---check)).
- All environment variables: [13. Configuration](13-configuration.md).
