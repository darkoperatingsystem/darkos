# 10. Security and trust boundaries

[← Architecture index](README.md) · Reporting a vulnerability: see [`SECURITY.md`](../../SECURITY.md)

![Trust boundaries](../diagrams/architecture/06_trust_boundaries.svg)

## Threat model in one paragraph

DarkOS runs code written by a language model, on a machine that holds the user's source, credentials and network. The model is **untrusted**: it may be wrong, may be steered by text in the repository it reads (prompt injection), and may try to make a failing check pass by editing the check. The user, the host, the container runtime and the DarkOS code itself are **trusted**. The design assumes a model that makes mistakes and takes shortcuts; it does not claim to stop a determined attacker who already has code execution on the host.

## Boundaries and what enforces them

| Boundary | Enforced by | Strength |
|---|---|---|
| Generated code vs the host | Container executor: no network, read-only root, no new privileges, memory/CPU/pid limits, mount-safety checks (page 5) | **Enforced** by the container runtime. Only as strong as the runtime |
| Worker vs files it does not own | Filtered writes: owned files only, symlink and traversal rejected (page 2) | **Enforced** in DarkOS code before any write |
| Worker vs the tests and gates that judge it | Test lock and gate lock, verified around every wave; reset on mismatch (pages 2, 7) | **Enforced** during a run. Key is ephemeral, see below |
| Plan vs the original intent | Intent anchor, red-thread ledger, trajectory sentinel (page 3) | **Tamper-evident**, opt-in |
| Agent vs `main` | Only `darkos approve` merges; self-mod audit and signed CI receipt where required (page 7) | Strong if the CI user is a separate OS account; otherwise the human review is the control |
| Operator input (steers) vs safety rules | Steering is data: bounded, scrubbed, and applied only through the same validated paths (page 6) | **Enforced** by the deterministic layers, not by the prompt |
| Local clients vs the daemon | Socket `0600`, `SO_PEERCRED`, loopback-only health, 16 MB frame cap (page 8) | Local user separation |
| Secrets vs logs | `strip_secrets` and `_scrub` on run files, LLM transcripts and reports | Best effort (pattern based) |

## Tripwires, not boundaries

Some controls make mistakes visible but would not stop a determined bypass. Do not count them as security:

- `control/safety.py`: regex denylist of destructive commands. By its own description, "a tripwire, NOT a security boundary".
- `command_policy`: a program allowlist plus a pytest option denylist. It narrows what a mistaken model can launch; it does not contain what an allowed program does. The container does that.
- The "binding guidance" block in prompts (`SteeredClient`): it asks the model to respect safety rules; the rules are enforced elsewhere.
- Ambiguity and trajectory scores: heuristics that decide whether to proceed, not proofs.

## Known limits (stated, not hidden)

1. **`subprocess` executor is not isolated.** If you choose it, or set `DARKOS_ALLOW_HOST_EXEC=1`, generated code runs as you.
2. **The release signature proves integrity, not authorship.** `artifacts/release.sig` uses a per-run Ed25519 key embedded in the file.
3. **The pipeline's gate lock is per-process.** Its HMAC key is generated in memory and the manifest is not saved unless you run `darkos evolve lock --output`. It protects against a worker, not against someone who controls the DarkOS process.
4. **Receipts need OS separation.** Without a separate CI user and a signers file the agent cannot edit, a receipt adds no protection.
5. **Language-profile entry points are in-process trust.** Installing a profile package runs its code with your privileges.
6. **The red-thread ledger is tamper-evident, not tamper-proof**, unless the tip hash or HMAC key is held outside the repository.
7. **The model's output is sent to the model's provider.** Prompts include your spec and source excerpts. Use a provider you trust with that content; secrets are redacted in DarkOS's own logs, not in what the provider receives from the files you include.
8. **The mock SMT path marks a spec verified without a proof** when the verifier is unavailable and `allow_mock_smt` is set. It is for tests and demos.
9. **Container escape and supply-chain compromise of images or dependencies** are outside the model. `darkos sbom`, `sign` and `provenance` produce artifacts that help you audit them; they do not prevent them.
10. **Operator defaults:** the Kubernetes operator health server binds `0.0.0.0` by default and command execution is off; restrict access with network policy.

## Supply chain

`supplychain/` generates CycloneDX SBOMs, signs artifacts with cosign, and produces SLSA provenance attestations (`darkos sbom`, `sign`, `verify-image`, `provenance`). The release packager writes an SBOM for every shipped branch. The project's own dependencies are pinned by `uv.lock` and installed with `uv sync --locked` in CI.

## Reporting

See [`SECURITY.md`](../../SECURITY.md) for the disclosure process and supported versions.
