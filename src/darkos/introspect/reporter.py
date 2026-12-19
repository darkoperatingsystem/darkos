"""Introspection Report Formatter & Automated ADR Draft Generator."""

import json
from typing import List

from .models import EntropyRisk, FileComplexity, IntrospectionReport


class IntrospectionReporter:
    """Formats introspection findings and drafts self-improvement ADRs."""

    @staticmethod
    def to_json(report: IntrospectionReport, indent: int = 2) -> str:
        """Serialize report to JSON."""
        return json.dumps(report.to_dict(), indent=indent)

    @staticmethod
    def to_markdown(report: IntrospectionReport) -> str:
        """Render terminal/markdown introspection report."""
        risk_emoji = {
            EntropyRisk.LOW: "🟢 LOW RISK",
            EntropyRisk.MODERATE: "🟡 MODERATE RISK",
            EntropyRisk.HIGH: "🟠 HIGH ENTROPY RISK",
            EntropyRisk.CRITICAL: "🔴 CRITICAL ENTROPY (BEHEMOTH DETECTED)",
        }

        gate_status_str = "✅ PASSED" if report.gate_passed else "❌ FAILED / BLOCKED"

        lines: List[str] = [
            "# 🧠 DarkOS Self-Introspection & Complexity Forecast Report",
            "",
            f"**Analyzed Root:** `{report.root_path}`  ",
            f"**Timestamp:** `{report.timestamp}`  ",
            f"**Introspection Gate:** `{report.gate.value.upper()}` — **{gate_status_str}**  ",
            f"**Gate Verdict:** *{report.gate_message}*  ",
            f"**Overall Health Rating:** **{risk_emoji[report.entropy_risk]}**  ",
            f"**Overall Entropy Score:** `{report.overall_entropy_score}` (Budget: `< {report.budget.max_complexity_score}`)  ",
            "",
            "---",
            "",
            "## 📊 Codebase Metrics Summary",
            "",
            "| Metric | Value | Budget Threshold | Status |",
            "| :--- | :---: | :---: | :---: |",
            f"| Total Monitored Files | `{report.total_files}` | — | Active |",
            f"| Total Physical LOC | `{report.total_loc}` | — | Info |",
            f"| Total Logical Code LOC | `{report.total_code_loc}` | — | Info |",
            f"| Average Code LOC / File | `{report.average_file_loc}` | `< {report.budget.max_file_loc}` | {'🟢 OK' if report.average_file_loc <= report.budget.max_file_loc else '🟡 WARN'} |",
            f"| Total Budget Violations | `{report.violations_count}` | `0` | {'🟢 ZERO' if report.violations_count == 0 else f'🟠 {report.violations_count} ALERTS'} |",
            "",
            "---",
            "",
            "## ⚠️ Complexity Creep & Behemoth Forecast",
            "",
        ]

        flagged_files = [f for f in report.files if f.entropy_risk in (EntropyRisk.HIGH, EntropyRisk.CRITICAL, EntropyRisk.MODERATE)]
        if flagged_files:
            lines.extend([
                "| File | Code LOC | Funcs | Nesting | Score | Risk | Primary Violations |",
                "| :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
            ])
            for f in sorted(flagged_files, key=lambda x: x.complexity_score, reverse=True):
                v_str = "; ".join(f.violations[:2]) if f.violations else "Within budget"
                lines.append(
                    f"| **`{f.name}`** | `{f.code_loc}` | `{f.function_count}` | `{f.max_indent_depth}` | `{f.complexity_score}` | **{f.entropy_risk.value}** | {v_str} |"
                )
            lines.append("")
        else:
            lines.append("✅ **All files adhere strictly to complexity budgets.** Zero monoliths or behemoths detected.\n")

        if report.refactoring_advisories:
            lines.extend([
                "---",
                "",
                "## 🛠️ Cybernetic Self-Improvement & Refactoring Advisories",
                "",
            ])
            for adv in report.refactoring_advisories:
                lines.append(f"- 💡 {adv}")
            lines.append("")

        return "\n".join(lines)

    @staticmethod
    def generate_draft_adr(file_comp: FileComplexity) -> str:
        """Generate a draft Architecture Decision Record (ADR) for a high-risk file."""
        return f"""# Architecture Decision Record: [ADR-DRAFT] Refactor Monolithic `{file_comp.name}`

**Status:** PROPOSED (Autonomous Self-Improvement Trigger)  
**Date:** Auto-Generated  
**Deciders:** DarkOS Cybernetic Introspection Engine / Human Operator  
**Creativity Trajectory Vector:** Autonomous Complexity Mitigation  
**Related Standards:** [Standard 33 (Modularity)](../../standards/33_MODULARITY_COMPOSABILITY_AND_ORTHOGONAL_ASSEMBLY.md), [Standard 38 (Continuous Introspection)](../../standards/38_CONTINUOUS_INTROSPECTION_AND_ENTROPY_MITIGATION.md), [Standard 39 (Dual-Gate Introspection)](../../standards/39_DETERMINISM_REPRODUCIBILITY_AND_DUAL_GATE_INTROSPECTION.md)

---

## 1. Context & Problem Statement
Introspection telemetry flagged `{file_comp.path}` with **{file_comp.entropy_risk.value}** entropy risk:
* **Code LOC:** {file_comp.code_loc} (Budget: <= 250)
* **Function Count:** {file_comp.function_count} (Budget: <= 15)
* **Max Indentation Depth:** {file_comp.max_indent_depth} (Budget: <= 4)
* **Composite Complexity Score:** {file_comp.complexity_score}
* **Violations:** {', '.join(file_comp.violations)}

Without autonomous intervention, this file will continue to accumulate responsibilities, resulting in a monolithic behemoth with high regression risk.

---

## 2. Recommended Decision Outcome
**Autonomous Recommendation:** {file_comp.recommended_refactoring or "Decompose file into orthogonal, cohesive modules."}

1. Decompose into dedicated sub-package.
2. Establish formal boundary contracts (interfaces/protocols).
3. Verify test pass and verify zero regression.
"""
