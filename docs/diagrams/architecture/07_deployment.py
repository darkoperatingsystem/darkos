"""Deployment views: developer workstation and Kubernetes.

Source of truth: docker/Dockerfile.{appliance,cvm,cvm-rust}, deploy/systemd/darkosd.service,
deploy/k8s/*, daemon/ (IPC, health), daemon/k8s_operator_daemon.py.
The daemon does not run the ship pipeline; `darkos make` runs it in the CLI process.
"""
from __future__ import annotations

from diagrams_as_code import Diagram


def diagram() -> Diagram:
    with Diagram("Deployment", theme="paper") as diag:
        with diag.group("Developer workstation (where the pipeline runs)") as g_ws:
            cli = diag.shape("darkos CLI process\nShipPipeline in-process", width=230, height=70).at(60, 90)
            repo = diag.shape("Target git repo\n.darkos/, planning/,\nworktrees darkos/task-<id>", width=230, height=84).at(60, 230)
            ctr = diag.shape("docker or podman container\ndarkos/cvm or darkos/cvm-rust\nworkspace at /workspace", width=250, height=84).at(380, 160)
            sd = diag.shape("darkosd (optional, systemd)\nUDS ~/.darkos/run/darkosd.sock\nhealth 127.0.0.1:8080", width=260, height=84).at(380, 330)

        with diag.group("Kubernetes (optional)") as g_k:
            op = diag.shape("darkos-operator\nDarkOSWorkspace and\nDarkOSWaveTask controller", width=240, height=84).at(760, 100)
            crd = diag.shape("CRDs, RBAC\ndeploy/k8s/*.yaml", width=200, height=64).at(760, 260)

        cli >> diag.edge("worktrees,\ncommits") >> repo
        cli >> diag.edge("every command") >> ctr
        ctr >> diag.edge("mount", style="dashed") >> repo
        cli >> diag.edge("status IPC", style="dashed") >> sd
        op >> diag.edge("watch") >> crd

    return diag
