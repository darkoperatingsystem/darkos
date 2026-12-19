"""State machine of a plan revision (TaskDAG plan_rev) during a run.

Source of truth: control/plan_amend.py (PlanAmender.amend, breach ladder),
control/plan_steer.py (PlanSteering.poll), control/ship_pipeline.py (wave loop).
Operator view: docs/diagrams/manual/03_plan_revision_lifecycle.py.
"""
from __future__ import annotations

from diagrams_as_code import Diagram


def diagram() -> Diagram:
    with Diagram("Plan revision state machine", theme="paper") as diag:
        start = diag.shape("", kind="circle", width=28, height=28).at(40, 150)
        rev = diag.shape("Rev N active\nplan_rev, parent_rev, reason", width=220, height=70).at(120, 130)
        wave = diag.shape("Wave running\nworkers in worktrees", width=200, height=70).at(430, 130)
        done = diag.shape("Shipped\nall waves merged -> phase 5", width=220, height=70).at(740, 40)
        proposed = diag.shape("Patch proposed\nedge, new_task, split", width=210, height=70).at(430, 310)
        checking = diag.shape("Validate against bounds\nREQ coverage, merged tasks,\ncycles, time", width=240, height=84).at(740, 310)
        steered = diag.shape("Constraint folded\nPlanSteering.poll", width=190, height=64).at(120, 320)
        adopted = diag.shape("Rev N+1 adopted\nplan_amend event", width=200, height=64).at(740, 480)
        collapse = diag.shape("Collapse subgraph\none task", width=190, height=64).at(430, 480)
        halted = diag.shape("Halted exit 1\nunmet REQs listed", width=190, height=64).at(120, 480)

        start >> diag.edge("") >> rev
        rev >> diag.edge("") >> wave
        wave >> diag.edge("all tasks merged") >> done
        wave >> diag.edge("dependency_discovered") >> proposed
        steered >> diag.edge("rev N+1") >> rev
        proposed >> diag.edge("") >> checking
        checking >> diag.edge("accepted") >> adopted
        adopted >> diag.edge("requeue", style="dashed") >> rev
        checking >> diag.edge("rejected") >> collapse
        collapse >> diag.edge("still fails", style="dashed") >> halted
        rev >> diag.edge("steer constrain", style="dashed") >> steered

    return diag
