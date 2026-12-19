# Architecture Decision Record: ADR-0002 Human Authority Model and Autonomy by Domain

**Status:** ACCEPTED
**Date:** 2026-12-05
**Deciders:** Owner (decisions D1, D7, D10 of the uplift review, accepted 2026-12-05); drafted by Claude
**Related Standards:** [Standard 29](../../standards/29_HUMAN_PRIMACY_AND_DUAL_AUDIENCE_ARTIFACTS.md), [Standard 30](../../standards/30_VARIABLE_GEAR_AUTONOMY_AND_CONTINUOUS_OBSERVABILITY.md), [Standard 03](../../standards/03_DEV_HYGIENE_AND_GIT_WORKFLOW.md), [Standard 04](../../standards/04_TESTING_AND_VERIFICATION_BAR.md), [Standard 51](../../standards/51_AUTONOMY_PROMOTION_PROTOCOL.md)

---

## 1. Context

The constitution gave three answers to one question.

- Tenet 1 said "Human oversight is elective and optional in the long run".
- Tenet 18 and AGENTS.md §4 said human judgment takes precedence at all times.
- Standard 03 and FACTORY_INSTRUCTIONS §6.2 prescribed agent auto-merge with `gh pr merge`, while the code (`commands/approve.py`) requires an interactive human `darkos approve` for every factory merge.

Coverage and warnings had the same problem: the docs claimed 90% coverage and zero warnings, while `pyproject.toml` enforces `fail_under = 86` and `ci/ratchet-baseline.json` tolerates existing ruff and mypy findings.

## 2. Decision

1. **Human governance is permanent; in-the-loop review is earned away per domain (D1).** Tenet 1 now separates *in-the-loop review* (removable per domain and stage, only after promotion) from *governance* (charter, policy, thresholds, halt right, residual risk), which is never optional. Tenet 18 makes primacy operational: halt/freeze/demote rights the factory cannot clear, every human decision recorded with a reason code, promotion signed by a human and demotion automatic. New Tenet 50 and Standard 51 state the promotion protocol. Gears are bound to earned levels (AGENTS.md §2, Standard 30).
2. **Merge authority is level-dependent (D7).** Level 3 (default, and every domain today): a human merges via `darkos approve` or a human-merged pull request. Level 4 (promoted domains only): `darkos merge --policy`. An agent's own `gh pr merge` is not a merge path.
3. **Coverage and warnings state the enforced floor, then the target (D10).** Floor = `fail_under` in `pyproject.toml` (86% today); target 90% statement and 85% branch; the floor rises one point per milestone. Warnings: counts may never increase (ratchet); target zero under `mypy --strict`.
4. `docs/TENETS.md` is generated from `FACTORY_INSTRUCTIONS.md` (`darkos docs generate`) and `darkos docs verify` fails on divergence. `test/test_constitution_consistency.py` checks these facts across the normative documents.

## 3. Rejected alternatives

- **Rejected: keep "human oversight is optional".** It contradicts Tenet 18 and the code, and a factory that removes a human must replace the functions the human performed; governance (accountability, thresholds, halt) cannot be replaced.
- **Rejected: human review mandatory forever.** It rules out any Level 4 domain even with evidence, and makes the promotion protocol pointless.
- **Rejected: keep `gh pr merge` auto-merge.** Unconditional agent merge is ungated by any risk policy and contradicts `darkos approve`.
- **Rejected: raise the coverage gate to 90% now.** Measured coverage is below 90%; raising the gate now would make local CI red until a large test effort lands. A stated floor plus a ratchet is honest and enforceable.

## 4. Consequences

- No domain is promoted today, so every merge stays human (`darkos approve`). Gear 3 is not eligible anywhere until a domain is promoted.
- The run ledger, assurance case, policy merge (`darkos merge --policy`) and escalation queue named in the new text do not exist yet; they are uplift Phases 1–3. The text is normative, not a status claim.
- Future changes to these facts fail the consistency test unless the documents change together.
