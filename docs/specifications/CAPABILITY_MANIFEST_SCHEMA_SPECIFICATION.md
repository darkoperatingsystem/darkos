# DarkOS Standardized Capability Manifest Schema Specification (v2.0)

**Status:** RATIFIED SPECIFICATION  
**Applies to:** Standard 43, Standard 46, Tenet 45, Tenet 46, `CapabilityRegistry`, and `darkos capabilities`.  
**Schema URI:** `https://darkos.dev/schemas/v2/capability-manifest.json`

---

## 1. Architectural Motivation & Research Analysis
Autonomous agentic factories require machine-processable capability definitions for automated tool discovery, feature mapping, task routing, and recursive introspection.

A review of existing industry standards reveals key insights:
- **OpenAPI 3.1 / AsyncAPI:** Strong for HTTP REST / message brokers, but lacks file-level, CLI, and process-level execution semantics.
- **Backstage Software Catalog Entity Schema:** Effective for high-level software catalogs (`spec.type`, `spec.lifecycle`), but lacks line-level executable verification commands and sub-5ms lightweight local file representation.
- **CycloneDX / SPDX SBOM:** Optimized for package dependency vulnerability tracking, but not for executable behavioral contracts.
- **W3C DID / Verifiable Credentials:** Suitable for identity, but excessively complex for local repository introspection.

Therefore, **DarkOS Capability Schema v2.0** synthesizes the best aspects of these standards into a streamlined, high-density JSON schema optimized for $< 5\,\text{ms}$ ingestion by autonomous AI agents and CLI tools.

---

## 2. Core Schema Structure

Every Dark Software Factory repository must provide `docs/capabilities.json` conforming to this schema:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "version": "2.0.0",
  "project_name": "Dark Software Factory OS (DarkOS)",
  "repository": "darkoperatingsystem/darkos",
  "poset_stratum": {
    "tier": 10,
    "name": "Infrastructure & Utility"
  },
  "hierarchy": {
    "parent_node": null,
    "subordinates": [
      "seed-brain-gh",
      "feed-brain-gh",
      "central_skills"
    ]
  },
  "last_updated": "2026-09-15T21:00:00Z",
  "summary": {
    "total_capabilities": 19,
    "operational": 18,
    "beta": 0,
    "planned": 1,
    "categories": [
      "Appliances & Virtualization",
      "Autonomous Swarms & Execution",
      "Fleet Orchestration & Seeding",
      "Quality Gates & Verification",
      "Introspection & Metrics",
      "Domain Languages & Compilers",
      "Documentation & Reporting"
    ]
  },
  "quick_answers": {
    "<inquiry_key>": {
      "supported": true,
      "capability_id": "CAP-...",
      "command": "...",
      "script": "...",
      "details": "..."
    }
  },
  "capabilities": [
    {
      "id": "CAP-IMAGE-DOCKER",
      "name": "Hermetic CVM Docker Container Image Builder",
      "category": "Appliances & Virtualization",
      "status": "OPERATIONAL",
      "description": "Builds reproducible, hermetic Docker/OCI container appliances...",
      "entrypoints": {
        "cli": "darkos image build ...",
        "api": "darkos.control.image.CVMImageBuilder.build_image",
        "script": "scripts/build_cvm_image.sh"
      },
      "inputs": ["docker/Dockerfile.cvm"],
      "outputs": ["Docker Image"],
      "verification_command": "pytest test/test_image_iso_builder.py -k test_cvm_image_builder",
      "tags": ["docker", "container", "cvm"],
      "dependencies": []
    }
  ]
}
```

---

## 3. Subordinate Self-Improvement Protocol

When `darkos capabilities --sync-subordinates` (or a capability query) is executed:
1. **Discovery:** Scans filesystem for subordinate repositories defined in `planning/factory.config.json` or discovered via `poset` hierarchy.
2. **Inspection:** Checks for presence and schema validity of `docs/capabilities.json`.
3. **Synthesis & Upgrade:** If missing or stale, analyzes the subordinate AST, entrypoints, and test suites, generating or updating its `docs/capabilities.json` and human-readable `docs/CAPABILITIES.md`.
4. **Upstream Ingestion:** Aggregates subordinate capabilities into the parent node's global capability index, providing instant omnidirectional discoverability.
