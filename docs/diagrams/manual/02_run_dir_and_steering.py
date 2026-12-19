"""The run directory and the steering loop, from the operator's seat.

Source of truth: src/darkos/steer/run.py (RunDir), commands/steer_cmd.py,
control/plan_steer.py, make/flow.py. One run dir exists per `darkos make` /
`darkos build` invocation: <project>/.darkos/runs/<id>/.
"""
from __future__ import annotations

from diagrams_as_code import Diagram


def diagram() -> Diagram:
    with Diagram("Run directory and steering loop", theme="paper") as diag:
        H, GAP = 76, 30
        with diag.group("Another terminal (the operator)") as g_op:
            watch = diag.shape("darkos watch [--follow]\n[--plan] [--json]", width=230, height=H)
            guide = diag.shape("darkos steer \"text\"\nguidance for every call", width=230, height=H)
            req = diag.shape("darkos steer --req REQ-N \"text\"\nconstraint on one requirement", width=230, height=H)
            ctl = diag.shape("darkos steer\n--pause | --resume | --halt", width=230, height=H)
            runs = diag.shape("darkos runs\nlist runs and states", width=230, height=H)
            guide.below(watch, margin=GAP)
            req.below(guide, margin=GAP)
            ctl.below(req, margin=GAP)
            runs.below(ctl, margin=GAP)

        with diag.group(".darkos/runs/<id>/  (git-ignored)") as g_run:
            events = diag.shape("events.jsonl\nseq, ts, kind, actor, payload", width=230, height=H)
            steerlog = diag.shape("steer.jsonl\nguide | constrain | pause | resume | halt\n(one line per steer)", width=230, height=3 * H + 2 * GAP)
            status = diag.shape("status.json\nrunning, then shipped | halted\n| failed | aborted", width=230, height=H)
            report = diag.shape("REPORT.md\nwritten at the end", width=230, height=H)
            steerlog.below(events, margin=GAP)
            status.below(steerlog, margin=GAP)
            report.below(status, margin=GAP)

        with diag.group("darkos make / build (the run)") as g_pipe:
            emit = diag.shape("Pipeline phases\nemit one event each", width=230, height=H)
            call = diag.shape("Before each LLM call\nguidance appended as\nbinding operator block", width=230, height=H)
            wave = diag.shape("Before each wave\nconstraints folded into\nplan revision N+1", width=230, height=H)
            safe = diag.shape("At each safe point\npause blocks, halt\nends the run (exit 130)", width=230, height=H)
            fin = diag.shape("Finish\nstatus, REPORT.md,\nexit code", width=230, height=H)
            call.below(emit, margin=GAP)
            wave.below(call, margin=GAP)
            safe.below(wave, margin=GAP)
            fin.below(safe, margin=GAP)

        g_op.at(40, 70)
        g_run.right_of(g_op, margin=110, align="top")
        g_pipe.right_of(g_run, margin=110, align="top")

        watch >> diag.edge("tails", style="dashed") >> events
        guide >> diag.edge("appends") >> steerlog
        req >> diag.edge("appends") >> steerlog
        ctl >> diag.edge("appends") >> steerlog
        runs >> diag.edge("reads", style="dashed") >> status
        emit >> diag.edge("appends") >> events
        steerlog >> diag.edge("polled", style="dashed") >> call
        steerlog >> diag.edge("polled", style="dashed") >> wave
        steerlog >> diag.edge("polled", style="dashed") >> safe
        fin >> diag.edge("writes") >> status
        fin >> diag.edge("writes") >> report

    return diag
