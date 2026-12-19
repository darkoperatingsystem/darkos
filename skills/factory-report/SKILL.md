---
name: factory-report
description: Introspects Dark Software Factory repositories, synthesizes exhaustive technical reports in Markdown and LaTeX, and compiles production PDF documents.
author: Dark Software Factory Swarm
version: 1.0.0
category: Documentation & Introspection
tier: Tier 50 (Autonomous Swarms & Skills)
---

# 📑 Factory Report Generation Skill (`factory-report`)

The `factory-report` skill automates end-to-end repository introspection, comprehensive technical report authoring (Markdown & LaTeX), and deterministic PDF rendering for Dark Software Factory repositories.

---

## 🎯 Purpose & Scope

This skill is invoked to:
1. **Introspect Factory Repository State:** Scan `FACTORY_INSTRUCTIONS.md`, `STANDARDS.md`, `standards/`, `ARCHITECTURE.md`, `planning/`, `journal/`, `src/darkos/`, and `templates/archetypes/`.
2. **Author Technical Reports:** Synthesize dense, publication-grade technical reports in `docs/report/` covering all foundational tenets, operational standards, poset lattices, cognitive architectures, control machinery, DarkLang/DarkIR, PTIA archetypes, and verification pyramids.
3. **Compile LaTeX to PDF:** Generate clean, publication-ready PDF documents using `pdflatex` with multiple passes to resolve references and tables.
4. **Enforce Compliance:** Verify repository test suites (`pytest test/ -v`) and factory compliance scripts (`./scripts/verify_factory_compliance.sh .`).

---

## 🛠️ Step-by-Step Workflow

### Step 1: Introspect Repository DNA
Run static introspection across the workspace:
```bash
# 1. Inspect standards and tenets
ls -la standards/
cat FACTORY_INSTRUCTIONS.md | head -n 60

# 2. Check test suites and compliance
pytest test/ -v
./scripts/verify_factory_compliance.sh .
```

### Step 2: Synthesize Technical Report in Markdown
Generate `docs/report/DARK_SOFTWARE_FACTORY_TECHNICAL_REPORT.md`:
- Document all 43 Foundational Tenets.
- Document all 41 Master Standards.
- Provide mathematical definitions for the Poset Semi-Lattice $(\mathcal{L}, \subseteq)$ (Tiers 10–70).
- Detail the 7-Layer Cognitive Mind Stack and 3 Cybernetic Feedback Loops.
- Detail the DarkOS Control Layer (LangGraph state machines, roles, safety engine).
- Detail DarkLang DSL and DarkIR multi-scale temporal horizons (Nano to Macro).
- Detail PTIA Archetype Scaffolding (Standard 40) and CVM/ISO Appliances (Standard 41).
- Include ASCII and Mermaid diagrams, data structures, and invariant formulas.

### Step 3: Author LaTeX Source
Create `docs/report/dark_software_factory_technical_report.tex`:
- Use `report` or `article` document class with `geometry`, `amsmath`, `booktabs`, `longtable`, `listings`, `tikz`, and `hyperref`.
- Format code blocks, math theorems, and multi-page tables.
- Use strict relative pathing and clean typographic styling.

### Step 4: Compile LaTeX to PDF
Run two passes of `pdflatex` in `docs/report/` to resolve citations and table of contents:
```bash
cd docs/report
pdflatex -interaction=nonstopmode dark_software_factory_technical_report.tex
pdflatex -interaction=nonstopmode dark_software_factory_technical_report.tex
pdfinfo dark_software_factory_technical_report.pdf
```

### Step 5: Verify Artifacts & Compliance
Confirm generated artifacts:
```bash
ls -lh docs/report/
pytest test/ -v
./scripts/verify_factory_compliance.sh .
```

---

## 🔒 Foundational Invariants

- **Inv-FR-01 (Zero-Fluff Directness):** Reports must adhere to strict technical rigor, Toulmin argumentation structures, and epistemic humility (Standard 39).
- **Inv-FR-02 (Deterministic Compilation):** LaTeX builds must execute cleanly without fatal errors or missing package dependencies.
- **Inv-FR-03 (Relative Pathing):** All paths in generated markdown and LaTeX must remain relative to repository roots (Standard 20).
- **Inv-FR-04 (Global Skill Availability):** This skill is maintained in `skills/factory-report/SKILL.md` and installed globally to `~/.gemini/config/skills/factory-report/SKILL.md`.
