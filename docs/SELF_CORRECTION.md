# Bounded self-correction

Principle (AGENTS.md section 18): inside authorised work, fix what you find, prove it, record it, and report it. Do not stop to ask permission for in-scope fixes. Human governance (Tenet 1, Tenet 18) stays intact because the loop is bounded and the hard stops below are never automatic.

## What may be repaired automatically
| Failure class | Automatic action |
|---|---|
| environment (missing image, binary, tool) | run the matching `darkos bootstrap --apply` step |
| generated code (tests red) | re-run the worker with the failure text as steering guidance |
| darkos defect (traceback in darkos code) | repair task in a sandbox (cvm) worktree: failing test first, local commit on `fix/auto-<slug>`, targeted tests must pass before the run resumes |
| missing small capability (preflight check, report field, flag) | same repair path; larger features go to `.darkos/backlog.md` with evidence |

## Bounds
At most 2 automatic repairs per run and 1 per distinct failure signature. Repair spend comes from the replan reserve of the run budget. Every repair is a ledger event traced to the requirement it unblocked.

## Hard stops (always the owner)
Push or merge; gate-set or CI-receipt signing changes; credential files; deleting anything the run did not create; raising budget ceilings.

## Status
Principle ratified in AGENTS.md. Machinery (classifier, repair policy table, ledger event) is planned as work item B0 and is not implemented yet. A new constitutional tenet was not added: that changes the tenet count across the repository and is the owner's decision.
