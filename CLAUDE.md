# Claude Code Guidelines: Factory Instructions

This repository is the constitutional kernel for the Dark Software Factory (Tier 10: Infrastructure & Utility).
It uses universal agent directives.

### Key Resources
- [`AGENTS.md`](./AGENTS.md) — Master universal agent operations & autonomy levels
- [`FACTORY_INSTRUCTIONS.md`](./FACTORY_INSTRUCTIONS.md) — Master operating directives & 50 constitutional tenets
- [`standards/README.md`](./standards/README.md) — Master standards index (Standards 01–51)
- [`docs/HOW_TO_USE.md`](./docs/HOW_TO_USE.md) — Comprehensive user and CLI manual
- [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md) — System architecture blueprint
- [`docs/PRODUCT_BROCHURE.md`](./docs/PRODUCT_BROCHURE.md) — Product capabilities and comparative brochure
- [`docs/TENETS.md`](./docs/TENETS.md) — 50 Foundational Factory Tenets
- [`docs/CAPABILITIES.md`](./docs/CAPABILITIES.md) — Human-readable capabilities catalog
- [`docs/capabilities.json`](./docs/capabilities.json) — Machine-processable capabilities manifest
- [`docs/CHANGELOG.md`](./docs/CHANGELOG.md) — Consolidated master changelog
- [`planning/STATE.md`](./planning/STATE.md) — Operational state & active workstreams
- [`docs/superpowers/REPLAY_PLAYBOOK.md`](./docs/superpowers/REPLAY_PLAYBOOK.md) — Master replay playbook

### Mandatory Pre-Commit & Verification Command
One entry point (it runs the ratchet, import contracts, tests with the coverage floor, structure check, capabilities, changelog and docs-truth checks):
```bash
./scripts/local_ci.sh          # full gate
./scripts/local_ci.sh --fast   # inner loop only; not valid for merge
```
