"""User flow of `darkos make` and `darkos build`: prose spec to a reviewed branch.

Source of truth: src/darkos/make/flow.py (run_make, run_build), make/build.py,
control/ship_pipeline.py. Every box is a step the user sees on the console.
"""
from __future__ import annotations

from diagrams_as_code import Diagram


def diagram() -> Diagram:
    with Diagram("darkos make and darkos build: from prose to a reviewed branch", theme="paper") as diag:
        with diag.group("darkos make \"<spec>\"  (drafts the intent)") as g_make:
            prose = diag.shape("Prose spec\nargument, --from FILE or stdin", width=170, height=64)
            project = diag.shape("1 Project\ngit init, PROMPT.md", width=150, height=64)
            draft = diag.shape("2 Draft\nplanning/INTENT.md\nspec gate, 2 repair rounds", width=190, height=76)
            project.right_of(prose, margin=40)
            draft.right_of(project, margin=40)

        existing = diag.shape("Existing project\nwith planning/INTENT.md\n(edit it by hand)", width=190, height=76)

        with diag.group("darkos build [PATH]  (runs the reviewed intent)") as g_build:
            review = diag.shape("3 Review\nrequirements, tasks, budget\n--plan-only stops here", width=190, height=76)
            confirm = diag.shape("Confirm?\n--yes or y/N", kind="diamond", width=150, height=96)
            seal = diag.shape("4 Seal\nintent_anchor.json", width=150, height=64)
            pre = diag.shape("5 Preflight\ngit, agent, sandbox,\nbudget (--check stops)", width=170, height=76)
            pipe = diag.shape("6 Pipeline\nspec gate, plan, locked tests,\nwave swarm, release", width=200, height=76)
            confirm.right_of(review, margin=40)
            seal.right_of(confirm, margin=40)
            pre.below(review, margin=60)
            pipe.right_of(pre, margin=40)

        report = diag.shape("7 REPORT.md\n.darkos/runs/<id>/", width=170, height=64)
        branch = diag.shape("Branch factory/M1-Phase-1\nstatus shipped, exit 0", width=190, height=64)
        approve = diag.shape("darkos approve --latest\nyou merge into main", width=190, height=64)
        halted = diag.shape("Not shipped\nexit 1, 2, 3 or 130\nfix, then darkos build", width=190, height=76)

        g_make.at(40, 70)
        existing.below(g_make, margin=60)
        g_build.right_of(g_make, margin=50, align="top")
        report.below(g_build, margin=60)
        branch.right_of(report, margin=110)
        approve.right_of(branch, margin=50)
        halted.below(report, margin=50)

        prose >> diag.edge("") >> project
        project >> diag.edge("") >> draft
        draft >> diag.edge("draft ok") >> review
        existing >> diag.edge("build") >> review
        review >> diag.edge("") >> confirm
        confirm >> diag.edge("yes") >> seal
        seal >> diag.edge("") >> pre
        pre >> diag.edge("ok") >> pipe
        pipe >> diag.edge("") >> report
        report >> diag.edge("shipped") >> branch
        branch >> diag.edge("") >> approve
        report >> diag.edge("otherwise", style="dashed") >> halted

    return diag
