# Standard 45: Continuous Capability Manifest & Machine-Processable Registry

## 1. Context & Motivation
In autonomous software factories and heterogeneous multi-agent swarms, external orchestrators, CI pipelines, and peer agents must instantly determine what a repository is capable of doing without parsing thousands of lines of documentation or trial-and-error execution.

Questions such as:
- *Can this project build a working Docker image?*
- *Can this project build a bootable ISO appliance?*
- *Can this project execute inside an isolated CVM sandbox?*
- *What CLI subcommands, APIs, and verification test commands exist?*

must be answerable programmatically in under 5 seconds with line-level detail.

Standard 43 establishes the **Continuous Capability Manifest & Machine-Processable Registry**:
1. Every factory repository must maintain an indexed, line-level functional capability registry in both human-readable format (`docs/CAPABILITIES.md`) and machine-processable JSON format (`docs/capabilities.json`).
2. Whenever capabilities are added, modified, verified, or deprecated, this manifest must be updated synchronously within the same commit.
3. DarkOS provides the `darkos capabilities` CLI interface and `CapabilityRegistry` API to allow instant programmatic assimilation and querying.

---

## 2. Foundational Invariants

### Inv-CAP-01: Dual Human & Machine-Processable Twin
Every repository must maintain:
- `docs/capabilities.json` (canonical JSON manifest adhering to standard JSON Schema; root symlink `capabilities.json`).
- `docs/CAPABILITIES.md` (canonical human-readable markdown catalog; root symlink `CAPABILITIES.md`).

### Inv-CAP-02: Granular Line-Level Detail Schema
Each registered capability record must contain:
- `id`: Globally unique identifier (e.g. `CAP-IMAGE-DOCKER`, `CAP-EXEC-CVM`).
- `name`: Descriptive title.
- `category`: Functional domain (e.g. *Appliances & Virtualization*, *Autonomous Swarms & Execution*).
- `status`: Lifecycle state (`OPERATIONAL`, `BETA`, `PLANNED`, `DEPRECATED`).
- `description`: Precise statement of functional capability.
- `entrypoints`: Exact operational CLI flags, Python APIs, and shell scripts.
- `inputs`: Requisite files, arguments, or environment variables.
- `outputs`: Resulting artifacts, images, or telemetry.
- `verification_command`: Verifiable terminal test command proving operational status.
- `tags`: Indexed search keywords for fuzzy discovery.

### Inv-CAP-03: Sub-5-Second Programmatic Assimilation
Agents and external tools must be capable of querying capabilities without reading repository source code:
```bash
# Full JSON export
darkos capabilities --json

# Fuzzy keyword search
darkos capabilities --query docker

# Filter by category
darkos capabilities --category "Appliances & Virtualization"
```

### Inv-CAP-04: Synchronous Pre-Commit Evolution
Whenever a new CLI command, executor, builder, or compiler is implemented or altered in `src/`, `docker/`, or `scripts/`, `docs/capabilities.json` and `docs/CAPABILITIES.md` must be updated within the same commit delta. Pre-commit hooks verify manifest presence and syntax validity.

---

## 3. Standard Capability JSON Schema

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "version": "1.0.0",
  "project_name": "Project Name",
  "repository": "org/repo",
  "last_updated": "YYYY-MM-DDTHH:MM:SSZ",
  "quick_answers": {
    "can_create_working_docker_image": {
      "supported": true,
      "capability_id": "CAP-IMAGE-DOCKER",
      "command": "darkos image build",
      "details": "..."
    }
  },
  "capabilities": [
    {
      "id": "CAP-XXX-YYY",
      "name": "Capability Name",
      "category": "Category",
      "status": "OPERATIONAL",
      "description": "...",
      "entrypoints": {
        "cli": "command string",
        "api": "python.module.path"
      },
      "inputs": ["..."],
      "outputs": ["..."],
      "verification_command": "pytest test/...",
      "tags": ["keyword1", "keyword2"]
    }
  ]
}
```
