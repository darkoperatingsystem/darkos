# Standard 12: Incidental Tooling Preservation & Process Archaeology

## 🏛️ Overview

In an autonomous Dark Software Factory, engineering sessions frequently produce **incidental tooling** — ad-hoc parsers, diagnostic telemetry probes, data migration shims, fuzzing spikes, graphic generators, and isolated reproduction harnesses.

While incidental tooling may not be prime material or primary deliverables for the core product, **it is strictly preserved rather than discarded**. Tooling constructed in-step with milestone plans and debugging sessions provides invaluable forensic insight into the development process, illuminates historic domain edge cases, and provides rich material for future system archaeology, post-mortems, and retrospection.

---

## 1. The Incidental Tooling Taxonomy

| Tool Category | Example Artifacts | Preservation Location |
| :--- | :--- | :--- |
| **Diagnostic & Telemetry Probes** | Trace analyzers, latency profilers, live metric inspectors | `scripts/incidental/` or `tools/probes/` |
| **Generators & Synthesizers** | SVG/ICO transformers, DOS ANSI builders (`generate_dos_logo.py`), mock data seeds | `scripts/incidental/` or `tools/generators/` |
| **Migration & Shim Utilities** | Schema version translators, AST JSON reformatters, format shims | `tools/migrators/` or `scripts/incidental/` |
| **Fuzzing & Reproduction Spikes** | Standalone crash reproduction harnesses, property spikes | `test/fixtures/spikes/` or `tools/spikes/` |
| **Plan-Specific Scratch Tooling** | Intermediate validators created during plan execution | `.planning/tooling/` or `.planning/plans/tooling/` |

---

## 2. Mandatory Archaeology Metadata Header

Every incidental tool committed to the repository must begin with a standardized archaeology header:

```python
#!/usr/bin/env python3
# ==============================================================================
# INCIDENTAL TOOLING RECORD
# ==============================================================================
# Tool Name:           <Name of Tool>
# Date Synthesized:    YYYY-MM-DD
# Triggering Context:  .planning/plans/YYYY-MM-DD-<name>.md (or Bug #123)
# Synthesizing Agent:  <Agent Name / Swarm ID / Human Pair>
# Purpose:             <Why this tool was built in-step with the engineering plan>
# Usage:               <Exact command line execution pattern>
# Archaeology Value:   <Forensic domain insights, assumptions, or failure modes documented>
# ==============================================================================
```

---

## 3. Preservation Invariants

1. **Zero-Deletion Policy:** Never delete, discard, or overwrite incidental tooling created during an active phase unless strictly superseded.
2. **Synchronous Commit:** Incidental tooling must be committed to git in the same commit or workstream as the plan tasks that triggered its creation.
3. **Replay Playbook Cataloging:** All incidental tools are cataloged in `docs/superpowers/REPLAY_PLAYBOOK.md` under `🛠️ Incidental Tooling & Diagnostic Catalog`.
4. **Self-Documenting Execution:** Even simple one-off scripts must include executable shebangs (`#!/usr/bin/env bash` or `#!/usr/bin/env python3`) and a basic `--help` or inline usage guide.

---

## 4. Retrospective Value & Process Archaeology

When future autonomous swarms or human engineers encounter:
- Subtle regressions or performance degradation.
- Obscure compiler or typing edge cases.
- Legacy format migrations.

The swarm navigates to `tools/incidental/` and `.planning/tooling/` to examine historical reproduction harnesses and diagnostic probes, instantly recovering the mental model and experimental evidence of the original engineers.
