"""C4 level 2: the deployable parts of DarkOS and the state they own.

Mirrors docs/architecture/model.json (level "container").
Code: pyproject.toml [project.scripts], src/darkos/{cli,commands,make,control,
isolation,steer,evolve,daemon,langs}, docker/Dockerfile.*.
"""
from __future__ import annotations

from diagrams_as_code import Diagram, Port


def diagram() -> Diagram:
    with Diagram("C4 level 2: containers", theme="paper") as diag:
        dev = diag.shape("Developer", width=150, height=50).at(30, 153)

        with diag.group("darkos package (one Python process per command)") as proc:
            cli = diag.shape("CLI\ncli.py + commands/\n~57 verbs, CommandRegistry", width=210, height=76).at(260, 140)
            make = diag.shape("make/\ndraft, review, seal,\npreflight, report", width=190, height=76).at(520, 140)
            engine = diag.shape("control/ engine\nShipPipeline, control layer,\nalignment, budgets", width=220, height=76).at(760, 140)
            langs = diag.shape("langs/\nPython and Rust\nprofiles", width=170, height=76).at(260, 300)
            iso = diag.shape("isolation/\nsubprocess, docker,\ncvm executors", width=190, height=76).at(520, 300)
            steer = diag.shape("steer/\nrun dir, steer.jsonl,\nevents.jsonl", width=190, height=76).at(760, 300)
            evolve = diag.shape("evolve/\ngate lock, self-mod guard,\nCI receipts, policy", width=210, height=76).at(260, 460)
            lib = diag.shape("Libraries\nontology, crypto, supplychain,\ntelemetry, mesh, consensus, lang", width=260, height=76).at(520, 460)

        daemon = diag.shape("darkosd and darkos-operator\ndaemon/: IPC socket, health,\nsystemd, K8s controller", width=250, height=90).at(1140, 140)
        state = diag.shape("State on disk\n.darkos/runs/<id>/, planning/,\nartifacts/, test lock commit", width=250, height=90).at(1140, 300)
        images = diag.shape("Sandbox images\ndarkos/cvm, darkos/cvm-rust\n(docker/Dockerfile.*)", width=250, height=90).at(1140, 460)

        dev >> diag.edge("") >> cli
        cli >> diag.edge("") >> make
        make >> diag.edge("") >> engine
        engine >> diag.edge("profile lookup") >> langs
        engine >> diag.edge("every command") >> iso
        engine >> diag.edge("events, steers") >> steer
        engine >> diag.edge("lock, guard", style="dashed") >> evolve
        engine >> diag.edge("", style="dashed") >> lib
        steer >> diag.edge("append") >> state
        iso >> diag.edge("docker run") >> images
        cli >> diag.edge("status IPC", style="dashed", source_port=Port.NORTH, target_port=Port.NORTH) >> daemon

    return diag
