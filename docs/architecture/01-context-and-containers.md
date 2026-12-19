# 1. Context and containers

[← Architecture index](README.md)

## Level 1: system context

![System context](../diagrams/architecture/01_context.svg)

DarkOS is one system. Its neighbours:

| Neighbour | Relationship | Code |
|---|---|---|
| Developer | Writes `INTENT.md`, runs `darkos make/build/watch/steer`, merges with `darkos approve` | `cli.py`, `commands/` |
| Operator | Runs `darkosd` under systemd, or applies Kubernetes manifests | `daemon/`, `deploy/` |
| LLM provider or coding agent | Receives prompts, returns plans, code and tests. Four client kinds: a mock, a generic HTTP client (OpenAI or Anthropic wire format), a CLI agent, and a CLI agent inside a container | `control/llm*.py`, `agents/` |
| Target project | A git repository. DarkOS adds worktrees `darkos/task-<id>`, a branch `factory/<milestone>-<phase>` and a `.darkos/` directory | `control/worktree_*.py` |
| Container runtime | `docker` or `podman`; every build, test and tool command can run in a locked-down container | `isolation/` |
| DarkLang verifier | Checks the spec's formal assertions with an SMT solver (DarkIR). If it is unavailable, the pipeline refuses to continue unless `allow_mock_smt` is set | `control/spec_gate.py`, `lang/` |
| CI receipt signer | A dedicated OS user holds an SSH signing key, runs the full local CI on the branch tree and signs a receipt that `darkos approve` verifies. Required when the target is DarkOS itself; opt-in elsewhere | `evolve/ci_receipt.py` |
| Kubernetes cluster | Optional: `DarkOSWorkspace` and `DarkOSWaveTask` custom resources, reconciled by `darkos-operator` | `daemon/k8s_operator_daemon.py` |

DarkOS makes no network calls of its own other than to the configured LLM endpoint (and `kubectl`-style API calls from the operator). Builds and tests inside the sandbox run with `--network none` unless a profile asks otherwise.

## Level 2: containers

![Containers](../diagrams/architecture/02_containers.svg)

DarkOS is a Python package (`src/darkos`, about 60k lines in 429 files, Python 3.10 to 3.13). A "container" here means a separately deployable or separately started unit. The entry points in `pyproject.toml` are:

- `darkos` and `dark-os`: the same CLI (`darkos.cli:main`). One short-lived process per command. `darkos make`/`build` run the whole pipeline **inside that process**.
- `darkos-operator`: the Kubernetes controller (`darkos.daemon.k8s_operator_daemon:main`).
- `darkos daemon ...` starts `darkosd`, the long-lived IPC and health process.

| Container | Path | Responsibility |
|---|---|---|
| CLI | `cli.py`, `commands/` (70 files, 57 verbs) | argparse front end. `CommandRegistry` maps a verb to a `BaseCommand` class ([ADR-0001](../adr/0001-modular-command-registry-for-darkos-cli.md)) |
| Make front end | `make/` | Draft `INTENT.md`, review, seal the intent anchor, preflight, scaffold, run the pipeline, write `REPORT.md` |
| Engine | `control/` (about 140 files) | `ShipPipeline`, spec gate, planner, test synthesizer, worktree swarm and merger, release packager, plan control, budgets, alignment, repair-loop machinery, LLM clients |
| Language profiles | `langs/` | Per-language test, build and sandbox settings (page 4) |
| Isolation | `isolation/` | Executors: `subprocess`, `docker`/`cvm` (page 5) |
| Steering | `steer/` | The run directory and its append-only streams (page 6) |
| Evolve | `evolve/` | Gate lock, self-modification guard, CI receipts, telemetry-driven policy (page 7) |
| Daemon | `daemon/` | `darkosd`, health endpoints, systemd integration, Kubernetes operator (page 8) |
| Libraries | `ontology/`, `crypto/`, `supplychain/`, `telemetry/`, `mesh/`, `consensus/`, `lang/`, `ingest/`, `substrates/`, `agents/` | Bounded contexts used by commands and the engine |
| State | `<project>/.darkos/`, `planning/`, `artifacts/`; `DARKOS_HOME` | Files only. DarkOS has no database |
| Sandbox images | `docker/Dockerfile.cvm`, `.cvm-rust`, `.appliance` | `darkos/cvm`, `darkos/cvm-rust` |

### Two orchestration paths

There are two ways the engine runs, and they are not the same thing:

1. **`ShipPipeline`** (`control/ship_pipeline.py`). The spec-to-ship factory used by `darkos make`, `darkos build` and `darkos boot --spec-to-ship`. Pages 2 and 3.
2. **The legacy boot repair loop** (`darkos boot` without `--spec-to-ship`). `FactoryMachinery` (`control/machinery.py`) runs four roles (manager, supervisor, line lead, safety officer) over a state graph, to find and repair defects in an existing repository. It uses LangGraph if it is installed and otherwise the pure-Python `control/graph.py`. LangGraph is not a dependency.

The repair loop is the older path and has the higher evidence grade (`CAP-BOOT-REPAIR-LOOP` is `OPERATIONAL`). The spec-to-ship path is the headline feature and is `MECHANISM_VERIFIED`.

## Level 3: layering inside the package

The rules are enforced, not aspirational. `.importlinter` declares two contracts and `scripts/local_ci.sh` runs `lint-imports`:

- **`core-no-upward`**: `control`, `mesh`, `isolation`, `telemetry`, `ontology`, `consensus`, `supplychain`, `evolve`, `crypto` and `lang` must not import `daemon`, `commands` or `cli`.
- **layers**: `cli` > `commands` > `daemon`. Higher layers may import lower ones, never the reverse.

```
cli  >  commands  >  daemon          (layers contract)
   everything above may import the core below, never the reverse
core: control, isolation, mesh, consensus, crypto, supplychain,
      telemetry, ontology, evolve, lang
features: make, steer, langs, agents, ingest, quarantine, ...
```

Known blemishes, from the release assessment: `control/` holds a third of the code and 44 four-line compatibility shims that re-export from the newer packages (for example `control/executor.py` re-exports `isolation/executor.py`); `lang/` and `langs/` are different packages with similar names (`lang/` is the DarkLang IR, `langs/` is language profiles); and one feature package (`validation`) imports `daemon`. New code should import from the real package, not from a shim.

The control-layer components are on page 3.
