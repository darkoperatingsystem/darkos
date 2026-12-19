# 8. Daemon and deployment

[← Architecture index](README.md)

![Deployment](../diagrams/architecture/07_deployment.svg)

## What runs where

**The ship pipeline runs inside the CLI process.** `darkos make`, `build` and `boot --spec-to-ship` start `ShipPipeline` in the process the user launched; the run directory (page 6) is the interface to everything else. The daemon is an optional companion, and it does not run the pipeline. This is a frequent misreading of the older docs, so it is stated plainly.

## `darkosd` (`src/darkos/daemon/`)

Start with `darkos daemon start [--foreground] [--run-dir DIR]`; stop, status and ping are sibling actions.

| Part | Behaviour |
|---|---|
| Process control | A pid file under the run directory, probed with `kill(pid, 0)` for `stop` and `status` (`daemon/process.py`) |
| systemd | `sd_notify` readiness and watchdog pings, for `deploy/systemd/darkosd.service` |
| IPC server | Unix domain socket at `~/.darkos/run/darkosd.sock` (mode `0600`). Peer credentials are read with `SO_PEERCRED`. Frames are a 4-byte length prefix plus JSON, capped at 16 MB. Handlers: `ping`, `status`, `shutdown`, `reload` |
| Health server | HTTP on `127.0.0.1:8080`: `/healthz`, `/readyz`, `/statusz` |

Local-only by construction: the socket is owner-only and the health server binds to loopback. The daemon's health server does not serve Prometheus metrics. Prometheus text exposition is a separate listener in `telemetry/otel_prometheus.py`, started by `darkos telemetry metrics --serve [--port N]` (it prints `http://127.0.0.1:<port>/metrics`, loopback only).

## Kubernetes operator (`darkos-operator`)

`daemon/k8s_operator_daemon.py` is a controller for two custom resources, defined in `deploy/k8s/crds/`:

- `DarkOSWorkspace`: a managed workspace.
- `DarkOSWaveTask`: one wave task.

Manifests: `deploy/k8s/operator.yaml`, `rbac.yaml` and `sample_*.yaml`. The operator talks to the API server with a small `urllib` client (no `kubernetes` package dependency). Safe defaults:

- `--mock` runs it with a mock API client in offline mode, for tests and demos.
- Command execution is **off** unless `enable_exec` is set (`--enable-exec`); when on, only the programs passed with the repeatable program flag run (default: `pytest`).
- The health server default host is `0.0.0.0` (so the kubelet can probe it); restrict with a NetworkPolicy.

Maturity: `MECHANISM_VERIFIED` against the mock API. It has not been run against a production cluster in this repository's CI.

## Images

| Image | File | Purpose |
|---|---|---|
| `darkos/cvm` | `docker/Dockerfile.cvm` | Python sandbox for pipeline commands |
| `darkos/cvm-rust` | `docker/Dockerfile.cvm-rust` | Rust sandbox |
| appliance | `docker/Dockerfile.appliance` | Pre-seeded, hermetic self-bootstrapping appliance image (Standard 41), based on `python:3.11-slim` |

## State and configuration locations

| Location | Contents | Override |
|---|---|---|
| `<project>/.darkos/` | Run directories, project config | n/a |
| `<project>/planning/` | `INTENT.md`, `intent_anchor.json`, `red_thread.jsonl`, `adaptive_policy.json`, `telemetry_runs.jsonl` | n/a |
| `DARKOS_HOME` (`~/.darkos`) | Registry, raft log, identities, telemetry spool, daemon socket and pid, kill-switch sentinels | `DARKOS_HOME` |
| Cache directory (`~/.cache/darkos`) | Quarantine area and feed database | `DARKOS_CACHE_DIR` |
| Ecosystem root (`~/ecosystem`) | Root of the sibling repository fleet | `DARKOS_ECOSYSTEM_ROOT` |
| Key store | Identity and signing keys (`crypto/`) | `DARKOS_KEYSTORE_DIR` |

## Deployment shapes

1. **Laptop (the supported path).** `pip install`, docker or podman, run `darkos make`. No daemon needed.
2. **Shared build host.** As above plus `darkosd` under systemd for health and status. Use a dedicated CI user for receipts (page 7).
3. **Kubernetes.** Apply the CRDs, RBAC and operator; create `DarkOSWorkspace` resources. Specified and mock-tested; treat as experimental.
