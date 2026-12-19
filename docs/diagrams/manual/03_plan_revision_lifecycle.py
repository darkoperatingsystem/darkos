"""How a plan changes during a run, as the operator sees it.

Source of truth: control/ship_pipeline.py (wave loop), control/plan_amend.py
(dependency edges, new tasks, ADaPT split, collapse, bounds), control/plan_steer.py
(darkos steer --req), steer/plan_view.py (darkos watch --plan).
"""
from __future__ import annotations

from diagrams_as_code import Diagram


def diagram() -> Diagram:
    with Diagram("Plan revision lifecycle", theme="paper") as diag:
        steer = diag.shape("darkos steer --req REQ-N \"text\"\n(any time during the run)", width=250, height=70).at(40, 40)
        steer_rev = diag.shape("Before the next wave:\nplan rev N+1 adds the text to\nthe REQ's unfinished tasks", width=250, height=76).at(400, 40)

        plan1 = diag.shape("Plan rev 1\nfrom INTENT.md\nshown by darkos watch --plan", width=210, height=76).at(40, 200)
        wave = diag.shape("Run wave k\none worktree per task;\neach worker checks its REQ slice", width=230, height=76).at(320, 200)
        green = diag.shape("All tasks\ngreen?", kind="diamond", width=150, height=100).at(640, 188)
        merge = diag.shape("Merge green tasks\nrun tests of all\nmerged tasks", width=190, height=76).at(870, 200)
        release = diag.shape("No tasks left:\nrelease branch\nfactory/M1-Phase-1, exit 0", width=230, height=76).at(1130, 200)

        kind = diag.shape("Why did a\nworker fail?", kind="diamond", width=170, height=100).at(630, 380)
        dep = diag.shape("It needs a file its task\ndoes not own\n(dependency discovered)", width=230, height=76).at(320, 392)
        split = diag.shape("Any other reason, or over\n250 lines in several files\n(ADaPT split)", width=230, height=76).at(900, 392)
        amend = diag.shape("Amend: add an edge from the\nowner, or add a task for the\nfile if a REQ needs it", width=250, height=76).at(300, 560)
        chain = diag.shape("Replace the task with a chain:\none subtask per owned file", width=250, height=76).at(960, 560)
        rev = diag.shape("Plan rev N+1 adopted\nfailed task requeued;\ngreen tasks still merge", width=230, height=76).at(660, 560)
        collapse = diag.shape("Refused (cycle or bound):\ncollapse the offending subgraph\ninto one task (adopted as rev N+1)", width=290, height=76).at(40, 720)
        halt = diag.shape("Still impossible: halt, exit 1\nlists unmet REQs;\nedit INTENT.md, darkos build", width=270, height=76).at(440, 720)

        steer >> diag.edge("") >> steer_rev
        steer_rev >> diag.edge("rev N+1") >> wave
        plan1 >> diag.edge("") >> wave
        wave >> diag.edge("") >> green
        green >> diag.edge("yes") >> merge
        merge >> diag.edge("tasks left: next wave", style="dashed") >> wave
        merge >> diag.edge("none left") >> release
        green >> diag.edge("no") >> kind
        kind >> diag.edge("imports") >> dep
        kind >> diag.edge("other") >> split
        dep >> diag.edge("") >> amend
        split >> diag.edge("") >> chain
        amend >> diag.edge("accepted") >> rev
        chain >> diag.edge("") >> rev
        rev >> diag.edge("requeue", style="dashed") >> wave
        amend >> diag.edge("refused") >> collapse
        collapse >> diag.edge("if impossible") >> halt

    return diag
