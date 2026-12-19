# Standard 27: Universal Resource Naming (URN) & Global Skill Installation 🌐🏷️

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 10 (Foundational Infrastructure)  
**Applicability:** All Repositories, Cross-Repo Bindings, Skill Deployments, Containers, and URI Schemes  
**Related Standards:** [Standard 10 (Central Skills)](./10_CENTRAL_SKILLS_AND_UTILITY_LAYER.md), [Standard 19 (Triadic Symbiosis)](./20_TRIADIC_ECOSYSTEM_SYMBIOSIS.md), [Standard 20 (Relative Pathing)](./22_STRICT_RELATIVE_PATHING_AND_PORTABILITY.md), [Standard 24 (Operational Bootstrap)](./26_OPERATIONAL_BOOTSTRAP_AND_CLOSED_LOOP_HOOKBACK.md)

---

## 🏛️ Foundational Axiom
> **"Relative links and no hardcoded cross-repo links where possible. Linking skills to the filesystem is acceptable for local iteration, but global installation of skills is strictly preferred. The ecosystem requires a unified, system-wide naming system operating consistently across local filesystems, container boundaries, multiple hosts, and GitHub remotes."**

Hardcoding fragile cross-repository directory paths (e.g. `../../meta/feed-brain-gh`) introduces brittle topological assumptions that collapse when repositories move across directories, execute inside containerized runners, deploy to cloud swarms, or target disparate git hosts.

---

## 1. The Universal Factory Naming System (DarkOS URI & URN)

To eliminate hardcoded filesystem assumptions across diverse substrates, all ecosystem entities must be addressable via the **DarkOS Universal Resource Identifier (URI)** specification.

```mermaid
flowchart TD
    URI["Universal URI: darkos://meta/feed-brain-gh/graphs/lattice.db"]
    
    RESOLVER{"DarkOS URI Resolver\n(darkos.uri.resolve)"}
    URI --> RESOLVER
    
    RESOLVER -->|Substrate: Local Workstation| FS["Filesystem: ~/src/knowledge-graph/graphs/lattice.db"]
    RESOLVER -->|Substrate: OCI / Docker Container| CONT["Container Mount: /factory/meta/feed-brain-gh/graphs/lattice.db"]
    RESOLVER -->|Substrate: Distributed Multi-System| NET["Cluster DNS: http://feed-brain.darkos.internal/graphs/lattice.db"]
    RESOLVER -->|Substrate: Remote Source Git| GH["Git Remote: https://git.example.com/org/knowledge-graph/graphs/lattice.db"]
```

### 1.1 Canonical URI Syntax

```
darkos://<authority-or-namespace>/<repository>[/<relative-path>[#<anchor-or-symbol>]]
```

| Component | Definition | Example |
| :--- | :--- | :--- |
| **Scheme** | `darkos` (or canonical URN prefix `urn:darkfactory:`) | `darkos://` |
| **Namespace** | Logical grouping / organization domain (`grok`, `meta`, `fleet`) | `meta` |
| **Repository** | Canonical repository slug | `feed-brain-gh` |
| **Relative Path** | Path within target repository root | `/graphs/lattice.db` |
| **Symbol Fragment**| Specific code symbol, markdown anchor, or block ID | `#collective-harmony` |

### 1.2 Canonical Examples

- **Sensory Knowledge Graph:** `darkos://meta/feed-brain-gh/graphs/lattice.db`
- **Motor Injection Engine:** `darkos://meta/seed-brain-gh`
- **Constitutional Standards:** `darkos://grok/factory_instructions/standards/25`
- **Agent Skill Vault:** `darkos://grok/central_skills/skills/darkseed`
- **GitHub Remotes:** `gh:bsommers/feed-brain-gh` $\leftrightarrow$ `darkos://meta/feed-brain-gh`

---

## 2. Dynamic Substrate Resolution

The DarkOS Resolver translates abstract `darkos://` URIs dynamically depending on the active execution context:

| Context Substrate | Environment Variable / Detection | Resolution Target |
| :--- | :--- | :--- |
| **Local Filesystem** | `DARKOS_ROOT` / Auto-Discovery | `$HOME/src/<namespace>/<repo>/<path>` |
| **Container Sandbox**| `CONTAINER_ID` / `/.dockerenv` | `/factory/<namespace>/<repo>/<path>` |
| **CI/CD Pipeline** | `GITHUB_WORKSPACE` / `CI=true` | `$GITHUB_WORKSPACE/<path>` |
| **Distributed Swarm** | `DARKOS_CLUSTER_ENDPOINT` | `https://api.darkos.internal/<namespace>/<repo>` |
| **Remote Git Origin**| `git remote get-url origin` | `https://github.com/<owner>/<repo>` |

---

## 3. Skill Deployment: Local Linking vs. Global Installation

### 3.1 The Symlink Anti-Pattern & Constraints
- **Permitted Scope:** Symlinking (`ln -sfn`) is permitted *only* for temporary scratch debugging on developer workstations.
- **Fragility Risk:** Filesystem symlinks break inside isolated subagent sandboxes, chroots, and ephemeral containers lacking access to the host parent tree.

### 3.2 Global Skill Installation (Mandatory Production Model)
All agent skills must be installed into recognized global discovery locations:
1. **User-Level Global Discovery (Local Workstations):**
   ```
   ~/.gemini/config/skills/<skill-name>/
   ```
2. **System-Level Global Discovery (Containers & Swarm Hosts):**
   ```
   /usr/local/share/darkos/skills/<skill-name>/
   /opt/darkos/skills/<skill-name>/
   ```
3. **Automated Synchronization:**
   The `darkos harvest` and `darkos hookback` commands automatically discover local repository skills, consolidate them into `central_skills`, and register them into the global discovery path:
   ```bash
   darkos harvest --install-global
   ```

---

## 4. Cross-Repository Decoupling Rules

1. **Zero Hardcoded Cross-Repo Filesystem Paths:**
   Never write `/home/...` or hardcode `../../../<other-repo>` in versioned code or documentation.
2. **Use Universal URIs in Declarations:**
   In configuration files (`planning/factory.config.json`), declare dependencies using canonical URIs:
   ```json
   {
     "system_harmony": {
       "factory_instructions": "darkos://grok/factory_instructions",
       "seed_brain": "darkos://meta/seed-brain-gh",
       "feed_brain": "darkos://meta/feed-brain-gh",
       "central_skills": "darkos://grok/central_skills"
     }
   }
   ```
3. **Transparent Resolver:**
   At runtime, tools query `darkos.uri.resolve(uri)` to get the concrete local path without hardcoding.

---

## 5. Automated Verification & Compliance

`scripts/verify_factory_compliance.sh` verifies:
- [ ] Zero hardcoded cross-repo absolute paths.
- [ ] Global skills discovery directory is populated and valid.
- [ ] `planning/factory.config.json` uses valid relative paths or `darkos://` URIs.
