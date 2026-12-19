# Release readiness assessment (A1)

Branch `release/prep`, Python package `darkos` (`src/darkos`: 429 files, about 59.9k lines; `test/`: 218 test modules, about 1950 test functions). Method: import-graph and AST scans, `import-linter`, `wc`/`rg`, directory walk. Not run: the test suite (A6 owns that), network checks. Sizes are physical lines unless stated.

## 1. Grades

| Area | Grade | Basis |
|---|---|---|
| Layering and boundaries | A- | `.importlinter` has two contracts, both KEPT on this tree (429 files, 1053 dependencies). `test_architecture_fitness.py` backs it with an AST test. Weak spot: `control/` is 33% of the code and holds 44 compat shims. |
| Code size and complexity | B | 8 modules over 400 lines (largest 883), 32 over the 250-line cap, 19 functions over 100 lines (largest 244), 107 over 60. Modest for a 60k-line code base, but the biggest ones are on the main path. |
| Test mapping | B+ | 218 test files, about 1950 tests. 38 modules are never named in any test (listed below); several are probably covered indirectly. |
| Dead or duplicate code | B- | 44 shim modules, two duplicate-looking pairs (`lang`/`langs`, `discover`/`discovery.py`), two modules reachable only from a test. |
| Repo structure for a public release | D | Internal working trees (`planning/`, `journal/`, `review/`, `artifacts/`, `security-reports/`, `graphs/`) are tracked and make up most of the file count. |
| Docs structure | D+ | 87 files in `docs/`, 39 of them reviews, reports, plans and checkpoints; stale product name in about 20; duplicates. |
| Release hygiene | D | No `LICENSE` file, no `license` field in `pyproject.toml`, `.github/workflows/` is empty, no project URLs in metadata. |
| **Overall** | **B-** for the code, **C-** for the repo as a public artifact | The code is releasable; the repository around it is not yet. |

## 2. Boundary map

Entry points (`pyproject.toml` `[project.scripts]`): `darkos` and `dark-os` -> `darkos.cli:main`; `darkos-operator` -> `darkos.daemon.k8s_operator_daemon:main`. Optional extras are declared in `[project.optional-dependencies]`.

```
                      users / CI / agents
                              |
              darkos, dark-os          darkos-operator
                    |                        |
   +----------------v------------+           |
   | cli.py  (argparse, version) |           |
   +----------------+------------+           |
                    v                        |
   +-----------------------------+           |
   | commands/  70 files         |           |
   | CommandRegistry, one        |           |
   | BaseCommand per verb        |           |
   +--------+--------------------+           |
            v                                v
   +-----------------------------------------------+
   | daemon/  darkosd IPC server+client, health,   |
   | systemd notify, k8s controller and operator   |
   +----------------------+------------------------+
        (layers contract: cli > commands > daemon, no upward imports)
                          |  all may import core
 ---------------------------------------------------------------
   CORE (must not import daemon, commands or cli)
   control/ (140 files)  engine: roles, machinery, llm*, executor,
        fleet, planner_dag, ship_pipeline, synthesizer, dispatcher,
        worktree_*, red_thread, safety, budget, registry_*,
        + 44 four-line compat shims to the packages below
   isolation (cvm sandbox)   mesh      consensus (raft)
   crypto     supplychain (sbom, signing, provenance)
   telemetry (otel)   ontology   evolve   lang (DarkLang IR)
 ---------------------------------------------------------------
   Feature packages (import core, not each other's hosts):
   make, steer, agents, langs (Python/Rust profiles),
   ingest, quarantine, discover, assimilate, feed, seed,
   remediate, repair, fleet, introspect, substrates, skills,
   validation (imports daemon, see finding 8), bootstrap
   Top-level: orchestrator, workspace, cockpit, state_paths,
   toolreg, uri, discovery, standards_registry
 ---------------------------------------------------------------
   External world
   LLM CLIs: claude, agy, codex  (control/llm_cli.py, agents/cli_args.py)
   LLM HTTP APIs                 (control/llm_http.py, llm_providers.py)
   cvm + docker/podman           (isolation/cvm.py, docker/Dockerfile.*)
   git, worktrees                (control/git.py, worktree_*.py)
   cargo, darklang               (langs/rust_profile.py, substrates/build.py)
   gh                            (assimilate/sensors.py)
   cosign                        (commands/sign.py)
   qemu-img, xorriso, grub-mkrescue (kvm, image commands, scripts/build_*)
   kubernetes API                (daemon/k8s_*.py)
   uv, bandit, pip-audit         (toolchain, security audit)
```

### Package responsibilities (lines of code, files)

| Package | LOC / files | Responsibility |
|---|---|---|
| `control` | 19461 / 140 | Execution engine and policy: agent roles, LLM clients (CLI, HTTP, mock), executors, fleet topology and anchors, planner DAG, ship pipeline, worktree swarm and merge, red-thread ledger, safety, budgets, registry server/client, intent compiler. Also 44 shims. |
| `commands` | 9495 / 70 | CLI verbs; thin wrappers that parse args and call core. |
| `daemon` | 2157 / 17 | Long-running `darkosd`: IPC over a unix socket, health HTTP, systemd notify, Kubernetes reconciler and operator. |
| `ontology` | 2526 / 13 | Typed RDF graph, reasoner, SPARQL, SMT, lifting, alignment, firewall. |
| `evolve` | 1903 / 9 | Standards and ontology evolution. |
| `crypto` | 1670 / 11 | Keystore, handshake, signing primitives. |
| `ingest` | 1659 / 10 | Crawl, score, admit, export external repos. |
| `consensus` | 1322 / 9 | Raft engine, storage, membership, wave lock. |
| `supplychain` | 1333 / 11 | SBOM, signing gate, provenance. |
| `telemetry` | 1287 / 9 | OpenTelemetry tracer, metrics, exporters, Prometheus. |
| `quarantine` | 1258 / 8 | Quarantine storage lifecycle. |
| `make` | 1311 / 10 | `darkos make` and `build`: draft, review, build flow. |
| `assimilate`, `repair`, `remediate`, `feed`, `seed`, `discover`, `introspect`, `fleet` | 240 to 1361 each | Ecosystem intake, repair and fleet sync. |
| `isolation` | 1130 / 6 | `cvm` container sandbox (447-line `cvm.py`). |
| `langs` | 1052 / 5 | `LanguageProfile` implementations: Python, Rust. |
| `lang` | 558 / 4 | DarkLang parser and IR. |
| `mesh`, `steer`, `agents`, `skills`, `substrates`, `validation`, `bootstrap`, `seed` | 344 to 808 each | Mesh transport and PKI, run steering, agent preflight and CLI args, skill registry, substrate build, cluster validation, repo bootstrap. |

### Data, state and run directories

Single owner: `src/darkos/state_paths.py` (stdlib only, so any package may import it).

| Location | Default | Env override | Holds |
|---|---|---|---|
| State | `~/.darkos` | `DARKOS_HOME` | registry, raft log, identities, telemetry spool, `run/darkosd.sock` |
| Cache | `~/.cache/darkos` | `DARKOS_CACHE_DIR` | quarantine, raw crawls, feed database |
| Ecosystem | `~/ecosystem` | `DARKOS_ECOSYSTEM_ROOT` | sibling repo fleet |
| Keystore | under state | `DARKOS_KEYSTORE_DIR` | keys |
| Per target repo | `<target>/.darkos/`, `.darkos/runs/` | `--target-dir` | run journals, receipts |

About 40 distinct `DARKOS_*` variables are read in `src` (LLM provider, model, base URL, API key, `DARKOS_LIVE`, token/second/call budgets, plan task cap, trusted substrate roots, receipt dir and signers, postoffice secret, gate lock key, and others). No single reference lists them (finding 10).

## 3. Findings ranked by release impact

1. **Resolved (2026-12-19): Apache-2.0 chosen; `LICENSE` and package metadata added.** Was: release blocker, no license. No `LICENSE` file at the root and no `license` in `pyproject.toml`. Nobody may legally use a public release. Action: orchestrator/maintainer picks a license, adds `LICENSE`, the `license` and `urls` metadata, and classifiers (A8 and A9 are adjacent; this is the maintainer's decision).
2. **Release blocker: internal working trees ship in the public tree.** `planning/` (305 tracked files, 2.7 MB, includes `planning/phases/` with 279 files), `journal/` (34 session logs), `review/`, `artifacts/`, `security-reports/` (raw `bandit_scan.json`, `pip_audit_scan.json`), `graphs/` (1.3 MB including a 232 KB generator script, an `ecosystem_graph.db` SQLite file, and graph data about the author's repo fleet). Standard 12 says "zero deletion" for incidental artifacts, so do not simply delete: archive to a tag or branch (for example `archive/pre-release-internal`) or a private companion repo, then remove from the release tree. See section 4.
3. **Docs are a pile, not a manual.** 87 files; 39 are reviews, reports, plans and checkpoints (including 131 KB and 79 KB executed plans); about 20 still say `factory_instructions`; `HOW_TO_USE.md` (65 KB) and `ARCHITECTURE.md` (29 KB) describe the old repo; duplicate `REPLAY_PLAYBOOK.md`; three overlapping DarkLang specs. Verdicts per file in `DOC-INVENTORY.md`: keep 20, merge 28, archive 39. `README.md`, `CLAUDE.md` and `AGENTS.md` link into `planning/` and `docs/superpowers/`, which will break when those move (A5 link checker).
4. **No CI in the repo.** `.github/workflows/` is empty; gating is `scripts/local_ci.sh` and CI receipts. A public repo needs at least a test, ruff and import-linter workflow (A9 and A6 own the proposal). Also note `lint-imports` is not in the dev dependency group, so the layering contract is only enforced if someone runs it; the AST fitness test partly covers it.
5. **`control/` is an overgrown namespace with 44 compat shims.** One third of the code, 140 files, of which 44 are 4-line `sys.modules` shims left from the P1.5 package split (`control.ontology*`, `control.otel*`, `control.raft*`, `control.provenance*`, `control.sbom*`, `control.signing*`, `control.cvm`, `control.mesh*`, and others). Shims are fine for one release; a public API with two import paths per thing is confusing. Action: add a deprecation notice now, remove after the next release; keep `control/__init__.py` lazy exports (160 lines) pointing at the new homes.
6. **Oversized modules and functions on the hot path.** Over 400 lines: `control/fleet.py` 883, `control/image.py` 554, `control/git.py` 536, `control/dispatcher.py` 506, `control/synthesizer.py` 474, `control/plan_amend.py` 465, `isolation/cvm.py` 447, `control/init.py` 446. Functions: `ship_pipeline.run` 244 lines, `init.bootstrap_repository` 223, `dispatcher.dispatch_darklang_manifest` 199, `synthesizer.synthesize_and_apply` 181, `fleet.sync_fleet` 170, `worktree_merge.merge_wave` 133, `isolation/cvm._build_container_args` 128. 32 modules exceed the 250-line cap that Standard 31 sets for generated modules (the cap is for generated code; for hand-written code these are warnings, not defects). Action: not for this release; add to the roadmap and put a ratchet in `scripts/ci_ratchet.py`.
7. **Naming collisions that confuse newcomers.** `lang` (DarkLang IR) vs `langs` (language profiles); `discovery.py` vs `discover/`; `quarantine/` vs `ingest/quarantine.py`; `control/ontology*` vs `ontology/`; `control/mesh.py` (236 lines, real) vs `mesh/`; `control/fleet.py` vs `fleet/`. Document them in the architecture doc (A4) now; rename later.
8. **One layering smell.** `validation/cluster_validator.py` and `validation/fire_drill.py` import `darkos.daemon`. `validation` is not in the core list, so the contract passes, but it should be declared a host-layer package or moved under `daemon`. Low urgency.
9. **Possible dead code.** `control/decoupled.py` and `control/benchmark.py` are imported only by `test/test_event_broker_research.py` (research code for the broker spike). `feed/shim.py` and `seed/shim.py` are test-only references. The import-graph scan cannot see dynamic loading by `CommandRegistry`, so command modules that look unreferenced (for example `route_cmd`, `hookback`, `skill_cmd`) are not dead: they are registered by name. Action: confirm with `vulture` or coverage before removing; move research code to `docs/research/` or an `experiments/` dir.
10. **Test mapping gaps.** 38 modules are not named by any test (may be covered indirectly): `toolreg`, `isolation.runtime_session`, `control.llm_support`, `control.llm_providers`, `control.kvm_executor`, `control.anchored_spec`, `control.manifest_v2`, `control.image_report`, `ingest.classifier`, `ingest.admitter`, `ingest.security_scanner`, `discover.classifier/inspectors/reporter`, `seed.indexer/synchronizer/anchor_parser`, `commands.make_cmd`, `commands.ontology_firewall/propose/spider`, `commands.fleet_converge_cmd`, `commands.crypto_handlers`, `assimilate.integrator`, and others. The ingest admission and security scanner modules matter most (admission gate). A6 owns the coverage view. Also undocumented: the `DARKOS_*` variable set (about 40) has no single reference; A3 should add one.
11. **Metadata and root clutter.** Root has `FACTORY_INSTRUCTIONS.md` (60 KB), `REVIEW.md` (a Bugbot-style review config, not a repo review), `AGENTS.md`, `CLAUDE.md` (header still "Factory Instructions"), `tools/` (empty), `graphs/`, `assets/` plus a byte-identical `artifacts/media/dark_factory_comic.jpg` (1 MB duplicate). Action: keep `AGENTS.md` and `CLAUDE.md` short and DarkOS-named; rename `REVIEW.md` to `.github/` or `docs/` per its purpose; delete empty `tools/`.
12. **`.importlinter` coverage is narrow.** Core is hand-listed (10 packages) so new packages are unprotected by default, and feature packages (`make`, `ingest`, `assimilate`, and so on) have no contract. Action: invert it: a `layers` contract listing every top-level package.

## 4. Top-level directory verdicts

| Dir | Files / size | Verdict | Notes |
|---|---|---|---|
| `src/` | 429 py | Keep | The product. |
| `test/` | 227 files, 2.1 MB | Keep | |
| `docs/` | 87 (+ new) | Keep, restructure | See DOC-INVENTORY.md. Target layout: `docs/manual/`, `docs/architecture/`, `docs/adr/`, `docs/specifications/`, `docs/papers/`, `docs/research/`, `docs/darklang/`, `docs/archive/` (or drop archive from the tree). |
| `examples/` | 4 | Keep | Small and smoke-testable (Examples Rule); add a CI smoke. |
| `schemas/` | 1 | Keep | |
| `scripts/` | 21 | Keep, trim | Release-relevant: `local_ci.sh`, `ci_ratchet.py`, `ci_receipt.py`, `build_*`. Review `reorganize_workspace.sh`, `migrate_workspace.py`, `update_factory_principles.sh` (internal workflows). `scripts/darkos` and `scripts/darkosd` are launchers; check they do not hard-code paths (A2). |
| `deploy/`, `docker/` | 9, 5 | Keep | Needed for k8s/systemd and the cvm images; `docker/darkos-birth.sh` run-through is A6/A2. |
| `ci/` | 1 | Keep | `ratchet-baseline.json`. |
| `assets/` | 12, 1.2 MB | Keep | Logos and favicons; the comic jpg is optional (use the site). |
| `standards/` | 52, 360 KB | Keep | Public engineering standards; they are the project's identity. Fix the "Standard 12 zero deletion" wording in line with the archive plan. |
| `templates/` | 46, 244 KB | Keep | Scaffolding templates used by `init`. Verify `init` reads them from the package, not the repo root (installed wheel check, A6). |
| `skills/` | 7 | Keep | Agent skills shipped to targets. |
| `ontology/` | 29, 180 KB | Keep | Logic and Turtle sources used at run time; confirm they are packaged (`package-data`). |
| `planning/` | 305, 2.7 MB | Exclude from release tree | Internal phase tracker and state. `CLAUDE.md` links `planning/STATE.md`. Archive to a tag or private repo. Keep `ROADMAP.md` (A5) as the public roadmap. |
| `journal/` | 34 | Exclude / archive | Internal session logs; the `journal/` convention is mandated by the standards, so keep the directory name in templates, not the contents. |
| `review/` | 2 | Exclude | `ISSUES_REPORT.md`, `file_issues.sh` are internal tooling. |
| `artifacts/` | 10 | Exclude / archive | One-off link-fixer scripts, `broken_links.txt`, duplicate jpg. |
| `security-reports/` | 4, 152 KB | Archive; publish a summary only | Raw scanner JSON and a 2026-09 audit. A2 decides what is publishable; `SECURITY.md` (A9) should carry the current posture. |
| `graphs/` | 9, 1.3 MB | Exclude / archive | Generated data about the private fleet. Regenerate on demand with the tool; keep only the generator if it is cleaned up (A2). |
| `tools/` | 0 | Delete | Empty. |

Root files: keep `README.md`, `AGENTS.md`, `CLAUDE.md`, `pyproject.toml`, `uv.lock`; add `LICENSE`, `CHANGELOG` pointer, community files (A9); decide on `FACTORY_INSTRUCTIONS.md` (60 KB, the "constitution"; keep but link from README and rename in a later release) and `REVIEW.md`.

## 5. Recommended actions (ordered)

Before release (blocking):
1. Choose and add `LICENSE`; add `license`, `urls`, `classifiers`, `readme` to `pyproject.toml` (not edited by A1).
2. Archive then remove `planning/`, `journal/`, `review/`, `artifacts/`, `security-reports/`, `graphs/`; fix inbound links in `CLAUDE.md`, `AGENTS.md`, README, docs, `templates/` and tests that read `planning/` (grep `planning/` in `src` and `test` first: many commands read `planning/`, so check the code defaults before moving; the tests may use `tmp_path`).
3. Apply the DOC-INVENTORY verdicts; fold HOW_TO_USE into the manual (A3) and ARCHITECTURE into the new architecture docs (A4); fix the `factory_instructions` name in the files kept.
4. Add a CI workflow (pytest, ruff, `lint-imports`, `scripts/ci_ratchet.py`); add `import-linter` to the dev dependency group.
5. Wait for A2 (sensitive content scan) and A8 (licenses) before tagging.

After release (roadmap):
6. Remove the `control/` shims after one deprecation release; invert the import-linter contract to cover every package.
7. Split the eight modules over 400 lines and the five functions over 170 lines; add a size ratchet.
8. Resolve naming collisions (`lang`/`langs`, `discovery`/`discover`).
9. Add tests for the 38 unnamed modules, beginning with `ingest.admitter` and `ingest.security_scanner`.
10. Publish a single `DARKOS_*` environment variable reference.

## 6. Not verified

I did not run the test suite, build the wheel (package-data for `templates/`, `ontology/`, `standards/` is unchecked), execute any command, or read the 305 planning files and the 34 journal files beyond their directory listing. Doc purposes in DOC-INVENTORY.md come from titles, sizes and the code, not a full read of each file. Dead-code candidates are from a static import scan and need confirmation. Counts: LOC from `wc -l` and AST, not logical LOC.
