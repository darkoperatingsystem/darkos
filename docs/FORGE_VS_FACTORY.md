# Forge vs Factory: terminology

Status: adopted vocabulary (2026-11-18). This is the canonical copy; `factory_instructions` keeps a mirror (`docs/FORGE_VS_FACTORY.md`).

## Definitions

**Forge**: a bounded, single-purpose pipeline with a contract. It has one kind of input, one kind of output and one verifier. It cannot change its own mechanism. A forge is useful because it is narrow.

**Factory**: a system that owns several forges and works at a meta level. It does three things a forge cannot:
1. **Route**: decide which forge handles a piece of work.
2. **Make forges**: build a new forge, or modify an existing one, including the ones it runs on.
3. **Govern**: enforce the rules about what may change itself and under which checks.

**Guards**: the verification and containment mechanisms (test-tamper guard D1, AST/secret scanner G5, kill switch, budgets, isolation, the `approve` gate). Guards are not forges, and a forge must not be able to modify them (see "The rule" below).

## The rule

> A factory may modify its forges. A forge may never modify the guards that judge it, and a factory may modify guards only through a separate, stricter, human-approved path.

D1 already applies this rule at small scale: the boot loop cannot edit the tests that verify it. The factory level must apply the same rule to itself, otherwise a self-improving system can also relax its own constraints. In `~/darkos` this is the job of Milestone 68 (`gate_lock`, `self_mod_guard`: invariant-locked self-modification).

## Mapping today (honest status)

| Thing | Class | Status |
|---|---|---|
| `darkos boot` (test-driven repair loop) | Forge | Working. Subagents wrote the code, boot has not yet built darkos itself. |
| CLI-agent provider (`--llm-cli claude\|agy`) | Forge component (LLM backend) | Implemented on branch `cli-provider`, propose-only. |
| Spec-to-ship (M67) | Forge | In `~/darkos`; `CAP-SPEC-TO-SHIP-FACTORY` is PLANNED/mechanism-level. |
| Borg assimilation (M68.2) | Forge | In `~/darkos`. |
| Capability registry, dispatcher, swarm | Factory (routing) | Partial. |
| Meta-meta self-evolution (M68) | Factory (forge-making) | PLANNED, in flight. |
| D1, G5, G7, kill switch, budgets, isolation, G8 branch gate | Guards | Working. |

So darkos is a factory in design and one working forge plus guards in practice. Calling it a factory is only fully honest once a forge has been built or changed through darkos itself, under the guards. The first self-build (see `docs/superpowers/plans/2026-11-18-cli-agent-provider-and-first-self-build.md` in `~/darkos`) is the first test of that.

## Usage guidance

- Name a thing a *forge* if it has one input type, one output type and a verifier.
- Name a thing *factory-level* if it routes among forges, creates or changes forges, or governs change.
- Do not market a forge as a factory. Capability entries should say which class they are, and the `PLANNED` tag stays until the meta-level behaviour is verified.
- New guards are added by humans through the stricter path, never by a forge.
