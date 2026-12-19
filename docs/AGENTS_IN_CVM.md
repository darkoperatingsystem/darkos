# Coding agents inside cvm (subscription login)

`CvmAgentClient` (`darkos.agents`) runs a coding agent headless inside a `cvm` sandbox and returns its JSON reply.
It is a drop-in for `CliAgentClient`: same `.complete()` contract, budget, circuit breaker, kill switch, and
`DARKOS_CLI_DEPTH` recursion guard. Select it with `--llm-cvm {claude,agy,cursor,codex}` (or
`DARKOS_LLM_PROVIDER=cvm DARKOS_CVM_AGENT=<agent>`). `cursor` is the route to Cursor/grok models:
`--llm-cvm cursor --model <grok model>`.

## Invocation

`cvm --agent A --no-color --network POLICY --dir <empty scratch dir> [--backend B] [--model M]`, prompt on stdin
(not argv). No host project is copied in. cvm prints a `[cvm]` banner (which echoes the task), then the agent's
stdout, then `[cvm]` status lines; the client strips the banner and status lines, unwraps a JSON wrapper if present,
and extracts the balanced JSON object. On timeout or kill switch the client sends SIGTERM (cvm traps it and stops its
container), then SIGKILL to the process group.

## Auth: subscription by default

`--auth auto` (default) means subscription. API keys are used only with `--auth api-key`. The env passed to cvm is a
whitelist (PATH, HOME, XDG_*, LC_*, LANG, USER, TMPDIR, docker/podman host vars) plus the chosen agent's subscription
token. `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `OPENAI_API_KEY`, `CODEX_API_KEY`, `CURSOR_API_KEY`
are removed in subscription mode; in api-key mode only the chosen agent's keys pass (claude: `ANTHROPIC_API_KEY`;
agy: `GEMINI_API_KEY`; codex: `CODEX_API_KEY`, `OPENAI_API_KEY`; cursor: `CURSOR_API_KEY`).

Files cvm stages into the sandbox `$HOME` (copied per run, deleted afterwards; from `lib/agents/*.sh`):

| Agent | Staged from host `$HOME` | Env token forwarded |
|-------|--------------------------|---------------------|
| claude | `.claude/.credentials.json`, `.claude/settings.json`, `.claude.json` | `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`; required on macOS) |
| agy | `.gemini/antigravity-cli/antigravity-oauth-token` | none |
| codex | `.codex/auth.json` | none |
| cursor | `.config/cursor/auth.json` | none |

Note: cvm's `docs/authentication.md` says cursor supports only `CURSOR_API_KEY`, but the driver stages
`~/.config/cursor/auth.json`, so a `cursor-agent login` is used. Staging happens even in api-key mode if the file exists.

## Exposure

The agent must hold a working credential, so anything running inside the sandbox (including a malicious repo or
prompt) can read it, and refreshed tokens may rotate the host's copy. Keep the network at `allow-agent-only`
(default `--cvm-network`) so the only reachable hosts are the agent's own API, prefer a scoped, revocable credential
for untrusted work, and rotate it after a run that had broader network access. Never use `--cvm-network` open policies
with untrusted specs.

## Preflight

`agent_preflight(agent, auth, cvm_bin=None, backend="auto")` checks, without network or agent runs and without
reading credential contents: cvm resolvable (`CVM_BIN`, tool registry, PATH), docker or podman on PATH (unless the
backend is not an OCI one), and the agent's login file or token (or API-key env var in api-key mode) exists.
