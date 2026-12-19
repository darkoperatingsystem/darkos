"""Trust boundaries: what is trusted, what is checked, what is untrusted.

Source of truth: docs/architecture/security.md. Code: isolation/cvm.py, control/command_policy.py,
evolve/gate_lock.py, evolve/self_mod_guard.py, evolve/ci_receipt.py, commands/approve.py,
steer/client.py, daemon/ipc_server.py.
"""
from __future__ import annotations

from diagrams_as_code import Diagram


def diagram() -> Diagram:
    with Diagram("Trust boundaries", theme="paper") as diag:
        with diag.group("Untrusted: model output") as g_u:
            llm = diag.shape("LLM or coding agent\nplans, code, tests", width=210, height=64).at(60, 80)
            steerm = diag.shape("Steering text\nguide / constrain", width=210, height=64).at(60, 200)

        with diag.group("Checked in-process (tripwires, not sandboxes)") as g_c:
            filt = diag.shape("Filtered writes\nowned files only, no locked\ntests or gate paths", width=230, height=76).at(380, 70)
            pol = diag.shape("command_policy\nprogram allowlist,\npytest option denylist", width=230, height=76).at(380, 190)
            lock = diag.shape("Gate lock + test lock\nsha256 verified before\nand after each wave", width=230, height=76).at(380, 310)
            guard = diag.shape("SelfModificationGuard\nno writes to DarkOS itself", width=230, height=64).at(380, 430)

        with diag.group("Enforced boundary: container") as g_b:
            cvm = diag.shape("CVM executor\nnetwork none, read-only root,\nno-new-privileges, 2g, 256 pids", width=250, height=84).at(730, 120)

        with diag.group("Trusted: human and host") as g_t:
            appr = diag.shape("darkos approve\nonly path onto main", width=210, height=64).at(1060, 70)
            rec = diag.shape("Signed CI receipt\ndedicated CI user, allowed signers", width=230, height=64).at(1060, 190)
            ipc = diag.shape("darkosd socket\n0600, SO_PEERCRED", width=210, height=64).at(1060, 310)

        llm >> diag.edge("proposed writes") >> filt
        steerm >> diag.edge("bounded text") >> pol
        filt >> diag.edge("accepted") >> cvm
        pol >> diag.edge("accepted") >> cvm
        lock >> diag.edge("reset --hard on\nmismatch", style="dashed") >> cvm
        cvm >> diag.edge("results") >> appr
        rec >> diag.edge("checked by") >> appr

    return diag
