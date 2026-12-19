# DarkAgent Inter-Agent Communication Protocol, Wire DSL & Event Mesh Blueprint

**Document Identifier:** `BLUEPRINT-DARKAGENT-MESH-2026-01`  
**Status:** RATIFIED & READY FOR EXECUTION  
**Target Milestone:** Milestone 36 (v1.36.0)  
**Governance:** Standard 01 (SDD), Standard 31 (Modularity), Standard 37 (Determinism & Reproducibility), Standard 41 (Toulmin Argumentation), Standard 47 (DarkAgent Comms Protocol & Wire DSL)

---

## 1. Executive Summary & Autonomous Swarm Intent

In autonomous multi-agent engineering workflows ("Lights-Out", Tenet 4), agents operate across diverse physical and logical execution topologies: within a single Python runtime process, across isolated Docker containers (`CVMExecutor`), across hardware-virtualized QEMU virtual machines (`KVMExecutor`), and across distributed cluster nodes.

Standardizing inter-agent communication solely on synchronous HTTP REST or bespoke JSON stdout/stderr captures creates fatal bottlenecks:
1. **High Serialization & Context Overhead:** Plain-text JSON HTTP roundtrips incur excessive token/memory overhead and multi-millisecond latency.
2. **Boundary Failure & Network Restrictions:** Hermetic sandboxes (`--network none`) cannot use TCP, breaking network-dependent agents.
3. **Lack of Causal Tracing & Toulmin Backing:** Multi-hop agent deliberations frequently lose causal provenance, making root-cause debugging intractable.

Milestone 36 establishes **DarkAgent-DSL** and a **Topology-Adaptive Wire Mesh**. It introduces a single unified communication contract that dynamically selects the fastest physical transport available while guaranteeing automatic degradation down to durable file-based mailboxes.

---

## 2. Dynamic Transport Degradation Cascade

Agents do not hardcode transport layers. The `AgentTransportEngine` inspects spatial locality and dynamically cascades through available transports:

```mermaid
flowchart TD
    Start(["Agent A Sends Message to Agent B"]) --> Locality{"Evaluate Spatial Locality"}

    Locality -->|Same Memory Space| T_SHM["Tier 0: Shared Memory / asyncio.Queue<br/>• Latency: < 1 µs<br/>• Zero serialization, lockless ring buffer"]
    
    Locality -->|Same Host / Shared Volume| T_UDS["Tier 1: Unix Domain Socket (UDS) / IPC<br/>• Latency: < 100 µs<br/>• Socket: /workspace/darkos.sock or /run/darkos.ipc"]
    
    Locality -->|Isolated Network / Cross-Node| T_NATS["Tier 2: Embedded / Sidecar NATS JetStream<br/>• Latency: < 1 ms<br/>• TCP Port 4222, Pub/Sub streams, clustering"]
    
    Locality -->|Air-gapped / Severed Comms| T_MAIL["Tier 3: SQLite WAL / File Mailbox<br/>• Latency: < 5 ms<br/>• Durable .darkos/mailbox.db with fcntl locks"]

    T_SHM -.->|Process Boundary Crossed| T_UDS
    T_UDS -.->|No Shared Volume / Networked| T_NATS
    T_NATS -.->|Network Partition / Broker Down| T_MAIL

    T_SHM --> Recv(["Agent B Processes Message"])
    T_UDS --> Recv
    T_NATS --> Recv
    T_MAIL --> Recv
```

---

## 3. Wire Protocol & Binary Packet Layout

High-throughput channels (UDS, TCP, NATS, Shared Memory) utilize the high-efficiency binary `DarkAgent Wire Packet (DAWP-1)` format:

```
 0                   1                   2                   3
 0 1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0 1
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|       Magic (4B: 0x44415750 - "DAWP")         |  Ver (2B: 01) | Flags (2B)    |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|                       Timestamp (8B Unix Microseconds)                        |
|                                                                               |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
| Priority (1B) | Reserved (3B) |        Topic Length (2B)      | Compression(2B)|
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|                                                                               |
|                       Causality Token UUID (16B)                              |
|                                                                               |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|                                                                               |
|                       Source Agent UUID (16B)                                 |
|                                                                               |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|                                                                               |
|                       Target Agent UUID (16B)                                 |
|                                                                               |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|                   Topic String (UTF-8, Variable Length)                       |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|                       Payload Length (4B Unsigned)                            |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|                   Payload Data (Protobuf / CBOR / JSON)                       |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|                                                                               |
|                   Toulmin Backing Hash (32B SHA-256)                          |
|                                                                               |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|                                                                               |
|                   HMAC-SHA256 Authentication Signature (32B)                  |
|                                                                               |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
```

---

## 4. DarkAgent-DSL Grammar & Message Contracts

The human-readable and intermediate representation for agent dialogue follows `DarkAgent-DSL`:

```bnf
<message>       ::= <header> NEWLINE <intent_block> NEWLINE <toulmin_block> NEWLINE <payload_block>
<header>        ::= "AGENT" SPACE <source_id> SPACE "-->" SPACE <target_id> SPACE "ON" SPACE <topic>
<intent_block>  ::= "INTENT:" SPACE <intent_keyword> [SPACE <params>]
<toulmin_block> ::= "CLAIM:" SPACE <text> NEWLINE
                    "GROUNDS:" SPACE <text> NEWLINE
                    "WARRANT:" SPACE <text>
<payload_block> ::= "DATA:" NEWLINE <fenced_code_block>
```

### Example DarkAgent-DSL Utterance
```darkagent
AGENT supervisor_01 --> line_lead_02 ON darkos.tasks.synthesis
INTENT: SYNTHESIZE_PATCH --timeout 30s --max-iterations 3
CLAIM: Test failure in test/test_fleet_sync.py requires AST patch
GROUNDS: KeyError: 'stratum' in discover_fleet() at line 142
WARRANT: Standard 14 requires Poset stratum key to be present on all FleetNodes
DATA:
```json
{
  "target_file": "src/darkos/control/fleet.py",
  "line_number": 142,
  "default_value": "PosetStratum.TIER_50"
}
```
```

---

## 5. Decoupled Swarm Coordination Lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant Sup as Supervisor
    participant Mesh as DarkMesh Router
    participant LL1 as LineLead (Host)
    participant LL2 as LineLead (CVM Container)
    participant Safety as Safety Officer

    Sup->>Mesh: publish("darkos.tasks.synthesis", task_context)
    par Speculative Parallel Synthesis
        Mesh->>LL1: dispatch(task_context) [Transport: SHM]
        Mesh->>LL2: dispatch(task_context) [Transport: UDS]
    end
    LL1->>Mesh: publish("darkos.events.candidate", patch_A)
    Note over Mesh,Safety: First-arriving candidate dispatched to Safety Officer
    Mesh->>Safety: dispatch(patch_A) [Transport: SHM]
    Safety->>Safety: execute_test_suite()
    alt Verification Passed
        Safety->>Mesh: publish("darkos.events.verdict", {status: "PASSED"})
        Mesh->>Sup: notify("Task Completed Successfully")
        Mesh->>LL2: publish("darkos.tasks.cancel", {token: "causal_123"})
    else Verification Failed
        Safety->>Mesh: publish("darkos.events.verdict", {status: "FAILED"})
        Mesh->>Safety: dispatch(patch_B_from_LL2)
    end
```

---

## 6. Formal Toulmin Argumentation Analysis

- **Claim:** A unified, topology-adaptive inter-agent communication layer with dynamic degradation guarantees swarm resilience and reduces execution wall-clock time by 35–60%.
- **Grounds (Evidence):**
  1. Synchronous single-worker synthesis causes idle supervisor time while waiting for LLM roundtrips.
  2. Running agents inside hermetic Docker containers requires distinct communication protocols than in-memory threads.
  3. Network partitions or daemon crashes halt brittle systems that depend on external message brokers.
- **Warrant:** Dynamic transport degradation from shared memory down to durable SQLite WAL mailboxes ensures agents communicate at the highest possible physical speed without risking fatal communication lockouts when network boundaries are crossed.
- **Backing:** Standard 37 (Determinism), Standard 47 (DarkAgent Comms DSL), and Reactive Streams specifications.
- **Rebuttal & Counter-Constraint:**
  - *Counter:* Multi-transport routers can introduce concurrency race conditions and duplicate messages.
  - *Synthesis:* Every message carries a 16-byte `Causality Token UUID` and deduplication sequence number. Consumers maintain an idempotent processed-set in memory and in the SQLite WAL ledger.

---

## 7. Five-Phase Implementation Breakdown (Milestone 36)

- [ ] **Phase 36.1: Deep Research, Trade-off Matrix & Topology Benchmarking (`docs/research/`)**
- [ ] **Phase 36.2: DarkAgent Communication DSL & Wire Schema Specification (`Standard 47`)**
- [ ] **Phase 36.3: Transport Abstraction Engine & Message Fabric (`src/darkos/control/comms/`)**
- [ ] **Phase 36.4: DarkOS Agent Mesh CLI (`darkos mesh` in `src/darkos/commands/mesh.py`)**
- [ ] **Phase 36.5: Multi-Agent Distributed Verification Suite (`test/test_agent_comms.py`)**
