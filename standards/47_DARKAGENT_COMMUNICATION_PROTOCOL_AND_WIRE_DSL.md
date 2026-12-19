# Standard 47: DarkAgent Inter-Agent Communication Protocol, Wire DSL & Topology-Adaptive Transports

**Status:** RATIFIED  
**Category:** Autonomous AI Agent Swarms & Wire Protocols (Tier 50)  
**Applies to:** Multi-agent swarms, DarkOS runtime, container/VM communication channels, `darkos mesh`.

---

## 1. Context & Purpose
In the Dark Software Factory, swarms of autonomous agents (e.g. LineLead, SafetyOfficer, FloorLead, CodeReviewer, TestEngineer) execute collaborative engineering workflows across diverse spatial boundaries: intra-process threads, containerized sandboxes (`cvm`), isolated virtual machines (KVM), and distributed nodes.

Standard 45 establishes a unified, topology-adaptive Domain-Specific Language (`DarkAgent-DSL`) and transport abstraction layer enabling high-throughput, low-latency, and deterministic message exchange across all boundaries.

---

## 2. Invariants & Requirements

1. **Topology-Adaptive Transport Selection:**
   Agents must dynamically negotiate transports optimizing for spatial and virtualization boundaries:
   - **Tier 0 (Intra-Process / Co-Located):** Atomic shared memory ring buffers, POSIX semaphores/mutexes ($< 1\,\mu\text{s}$ latency).
   - **Tier 1 (Inter-Container / Local Host):** Unix Domain Sockets (UDS) and named pipes (`fifo`) ($< 100\,\mu\text{s}$ latency).
   - **Tier 2 (Durable / Offline-Capable):** File-based mailboxes with POSIX `fcntl` locking in shared `/workspace` or tmpfs.
   - **Tier 3 (Inter-VM / Hypervisor Crossing):** `virtio-vsock` (Zero-configuration socket protocol directly between host and guest VM without network IP stack) or gRPC/Protocol Buffers.
   - **Tier 4 (Distributed / Mesh Messaging):** Multi-protocol message bus bound to `dsfo:DistributedMeshBusRole` and cryptographic Zero-CGO mutual TLS (mTLS) / X.509 PKI authentication bound to `dsfo:CryptographicPKIProviderRole`. `PostOffice` and `mgtls` (along with `bil`, `bilz`, `clif2OntoLogic`, `mad`, `reading-list`, `feed-brain-gh`, and `cvm`) are pluggable, removable reference providers resolved via `SubstrateRegistry` (Inv-Onto-Bind-01).
2. **Formal DarkAgent-DSL Wire Envelope:**
   Every message transmitted between agents must conform to a standardized schema:
   ```json
   {
     "id": "msg_01J7Z8XYZ...",
     "timestamp": "2026-09-15T21:00:00Z",
     "sender": { "agent_id": "line_lead_01", "role": "LineLead", "stratum": 50 },
     "recipient": { "agent_id": "safety_officer_01", "role": "SafetyOfficer" },
     "topology": "container_uds",
     "action": "AUDIT_CODE_DIFF",
     "payload": { ... },
     "causality_token": "token_abc123"
   }
   ```
3. **Epistemic Humility & Toulmin Backing:**
   Inter-agent claim assertions (e.g., test pass, security clearance) must include empirical execution evidence.
4. **Failure Isolation & Deadlock Prevention:**
   All inter-agent communication channels must enforce strict non-blocking timeouts with dual-tier timeout process killing and fallback queues.
5. **Ontological Role Indirection (`Inv-Onto-Bind-01`):**
   Distributed mesh messaging and cryptographic transport security requirements are normatively bound to `dsfo:DistributedMeshBusRole` and `dsfo:CryptographicPKIProviderRole`. Concrete implementations (`PostOffice`, `mgtls`) are pluggable, removable reference providers resolved via `SubstrateRegistry`. Consumer bridges (`mesh/mesh_postoffice.py`, `mesh/mgtls_pki.py`) never hardcode repository paths or names.
6. **Authenticated, Replay-Protected Tier 4 Envelopes:**
   Tier 4 envelopes MUST be signed by the single canonical signer (`mesh/postoffice_signing.py`, HMAC-SHA256 over `"event\0" + payload`) and MUST carry a timestamp and nonce inside the signed body. Receivers MUST reject unsigned, wrong-kid, tampered, stale (outside the replay window) and replayed envelopes, and MUST NOT fall back to an alternative verifier on error. Non-loopback transmission without mTLS MUST be refused unless the operator opts in (`DARKOS_ALLOW_PLAINTEXT_POSTOFFICE=1`).

---

## 3. Topology Optimization Matrix

| Boundary | Optimal Transport | Secondary Fallback | Latency Target | Serialization |
|:---|:---|:---|:---:|:---|
| **Intra-Process** | POSIX Shared Memory / Semaphores | In-Memory Queue | $< 1\,\mu\text{s}$ | Zero-Copy |
| **Container $\longleftrightarrow$ Container** | Unix Domain Socket (UDS) | Named Pipes / Shared File | $< 100\,\mu\text{s}$ | MsgPack / JSON |
| **Host $\longleftrightarrow$ CVM / KVM** | `virtio-vsock` | gRPC over Bridge | $< 500\,\mu\text{s}$ | Protobuf / FlatBuffers |
| **Distributed / Cloud** | gRPC / QUIC Datagrams | HTTP/2 REST + SSE | $< 5\,\text{ms}$ | Protobuf |

---

## 4. Verification & Validation
- **Command:** `pytest test/test_agent_comms.py`
- **CLI Gate:** `darkos mesh status`
