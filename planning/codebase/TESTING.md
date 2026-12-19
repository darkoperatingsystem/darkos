# Testing & Verification Matrix: Dark Software Factory OS

## 1. Multi-Tier Verification Suite

All modifications must pass the complete local verification pyramid prior to git staging or committing.

| Tier | Scope | Command | Purpose / Assertions |
| :--- | :--- | :--- | :--- |
| **Unit & Integration Tests** | Full Pytest Suite (215 tests across 18 files) | `pytest test/ -v` | Validates DarkOS control runtime, CVM executor, fleet sync, image builder, DarkLang parser/IR, ontology engine, capability registry, resilience waves 1-4, and changelog engine. Must be 100% green. |
| **Factory Compliance Linter** | 11-Point Compliance Gate | `./scripts/verify_factory_compliance.sh .` | Audits context memory, living docs, pipe-to-shell, relative pathing (Standard 22), hookback (Standard 26), 47 constitutional tenets (Standard 40), GSD independence, PTIA templates (Standard 42), changelog sync (Standard 44), capability manifests (Standard 45), and monotonic standards catalog (Phase 34.2). Must be Grade A. |
| **Pre-Commit Hookback Gate** | Closed-Loop Harmony & Anchor Audit | `./scripts/hookback.sh --pre-commit` | Audits triadic connectivity, changelog freshness (`darkos changelog verify`), and HTML anchor integrity across all `.md` files. |
| **Capability Manifest Verifier** | Standard 45 v2 Schema & Integrity | `darkos capabilities --verify` | Audits JSON schema compliance, command entrypoints, test commands, and 1-to-1 sync between `docs/capabilities.json` and `docs/CAPABILITIES.md`. |
| **Changelog Freshness Gate** | Standard 44 Drift Prevention | `darkos changelog verify` | Ensures substantive code changes are accompanied by matching entries in `docs/CHANGELOG.md`. |
| **Introspection & Complexity** | AST Complexity & Budget Audit | `darkos introspect .` | Audits LOC budgets ($\le 250$), nesting depth ($\le 4$), and class counts per module. |
| **Shell Syntax Validation** | Portability & Strict POSIX | `bash -n scripts/*.sh` | Validates bash syntax without execution. |
| **Anchor Integrity Verification** | Non-Destructive HTML Comments | `darkos fleet verify` | Detects unbalanced or orphaned `<!-- SEED_BRAIN_GH_START -->` blocks. |

---

## 2. Test File Mapping (220 Total Tests across 19 Test Suites)

| Test File | Target Modules Covered | Collected Tests |
| :--- | :--- | :--- |
| `test/test_compliance.py` | Compliance script invocation, hookback check, 48 standards presence | 3 |
| `test/test_darkos.py` | DarkOS metadata, node discovery, cockpit, CLI status, standards registry, logo ANSI | 14 |
| `test/test_darklang.py` | Temporal horizons, execution states, IR serialization, parser | 9 |
| `test/test_workspace.py` | 9-domain taxonomy, canonical domain resolution, drift detection, scaffolding | 7 |
| `test/test_discover.py` | System scanner, data models, discovery reporter, CLI | 4 |
| `test/test_introspect.py` | Complexity analyzer, behemoth detector, dual-gate protocol | 5 |
| `test/test_factory_boot.py` | Factory runtime, LLM client, SafetyOfficer, boot command | 7 |
| `test/test_cvm_executor.py` | BaseExecutor, CVM container sandbox, fallback, COW sandboxing, CLI options | 19 |
| `test/test_fleet_sync.py` | Anchor formatting, injection idempotency, Poset stratum, CLI, fleet verify | 38 |
| `test/test_autonomous_lifecycle.py` | Bootstrapper, intent ingestor, code synthesizer, git committer, PTIA verification | 21 |
| `test/test_image_iso_builder.py` | CVM container image, bootable ISO builder, toolchain probing, birth lifecycle | 6 |
| `test/test_changelog_sync.py` | ChangelogManager, pre-commit drift detection, CLI command | 7 |
| `test/test_capabilities.py` | Capability models, registry loader, JSON export, verify CLI | 10 |
| `test/test_ontology.py` | BFO 2020, CCO, DSF 4-tier realist ontologies, graph spider engine | 9 |
| `test/test_harvest.py` | SkillHarvester, skill parser, discovery, harmonization, script deprecation wrappers | 5 |
| `test/test_resilience_wave1.py` | SafetyOfficer `/dev/null` permission, virtual disk whitelist, git index lock backoff | 12 |
| `test/test_resilience_wave2.py` | Multi-tier LLM provider cascade, 3-state circuit breaker, balanced bracket parser | 15 |
| `test/test_resilience_wave3.py` | In-memory pre-mutation snapshotting, anti-spinning rollback, COW guest isolation | 17 |
| `test/test_resilience_wave4.py` | Git cleanliness gate (`skip_dirty`), `FleetLock` advisory locking, `FleetTransaction` rollback | 16 |
