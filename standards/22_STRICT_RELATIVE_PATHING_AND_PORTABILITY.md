# Standard 22: Strict Relative Pathing & Ecosystem Portability 📍📂

**Status:** MANDATORY  
**Lattice Tier:** Tier 0 (Constitutional Architecture) / Tier 10 (Foundational Infrastructure)  
**Applicability:** All Repositories, Documentation, Scripts, Configs, Markdown Links  
**Reference Scripts:** [`scripts/verify_factory_compliance.sh`](../scripts/verify_factory_compliance.sh)

---

## 🏛️ Foundational Axiom
> **"Never commit absolute filesystem paths. All references, links, scripts, and configurations must be relative or environment-parameterized to guarantee absolute portability across developer workstations, CI/CD runners, and containerized swarms."**

Hardcoding absolute paths (e.g., `/home/<user>/...`, `/Users/username/...`, `C:\...`) causes severe fragility:
1. Breaks builds when cloned on other machines or in CI environments.
2. Breaks containerization and cloud orchestration.
3. Leaks local username and filesystem topology into version control.
4. Prevents relocating repositories within workspace directories.

---

## 1. Pathing Rules & Standards

### 1.1 Intra-Repository Links (Markdown & Documentation)
All markdown links pointing to other files within the same repository **must strictly use relative paths**:
- ✅ **Correct:** `[Standard 01](./01_SPEC_DRIVEN_DEVELOPMENT.md)`
- ✅ **Correct:** `[Replay Playbook](../docs/superpowers/REPLAY_PLAYBOOK.md)`
- ❌ **Forbidden:** `[Standard 01](/home/user/standards/01_SPEC_DRIVEN_DEVELOPMENT.md)` (Hardcoded absolute path)

### 1.2 Cross-Repository References
When referring to sibling ecosystem repositories:
- Use workspace-relative paths: `../feed-brain-gh`, `../seed-brain-gh`, `../central_skills`.
- Or use environment variables with fallback defaults in shell/python scripts:
  ```bash
  FEED_BRAIN_DIR="${FEED_BRAIN_DIR:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../../meta/feed-brain-gh" 2>/dev/null && pwd || echo "${HOME}/src/meta/feed-brain-gh")}"
  ```

### 1.3 Shell Scripts & Shebang Invariants
- Use `#!/usr/bin/env bash` and `#!/usr/bin/env python3` instead of hardcoded paths like `#!/bin/bash` or `#!/usr/local/bin/python3`.
- Dynamically resolve script directories relative to the executing script:
  ```bash
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
  ```

---

## 2. Automated Compliance Auditing

The compliance script (`scripts/verify_factory_compliance.sh`) statically scans repositories to detect and reject hardcoded absolute home paths:
```bash
# Audits for hardcoded home directory paths in committed files
grep -rnE "(/home/[a-zA-Z0-9_\-]+|/Users/[a-zA-Z0-9_\-]+)" \
  --exclude-dir={.git,.venv,venv,node_modules,dist,build,__pycache__} \
  --exclude="*.log" .
```
Any detected hardcoded absolute path fails pre-commit verification.
