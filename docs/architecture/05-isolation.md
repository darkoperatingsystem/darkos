# 5. Isolation and executors

[← Architecture index](README.md)

Every build, test and tool command the pipeline runs goes through an **executor** (`src/darkos/isolation/`). The executor is the one place where "run this command" becomes a process, so it is where isolation is enforced.

## Executors

`ExecutorFactory.get_executor(kind)` accepts these names:

| Kind | Resolves to | Isolation |
|---|---|---|
| `docker`, `cvm`, `container` | `CVMExecutor` | Container (docker or podman) with the hardening below |
| `subprocess`, `local`, `host` | `SubprocessExecutor` | None. Runs on the host as the current user |
| `kvm`, `qemu`, `vm` | `KVMExecutor` (`control/kvm_executor.py`) | Accepted by the factory; used for appliance work (`darkos kvm`), not by the default pipeline paths |
| `auto` | `CVMExecutor` if a runtime is present | Otherwise **fails closed** with `IsolationUnavailable`, unless `DARKOS_ALLOW_HOST_EXEC=1` or `allow_host` is set, in which case it falls back to the host |

Defaults differ by entry point, and this matters: `ShipPipeline` itself defaults to `executor_kind="subprocess"` (so library use and tests need no container), while `darkos make`/`build` default to `--executor auto`. A user who runs `darkos make` therefore gets a container or an explicit refusal, not silent host execution.

`control/executor.py`, `control/cvm.py` and `control/runtime.py` are four-line shims that re-export `isolation/*` for older imports.

## The CVM executor (`isolation/cvm.py`)

"CVM" is a short-lived container for one command. The workspace is mounted at `/workspace`; everything else is locked down:

| Control | Setting |
|---|---|
| Network | `--network none` when the command is offline (the default for builds and tests) |
| Root filesystem | `--read-only`; `/tmp` is a tmpfs mounted `noexec,nosuid` |
| Privileges | `--security-opt no-new-privileges:true`; optional `--cap-drop` |
| Resources | memory 2g, 2.0 CPUs, 256 pids (overridable) |
| User | Mapped to the invoking user so files written to the workspace have correct ownership |
| Upstream mounts | Read-only; an invariant check refuses a writable upstream mount |
| Mount safety | `UpstreamPoisoningProtectionError` if a mount source is the home directory, `/`, or a dot-directory such as `~/.ssh` |

Images: `darkos/cvm:latest` (Python) and `darkos/cvm-rust:latest` (Rust), built from `docker/Dockerfile.cvm` and `Dockerfile.cvm-rust`. `darkos doctor` and the `make` preflight check that the image exists.

## The subprocess executor

`SubprocessExecutor` never uses a shell unless the command is wrapped as a `TrustedHostCommand` (a type that only DarkOS's own code constructs). Commands run in a new process group; on timeout the whole group is killed, so a runaway test cannot leave children behind.

## Command policy (`control/command_policy.py`)

`parse_command` splits a command into an argument vector and checks the program against the active profile's `allowed_programs`. It also denies `pytest` options that load other code or swap the configuration that judges the run: `-p`, `-c`, `-o`, `--override-ini`, `--rootdir`, `--confcutdir` and `--config-file`. This is an **allowlist**, not a sandbox: an allowed program can still do what it can do. The container is the sandbox.

## Other, weaker guards

- `control/safety.py` is a regex denylist for obviously destructive commands. Its own docstring calls it a tripwire, not a security boundary, and this documentation agrees: do not rely on it.
- `code_scanner` runs an AST and secret scan over generated code (and `bandit` when `DARKOS_SCANNER` selects it).
- `strip_secrets` redacts credentials from logs and run-directory files.
- `control/kill_switch.py` is a cross-process emergency stop: `engage` writes a sentinel file under `<state>/control/kill/`; the boot loop and swarm poll it and stop (an unreadable sentinel counts as engaged; the token `*` stops everything).

## Agents inside containers

`CvmAgentClient` (`agents/cvm_client.py`, [`docs/AGENTS_IN_CVM.md`](../AGENTS_IN_CVM.md)) runs a third-party coding agent inside a CVM using the user's own subscription login (`darkos make --llm-cvm {claude,agy,cursor,codex}`). The default container network policy is `allow-agent-only`, so the agent can reach its own endpoint. This is the case in which a CVM has network access; see `docs/AGENTS_IN_CVM.md` for the exact mounts and the limits of the policy.

## What isolation does not cover

- Anything that runs with the `subprocess` executor is not isolated. Use it only for trusted projects or in an already-isolated environment (a throwaway VM or CI job).
- DarkOS's own process (the pipeline, the LLM client, language profiles from entry points) runs unsandboxed on the host. Isolation protects the host from *generated code*, not from DarkOS or its plugins.
- Container escape vulnerabilities in the runtime are out of scope. Keep docker or podman patched, and prefer rootless podman where available.
