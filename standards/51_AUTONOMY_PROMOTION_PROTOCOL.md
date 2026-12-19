# Standard 51: Autonomy Promotion Protocol (Autonomy Earned per Domain)

**Status:** RATIFIED (normative text). Supporting machinery: PLANNED. The run ledger, assurance case, shadow merge policy, SPRT and escalation queue do not exist yet (uplift Phases 1–3). Until they do, no domain is promoted and every domain runs at Level 3 or below with human merge and release.
**Category:** Governance (Tier 0, constitutional)
**Implements:** Tenet 1, Tenet 18, Tenet 50; [ADR 0002](../docs/adr/0002-human-authority-and-autonomy-by-domain.md)

---

## 1. Purpose

An autonomy level is a claim about operation, not about architecture. This standard says how a domain earns a level, how it loses one, and who signs.

## 2. Definitions

- **Domain:** a bounded class of work (paths, repositories, change types) with a charter and a named accountable owner.
- **Mandatory stages:** intent and specification, planning, generation, verification, merge, release and deployment.
- **Domain level:** the minimum level over the domain's mandatory stages (weakest gate).
- **Evidence grades:** E0 claimed; E1 built and tested; E2 exercised on real work with a ledger record; E3 operated repeatedly with rates (Tenet 7).

## 3. Rules

1. A stage rises only with E2 or better evidence recorded in the run ledger. A capability that exists but is not on the normal path does not raise a stage.
2. **Shadow before authority.** Before the factory acts on a stage, it runs the stage in shadow and its decisions are compared with recorded human decisions.
3. **Thresholds are sealed before each round.** The round configuration (thresholds, seeded-defect corpus, held-out set) is fixed before the round starts and cannot be changed by the factory.
4. **Promotion needs a human signature** on the updated assurance case. **Demotion is automatic:** any breached safety performance indicator demotes the domain one stage, without a signature.
5. Component maturity (counts, averages) is reported separately and never presented as a level.
6. Gear eligibility follows the level (Standard 30): Gear 3 only in domains promoted to Level 4 on every mandatory stage.
7. Human governance (charter, policy, thresholds, halt right, acceptance of residual risk) is never delegated (Tenet 1).

## 4. Verification

- `test/test_constitution_consistency.py` checks that the normative documents state the same authority model, merge authority, coverage floor and tenet set.
- Promotion and demotion events will be checked against the run ledger once it exists (uplift Phase 2).
