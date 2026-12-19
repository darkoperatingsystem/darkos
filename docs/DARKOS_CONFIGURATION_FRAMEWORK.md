# DarkOS Configuration Framework: Node Manifests, Wire DSL & Semantic Schemas ⚙️🏛️

**Version:** 1.45.0  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 20 (Formal Schemas) / Tier 60 (Tooling)  
**Standard Authority:** [Standard 26: Operational Bootstrap & Closed-Loop Hookback](../standards/26_OPERATIONAL_BOOTSTRAP_AND_CLOSED_LOOP_HOOKBACK.md), [Standard 42: PTIA](../standards/42_PROTOTYPICAL_TEMPLATE_ISOLATION_AND_ARCHETYPE_SCAFFOLDING.md), [Standard 47: Wire DSL](../standards/47_DARKAGENT_COMMUNICATION_PROTOCOL_AND_WIRE_DSL.md)  
**Associated Documents:**
- [DarkLang Language Specification](./DARKLANG_SPECIFICATION.md)
- [Why and What Do We Use DarkLang For?](./DARKLANG_PURPOSE_AND_RATIONALE.md)
- [When and in What Circumstances Do We Use This DSL?](./DARKLANG_WHEN_TO_USE.md)

---

## 1. Executive Summary & Configuration Taxonomy

Engineers and autonomous agents often ask: **"Does DarkOS have a configuration language, and is it the same as DarkLang?"**

DarkOS distinguishes between **three complementary languages/formats**, each addressing a different architectural domain:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│ 1. DarkLang (.dark / .darklang)                                             │
│    Dynamic Orchestration & Policy DSL: Encodes intents, mathematical        │
│    invariants, multi-scale temporal horizons, and imperative execution DAGs.│
├─────────────────────────────────────────────────────────────────────────────┤
│ 2. DarkOS Node Configuration (planning/factory.config.json)                 │
│    Static Node Manifest & Lattice Topology: Encodes repository identity,    │
│    Poset stratum tier (10-80), system harmony URIs, and container sandboxes. │
├─────────────────────────────────────────────────────────────────────────────┤
│ 3. DarkAgent Wire DSL / DAWP-1 (Standard 47)                                │
│    Inter-Agent Communication Protocol: Encodes topology-adaptive messaging │
│    envelopes, causality tokens, and transport negotiation across sandboxes. │
└─────────────────────────────────────────────────────────────────────────────┘
```

They are **not the same language**, but operate in harmony:
- **DarkLang** is the *procedural & governance language* governing what swarms do and what invariants they must uphold.
- **`factory.config.json`** is the *persistent declarative configuration* defining who the node is and where it fits in the ecosystem lattice.
- **`DarkAgent-DSL`** is the *runtime wire protocol* over which swarms communicate across container and VM boundaries.

---

## 2. The Node Configuration Manifest (`factory.config.json`)

Every autonomous repository node in the Dark Software Factory maintains a canonical configuration manifest at `planning/factory.config.json` (or `.planning/factory.config.json`).

### 2.1 JSON Schema Specification

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "name": "<repository_name>",
  "version": "<semver_version>",
  "role": "<architectural_role>",
  "poset": {
    "tier": 60,
    "stratum": "DEVELOPER_TOOLING",
    "monotonic_dependencies": ["darkos://meta/central_skills"]
  },
  "system_harmony": {
    "factory_instructions": "darkos://autonomous-ai/factory_instructions",
    "seed_brain": "darkos://meta/seed-brain-gh",
    "feed_brain": "darkos://meta/feed-brain-gh",
    "central_skills": "darkos://meta/central_skills"
  },
  "isolation": {
    "engine": "docker",
    "image": "darkos/cvm:latest",
    "memory_limit": "2g",
    "cpu_limit": "2.0",
    "pids_limit": 256,
    "offline": false
  },
  "anchors": {
    "harmony_block_id": "collective-harmony",
    "synergy_block_id": "ecosystem-synergy"
  }
}
```

### 2.2 Field Definitions & Invariants

| Field | Type | Required | Description | Invariant Constraint |
|:---|:---:|:---:|:---|:---|
| `name` | string | **YES** | Unique repository display and slug name. | Must match repository basename. |
| `version` | string | **YES** | Current semantic version (`X.Y.Z`). | Must match `pyproject.toml` or package version. |
| `role` | string | **YES** | Primary architectural classification. | Standard roles: `constitutional`, `infrastructure`, `swarm`, `app`. |
| `poset.tier` | integer | **YES** | Stratum level in the 7-tier Poset lattice. | Must be $\in \{10, 20, 30, 40, 50, 60, 70, 80\}$. |
| `system_harmony` | object | **YES** | Canonical mapping of upstream dependencies. | Must use canonical `darkos://<domain>/<repo>` URIs (Standard 22). |
| `isolation.engine` | string | NO | Default sandbox execution backend. | Supported: `"docker"`, `"cvm"`, `"subprocess"`, `"auto"`. |
| `anchors` | object | NO | Markdown anchor markers for collective sync. | Used by `feed-brain-gh` and `seed-brain-gh`. |

---

## 3. DarkAgent Wire DSL Envelope (Standard 47)

When autonomous agents communicate across process, container, or VM boundaries, they exchange messages serialized via the **DarkAgent-DSL** wire envelope:

```json
{
  "id": "msg_01J7Z8XYZ9ABCD",
  "timestamp": "2026-09-17T21:00:00Z",
  "causality_token": "cau_987654321",
  "sender": {
    "agent_id": "agent_line_lead_01",
    "role": "LineLead",
    "stratum": 50,
    "domain": "autonomous-ai"
  },
  "recipient": {
    "agent_id": "agent_safety_officer_01",
    "role": "SafetyOfficer",
    "stratum": 40,
    "domain": "systems-programming"
  },
  "topology": "container_uds",
  "action": "AUDIT_CODE_DIFF",
  "payload": {
    "diff_uri": "darkos://autonomous-ai/factory_instructions/diffs/patch_01.patch",
    "target_invariants": ["no_absolute_paths", "coverage >= 0.90"],
    "blast_radius_files": 3
  },
  "evidence": {
    "terminal_log": "348 passed in 15.13s",
    "linter_exit_code": 0
  }
}
```

### 3.1 Topology Transport Negotiation
DarkAgent-DSL dynamically adapts its underlying transport based on spatial locality ([Standard 47](../standards/47_DARKAGENT_COMMUNICATION_PROTOCOL_AND_WIRE_DSL.md)):
- **Intra-Process:** Lockless POSIX shared memory ring buffers ($< 1\,\mu\text{s}$).
- **Inter-Container:** Unix Domain Sockets (UDS) mounted in `/tmp/darkos/` ($< 100\,\mu\text{s}$).
- **Inter-VM:** `virtio-vsock` hypervisor crossing without IP stack overhead ($< 500\,\mu\text{s}$).
- **Distributed Hosts:** QUIC datagrams or gRPC with Protocol Buffers ($< 5\,\text{ms}$).

---

## 4. Practical Configuration Manifest Examples

### 4.1 Constitutional Core Node (`factory_instructions`)
```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "name": "factory_instructions",
  "version": "1.45.0",
  "role": "constitutional_standards_and_templates",
  "poset": {
    "tier": 10,
    "stratum": "CONSTITUTIONAL_INFRASTRUCTURE"
  },
  "system_harmony": {
    "factory_instructions": "darkos://autonomous-ai/factory_instructions",
    "seed_brain": "darkos://meta/seed-brain-gh",
    "feed_brain": "darkos://meta/feed-brain-gh",
    "central_skills": "darkos://meta/central_skills"
  },
  "anchors": {
    "harmony_block_id": "collective-harmony"
  }
}
```

### 4.2 Standard Application Node (`Tier 60`)
```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "name": "analytics-collector",
  "version": "0.1.0",
  "role": "application_service",
  "poset": {
    "tier": 60,
    "stratum": "DEVELOPER_TOOLING"
  },
  "system_harmony": {
    "factory_instructions": "darkos://autonomous-ai/factory_instructions",
    "central_skills": "darkos://meta/central_skills"
  },
  "isolation": {
    "engine": "docker",
    "image": "darkos/cvm:latest",
    "memory_limit": "4g",
    "cpu_limit": "4.0"
  }
}
```

---

## 5. Tooling & Discovery Ingestion

The DarkOS configuration manifest is automatically ingested and audited by multiple operational engines:
- **`NodeDiscovery` ([`src/darkos/discovery.py`](../src/darkos/discovery.py)):** Reads `factory.config.json` to identify workspace node boundaries and parse `darkos://` URIs.
- **`FleetSynchronizer` ([`src/darkos/control/fleet.py`](../src/darkos/control/fleet.py)):** Reads `poset.tier` to compute the dependency DAG and build topological wave execution orders.
- **`RepositoryScaffolder` ([`src/darkos/control/init.py`](../src/darkos/control/init.py)):** Projects the configuration manifest into new nodes during `darkos init` or `darkos fleet replicate`.
- **`verify_factory_compliance.sh` ([`scripts/verify_factory_compliance.sh`](../scripts/verify_factory_compliance.sh)):** Audits Gate 5 (presence and validity of `planning/factory.config.json`).
