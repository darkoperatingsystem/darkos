"""Components of the control layer (src/darkos/control and evolve) around ShipPipeline.

Source of truth: control/{ship_pipeline,plan_amend,plan_steer,plan_slices,budget,run_budget,
alignment_wiring,intent_anchor,red_thread,trajectory,poset_reconciler}.py, evolve/gate_lock.py.
"""
from __future__ import annotations

from diagrams_as_code import Diagram


def diagram() -> Diagram:
    with Diagram("C4 level 3: control layer components", theme="paper") as diag:
        pipe = diag.shape("ShipPipeline\nphases 1 to 5, wave loop", width=230, height=76).at(640, 40)

        with diag.group("Plan control") as g_plan:
            amend = diag.shape("PlanAmender\nPlanPatch, AmendBounds,\nTimeFeasibility", width=200, height=76).at(60, 190)
            steer = diag.shape("PlanSteering\nconstrain -> rev N+1", width=200, height=64).at(60, 330)
            slices = diag.shape("plan_slices\nper-REQ test selectors,\ncommit trailers", width=200, height=76).at(60, 450)

        with diag.group("Budgets") as g_bud:
            bt = diag.shape("BudgetTracker\ntokens, seconds, calls", width=190, height=64).at(330, 190)
            rb = diag.shape("RunBudget\nroot, reserve, child\n(workers 0.55)", width=190, height=76).at(330, 320)

        with diag.group("Alignment") as g_al:
            pa = diag.shape("PipelineAlignment\nred thread, opt-in", width=210, height=64).at(730, 190)
            anchor = diag.shape("Intent anchor\nREQ-NNN, NG-NNN, sha256", width=210, height=64).at(590, 300)
            ledger = diag.shape("RedThreadLedger\nhash-chained JSONL", width=210, height=64).at(590, 410)
            sentinel = diag.shape("TrajectorySentinel\n6 signals -> verdict", width=210, height=64).at(850, 300)
            poset = diag.shape("BoundedPosetReconciler\nstrata 0-5, bounded repair", width=230, height=64).at(850, 410)

        with diag.group("Integrity (evolve/)") as g_int:
            gl = diag.shape("ImmutableGateLock\nsha256 of gate files,\noptional HMAC seal", width=210, height=76).at(1180, 190)
            guard = diag.shape("SelfModificationGuard\nDAG, writes, branch diff", width=210, height=64).at(1180, 330)

        pipe >> diag.edge("") >> amend
        pipe >> diag.edge("") >> bt
        pipe >> diag.edge("") >> pa
        pipe >> diag.edge("") >> gl
        steer >> diag.edge("") >> amend
        bt >> diag.edge("") >> rb
        pa >> diag.edge("") >> anchor
        pa >> diag.edge("") >> ledger
        sentinel >> diag.edge("verdict") >> ledger
        poset >> diag.edge("") >> ledger
        gl >> diag.edge("", style="dashed") >> guard

    return diag
