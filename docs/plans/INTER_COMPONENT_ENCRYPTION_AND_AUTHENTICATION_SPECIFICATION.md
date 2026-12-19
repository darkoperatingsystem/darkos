# Architecture Specification: Zero-Trust Inter-Component Encryption & Mutual Authentication (`CAP-CRYPTO-MESH`)

**Author:** Dark Software Factory Swarm  
**Status:** DRAFT / PROPOSED (Milestone 49 Target)  
**Classification:** Core Security & Inter-Agent Mesh (Tier 50 / Standard 47 / Standard 50)  
**Target Capabilities:** `CAP-CRYPTO-MESH` (Zero-Trust Inter-Component Mutual Authentication & AEAD Envelope Encryption)

---

## 1. Executive Summary & Problem Statement

Autonomous multi-agent swarms in the Dark Software Factory (`LineLead`, `FloorLead`, `SafetyOfficer`, `CodeReviewer`, `TestEngineer`, `CVMExecutor`) exchange mission-critical telemetry, code mutations, execution intents, and control directives across a variety of spatial topologies:
- **Intra-host shared memory**
- **Unix Domain Sockets (UDS)** (`/tmp/.darkos-mesh.sock`)
- **Localhost TCP bridges** (`127.0.0.1:42220`)
- **Durable file mailboxes** (`/tmp/.darkos-mailboxes/{target_id}.box`)
- **Microservice HTTP/gRPC daemons** (e.g. `ontofire-sidecar` on `0.0.0.0:8080`)
- **Cross-VM hypervisor boundaries** (`virtio-vsock`)

### Current State Audit (Milestone 47 / 48 Baseline):
1. **Encryption Status: ZERO (0%).**
   Payloads inside `DAWPFrame` (`self.payload`), HTTP sidecars, and mailbox files are transmitted and stored in plain, unencrypted bytes. Any compromised co-located process, container with volume mount access, or loopback sniffer can eavesdrop on source code diffs, prompts, and tokens.
2. **Authentication Status: PRIMITIVE / PARTIAL.**
   `DAWPFrame` specifies a 32-byte HMAC-SHA256 signature field, but:
   - It relies on a single static symmetric pre-shared secret across all swarms.
   - It is not wired or enforced by default in `DarkMeshRouter.route_message`.
   - There is no public-key identity (e.g. Ed25519) per agent or node.
   - There is no handshake, no identity attestation, no forward secrecy, and no mutual component verification.
   - Sidecars and HTTP daemons operate completely unauthenticated.

### Strategic Objective:
Construct a native, zero-dependency, bare-metal **Zero-Trust Cryptographic Mesh** providing:
1. Sovereign asymmetric public key identity for every node, agent, and sidecar.
2. End-to-end Authenticated Encryption with Associated Data (AEAD) using **ChaCha20-Poly1305**.
3. Mutual Component Authentication (mCA) with ephemeral session keys via **X25519 ECDH / Noise Protocol** handshake.
4. Cryptographically attenuated capability tokens (PASETO v4 / Macaroons) enforcing stratum-based least privilege.

---

## 2. Threat Model & Security Invariants

| Threat | Description | Attack Vector | Zero-Trust Mitigation |
| :--- | :--- | :--- | :--- |
| **T1: Passive Eavesdropping** | Unauthorized entity inspects code diffs or secrets in transit | Snooping on UDS socket, loopback TCP, or mailbox files | **AEAD Envelope Encryption:** All payload and Toulmin evidence bytes are encrypted via ChaCha20-Poly1305 with unique 96-bit nonces. |
| **T2: Active Man-in-the-Middle (MitM) & Tampering** | Attacker intercepts and modifies agent instructions or reports | Injecting modified frames into UDS socket or mailbox file | **Poly1305 MAC & Frame Integrity:** Any bit-flip in header or ciphertext triggers immediate decryption failure and frame drop. |
| **T3: Replay Attacks** | Stale valid frames replayed to re-execute destructive actions | Capturing signed packets and re-transmitting to socket | **Monotonic Epoch Counters & Nonce Windows:** Frame timestamps ($\le 5$s drift) combined with sliding-window causality token ring buffers and monotonic sequence numbers. |
| **T4: Impersonation & Lateral Privilege Escalation** | Subordinate test worker impersonates SafetyOfficer to bypass gates | Spoofing `source_id` in unauthenticated packet header | **Asymmetric Ed25519 Identity:** Frames must be signed by the sender's private identity key; receivers verify against the sender's Component Identity Document (CID). |
| **T5: Unauthenticated Sidecar Invocation** | Untrusted entity sends lateral repair commands to `ontofire-sidecar` | Direct HTTP POST to port 8080 | **Mutual TLS (mTLS) & PASETO Tokens:** Sidecar rejects any request lacking a valid client certificate or Ed25519-signed PASETO bearer token. |

---

## 3. Cryptographic Architecture

```mermaid
flowchart TD
    subgraph CPKI["Component PKI & Identity Layer"]
        A["Genesis Root Authority (Ed25519)"] --> B["Component Identity Document (CID)"]
        B --> C["Agent Signing Key (Ed25519)"]
        B --> D["Agent Key Exchange (X25519)"]
    end

    subgraph DAWP2["DAWP-2 Encrypted Wire Frame"]
        E["Unencrypted Header (Routing & Telemetry)"]
        F["X25519 Ephemeral Key (ECDH)"]
        G["96-bit Monotonic Nonce"]
        H["ChaCha20-Poly1305 Ciphertext (Payload + Toulmin Evidence)"]
        I["Poly1305 128-bit Authentication Tag"]
        J["Ed25519 Sender Signature"]
    end

    subgraph Handshake["Mutual Authentication Handshake"]
        K["Client Hello (Ephemeral X25519 + Timestamp)"] --> L["Server Challenge (Signed Nonce + Server CID)"]
        L --> M["Client Response (Signed Nonce + Client CID)"]
        M --> N["Derived Shared Session Secret (AEAD Established)"]
    end
```

### 3.1 Component Identity Document (`CID`)
Every sovereign component (Agent, Daemon, Node, Virtual Machine) generates an ephemeral or persistent sovereign identity:
```json
{
  "$schema": "https://darkos.org/schemas/crypto/cid-v1.json",
  "component_id": "urn:uuid:7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "name": "SafetyOfficer-01",
  "domain": "autonomous-ai",
  "stratum": 50,
  "signing_public_key": "ed25519:3b6a27bc...",
  "exchange_public_key": "x25519:8f912de4...",
  "issued_at": "2026-09-19T07:00:00Z",
  "expires_at": "2026-09-20T07:00:00Z",
  "capabilities": ["AUDIT_CODE_DIFF", "VETO_LATERAL_WRITE"],
  "issuer_signature": "ed25519:a1f0c4..."
}
```

### 3.2 DAWP-2 Encrypted Wire Packet Format
The DarkAgent Binary Wire Packet (DAWP-1) is upgraded to **DAWP-2**:

| Field Offset | Size | Type | Description |
| :--- | :--- | :--- | :--- |
| `0..4` | 4 bytes | Magic Bytes | `b"DAW2"` |
| `4..6` | 2 bytes | UInt16 | Protocol Version (`2`) |
| `6..8` | 2 bytes | UInt16 | Encryption Flags (`0x0001` = ChaCha20-Poly1305, `0x0002` = Compressed) |
| `8..16` | 8 bytes | UInt64 | Timestamp Microseconds (`ts_us`) |
| `16..24` | 8 bytes | UInt64 | Monotonic Frame Sequence Counter |
| `24..25` | 1 byte | UInt8 | Priority (`0..255`) |
| `25..41` | 16 bytes | UUID | Causality Token |
| `41..57` | 16 bytes | UUID | Source Component UUID |
| `57..73` | 16 bytes | UUID | Target Component UUID |
| `73..105` | 32 bytes | Bytes | Sender Ephemeral X25519 Public Key |
| `105..117` | 12 bytes | Bytes | AEAD 96-bit Nonce |
| `117..119` | 2 bytes | UInt16 | Topic String Length ($L_{topic}$) |
| `119..119+L` | $L$ bytes | UTF-8 | Routing Topic String |
| `Offset..+4` | 4 bytes | UInt32 | Ciphertext Payload Length ($L_{cipher}$) |
| `Offset..+L` | $L_{cipher}$ | Bytes | Encrypted Payload + Toulmin Backing Evidence |
| `Offset..+16`| 16 bytes | Bytes | Poly1305 Authentication Tag |
| `Offset..+64`| 64 bytes | Bytes | Ed25519 Sender Signature over entire packet |

---

## 4. Milestone 49 Phase Breakdown

### Phase 49.1: Component PKI & Cryptographic Identity Engine
- Implement `darkos.crypto.identity` and `crates/darkos-crypto`:
  - Ed25519 keypair generation, storage, and zeroization in memory.
  - X25519 Diffie-Hellman key exchange module.
  - Component Identity Document (`CID`) serialization, verification, and local keystore (`~/.darkos/identities/`).
- CLI Integration: `darkos crypto init`, `darkos crypto id`, `darkos crypto verify`.

### Phase 49.2: DAWP-2 Encrypted Binary Wire Frame & AEAD Payload Cipher
- Implement `DAWP2Frame` in `src/darkos/control/mesh_frame.py` and Rust equivalent:
  - ChaCha20-Poly1305 encryption of payload and Toulmin evidence.
  - Associated Authenticated Data (AAD) covering unencrypted routing headers.
  - Ephemeral session key derivation using HKDF-SHA256 over X25519 shared secrets.
- Unit and property tests verifying zero-leakage of plaintext payload in raw frame bytes.

### Phase 49.3: Mutual Authentication Handshake & Sovereign Mesh Attestation
- Implement `MutualAuthHandshake` in `src/darkos/control/mesh.py`:
  - 2-message authenticated key exchange over UDS and TCP before frame streaming.
  - Sovereign node attestation: verifying peer CIDs against the local Genesis trust anchor.
  - Anti-replay ring buffer and sequence tracking.
  - Automatic fallback or fail-fast termination on authentication failure.

### Phase 49.4: Sidecar & Microservice mTLS / PASETO Authentication Gateway
- Secure `ontofire-sidecar` and HTTP daemons:
  - Add native TLS/mTLS support using `rustls`.
  - Implement PASETO (Platform-Agnostic Security Tokens) v4.local and v4.public for stateless bearer authentication.
  - CLI commands: `darkos sidecar start --tls --require-auth`, `darkos crypto token mint`.

### Phase 49.5: End-to-End Multi-Node Swarm Verification Suite
- Comprehensive security test harness in `test/test_mesh_crypto.py`:
  - Eavesdropping test: assert payload in transit across UDS/TCP/Mailbox cannot be read without private key.
  - Tampering test: assert modified ciphertext or header triggers Poly1305 MAC failure.
  - Replay test: assert duplicate or expired nonce frames are dropped.
  - Impersonation test: assert frames signed with invalid Ed25519 keys are rejected with security audit alerts.
- Factory compliance audit and capability promotion to `OPERATIONAL`.

---

## 5. Architectural Invariants

1. **Inv-CRYPTO-01 (Zero Plaintext Transits):** No inter-agent or inter-component message payload may traverse UDS, TCP, or disk mailbox without ChaCha20-Poly1305 or AES-256-GCM AEAD encryption.
2. **Inv-CRYPTO-02 (Asymmetric Proof of Origin):** Every message frame must carry an unforgeable Ed25519 signature traceable to a valid Component Identity Document.
3. **Inv-CRYPTO-03 (Replay Immunity):** Frames older than 5 seconds or bearing already-seen causality tokens / sequence numbers must be rejected unconditionally.
4. **Inv-CRYPTO-04 (Hermetic Cryptography):** Cryptographic operations must use standard pure algorithms (RFC 8439, RFC 8032) without external runtime daemons or cloud dependencies.
