# DarkOS Functional Capabilities Manifest

**Status:** LIVING OPERATIONAL MANIFEST  
**Specification:** Standard 43 / Tenet 45  
**Machine-Readable Twin:** [`docs/capabilities.json`](capabilities.json) (Root symlink: `capabilities.json`)  
**Last Updated:** 2026-11-19 02:35:50 UTC  

**Counts:** 70 capabilities (6 operational, 59 mechanism verified, 0 planned, 2 simulation, 2 prototype, 1 withdrawn)  
**Evidence grades (Tenet 7):** E0 claimed; E1 built and tests pass; E2 exercised on real work with a record; E3 operated repeatedly with rates. `OPERATIONAL` requires E2. Until the run ledger exists (uplift Phase 1), E2 records are dated journal entries and run reports in this repository.  

---

## 1. Executive Capability Inquiries (Quick Answers)

| Inquiry | Supported? | Operational Entrypoint | Details & Artifacts |
| :--- | :---: | :--- | :--- |
| **Can this project create a working Docker image?** | **YES** | `darkos image build --tag darkos/cvm:latest` | Builds hermetic, reproducible Docker/OCI images using `docker/Dockerfile.cvm` and `docker/Dockerfile.appliance` pre-seeded with DarkOS runtime and templates. |
| **Can this project create a working ISO image?** | **YES** | `darkos iso build --output dist/darkos-cvm.iso` | Generates bootable hybrid live ISO appliances equipped with GRUB, Linux kernel, and systemd `darkos-birth.service`. |
| **Can this project run KVM / CVM sandboxes?** | **YES** | `darkos boot --executor cvm --memory 2g --cpus 2.0 --offline` | Runs builds and tests inside isolated, non-root, network-isolated container/CVM sandboxes with memory/CPU caps and timeout kills. |
| **Can this project create a working KVM image?** | **YES** | `darkos kvm build --format qcow2 --size 2048` | Builds bootable `.qcow2`/`.raw` KVM virtual disk images utilizing CVM rootfs projection, user-space ext4 population (`mke2fs -d`), `qemu-img convert`, and Cloud-Init NoCloud automated provisioning. |

---

## 2. Capability Catalog by Domain

### 2.1 Appliances & Virtualization

#### `CAP-IMAGE-KVM`: KVM Virtual Machine Disk Appliance Builder
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_kvm_image_builder.py`
- **Target Release:** `v1.35.0`
- **CLI Command:** `darkos kvm build [--format qcow2|raw] [--size SIZE] [--output PATH] [--cloud-init]`
- **Python API:** `darkos.control.kvm.CVMDiskImageBuilder.build_disk_image`
- **Script:** `scripts/build_kvm_image.sh`
- **Tooling Stack:** CVM rootfs projection (`docker export` / squashfs) + user-space ext4 population (`mke2fs -d`) + `qemu-img convert` + Cloud-Init NoCloud seed volume.
- **Outputs:** Bootable KVM virtual disk appliance (`dist/darkos-cvm.qcow2`, `dist/darkos-cvm.raw`)
- **Verification:** `pytest test/test_kvm_image_builder.py`

#### `CAP-EXEC-KVM`: KVM Hardware Virtual Machine Execution Engine
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_kvm_image_builder.py -k test_kvm_executor`
- **Target Release:** `v1.35.0`
- **CLI Command:** `darkos boot --executor kvm [--image PATH] [--memory MEM] [--cpus CPUS]`
- **Python API:** `darkos.control.kvm.KVMExecutor.run_command`
- **Factory:** `darkos.control.executor.ExecutorFactory.get_executor(kind="kvm")`
- **Features:** Direct `/dev/kvm` hardware acceleration with automatic TCG emulation fallback, isolated kernel execution boundary, dual-tier process group timeout termination
- **Verification:** `pytest test/test_kvm_image_builder.py -k test_kvm_executor`

#### `CAP-IMAGE-DOCKER`: Hermetic CVM Docker Container Image Builder
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_image_iso_builder.py -k test_cvm_image_builder`
- **CLI Command:** `darkos image build [--tag TAG] [--dockerfile PATH] [--context DIR] [--push]`
- **Python API:** `darkos.control.image.CVMImageBuilder.build_image`
- **Script:** `scripts/build_cvm_image.sh`
- **Inputs:** `docker/Dockerfile.cvm`, `docker/Dockerfile.appliance`
- **Outputs:** Docker images tagged `darkos/cvm:latest` or `darkos/appliance:latest`
- **Verification:** `pytest test/test_image_iso_builder.py -k test_cvm_image_builder`

#### `CAP-IMAGE-ISO`: Bootable Live ISO Appliance Builder
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_image_iso_builder.py -k test_cvm_iso_builder`
- **CLI Command:** `darkos iso build [--output PATH] [--label LABEL] [--kernel PATH] [--strict] [--allow-stub]`
- **Python API:** `darkos.control.image.CVMISOBuilder.build_iso`
- **Script:** `scripts/build_cvm_iso.sh`
- **Inputs:** GRUB stage, Linux kernel, squashfs rootfs, `docker/systemd/darkos-birth.service`
- **Outputs:** Bootable ISO appliance (`dist/darkos-cvm.iso`)
- **Features:** Pre-flight toolchain probing (`check_toolchain`) requiring `xorriso`/`grub-mkrescue` (rejecting silent fake stubs), automated GRUB bootloader configuration, and systemd `darkos-birth.service` packaging
- **Verification:** `pytest test/test_image_iso_builder.py test/test_resilience_wave4.py -k iso`


#### `CAP-EXEC-CVM`: Isolated CVM / Container Virtualization Sandbox
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_cvm_executor.py -v`
- **CLI Command:** `darkos boot --executor [auto|docker|cvm|subprocess] [--image IMG] [--memory MEM] [--cpus CPUS] [--offline]`
- **Python API:** `darkos.control.cvm.CVMExecutor.run_command`
- **Factory:** `darkos.control.executor.ExecutorFactory.get_executor`
- **Security Controls:** `--network none`, `--read-only`, `--tmpfs /tmp`, non-root `--user`, process group kill + `docker kill`
- **Verification:** `pytest test/test_cvm_executor.py -v`

#### `CAP-COW-SANDBOX`: Ephemeral Copy-on-Write (COW) Container Workspace Sandboxing
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_resilience_wave3.py`
- **CLI Command:** `darkos boot --cow [--cow-sync] [--user-mapping auto|none|keep-id|UID:GID]`
- **Python API:** `darkos.control.cvm.CVMExecutor.run_command(..., cwd=...)`
- **Security Controls:** Ephemeral tmpfs/clone isolation (`/tmp/darkos-cvm-cow-XXXXXX`), completely shielding host files from destructive guest commands (e.g. `rm -rf /workspace/*`), cross-platform user namespace adaptation (`--userns=keep-id` for Podman, auto-omission on macOS/Windows Docker Desktop), and selective synchronization on green
- **Verification:** `pytest test/test_resilience_wave3.py -k cow`

#### `CAP-BIRTH-LIFECYCLE`: Zero-Touch Appliance First-Boot Birth Lifecycle
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_image_iso_builder.py -k test_birth`
- **CLI Command:** `darkos birth [--workspace PATH] [--tier TIER] [--strict]`
- **Systemd Daemon:** `docker/systemd/darkos-birth.service`
- **Script:** `docker/darkos-birth.sh`
- **Inputs:** `/workspace` mount point
- **Outputs:** Scaffolded repository node and birth log in `/var/log/darkos-birth.log`
- **Verification:** `pytest test/test_image_iso_builder.py -k test_birth`

#### `CAP-UPDATE-CLIENT`: Continuous Upstream Update Client
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_image_iso_builder.py -k test_update`
- **CLI Command:** `darkos update [--dry-run] [--remote URL] [--branch BRANCH]`
- **Python API:** `darkos.control.image.UpdateClient.check_and_sync`
- **Outputs:** Non-destructively updated standards and templates in deployed appliances
- **Verification:** `pytest test/test_image_iso_builder.py -k test_update`

#### `CAP-OCI-REGISTRY`: Production OCI Registry, Artifact Pinning & SBOM Provenance
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_oci_registry.py -q`
- **Target Release:** `v1.50.0`
- **Specification:** Standard 41 / Standard 43 / Standard 50
- **CLI Command:** `darkos registry`, `darkos sign`, `darkos verify-image`, `darkos sbom`, `darkos provenance`
- **Python API:** `darkos.control.registry_client.RegistryClient`, `darkos.supplychain.signing_engine.ArtifactSigningEngine`, `darkos.supplychain.sbom_generators.CycloneDXGenerator`, `darkos.supplychain.provenance_builder.ProvenanceBuilder`
- **Script:** `scripts/verify_factory_compliance.sh .`
- **Features:** Immutable OCI-compliant local and remote artifact registry, automated Cosign detached cryptographic signing, SLSA Level 3 build provenance attestation (in-toto v1), and automated SPDX 2.3 / CycloneDX 1.5 SBOM generation across container and KVM disk images.
- **Verification:** `pytest test/test_oci_registry.py test/test_oci_registry_core.py test/test_oci_signing.py test/test_oci_sbom.py test/test_oci_provenance.py -v`

---

### 2.2 Autonomous Swarms & Execution

#### `CAP-BOOT-REPAIR-LOOP`: Test-Driven Repair Loop MVP (`darkos boot`)
- **Status:** `OPERATIONAL`
- **Evidence:** `E2` — `journal/2026-11-20-second-real-self-build-experiment.md`
- **CLI Command:** `darkos boot [PATH] [--instruction TEXT] [--executor EXECUTOR] [--llm-cli claude|agy] [--test-cmd CMD] [--test-timeout S] [--max-iterations N] [--mock] [--allow-network] [--max-tokens N] [--max-seconds S] [--max-llm-calls N] [--push]`
- **Python API:** `darkos.isolation.runtime.FactoryRuntime.execute`
- **Features:** Given a git repo with a failing test command, asks an LLM (Anthropic or OpenAI-compatible, or `--mock`) for whole-file patches, gates them through an AST/secret scanner, verifies with the unmodified tests in an offline-by-default container (pytest pass counts checked; zero collected tests is not a pass), honours token/time/call budgets and a cross-process sentinel-file kill switch, and commits only on green. NOT a spec-to-ship factory (see `CAP-SPEC-TO-SHIP-FACTORY`).
- **Verification:** `pytest test/test_e2e_unattended.py test/test_loop_security_gate.py -q`

#### `CAP-BRANCH-REVIEW-GATE`: Factory Branch Shipping & Approval Gate
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_g8_branch_gate.py -q`
- **CLI Command:** `darkos approve [BRANCH|--latest|--list] [--target main] [--yes]`
- **Python API:** `darkos.commands.approve.ApproveCommand`
- **Features:** Passing boot runs ship to `factory/<milestone>-<phase>`; `boot --push` pushes only that branch; `darkos approve` merges only with `--yes` or interactive confirmation. Boot never merges.
- **Verification:** `pytest test/test_g8_branch_gate.py -q`

#### `CAP-DOCTOR`: Environment Doctor
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_doctor.py -q`
- **CLI Command:** `darkos doctor`
- **Python API:** `darkos.commands.doctor`
- **Features:** Checks Python/uv, cargo/rustc, darklang, pyoxigraph, xorriso/qemu-img and trusted substrate roots; READY/NOT READY verdict.
- **Verification:** `pytest test/test_doctor.py -q`

#### `CAP-AUTO-BOOT`: Factory Boot Machinery (LangGraph state machine)
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_factory_boot.py test/test_autonomous_lifecycle.py -v`
- **CLI Command:** `darkos boot [--instruction TEXT] [--executor EXECUTOR] [--max-iterations N] [--offline]`
- **Python API:** `darkos.isolation.runtime.FactoryRuntime.execute`
- **Features:** LangGraph state machine behind `darkos boot` with role nodes (`LineLead`, `SafetyOfficer`, `FloorLead`); verified under mock/deterministic tests. The roles are graph nodes, not a swarm of independent real-LLM workers.
- **Verification:** `pytest test/test_factory_boot.py test/test_autonomous_lifecycle.py -v`

#### `CAP-SPEC-TO-SHIP-FACTORY`: Spec-to-Plan-to-Ship Autonomous Factory
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_spec_gate.py test/test_planner_dag.py test/test_test_synth.py test/test_worktree_swarm.py test/test_release_packager.py test/test_ship_pipeline.py -q`
- **Roadmap Milestone:** Milestone 67
- **CLI Command:** `darkos boot [PATH] --spec-to-ship [--ambiguity-threshold FLOAT] [--instruction TEXT] [--executor EXECUTOR] [--llm-cli claude|agy] [--test-cmd CMD] [--test-timeout S] [--mock] [--push]`
- **Python API:** `darkos.control.ship_pipeline.ShipPipeline.run`, `darkos.control.spec_gate.SpecGate`, `darkos.control.planner_dag.PlannerNode`, `darkos.control.test_synth.SpecTestSynthesizer`, `darkos.control.worktree_swarm.WorktreeSwarmRunner`, `darkos.control.worktree_merge.WorktreeMerger`, `darkos.control.release_packager.ReleasePackager`
- **Features:** 5-phase Spec-to-Plan-to-Ship autonomous pipeline: `SpecGate` (ambiguity scoring + `IntentTranspiler` DarkIR/SMT invariant verification), `PlannerNode`/`TaskDAG` (deterministic SHA-256 `spec_hash` and file-disjoint topological wave planner), `SpecTestSynthesizer` (SHA-256 `TestLockManifest` tamper protection), `WorktreeSwarmRunner` + `WorktreeMerger` (concurrent isolated `git worktree` execution and deterministic `--no-ff` wave merging), and `ReleasePackager` + `ShipPipeline` (post-build ontology hook, compliance gate, CycloneDX 1.5 SBOM, Ed25519/SHA-256 signing, and atomic `factory/<milestone>-<phase>` ship commit).
- **Verification:** `pytest test/test_spec_gate.py test/test_planner_dag.py test/test_test_synth.py test/test_worktree_swarm.py test/test_release_packager.py test/test_ship_pipeline.py -q`

#### `CAP-INIT-SCAFFOLD`: Python-Native Repository Scaffolder & Bootstrapper
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_autonomous_lifecycle.py -k test_scaffolder`
- **CLI Command:** `darkos init <target_path> [--name NAME] [--tier TIER] [--domain DOMAIN] [--force]`
- **Python API:** `darkos.control.init.RepositoryScaffolder.scaffold`
- **Outputs:** Standard repository directory layout, `factory.config.json`, git hooks, and passing test baselines
- **Verification:** `pytest test/test_autonomous_lifecycle.py -k test_scaffolder`

#### `CAP-PTIA-TEMPLATES`: Prototypical Template Isolation Vault (PTIA)
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `./scripts/verify_factory_compliance.sh .`
- **Vault Path:** `templates/archetypes/node/` (30 templates)
- **Features:** Standalone templates for AGY, Claude Code, Cursor, Python, Docker, PowerShell, and git hooks; isolates code from shell scripts
- **Verification:** `./scripts/verify_factory_compliance.sh .`

#### `CAP-COCKPIT-STATUS`: Multi-Plane Operational Terminal Cockpit
- **Status:** `OPERATIONAL`
- **Evidence:** `E2` — `docs/EXTERNAL_REPO_VALIDATION_REPORT.md`
- **CLI Command:** `darkos status [--target DIR] [--json]`
- **Features:** Visual ASCII cockpit rendering triadic node connectivity, intent/state tracking, and compliance health
- **Verification:** `pytest test/test_darkos.py -k test_cli_status`

#### `CAP-COGNITIVE-CASCADE`: Multi-Tier Cognitive Substrate & Circuit Breaker Cascade
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_resilience_wave2.py`
- **Python API:** `darkos.control.llm.GenericLLMClient.complete`
- **Features:** Multi-tier inference cascade (Cloud API $\to$ Local Ollama/vLLM/llama.cpp probe $\to$ Deterministic offline heuristic) protected by a 3-state circuit breaker (`CLOSED`/`OPEN`/`HALF_OPEN`), exponential jitter backoff, balanced bracket JSON extraction, and token window budgeting (~16k chars diagnostics, ~32k chars source files)
- **Verification:** `pytest test/test_resilience_wave2.py`

#### `CAP-TRANSACTIONAL-SYNTHESIS`: Transactional Code Synthesizer & Workspace Rollback Buffer
- **Status:** `MECHANISM_VERIFIED` (Verified mechanism & algorithmic rollback; live multi-agent synthesis verified under simulation/mock inference)
- **Evidence:** `E1` — `pytest test/test_resilience_wave3.py`
- **Python API:** `darkos.control.synthesizer.CodeSynthesizer.synthesize_and_apply`
- **Transaction Engine:** `darkos.control.synthesizer.SynthesisTransaction`
- **Features:** Pre-mutation in-memory file snapshotting, binary preservation, ephemeral git stash snapshotting, multi-iteration baseline retention, and automatic rollback on verification failure or anti-spinning trigger; guarantees zero workspace corruption from non-convergent repair hypotheses
- **Verification:** `pytest test/test_resilience_wave3.py -k synthesis`

#### `CAP-EVENT-FABRIC`: Tier 0 Embedded Event Bus & Speculative Swarm Messaging Fabric
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_event_broker_research.py`
- **Specification:** Standard 47 / Tenet 45
- **Python API:** `darkos.control.events.AsyncIOEventBus`, `darkos.control.events.SQLiteWALEventBus`, `darkos.control.swarm.SpeculativeSwarmCoordinator`, `darkos.control.decoupled.DecoupledFactoryRuntime`
- **Features:**
  - Standardized `EventEnvelope` with causal correlation tokens, ISO timestamps, source/target routing, priority rankings, and Toulmin evidence.
  - Sub-microsecond Tier 0 in-memory `AsyncIOEventBus` with wildcard pattern matching and correlation-token request-reply.
  - Sub-millisecond persistent ACID `SQLiteWALEventBus` with zero external daemons, WAL journaling, and historical chronological replay.
  - Speculative multi-model synthesis swarms with first-past-the-post racing and immediate cancellation broadcast.
  - Decoupled asynchronous execution loop eliminating head-of-line blocking for telemetry and out-of-band preemption.
- **Verification:** `pytest test/test_event_broker_research.py -v`

#### `CAP-DARKAGENT-MESH`: DarkAgent Wire Mesh & Inter-Agent Communication Protocol
- **Status:** `PROTOTYPE`
- **Evidence:** `E1` — `pytest test/test_darkagent_mesh.py` (Wire mesh routing is unit-tested; `mesh listen` has no exercised multi-node deployment (A+ review P1, D5).)
- **Target Release:** `v1.36.0`
- **Specification:** Standard 47 / Tenet 45
- **CLI Command:** `darkos mesh [status|ping|trace|listen] [--json]`
- **Python API:** `darkos.control.mesh.DarkMeshRouter.route_message`
- **Features:** Standard 47 topology-adaptive communication DSL and binary wire protocol (`DAWP-1`), 4-tier dynamic transport degradation cascade (Tier 0 Shared Memory $\to$ Tier 1 Unix Domain Sockets $\to$ Tier 2 TCP loopback $\to$ Tier 3 File Mailbox), sliding-window deduplication, and HMAC-SHA256 frame integrity
- **Verification:** `pytest test/test_darkagent_mesh.py -v`

#### `CAP-CRYPTO-MESH`: Zero-Trust Inter-Component Mutual Authentication & AEAD Envelope Encryption
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_mesh_crypto.py -q`
- **Target Release:** `v1.49.0`
- **Specification:** Standard 47 / Standard 50 / Tenet 45
- **Blueprint:** [`docs/plans/INTER_COMPONENT_ENCRYPTION_AND_AUTHENTICATION_SPECIFICATION.md`](plans/INTER_COMPONENT_ENCRYPTION_AND_AUTHENTICATION_SPECIFICATION.md)
- **CLI Command:** `darkos crypto [init|id|verify|token]`
- **Python API:** `darkos.crypto.ComponentPKIEngine`, `darkos.crypto.DAWP2Frame`, `darkos.crypto.MutualAuthHandshake`, `darkos.control.mesh.DarkMeshRouter`
- **Features:** Sovereign zero-trust cryptographic mesh securing inter-agent and inter-component communications:
  1. Component PKI (`CPKI`): Ed25519 signing identities, X25519 key exchange, and Component Identity Documents (`CID`).
  2. DAWP-2 Binary Wire Packet: ChaCha20-Poly1305 AEAD envelope payload encryption with 96-bit nonces.
  3. Mutual Component Authentication (mCA): 2-way authenticated handshake over UDS, TCP, and virtio-vsock.
  4. Microservice Security Gateway: Native TLS/mTLS and PASETO v4 token authorization for sidecar daemons.
  5. Monotonic sequence numbers, sliding-window anti-replay buffers, and stratum least-privilege tokens.
- **Verification:** `pytest test/test_mesh_crypto.py -v`

#### `CAP-RAFT-CONSENSUS`: Distributed Poset Raft Consensus & Multi-Node State Synchronization
- **Status:** `SIMULATION`
- **Evidence:** `E1` — `pytest test/test_raft_core.py test/test_raft_poset.py test/test_raft_cluster.py -q` (Raft engine runs in-process only; no network transport (A+ review P1). Withdrawn as a distributed-consensus claim (D5).)
- **Target Release:** `v1.51.0`
- **Specification:** Standard 47 / Standard 51
- **CLI Command:** `darkos raft [status|log|cluster]`
- **Python API:** `darkos.consensus.raft_engine.RaftEngine`, `darkos.consensus.raft_poset_sm.PosetStateMachine`, `darkos.consensus.raft_wave_lock.DistributedWaveLock`, `darkos.consensus.raft_membership.MembershipManager`, `darkos.consensus.raft_gossip.RaftGossipLayer`
- **Features:** Embedded zero-dependency Raft consensus state machine replicating Poset semi-lattice state, wave task execution barriers, distributed lease locks, dynamic single-server membership changes, and auto-healing gossip health monitoring across distributed factory swarms with strict linearizability guarantees.
- **Verification:** `pytest test/test_raft_core.py test/test_raft_poset.py test/test_raft_cluster.py -q`

#### `CAP-OTEL-TRACING`: Enterprise Telemetry, OpenTelemetry Tracing & Cockpit Prometheus Exporter
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_otel_core.py test/test_otel_metrics.py test/test_otel_export.py -q`
- **Target Release:** `v1.52.0`
- **Specification:** Standard 47 / Standard 52
- **CLI Command:** `darkos telemetry [trace|metrics|export]`
- **Python API:** `darkos.telemetry.otel_tracer.SpanTracer`, `darkos.telemetry.otel_metrics.MetricsRegistry`, `darkos.telemetry.otel_prometheus.PrometheusExporterServer`, `darkos.telemetry.otel_logger.StructuredLogger`, `darkos.telemetry.otel_exporter.OTLPExporter`
- **Features:** Unified factory execution telemetry under W3C OpenTelemetry. Distributed trace propagation across swarm workers, native Prometheus /metrics exporter on DarkOS cockpit server, structured OTLP log streaming, and offline spooling fallback.
#### `CAP-ENTERPRISE-GA`: DarkOS v2.0.0 Enterprise Lights-Out Software Factory General Availability
- **Status:** `WITHDRAWN`
- **Evidence:** `E1` — `pytest test/test_external_repo_lifecycle.py test/test_enterprise_security_audit.py -q` (v2.0.0 GA claim withdrawn (D5): docs/PRODUCTION_READINESS_PLAN.md has 0 of 28 readiness items verified. Component tests remain (external lifecycle, security audit).)
- **Target Release:** `v2.0.0`
- **Roadmap Milestone:** Milestone 55
- **CLI Command:** `darkos release ga [--verify-all]`
- **Python API:** `darkos.control.external_lifecycle.ExternalLifecycleRunner`
- **Features:** Complete end-to-end integration and enterprise qualification of all factory subsystems: non-sibling external repository lifecycle validation, independent OWASP Top 10 automated security & penetration audit, and Golden Master v2.0.0 release packaging with 100% lights-out autonomous operations.
- **Verification:** `pytest test/test_external_repo_lifecycle.py test/test_enterprise_security_audit.py -q`

---


### 2.3 Fleet Orchestration & Seeding

#### `CAP-RECURSIVE-RECON`: Recursive Capability Reconciliation Engine
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_recursive_capabilities.py`
- **Target Release:** `v1.37.0`
- **Specification:** Standard 48 / Standard 46
- **CLI Command:** `darkos capabilities --sync-subordinates [--recursive] [--dry-run] [--strict]`
- **Python API:** `darkos.control.reconcile.RecursiveCapabilityReconciler.reconcile_hierarchy`
- **Features:** Discovers, tests, updates, and writes canonical capability manifests across multi-repository fleet hierarchies with SHA-256 anti-loop fixed-point termination and AST introspection
- **Verification:** `pytest test/test_recursive_capabilities.py -v`

#### `CAP-FAST-TOOLCHAIN`: Universal Fast Python Toolchain & uv Primacy Engine
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_toolchain.py`
- **Target Release:** `v1.37.0`
- **Specification:** Standard 49 / Tenet 48
- **Python API:** `darkos.control.toolchain.PythonToolchain`
- **Features:** Probes for Astral `uv` to formulate ultra-fast virtualenv provisioning (`uv venv`), package installation (`uv pip`), and command execution (`uv run`) with seamless graceful fallback to `virtualenv` or standard `python3 -m venv`
- **Verification:** `pytest test/test_toolchain.py -v`

#### `CAP-FLEET-SYNC`: Multi-Repository Fleet Scanner & Poset DAG Synchronizer
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_fleet_sync.py test/test_resilience_wave4.py -v`
- **CLI Command:** `darkos fleet [status|sync|inject|verify] [--skip-dirty] [--force-dirty] [--require-clean] [--no-locks] [--dry-run] [--strict] [--json]`
- **Python API:** `darkos.control.fleet.FleetSynchronizer.sync_fleet`
- **Locking & Cleanliness:** `darkos.control.fleet.FleetLock` & `darkos.control.fleet.FleetTransaction`
- **Features:** Discovers fleet nodes, classifies Poset lattice stratum ranks (Tiers 10-70), enforces pre-sync git cleanliness gates (`skip_dirty=True`, `require_clean`), acquires per-node mutual exclusion file locks (`.fleet.lock`), and synchronizes central skills and standards with automatic transactional rollback on error
- **Verification:** `pytest test/test_fleet_sync.py test/test_resilience_wave4.py -v`


#### `CAP-ANCHOR-INJECT`: Non-Destructive HTML Comment Block Anchor Injector
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_fleet_sync.py -k test_inject_anchor`
- **CLI Command:** `darkos fleet inject <path> --block-id <id> --content <text>`
- **Python API:** `darkos.control.fleet.FleetSynchronizer.inject_anchor`
- **Features:** 100% idempotent replacement bounded by `<!-- SEED_BRAIN_GH_START: id -->` and `<!-- SEED_BRAIN_GH_END: id -->`; preserves user code
- **Verification:** `pytest test/test_fleet_sync.py -k test_inject_anchor`

#### `CAP-WORKSPACE-ROUTING`: 9-Domain Workspace Taxonomy Routing & Drift Reconciliation
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_workspace.py -v`
- **CLI Command:** `darkos workspace [status|scaffold|drift|clone] [--json]`
- **Python API:** `darkos.workspace.WorkspaceManager`
- **Domains:** `data-science`, `cybersecurity`, `autonomous-ai`, `software-engineering`, `infrastructure-devops`, `hardware-iot`, `ontologies-semantics`, `systems-programming`, `media-rendering`
- **Verification:** `pytest test/test_workspace.py -v`

#### `CAP-PRODUCTION-DAEMON`: Production Daemon Architecture (darkosd) & Container/K8s Integration
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_daemon_core.py test/test_daemon_ipc.py test/test_daemon_k8s.py -q`
- **Target Release:** `v1.53.0`
- **Roadmap Milestone:** Milestone 53
- **CLI Command:** `darkosd [start|stop|status]`
- **Python API:** `darkos.daemon.server.DarkOSDaemon`
- **Features:** Transform darkos from an ephemeral CLI into a resilient system daemon (`darkosd`) managed by systemd, communicating via Unix Domain Sockets, with optional Kubernetes Custom Resource Definition (`darkos-operator`) for cloud-native deployments
- **Verification:** `pytest test/test_daemon_core.py test/test_daemon_ipc.py test/test_daemon_k8s.py -q`

#### `CAP-BORG-ASSIMILATION`: Borg Repository Scanner & Assimilation Engine
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_assimilate_sensors.py test/test_assimilate_triage.py test/test_assimilate_quarantine.py test/test_assimilate_integrator.py test/test_assimilate_ledger.py test/test_assimilate_cli.py -q`
- **Roadmap Milestone:** Milestone 68 (Phase 68.2)
- **CLI Commands:** `darkos assimilate [scan|triage|run|ledger]` (alias: `darkos borg`)
- **Python API:** `darkos.assimilate.sensors.LongRangeSensors`, `darkos.assimilate.triage.DistinctivenessScanner`, `darkos.assimilate.quarantine.QuarantineAdapter`, `darkos.assimilate.integrator.CollectiveIntegrator`, `darkos.assimilate.ledger.AssimilationLedger`, `darkos.commands.assimilate.AssimilateCommand`
- **Features:** 5-stage autonomous assimilation pipeline: Stage 1 `gh api` ETag/`304 Not Modified` and local git discovery (`LongRangeSensors`, `RepoDescriptor`); Stage 2 shallow/sparse metadata & `dsfo:SubstrateRole` distinctiveness triage (`DistinctivenessScanner`, `TriageReport`); Stage 3 isolated sandbox validation for permissive licenses, secrets, pipe-to-shell/bandit hygiene, `$HOME` portability, and Standard 31 LOC budgets (`QuarantineAdapter`, `QuarantineResult`); Stage 4 fail-closed `factory/assimilate-<slug>` branch integration (`CollectiveIntegrator`, `IntegrationReport`); and Stage 5 persistent `planning/assimilation_ledger.json` + `ontology/assimilated.ttl` RDF provenance (`AssimilationLedger`, `LedgerEntry`).
- **Verification:** `pytest test/test_assimilate_sensors.py test/test_assimilate_triage.py test/test_assimilate_quarantine.py test/test_assimilate_integrator.py test/test_assimilate_ledger.py test/test_assimilate_cli.py -q`

---

### 2.4 Quality Gates & Verification

#### `CAP-CHANGELOG-GATE`: Pre-Commit Documentation Drift & Changelog Gate
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_changelog_sync.py -v`
- **CLI Command:** `darkos changelog [status|verify|generate|append] [--strict] [--json]`
- **Python API:** `darkos.control.changelog.ChangelogManager.verify_pre_commit`
- **Git Hook:** `.git/hooks/pre-commit` (and `scripts/hookback.sh --pre-commit`)
- **Features:** Inspects staged git index; blocks commits when code is modified without accompanying living docs or changelog entries
- **Verification:** `pytest test/test_changelog_sync.py -v`

#### `CAP-DOCS-TRUTH-GATE`: Generated Documentation Facts & Docs Truth Gate
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_docs_verify.py -v`
- **CLI Command:** `darkos docs [facts|generate|verify] [--root PATH] [--json]`
- **Python API:** `darkos.control.doc_verify.verify_docs` (facts: `darkos.control.doc_facts.collect_facts`)
- **Features:** Derives version, tenet, standard and capability counts from their sources; regenerates the README facts block; fails on a stale block, a wrong count claim in a live doc (lines marked `darkos-docs: historical` are skipped), or a broken relative Markdown link
- **Verification:** `pytest test/test_docs_verify.py -v`

#### `CAP-ANCHOR-VERIFY`: Anchor Block Integrity & Balance Linter
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_fleet_sync.py -k test_verify`
- **CLI Command:** `darkos fleet verify [<path>] [--strict] [--json]`
- **Python API:** `darkos.control.fleet.FleetSynchronizer.verify_anchors`
- **Features:** Scans markdown files for unclosed, mismatched, nested, or orphaned anchor blocks with line numbers
- **Verification:** `pytest test/test_fleet_sync.py -k test_verify`

#### `CAP-SAFETY-ENGINE`: Safety Officer & Security Policy Engine
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_resilience_wave1.py`
- **Python API:** `darkos.control.safety.SafetyOfficer.audit`
- **Features:** Audits shell commands, process pipelines, and code diffs before host or container execution, preventing physical device destruction, fork bombs, privilege escalation, and remote code execution while safely permitting virtual disk image formatting (`mkfs.ext4 -F *.raw`, `mkfs.vfat *.img`), virtual disk zeroing (`dd if=/dev/zero of=*.img`), and standard null stream redirections (`pytest > /dev/null 2>&1`)
- **Verification:** `pytest test/test_resilience_wave1.py`

#### `CAP-TOOLCHAIN-RETROFIT`: Universal Fast Python Toolchain Infrastructure Retrofit & Tooling Modernization
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_uv_retrofit.py`
- **Target Release:** `v1.39.0`
- **Specification:** Standard 49 / Tenet 48
- **CLI Commands:** `darkos`, `scripts/darkos`, `scripts/bootstrap_repo.sh`
- **Python API:** `darkos.control.toolchain.PythonToolchain.get_runner_command`
- **Features:** Systematically modernizes legacy shell scripts, archetype bootstrap templates, and runtime loops to leverage Astral `uv` with seamless virtualenv fallback
- **Verification:** `pytest test/test_uv_retrofit.py`

#### `CAP-UNIFIED-REFRESH`: Transactional Multi-Plane Ecosystem Refresh & Synchronization
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_inventory_refresh.py`
- **Target Release:** `v1.40.0`
- **Specification:** Standard 14 / Standard 29 / Standard 43
- **CLI Command:** `darkos refresh | darkos sync-all [--dry-run] [--skip-dirty] [--plane PLANE]`
- **Python API:** `darkos.control.refresh.EcosystemRefresher.refresh`
- **Features:** Two-phase transactional ecosystem synchronization coordinating preflight cleanliness validation, mutually exclusive file locking, and ordered propagation across fleet, capabilities, skills, and hooks
- **Verification:** `pytest test/test_inventory_refresh.py`

#### `CAP-SWARM-SPECULATIVE`: Autonomous Speculative Multi-Agent Swarm Mesh
- **Status:** `MECHANISM_VERIFIED` (Verified mechanism, worker race, and preemption protocol; full cluster swarm execution verified under simulation/mock)
- **Evidence:** `E1` — `pytest test/test_speculative_swarm.py`
- **Target Release:** `v1.41.0`
- **Specification:** Standard 47 / Standard 31
- **CLI Command:** `darkos swarm run --task PROMPT [--workers N] [--timeout S] [--with-ontology] [--json]`
- **Python API:** `darkos.control.swarm.SpeculativeSwarmCoordinator.race_synthesis`
- **Features:** Speculative swarm coordinator deploying parallel heterogeneous workers across in-process, host subprocess, and container CVM sandboxes with first-past-the-post verification, broadcast preemption, and optional `--with-ontology` post-build ontology synchronization hook (`run_post_build_ontology_hook`)
- **Verification:** `pytest test/test_speculative_swarm.py`

#### `CAP-FLEET-REPLICATOR`: Fleet Self-Replication & Autonomous Bootstrap Engine
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_fleet_replicator.py`
- **Target Release:** `v1.42.0`
- **Specification:** Standard 14 / Standard 46 / Standard 48
- **CLI Command:** `darkos fleet replicate <target_path> [--source <path>] [--archetype <name>] [--name <name>] [--tier <int>] [--force] [--dry-run] [--json]`
- **Python API:** `darkos.control.replicator.FleetReplicator.replicate`
- **Features:** Fleet self-replication orchestrator generating hermetic repository clones, bootstrapping Poset dependencies, and verifying cross-repo synchronization
- **Verification:** `pytest test/test_fleet_replicator.py`

#### `CAP-FLEET-RECONCILER`: Fleet Topology Reconciliation & Anchor Hardening Engine
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_fleet_sync.py`
- **Target Release:** `v1.43.0`
- **Specification:** Standard 14 / Standard 46 / Standard 29
- **CLI Command:** `darkos scan --plane fleet`
- **Python API:** `darkos.control.fleet.FleetSynchronizer.verify_file_anchors`
- **Features:** Code-fence aware anchor verification, sovereign repository boundary containment, and cross-repo anchor documentation sanitization
- **Verification:** `pytest test/test_fleet_sync.py`

#### `CAP-WORKSPACE-RESTRUCTURING`: Stratified Multi-Workspace Restructuring & Sovereign Boundary Relocation Engine
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_workspace_drift.py test/test_workspace_provisioner.py test/test_workspace_mapper.py`
- **Target Release:** `v1.44.0`
- **Specification:** Standard 19 / Standard 22 / Standard 28 / Standard 31
- **CLI Command:** `darkos workspace [scaffold|clone|drift] [--source-root <path>] [--target-root <path>] [--domain <name>] [--strict] [--json]`
- **Python API:** `darkos.control.drift.WorkspaceDriftDetector.detect_drift`, `darkos.control.provisioner.PristineWorkspaceProvisioner.provision_all`, `darkos.control.workspace.WorkspaceTopologyMapper`
- **Features:** Automated workspace migration, pristine remote cloning with Astral `uv` `.venv` bootstrapping, and drift reconciliation engine mapping repositories into 9 canonical semantic domains with zero-downtime pristine cloning and unmanaged orphan node discovery
- **Verification:** `pytest test/test_workspace_drift.py test/test_workspace_provisioner.py test/test_workspace_mapper.py`

#### `CAP-POSET-WAVE-DISPATCHER`: Dynamic Poset Semi-Lattice Task Dispatcher & Topological Wave Engine
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_poset_scheduler.py test/test_wave_dispatcher.py test/test_dispatch_cli.py`
- **Target Release:** `v1.45.0`
- **Specification:** Standard 11 / Standard 19 / Standard 47 / Standard 48
- **CLI Command:** `darkos dispatch [plan|run] [<task_name>] [--command <cmd>] [--domain <name>] [--repos <repo>...] [--format ascii|mermaid|json] [--concurrency <N>] [--timeout <sec>] [--fail-fast] [--continue-on-error] [--dry-run] [--json]` (Alias: `darkos wave ...`)
- **Python API:** `darkos.control.dispatcher.WaveTaskExecutor.dispatch_wave_task`, `darkos.control.scheduler.PosetWaveScheduler.build_wave_schedule`
- **Features:** Mathematical topological wave scheduler and multi-repo task dispatcher executing speculative swarms, builds, capability reconciliations, and test audits across the 9-domain Poset semi-lattice in parallel dependency-ordered waves with fail-fast anti-spinning guarantees
- **Verification:** `pytest test/test_poset_scheduler.py test/test_wave_dispatcher.py test/test_dispatch_cli.py`

#### `CAP-META-META-EVOLUTION`: Meta-Meta Factory Self-Evolution & Immutable Gate Lock
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_evolve_telemetry_policy.py test/test_evolve_ontology.py test/test_evolve_standards.py test/test_evolve_gate_lock.py test/test_evolve_self_mod_pipeline.py test/test_evolve_cli.py -q`
- **Roadmap Milestone:** Milestone 68 (Phases 68.1, 68.3, 68.4)
- **CLI Commands:** `darkos evolve {telemetry|adapt|ontology|standards|lock|audit-selfmod}` (aliases: `darkos meta`, `darkos selfmod`)
- **Python API:** `darkos.evolve.ImmutableGateLock`, `darkos.evolve.SelfModificationGuard`, `darkos.evolve.TelemetryMiner`, `darkos.evolve.PolicyAdapter`, `darkos.evolve.OntologyEvolver`, `darkos.evolve.StandardsEvolver`, `darkos.commands.evolve.EvolveCommand`
- **Features:** Closed-loop meta-meta factory governance: mines `journal/*.md` and `planning/telemetry_runs.jsonl` into bounded `AdaptivePolicy` overrides (`planning/adaptive_policy.json`) with conflict-hotspot serialization; evolves `ontology/tier3_dsf_o.ttl` monotonically (Standard 23) from `ontology/product_domain.ttl` lessons and stages standards/skill amendments under `planning/evolution_proposals/`; enforces HMAC-SHA256 `ImmutableGateLock` and `SelfModificationGuard` across `ShipPipeline`, `WorktreeSwarmRunner`, `WorktreeMerger`, and `ApproveCommand` with `ontology/shapes/gate_lock.shacl.ttl` verification.
- **Verification:** `pytest test/test_evolve_telemetry_policy.py test/test_evolve_ontology.py test/test_evolve_standards.py test/test_evolve_gate_lock.py test/test_evolve_self_mod_pipeline.py test/test_evolve_cli.py -q`



---

### 2.5 Introspection & Metrics

#### `CAP-UNIFIED-INVENTORY`: Unified Multi-Plane Ecosystem Inventory & Version Check
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_inventory_refresh.py`
- **Target Release:** `v1.40.0`
- **Specification:** Standard 43 / Standard 20 / Standard 44
- **CLI Command:** `darkos inventory | darkos scan [--plane PLANE] [--strict] [--json]`
- **Python API:** `darkos.control.inventory.InventoryScanner.scan`
- **Features:** Decoupled zero-write inspection engine auditing fleet topology, capabilities AST, distributed agent skills, closed-loop hookback, and 4-tier ontologies with strict check-only guarantees
- **Verification:** `pytest test/test_inventory_refresh.py`

#### `CAP-INTROSPECT-AST`: Dual-Gate AST Complexity & Behemoth Introspection
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_introspect.py -v`
- **CLI Command:** `darkos introspect [<path>] [--strict] [--json] [--draft-adr]`
- **Python API:** `darkos.introspect.analyzer.ComplexityAnalyzer.analyze_directory`
- **Metrics:** LOC per file ($\le 250$), branching depth ($\le 4$), class counts, behemoth forecasting
- **Verification:** `pytest test/test_introspect.py -v`

#### `CAP-SYSTEM-DISCOVER`: Universal Workstation & System Discovery Scanner
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_discover.py -v`
- **CLI Command:** `darkos discover [<root>] [--json] [--report FILE]`
- **Python API:** `darkos.discover.scanner.SystemScanner.scan`
- **Features:** Zero-dependency sensory discovery engine scanning Linux, macOS, and container environments to catalog software projects and tech stacks
- **Verification:** `pytest test/test_discover.py -v`

---

### 2.6 Domain Languages & Compilers

#### `CAP-DARKLANG-DSL`: DarkLang DSL & Multi-Scale Temporal DarkIR Compiler
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_darklang.py -v`
- **CLI Command:** `darkos lang [validate|compile|inspect|status] <file> [--horizon H] [--json]`
- **Python API:** `darkos.lang.parser.DarkLangParser.parse_manifest`
- **Temporal Horizons:** `Nano` (atomic test/commit), `Micro` (task wave), `Meso` (phase milestone), `Macro` (strategic initiative)
- **Verification:** `pytest test/test_darklang.py -v`

#### `CAP-DARKLANG-RUST-COMPILER`: High-Performance Rust DarkLang Compiler & Static Invariant Solver
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `cargo test --manifest-path src/darklang/Cargo.toml && pytest test/test_darklang_rust_bridge.py`
- **Target Release:** `v1.46.0`
- **Specification:** Standard 32 / Standard 34 / Standard 10 / Standard 31
- **CLI Command:** `darklang [check|inspect|compile|version] <file> [--json] [-o <out>]` | `darkos lang check <file>`
- **Rust API:** `darklang_core::check_source`, `darklang_core::parse_source`, `darklang_core::solver::InvariantSolver`
- **Python API:** `darkos.lang.bridge.RustDarkLangBridge.check`, `darkos.lang.bridge.RustDarkLangBridge.inspect`
- **Features:** Bare-metal, high-performance compiler frontend with sub-millisecond execution (< 2ms), 8-strata algebraic DarkIR AST, static invariant solver (Poset stratum bounds, timeout & retry anti-spinning clamps, CRMA boundary verification, pipe-to-shell detection), ANSI source-underlined diagnostics, and transparent Python control bridge
- **Verification:** `cargo test --manifest-path src/darklang/Cargo.toml && pytest test/test_darklang_rust_bridge.py`

#### `CAP-DARKLANG-V3`: DarkLang v3 Multi-Target Poset Wave Dispatcher & Swarm Topology Compiler
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `cargo test --manifest-path src/darklang/Cargo.toml && pytest test/test_dispatch_darklang.py test/test_darklang_rust_bridge.py`
- **Target Release:** `v1.47.0`
- **Specification:** Standard 32 / Standard 30 / Standard 45 / Standard 47
- **CLI Command:** `darkos dispatch manifest <file.dark> [--dry-run] [--continue-on-error] [--fail-fast] [--json]` | `darkos dispatch run --lang <file.dark>`
- **Rust API:** `darklang_core::parse_source`, `darklang_core::check_source`, `darklang_core::solver::InvariantSolver`
- **Python API:** `darkos.control.dispatcher.WaveTaskExecutor.dispatch_darklang_manifest`
- **Features:** 5-dimensional language expansion directly integrating native Rust DarkLang compiler with Poset topological wave dispatcher:
  1. Multi-repository target coordinate resolution across the 9 ecosystem domains.
  2. Speculative multi-agent synthesis swarms with preemption policies (`first_converged`, `consensus`, `best_of_n`, `majority_vote`).
  3. Strict virtualization sandboxing contracts (`kvm`, `cvm`, `container`, `chroot`, `host`) with CPU/memory resource quotas and network policies.
  4. First-order SMT invariant predicates (`==`, `!=`, `<`, `<=`, `>`, `>=`) and Poset semi-lattice monotonic wave verification.
  5. Declarative wave task dispatch with pre-flight static verification, barrier synchronization, and fail-fast circuit breakers.
- **Verification:** `cargo test --manifest-path src/darklang/Cargo.toml && pytest test/test_dispatch_darklang.py test/test_darklang_rust_bridge.py`

---

### 2.7 Documentation & Reporting

#### `CAP-REPORT-LATEX`: Publication-Grade Technical Report & PDF Compiler
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pdfinfo docs/report/dark_software_factory_technical_report.pdf`
- **Skill:** `skills/factory-report/SKILL.md`
- **Compiler:** `pdflatex -interaction=nonstopmode dark_software_factory_technical_report.tex`
- **Outputs:** Exhaustive 50+ page Markdown treatise, LaTeX source, and compiled 23-page PDF with TikZ diagrams
- **Verification:** `pdfinfo docs/report/dark_software_factory_technical_report.pdf`

#### `CAP-DOS-LOGO`: Retro 1990s MS-DOS 80x25 ANSI.SYS Splash & Visual Showcase
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_darkos.py -k test_cli_logo`
- **CLI Command:** `darkos logo [--plain]`
- **Python API:** `darkos.commands.logo.LogoCommand.execute`
- **Script:** `scripts/generate_dos_logo.py`
- **Showcase Doc:** [`docs/DOS_LOGO.md`](DOS_LOGO.md)
- **Features:** Authentic 1990s MS-DOS 80x25 CP437 box-drawing and EGA/VGA 16-color ANSI splash screen renderer, plain text ASCII fallback, full vector brand asset catalog, and automated incidental generator tooling
- **Verification:** `pytest test/test_darkos.py -k test_cli_logo`


---

### 2.8 Knowledge & Semantic Ontologies

#### `CAP-ONTOLOGY-4TIER`: 4-Tier Realist Ontological Framework & Semantic Subsumption
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `darkos ontology verify`
- **CLI Command:** `darkos ontology [status|verify|lint]`
- **Python API:** `darkos.ontology.ontology.OntologySpider`
- **Tiers:** Tier 1 BFO 2020 (ISO/IEC 21838-2), Tier 2 CCO Mid-Level Suite (AgO, AO, IEO, EO), Tier 3 Dark Software Factory Domain (DSF), Tier 4 Component Models
- **Formats:** W3C RDF/Turtle (`.ttl`), Native OntoLogic DSL (`.logic`), OpenCypher Property Graphs (`.cql`)
- **Verification:** `darkos ontology verify` (and `pytest test/test_ontology.py -v`)

#### `CAP-ONTOLOGY-SPIDER`: Component Fleet Ontology Spidering & Seeding Engine
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_ontology.py -k test_spider_fleet_dry_run`
- **CLI Command:** `darkos ontology spider [--root DIR] [--dry-run]`
- **Python API:** `darkos.ontology.ontology.OntologySpider.spider_fleet`
- **Features:** Crawls multi-repository fleet hierarchies, classifies repository stratum, discovers capabilities, and non-destructively seeds component ontology bindings (`ontology/component_schema.ttl`, `ontology/component.logic`, `ontology/bfo_binding.cql`)
- **Verification:** `pytest test/test_ontology.py -k test_spider_fleet_dry_run`

#### `CAP-ONTOLOGY-REALIST`: 4-Tier Realist Ontological Framework & Component Fleet Spidering
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_ontology.py`
- **Target Release:** `v1.38.0`
- **Specification:** Standard 17
- **CLI Command:** `darkos ontology spider [--root ROOT] [--dry-run]`
- **Python API:** `darkos.ontology.ontology.OntologySpider.spider_fleet`
- **Features:** 4-tier realist ontological architecture grounded in BFO 2020 / CCO with OntoLogic DSL compilation, SMT satisfiability checking, and autonomous component fleet spidering
- **Verification:** `pytest test/test_ontology.py`

#### `CAP-ONTOLOGICAL-FIREWALL`: Ontological Semantic Firewall & Realist Boundary Verification
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `cargo test --manifest-path src/darklang/Cargo.toml && pytest test/test_ontological_firewall_bridge.py`
- **Target Release:** `v1.48.0`
- **Specification:** Standard 17, Standard 30, Standard 37, Standard 45
- **CLI Command:** `darkos ontology firewall <target> [--shape <shape>] [--ontology <ontology>] [--repair] [--in-place] [--json]`
- **Python API:** `darkos.ontology.ontology.OntoFireBridge`
- **Rust Engine:** `ontofire check <target> [-s shapes] [-f json]`
- **DarkLang Solver Integration:** `src/darklang/src/solver.rs` (`assert conforms_to == "..."`)
- **Features:** Sub-millisecond 4-tier realist boundary enforcement checking intent declarations, DarkLang AST invariants, and Poset task topologies against formal BFO 2020 (ISO/IEC 21838-2), CCO, and DSF SHACL shapes with automated RFC 6902 repairs.
- **Verification:** `cargo test --manifest-path src/darklang/Cargo.toml && pytest test/test_ontological_firewall_bridge.py`

#### `CAP-REALIST-ONTOLOGY-ELEVATION`: Realist Ontology Elevation: ISO/IEC 21838-2 BFO 2020 & 11-Module CCO Subsumption Core
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_ontology_corpus.py test/test_ontology_reasoner.py test/test_dsf_ontology.py test/test_ontology_graph.py test/test_ontology_lifting.py -q`
- **Target Release:** `v1.54.0`
- **Roadmap Milestone:** Milestone 54
- **CLI Command:** `darkos ontology [corpus|reasoner|query|serialize|lift|align]`
- **Python API:** `darkos.ontology.ontology_graph.TypedRDFGraph`
- **Features:** Production-grade semantic substrate: vendored normative BFO 2020 (ISO/IEC 21838-2) and 11 CCO modules with cryptographic verification (`manifest.json`), in-process Description Logic reasoner (`OntologyReasoner`) and SMT co-solver bridge, canonical Tier 3 software factory domain ontology (`ontology/tier3_dsf_o.ttl`), pure-Python typed RDF graph triplestore (`TypedRDFGraph`) with 3-way indexing, native in-memory SPARQL 1.1 query engine (`SPARQLEngine`), and AST-to-RDF lifting and SARIF/SBOM alignment engines (`ASTSemanticLifter`, `SchemaAligner`).
- **Verification:** `pytest test/test_ontology_corpus.py test/test_ontology_reasoner.py test/test_dsf_ontology.py test/test_ontology_graph.py test/test_ontology_lifting.py -q`

#### `CAP-ENTERPRISE-GA`: DarkOS v2.0.0 Enterprise Lights-Out Software Factory General Availability
- **Status:** `WITHDRAWN`
- **Evidence:** `E1` — `pytest test/test_external_repo_lifecycle.py test/test_enterprise_security_audit.py -q` (v2.0.0 GA claim withdrawn (D5): docs/PRODUCTION_READINESS_PLAN.md has 0 of 28 readiness items verified. Component tests remain (external lifecycle, security audit).)
- **Target Release:** `v2.0.0`
- **Roadmap Milestone:** Milestone 55
- **CLI Command:** `darkos security audit [--output PATH] [--json] [--strict]`
- **Python API:** `darkos.control.external_lifecycle.ExternalLifecycleRunner`, `darkos.control.security_audit.EnterpriseSecurityAuditor`
- **Script:** `scripts/verify_factory_compliance.sh`
- **Features:** Complete end-to-end qualification of 100% lights-out software factory operations: non-sibling external repository lifecycle validation (assimilation, DarkLang SMT solving, Poset wave task execution, AST-to-RDF lifting, and CRMA zero-leakage isolation) and automated 10-axis OWASP Top 10 penetration probes generating formal Toulmin-backed audit reports.
- **Verification:** `pytest test/test_external_repo_lifecycle.py test/test_enterprise_security_audit.py -q`

#### `CAP-FLEET-CONVERGENCE`: Autonomous Fleet-Wide Convergence & Live Operator Deployment
- **Status:** `PROTOTYPE`
- **Evidence:** `E1` — `pytest test/test_fleet_drift_waves.py test/test_fleet_verification.py test/test_cluster_operator_validation.py -q` (Fleet attestation is a self-handshake, not a remote attestation (A+ review P1, D5).)
- **Target Release:** `v2.1.0`
- **Roadmap Milestone:** Milestone 56
- **CLI Commands:** `darkos dispatch drift-plan`, `darkos dispatch drift-reconcile`, `darkos fleet verify-all`, `darkos daemon validate`
- **Python API:** `darkos.control.drift_waves.FleetDriftReconciler`, `darkos.control.fleet_verifier.FleetVerifier`, `darkos.validation.cluster_validator.ClusterOperatorValidator`
- **Features:** Autonomous Poset-ordered drift reconciliation across 9 taxonomy domains preserving CRMA zero-lateral-write boundaries; concurrent fleet-wide test, compliance, and capability verification; bilateral Ed25519 3-way AKE cryptographic mutual mesh attestation; in-process long-running daemon supervision (`darkosd`), Kubernetes CRD controller reconciliation (`DarkOSWorkspace`, `DarkOSWaveTask`), health probes, Prometheus metrics exposition, cockpit telemetry streaming, and automated fault recovery.
- **Verification:** `pytest test/test_fleet_drift_waves.py test/test_fleet_verification.py test/test_cluster_operator_validation.py -q`

#### `CAP-AUTONOMOUS-COGNITIVE-ENGINE`: Autonomous Cognitive Agent Engine, Intent Transpiler & In-Cluster Operator
- **Status:** `SIMULATION`
- **Evidence:** `E1` — `pytest test/test_cognitive_agent_engine.py test/test_intent_compiler.py test/test_k8s_cluster_deployment.py -q` (Swarm workers sleep instead of doing work (A+ review P1); intent transpiler and operator parts are E1 only (D5).)
- **Target Release:** `v2.1.0`
- **Roadmap Milestone:** Milestone 57
- **CLI Commands:** `darkos intent compile "<requirement>"`, `darkos intent check <manifest>`, `darkos operator run`, `darkos-operator`
- **Python API:** `darkos.control.intent_compiler.IntentTranspiler`, `darkos.control.agent_engine.CognitiveAgentEngine`, `darkos.control.agent_runners.AutonomousTDDLoop`, `darkos.daemon.k8s_operator_daemon.DarkOSOperatorDaemon`
- **Features:** Headless cognitive agent reasoning core, natural language intent transpiler bridging human software engineering requirements with formal 8-strata DarkIR AST execution, and standalone out-of-process in-cluster Kubernetes operator loop (`darkos-operator`) reconciling `DarkOSWorkspace` and `DarkOSWaveTask` CRDs; sub-second context assimilation; local LLM driver integration (Ollama / vLLM); compile-time Rust SMT invariant & termination proofs; CRMA sandbox containment asserting zero lateral writes; anti-spinning lifecycle transitions; embedded HTTP health server.
- **Verification:** `pytest test/test_cognitive_agent_engine.py test/test_intent_compiler.py test/test_k8s_cluster_deployment.py -q`

#### `CAP-CORE-PLATFORM-HYBRID`: Unified In-Process Core Platform Engines (darkos.feed, darkos.seed & darkos.skills)
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_platform_hybrid_e2e.py test/test_feed_engine_native.py test/test_seed_engine_native.py test/test_skills_catalog_native.py -q`
- **Target Release:** `v2.2.0`
- **Roadmap Milestone:** Milestone 58
- **CLI Commands:** `darkos feed [path]`, `darkos seed [path]`, `darkos skill list`, `darkos skill validate <path>`, `darkos harvest`
- **Python API:** `darkos.feed.SensoryGraphEngine`, `darkos.seed.AnchorInjector`, `darkos.seed.CollectiveSyncEngine`, `darkos.skills.SkillCatalog`, `darkos.skills.SkillHarvester`
- **Features:** In-process unification of sensory graph parsing (`darkos.feed`), motor block anchor injection (`darkos.seed`), and canonical skill catalog/harvester (`darkos.skills`) with code-fence immunity, eliminating multi-process subprocess overhead while strictly enforcing CRMA boundary isolation and providing PEP 562 backward compatibility shims.
- **Verification:** `pytest test/test_platform_hybrid_e2e.py test/test_feed_engine_native.py test/test_seed_engine_native.py test/test_skills_catalog_native.py -q`

#### `CAP-QUARANTINE-SCORING-GATE`: Quarantined Ingestion, 6-Pillar Quality Scoring & Admission Gating
- **Status:** `OPERATIONAL`
- **Evidence:** `E2` — `docs/reports/FLEET_INGESTION_REPORT_REDACTED.md`
- **Target Release:** `v2.3.0`
- **Roadmap Milestone:** Milestone 59
- **CLI Commands:** `darkos ingest crawl <user>`, `darkos ingest score <path>`, `darkos ingest admit`, `darkos ingest sweep <target>`
- **Python API:** `darkos.ingest.quarantine.QuarantineWorkspace`, `darkos.ingest.scorer.QualityScorer`, `darkos.ingest.admitter.AdmissionGate`, `darkos.ingest.pipeline.FleetPipeline`
- **Features:** Isolated read-only quarantine staging area, 6-pillar multi-dimensional quality scoring engine (100-point scale: AST integrity, testing rigor, doc clarity, build integrity, security hygiene, taxonomy fit), admission threshold gates (Grade A/B admitted; Grade C remediated; Grade D/F rejected), automated 9-domain taxonomy categorization, selective skill harvesting, and end-to-end fleet qualification sweeps.
- **Verification:** `pytest test/test_quarantine_staging.py test/test_quality_scoring.py test/test_admission_gating.py test/test_e2e_ingestion_pipeline.py -q`

#### `CAP-AUTONOMOUS-REMEDIATION-ENGINE`: Autonomous Quarantine Remediation Engine
- **Status:** `OPERATIONAL`
- **Evidence:** `E2` — `docs/reports/REMEDIATION_REPORT.md`
- **Target Release:** `v2.4.0`
- **Roadmap Milestone:** Milestone 60
- **CLI Commands:** `darkos remediate plan <target>`, `darkos remediate scaffold <target>`, `darkos remediate testgen <target>`, `darkos remediate run <target>`, `darkos remediate sweep --target-root <dir>`
- **Python API:** `darkos.remediate.planner.RemediationPlanner`, `darkos.remediate.scaffolder.RemediationScaffolder`, `darkos.remediate.testgen.RemediationTestGen`, `darkos.remediate.runner.RemediationRunner`
- **Features:** Closed-loop autonomous remediation engine that systematically diagnoses 6-pillar score deficits, synthesizes packaging manifests (`pyproject.toml`, `pytest.ini`, `LICENSE`, `README.md`), generates AST-driven pytest smoke test suites, and verifies execution to elevate quarantined Grade C codebases to Grade B/A admission.
- **Verification:** `pytest test/test_remediation_planner.py test/test_remediation_scaffolder.py test/test_remediation_testgen.py test/test_e2e_remediation_pipeline.py -q`

#### `CAP-FLEET-INGESTION-HOOKBACK`: Admitted Fleet Ingestion & Knowledge Graph Hookback
- **Status:** `OPERATIONAL`
- **Evidence:** `E2` — `docs/reports/FLEET_CONVERGENCE_REPORT.md`
- **Target Release:** `v2.41.0`
- **Roadmap Milestone:** Milestone 61
- **CLI Commands:** `darkos ingest export`, `darkos feed ingest-fleet`, `darkos skills harvest-fleet`, `darkos fleet converge`
- **Python API:** `darkos.ingest.exporter.AdmissionExporter`, `darkos.feed.bulk_ingester.BulkSensoryIngester`, `darkos.skills.fleet_harvester.FleetSkillHarvester`, `darkos.fleet.converge.FleetConvergenceRunner`
- **Features:** Closed-loop fleet ingestion pipeline wiring admitted quarantined repositories into darkos.feed sensory knowledge graph (SQLite) and darkos.skills canonical vault, with 9-domain taxonomy staging, symbol indexing, SHA-256 deduplication, in-memory dry runs, and end-to-end convergence dossier generation.
- **Verification:** `pytest test/test_admission_exporter.py test/test_bulk_sensory_ingester.py test/test_fleet_skill_harvester.py test/test_e2e_fleet_convergence.py -q`

#### `CAP-QUARANTINE-LIFECYCLE`: Quarantine Cache Lifecycle, Disk Quotas & Retention Engine
- **Status:** `OPERATIONAL`
- **Evidence:** `E2` — `docs/reports/QUARANTINE_LIFECYCLE_REPORT.md`
- **Target Release:** `v2.42.0`
- **Roadmap Milestone:** Milestone 62
- **CLI Commands:** `darkos quarantine quota`, `darkos quarantine prune`, `darkos quarantine archive`, `darkos quarantine unpack`, `darkos quarantine clean`
- **Python API:** `darkos.quarantine.tracker.QuarantineStorageTracker`, `darkos.quarantine.pruner.QuarantinePruner`, `darkos.quarantine.archiver.QuarantineArchiver`, `darkos.quarantine.manager.QuarantineLifecycleManager`
- **Features:** Production retention engine providing real-time storage metrics, disk quota enforcement without cyclic symlink escape (`Inv-Quota-Precision-62`), policy-driven candidate eviction (`Inv-Prune-Safety-62`), cold archive compression (`.tar.gz`) with SHA-256 verification before uncompressed deletion (`Inv-Archive-Integrity-62`), Tar Slip traversal-safe restoration (`Inv-Archive-Traversal-62`), and automated maintenance orchestration via JSON policy manifests.
- **Verification:** `pytest test/test_quarantine_quota.py test/test_quarantine_pruner.py test/test_quarantine_archiver.py test/test_e2e_quarantine_lifecycle.py -q`

#### `CAP-COGNITIVE-REPAIR`: Cognitive Code Repair & Generative Refactoring Bridge
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_repair_diagnostics.py test/test_repair_engine.py test/test_repair_verifier.py test/test_e2e_cognitive_repair.py -q`
- **Target Release:** `v2.43.0` (Dual Tag: `v2.7.0`)
- **Roadmap Milestone:** Milestone 63
- **CLI Commands:** `darkos repair plan <target>`, `darkos repair run <target>`, `darkos repair verify <target>`, `darkos repair sweep [target_root]`
- **Python API:** `darkos.repair.diagnostics.ASTDeficitDiagnoser`, `darkos.repair.prompt.RepairPromptSynthesizer`, `darkos.repair.sandbox.COWSandbox`, `darkos.repair.llm.LLMDriver`, `darkos.repair.engine.CognitiveRepairEngine`, `darkos.repair.verifier.RepairVerifier`, `darkos.repair.pipeline.FleetRepairPipeline`
- **Features:** Autonomous cognitive code repair subsystem diagnosing AST deficits and syntax errors, synthesizing context-bounded prompt payloads, driving iterative COW-sandboxed LLM repair loops (Ollama / Mock cascade) with compiler feedback, executing 4-tier adversarial verification gates (AST syntax, Standard 05 security hygiene, type consistency, and test runners), and orchestrating fleet-wide sweeps across quarantined Grade D/F repositories.
- **Verification:** `pytest test/test_repair_diagnostics.py test/test_repair_engine.py test/test_repair_verifier.py test/test_e2e_cognitive_repair.py -q`

#### `CAP-FLOWSCOPE-REMEDIATION`: Flowscope SAST Audit & Precision Taint Remediation
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_registry_client_security.py test/test_cockpit_security.py test/test_daemon_security.py test/test_architecture_fitness.py -q`
- **Target Release:** `v2.44.0` (Dual Tag: `v2.8.0`)
- **Roadmap Milestone:** Milestone 64
- **CLI Commands:** `darkos registry pull <image>`, `darkos cockpit`, `darkos daemon start`
- **Python API:** `darkos.control.registry_client.OCIRegistryClient`, `darkos.cockpit.CockpitRenderer`, `darkos.daemon.server.DarkOSDaemon`, `darkos.control.registry_server.EmbeddedRegistryServer`
- **Features:** Interprocedural SAST taint remediation and security verification subsystem providing SSRF origin and redirect validation for OCI registry clients (`CWE-918`), path traversal containment and directory permission enforcement for cockpit and daemon servers (`CWE-022`, `CWE-434`), reflected output sanitization with OCI repository regex validation (`CWE-079`), and verified local sink annotations.
- **Verification:** `pytest test/test_registry_client_security.py test/test_cockpit_security.py test/test_daemon_security.py test/test_architecture_fitness.py -q`

#### `CAP-ECOSYSTEM-SUBSTRATES`: Ecosystem Substrate Integration (`mad`, `PostOffice`/`mgtls`, `bil`/`clif2OntoLogic`, `reading-list`)
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_ecosystem_substrates_stratum.py test/test_mad_router_bridge.py test/test_bil_logic_bridge.py test/test_mesh_postoffice_mtls.py -q`
- **Roadmap Milestone:** Milestone 65
- **CLI Commands:** `darkos route [status|plan|context]`, `darkos ontology bil [status|check|translate]`, `darkos mesh status`
- **Python API:** `darkos.control.mad_router.MadRouterBridge`, `darkos.control.bil_bridge.BilLogicBridge`, `darkos.mesh.mesh_postoffice.PostOfficeTransport`, `darkos.mesh.mesh_postoffice.MgTLSConfig`
- **Features:** Operationalizes Standards 10, 21, and 47 substrates across DarkOS: classifies all 34 repositories of the local ecosystem checkout into Poset Tiers 10–70 (`0` Unclassified); routes tasks deterministically across Claude Code and Antigravity (`agy`) with zero-loss rate-limit handoffs and read-only OKF Markdown context assembly from `reading-list` and `feed-brain-gh`; validates Tier 20 Bounded Invariant Logic (`bil`/`bilz`) formulas and translates Common Logic (`.clif`) to OntoLogic (`.logic`); and provides Tier 4 `PostOffice` distributed mesh transport (`mqtt5`, `mqtt6`, `amqp`, `kafka`) with fail-closed `mgtls` X.509 mutual TLS verification.
- **Verification:** `pytest test/test_ecosystem_substrates_stratum.py test/test_mad_router_bridge.py test/test_bil_logic_bridge.py test/test_mesh_postoffice_mtls.py -q`

#### `CAP-SUBSTRATE-LIVE-WIRE`: Ontological Role Indirection & Live-Wire Substrate Qualification
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_substrate_live_wire.py test/test_substrates_invokers.py test/test_dsf_ontology.py -q`
- **Roadmap Milestone:** Milestone 66
- **CLI Commands:** `darkos route [status|plan|context]`, `darkos ontology bil [status|check|translate]`, `darkos mesh status`
- **Python API:** `darkos.control.substrate_registry.SubstrateRegistry`, `darkos.control.substrate_registry.SubstrateRole`, `darkos.mesh.mgtls_pki.provision_mgtls_certificates`
- **Features:** Decouples control-plane bridges from specific repository names and directory paths (`Inv-Onto-Bind-01`), binding all capabilities to Tier 3 DSF-O `dsfo:SubstrateRole` subclasses (`bfo:0000023`) via `SubstrateRegistry` (`register`, `unregister`, `resolve_all`, `resolve_primary`), executes live cross-process integration against sibling substrates with zero lateral writes (`PYTHONDONTWRITEBYTECODE=1`, out-of-tree binary cache), and surfaces explicit `mode: "stub" | "live"` across `MadRouterBridge`, `BilLogicBridge`, `image.py`, `kvm.py`, and `K8sApiClient`.
- **Verification:** `pytest test/test_substrate_live_wire.py test/test_dsf_ontology.py test/test_bridge_modes.py -q`

#### `CAP-PRODUCT-ONTOLOGY`: Product Domain Ontology Proposal & Post-Build Hook
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_product_ontology.py -q`
- **CLI Commands:** `darkos ontology propose [--target-dir DIR] [--dry-run] [--json]`, `darkos swarm run --task PROMPT --with-ontology`
- **Python API:** `darkos.ontology.product_ontology.propose_product_ontology`, `darkos.ontology.product_ontology.run_post_build_ontology_hook`, `darkos.commands.ontology_propose.handle_propose_action`
- **Features:** Extracts product metadata (`planning/INTENT.md`, `planning/PROJECT.md`, `pyproject.toml`) and `src/` Python AST entities/functions to synthesize BFO 2020, CCO, and DSF-O anchored `ontology/product_domain.ttl` and `ontology/product_domain.logic` validated by `OntologyReasoner` and optional `OntoLogic` lint, plus post-build ontology synchronization hook wired into `darkos swarm run --with-ontology`.
- **Verification:** `pytest test/test_product_ontology.py -q`

#### `CAP-RED-THREAD-ALIGNMENT`: Red-Thread Intent Alignment (Anchor, Ledger, Sentinel, Reconciler)
- **Status:** `MECHANISM_VERIFIED`
- **Evidence:** `E1` — `pytest test/test_intent_anchor.py test/test_intent_refiner.py test/test_red_thread.py test/test_trajectory_sentinel.py test/test_poset_reconciler.py test/test_machinery_alignment_gate.py test/test_align_cli.py test/test_red_thread_pipeline_integration.py -q`
- **CLI Commands:** `darkos intent refine`, `darkos align status [--json]`, `darkos align trace --req REQ-N`, `darkos align reconcile [--dry-run]`
- **Python API:** `darkos.control.intent_anchor`, `intent_refiner`, `red_thread`, `trajectory.TrajectorySentinel`, `poset_reconciler.BoundedPosetReconciler`, `darkos.commands.align`
- **Features:** Sealed `planning/intent_anchor.json`, hash-chained `planning/red_thread.jsonl` pinned by `DarkOS-Ledger-Tip` trailers in commits and journals, 6-signal drift scoring, bounded downward-only reconciliation (integer Lyapunov), `off_course` halt in `ShipPipeline` and LangGraph `manager_gate`. Exit codes: 0 aligned, 2 drifting/off-course, 1 tamper/error.
- **Verification:** `pytest test/test_intent_anchor.py test/test_intent_refiner.py test/test_red_thread.py test/test_trajectory_sentinel.py test/test_poset_reconciler.py test/test_machinery_alignment_gate.py test/test_align_cli.py test/test_red_thread_pipeline_integration.py -q`

---


## 3. Programmatic Querying for External Tools & Agents

Agents and external orchestration systems can programmatically assimilate this manifest in $< 1$ second:

```bash
# Query complete capabilities manifest in JSON
darkos capabilities --json

# Query capabilities matching a keyword (e.g. docker, iso, cvm)
darkos capabilities --query docker

# Query capabilities by category
darkos capabilities --category "Appliances & Virtualization"
```
