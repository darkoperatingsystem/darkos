# 12. Command reference

[← Manual index](README.md) · Previous: [11. Approve and CI receipts](11-approve-and-ci-receipts.md) · Next: [13. Configuration](13-configuration.md)

`darkos --help` lists 57 commands. This chapter groups them by purpose and says which ones
the spec-to-ship path uses. The exact flags of every command, with every subcommand, are in
the generated [full flag reference](reference/commands.md); it is produced from the real
argument parsers, so it cannot drift from the code.

## Contents

- [Conventions](#conventions)
- [Ship a project from a spec](#ship-a-project-from-a-spec)
- [Observe and steer a run](#observe-and-steer-a-run)
- [Diagnostics, repair and alignment](#diagnostics-repair-and-alignment)
- [Repository setup, fleet and documentation](#repository-setup-fleet-and-documentation)
- [Images, appliances and supply chain](#images-appliances-and-supply-chain)
- [Swarms, ontology, ingestion and other advanced tools](#swarms-ontology-ingestion-and-other-advanced-tools)
- [Keeping this reference current](#keeping-this-reference-current)

## Conventions

- The binary is `darkos`; `dark-os` is the same program. `darkos --version` prints the
  installed version.
- Every command accepts `-h`/`--help` and `--target-dir DIR` / `-t DIR` (the target repository,
  default: the current directory). Commands that take their own `path` or `--repo`/`--project`
  argument use that instead.
- Many commands have aliases (`darkos fl` for `darkos fleet`, `darkos caps` for
  `darkos capabilities`). The full flag reference lists them under each command.
- An invalid flag or missing required argument exits 2, from the argument parser. Other
  exit codes are command-specific and documented where they matter (see the chapter named
  in the table).
- Commands outside the spec-to-ship path belong to the wider DarkOS toolkit (managing a
  fleet of repositories, ontologies, an in-cluster operator, supply-chain tooling). Their
  one-line descriptions below are the commands' own help text; read `darkos <command> --help`
  before running one on a repository you care about.

## Ship a project from a spec

The path this manual is about. [Full flags](reference/commands.md#darkos-make).

| Command | What it does | Chapter |
|---|---|---|
| [`make`](reference/commands.md#darkos-make) | Build a project from a prose spec: draft `INTENT.md`, review, seal, run spec-to-ship. | [4](04-make-and-build.md), [5](05-intent-and-anchor.md) |
| [`build`](reference/commands.md#darkos-build) | Run the reviewed pipeline on a project that already has `planning/INTENT.md`. | [4](04-make-and-build.md) |
| [`bootstrap`](reference/commands.md#darkos-bootstrap) | Check this machine for `make`/`build`; `--apply` performs the safe local fixes. | [2](02-install-and-bootstrap.md) |
| [`approve`](reference/commands.md#darkos-approve) | Review and merge a `factory/*` branch (the explicit human gate). | [11](11-approve-and-ci-receipts.md) |

## Observe and steer a run

| Command | What it does | Chapter |
|---|---|---|
| [`runs`](reference/commands.md#darkos-runs) | List the runs of a project with their state. | [9](09-steering-and-observation.md) |
| [`watch`](reference/commands.md#darkos-watch) | Show, and optionally follow, a run's event stream; `--plan` shows the task graph. | [9](09-steering-and-observation.md) |
| [`steer`](reference/commands.md#darkos-steer) | Send guidance, a per-requirement constraint, pause, resume or halt. | [9](09-steering-and-observation.md) |

## Diagnostics, repair and alignment

| Command | What it does | Chapter |
|---|---|---|
| [`align`](reference/commands.md#darkos-align) | Verify intent alignment: `status`, `trace`, `reconcile`. | [5](05-intent-and-anchor.md#darkos-align) |
| [`intent`](reference/commands.md#darkos-intent) (`intent-transpile`) | Transpile requirements to DarkIR and verify SMT invariants: `compile`, `check`, `firedrill`, `refine`. | [5](05-intent-and-anchor.md#darkos-intent-refine) |
| [`doctor`](reference/commands.md#darkos-doctor) | Check the local runtime, native toolchain and substrate environment (`--json`, `--strict`). | [14](14-troubleshooting-and-faq.md) |
| [`status`](reference/commands.md#darkos-status) | Show the ecosystem and repository telemetry cockpit. | |
| [`audit`](reference/commands.md#darkos-audit) | Audit a repository against the Dark Factory compliance rules. | |
| [`boot`](reference/commands.md#darkos-boot) | The autonomous TDD repair loop. `darkos boot --spec-to-ship` runs the five-phase spec-to-ship pipeline directly; `make` and `build` wrap it with the draft, review, seal, preflight and report steps. Has its own sandbox flags (`--image`, `--offline`, `--allow-network`, `--cow`, ...). | |
| [`repair`](reference/commands.md#darkos-repair) | Cognitive code repair and refactoring: `plan`, `run`, `verify`, `sweep`. | |

## Repository setup, fleet and documentation

| Command | What it does |
|---|---|
| [`init`](reference/commands.md#darkos-init) (`create`) | Initialize a Python-native Dark Factory repository node. |
| [`workspace`](reference/commands.md#darkos-workspace) | Manage the nine-domain workspace topology, cloning and drift. |
| [`fleet`](reference/commands.md#darkos-fleet) (`fl`) | Manage multi-repository fleet synchronization and anchor verification. |
| [`refresh`](reference/commands.md#darkos-refresh) (`sync-all`, `ref`) | Two-phase transactional ecosystem refresh and synchronization. |
| [`inventory`](reference/commands.md#darkos-inventory) (`scan`, `inv`, `check`) | Scan the ecosystem, inventory assets and verify versions (check-only, writes nothing). |
| [`discover`](reference/commands.md#darkos-discover) | Scan and catalog projects across systems for assimilation. |
| [`introspect`](reference/commands.md#darkos-introspect) | Inspect codebase complexity, forecast oversized modules and enforce the size gates. |
| [`hookback`](reference/commands.md#darkos-hookback) | Synchronize a repository with the collective ecosystem. |
| [`seed`](reference/commands.md#darkos-seed) | Inject collective synergy anchors with the native seed engine. |
| [`feed`](reference/commands.md#darkos-feed) | Index repositories with the native knowledge-graph engine. |
| [`resolve`](reference/commands.md#darkos-resolve) | Resolve a DarkOS URI to a filesystem path or GitHub URL. |
| [`standards`](reference/commands.md#darkos-standards) | List the codified Dark Factory standards. |
| [`harvest`](reference/commands.md#darkos-harvest) | Harvest ecosystem agent skills into the central skills repository. |
| [`skill`](reference/commands.md#darkos-skill) (`skills`) | Manage, validate, inspect and harvest agent skills. |
| [`docs`](reference/commands.md#darkos-docs) | Generate documented counts and verify documentation claims and links. |
| [`changelog`](reference/commands.md#darkos-changelog) (`cl`, `changes`) | Inspect, generate and verify the consolidated changelog. |
| [`capabilities`](reference/commands.md#darkos-capabilities) (`caps`, `capability`) | Query, inspect and verify the repository capabilities manifest. |

## Images, appliances and supply chain

| Command | What it does |
|---|---|
| [`image`](reference/commands.md#darkos-image) (`iso`, `appliance`, `birth`, `update`) | Build custom cvm container images and bootable ISO appliances; manage birth and update lifecycles. `darkos image build [--lang rust]` builds the sandbox images ([chapter 6](06-language-profiles.md#sandbox-images)). |
| [`kvm`](reference/commands.md#darkos-kvm) (`vm`) | Build KVM virtual disk appliances (qcow2, raw) and probe hardware virtualization. |
| [`registry`](reference/commands.md#darkos-registry) (`oci`) | Manage the embedded OCI Distribution registry; push, pull and inspect artifacts. |
| [`sign`](reference/commands.md#darkos-sign) (`cosign`) | Sign an OCI container or VM image manifest (Cosign). |
| [`verify-image`](reference/commands.md#darkos-verify-image) (`verify-sig`) | Verify a Cosign signature on an OCI artifact. |
| [`sbom`](reference/commands.md#darkos-sbom) (`bom`) | Generate, attach and inspect CycloneDX 1.5 and SPDX 2.3 SBOMs. |
| [`provenance`](reference/commands.md#darkos-provenance) (`prov`, `slsa`) | Attest, verify and inspect SLSA v1.0 / in-toto build provenance. |
| [`security`](reference/commands.md#darkos-security) (`sec`) | Enterprise security and OWASP Top 10 auditor. |
| [`crypto`](reference/commands.md#darkos-crypto) (`pki`, `identity`) | Manage cryptographic identities, PKI and PASETO tokens. |

## Swarms, ontology, ingestion and other advanced tools

| Command | What it does |
|---|---|
| [`swarm`](reference/commands.md#darkos-swarm) (`sw`) | Speculative swarm coordination and parallel candidate synthesis. |
| [`dispatch`](reference/commands.md#darkos-dispatch) (`wave`) | Dispatch wave-partitioned tasks across the mesh. |
| [`mesh`](reference/commands.md#darkos-mesh) (`wire`) | Inspect and interact with the DarkAgent wire mesh. |
| [`raft`](reference/commands.md#darkos-raft) (`consensus`) | Inspect and manage Raft consensus state, log entries and peers. |
| [`telemetry`](reference/commands.md#darkos-telemetry) (`otel`, `traces`) | Inspect traces and metrics; export OTLP bundles. |
| [`daemon`](reference/commands.md#darkos-daemon) (`darkosd`) | Manage and talk to the DarkOS system daemon over a Unix socket. |
| [`operator`](reference/commands.md#darkos-operator) (`k8s-operator`) | Manage and inspect the in-cluster Kubernetes operator. |
| [`ontology`](reference/commands.md#darkos-ontology) (`onto`, `bfo`) | Inspect, compile and spider the four-tier ontologies across component repositories. |
| [`lang`](reference/commands.md#darkos-lang) | Manage DarkLang manifests and the DarkIR intermediate representation. |
| [`ingest`](reference/commands.md#darkos-ingest) | Quarantined external repository crawler, scoring engine and admission gate. |
| [`quarantine`](reference/commands.md#darkos-quarantine) | Quarantine storage lifecycle, disk quotas and retention. |
| [`remediate`](reference/commands.md#darkos-remediate) | Quarantine remediation engine, deficit analyzer and recipe planner. |
| [`assimilate`](reference/commands.md#darkos-assimilate) (`borg`) | Repository scanner, distinctiveness triage and assimilation engine. |
| [`evolve`](reference/commands.md#darkos-evolve) (`meta`, `selfmod`) | Self-evolution: telemetry adaptation, ontology and standards evolution, the immutable gate lock. |
| [`route`](reference/commands.md#darkos-route) (`mad`) | Route tasks across Claude Code and Antigravity and assemble context. |
| [`substrate`](reference/commands.md#darkos-substrate) | Build or inspect substrate provider binaries (explicit; lookups never build). |
| [`logo`](reference/commands.md#darkos-logo) (`splash`, `dos-logo`) | Display the retro DOS ANSI splash screen. |

## Keeping this reference current

[`reference/commands.md`](reference/commands.md) is generated. To refresh it after changing
a command's arguments, from a source checkout:

```bash
uv run python docs/manual/tools/gen_reference.py           # rewrite
uv run python docs/manual/tools/gen_reference.py --check   # exit 1 if stale
```

The generator reads the same parser that `darkos` runs, groups the commands as above, fails
if a command exists that no group lists (or a listed command no longer exists), and refuses
to write a file that contains an absolute home-directory path. Do not edit the generated file
by hand.
