# Operational State & Active Context: [Project Name]

**Last Updated:** YYYY-MM-DD HH:MM:SS UTC  
**Active Milestone:** Milestone X ([Name])  
**Active Phase:** Phase X.Y ([Phase Name])  
**Current Status:** [EXECUTING / VERIFYING / BLOCKED / READY_FOR_NEXT_PHASE]

---

## 📍 Active Workstreams & Focus

- **Active Plan:** `docs/superpowers/plans/YYYY-MM-DD-<name>.md`
- **Active Branch:** `feature/<name>`
- **Assigned Agent(s):** [Agent Name / Swarm ID / Human Pair]

---

## ⚡ Immediate Next Actions (Ordered Priority)

1. [ ] **Task 1:** [Specific action with file path, e.g. Implement `compileToModelIR` in `src/IR.hs`]
2. [ ] **Task 2:** [Specific action with file path, e.g. Add property tests for interval bounds in `test/property/IntervalSpec.hs`]
3. [ ] **Task 3:** [Run local verification: `stack test --ghc-options="-Wall -Werror"`]
4. [ ] **Task 4:** [Sync `.planning/STATE.md` and create PR]

---

## 🛑 Blockers & Open Questions

- **Blocker 1:** None.
- **Decision Needed:** [Any architectural choice requiring stakeholder or adversarial review]

---

## 📝 Recent Decisions & Architectural Notes

- **YYYY-MM-DD:** Decided to decouple Frontend AST from Emitters via intermediate `ModelIR` to prevent combinatoric explosion.
- **YYYY-MM-DD:** Enforced topological sorting on class emission to eliminate Python `NameError` bugs.
- **YYYY-MM-DD:** Migrated all process spawning to explicit argument arrays (`System.Process.callProcess`) for command injection safety.

---

## 🔍 Verification Health Snapshot

- **Last Test Run:** `stack test` $\to$ PASS (X tests, 0 failures, 0 warnings)
- **Security Score:** Grade A (98/100) — `.security-reports/scan-YYYY-MM-DD.md`
- **Git Status:** Clean / feature branch ready for merge
