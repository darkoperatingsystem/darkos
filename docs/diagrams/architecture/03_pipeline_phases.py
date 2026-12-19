"""The five-phase spec-to-ship pipeline and what each phase writes.

Source of truth: src/darkos/control/ship_pipeline.py (ShipPipeline.run), spec_gate.py,
planner_dag.py, test_synth.py, worktree_swarm.py, worktree_merge.py, release_packager.py.
"""
from __future__ import annotations

from diagrams_as_code import Diagram


def diagram() -> Diagram:
    with Diagram("Five-phase pipeline: spec to a factory/* branch", theme="paper") as diag:
        intent = diag.shape("INTENT.md + sealed\nintent_anchor.json", width=190, height=70).at(40, 40)
        p1 = diag.shape("1 SpecGate\nambiguity score <= 0.25,\nthen SMT verification", width=210, height=84).at(290, 40)
        p2 = diag.shape("2 PlannerNode\nTaskDAG: disjoint waves,\nspec_hash, self-mod check", width=220, height=84).at(560, 40)
        p3 = diag.shape("3 SpecTestSynthesizer\nacceptance tests, red baseline,\nsha256 lock + commit", width=230, height=84).at(840, 40)
        p4 = diag.shape("4 WorktreeSwarm\none worktree per task,\nfiltered writes, 250 LOC cap", width=220, height=84).at(840, 250)
        merge = diag.shape("Wave merge\n--no-ff into factory/<m>-<p>,\nlocks verified, tests run", width=230, height=84).at(560, 250)
        p5 = diag.shape("5 ReleasePackager\nSBOM, release.sig,\ncompliance gate, commit", width=220, height=84).at(290, 250)
        out = diag.shape("Branch factory/M1-Phase-1\nhuman: darkos approve", width=210, height=70).at(40, 257)

        bud = diag.shape("Budget gate between phases\nexit 3 on tokens, time, calls", width=240, height=64).at(290, 450)
        lock = diag.shape("Gate lock captured, recaptured\nafter phase 3, checked per wave", width=250, height=64).at(580, 450)
        amend = diag.shape("Plan amendment\ndependency_discovered, steer\n-> plan rev N+1", width=230, height=76).at(870, 450)

        intent >> diag.edge("") >> p1
        p1 >> diag.edge("pass") >> p2
        p2 >> diag.edge("TaskDAG") >> p3
        p3 >> diag.edge("red locked") >> p4
        p4 >> diag.edge("green tasks") >> merge
        merge >> diag.edge("no tasks left") >> p5
        p5 >> diag.edge("") >> out
        amend >> diag.edge("requeue", style="dashed") >> p4

    return diag
