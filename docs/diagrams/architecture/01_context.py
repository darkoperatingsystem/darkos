"""C4 level 1: DarkOS in its environment.

Mirrors docs/architecture/model.json (elements with level "context").
Code: src/darkos/cli.py, isolation/, control/llm*.py, evolve/ci_receipt.py.
"""
from __future__ import annotations

from diagrams_as_code import Diagram, Port


def diagram() -> Diagram:
    with Diagram("C4 level 1: system context", theme="paper") as diag:
        dev = diag.shape("Developer\nwrites INTENT.md, runs darkos,\nsteers, approves the merge", width=230, height=80).at(40, 40)
        ops = diag.shape("Operator\nruns darkosd and the\nKubernetes operator", width=230, height=80).at(40, 330)

        core = diag.shape("DarkOS\nspec-to-ship factory\nCLI + library + daemon", width=260, height=110).at(400, 190)

        llm = diag.shape("LLM provider or coding agent\nOpenAI/Anthropic wire format,\nagent CLI, agent in a container", width=270, height=90).at(800, 40)
        repo = diag.shape("Target project\ngit repository, worktrees,\nfactory/* branches", width=250, height=80).at(800, 205)
        rt = diag.shape("Container runtime\ndocker or podman\n(sandbox for every command)", width=250, height=80).at(800, 330)
        verifier = diag.shape("DarkLang verifier (SMT)\nchecks the spec's formal\nassertions", width=250, height=80).at(800, 470)
        signer = diag.shape("CI receipt signer\ndedicated OS user, ssh-keygen -Y,\nsigns the tested tree", width=250, height=80).at(40, 195)
        k8s = diag.shape("Kubernetes cluster\nDarkOSWorkspace and\nDarkOSWaveTask CRDs", width=250, height=80).at(400, 340)

        dev >> diag.edge("darkos make, build,\nwatch, steer, approve") >> core
        ops >> diag.edge("systemd or\nkubectl apply") >> k8s
        k8s >> diag.edge("reconciled by\ndarkos-operator", style="dashed") >> core
        core >> diag.edge("prompts, replies\n(secrets stripped)", source_port=Port.NORTH, target_port=Port.WEST) >> llm
        core >> diag.edge("worktrees,\nmerge, commits") >> repo
        core >> diag.edge("run tests and\ntools offline", source_port=Port.SOUTH, target_port=Port.WEST) >> rt
        core >> diag.edge("verify spec") >> verifier
        signer >> diag.edge("signed receipt\nchecked at approve") >> core

    return diag
