"""Dossier synthesizer generating markdown and structured JSON digests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Tuple

from .models import ArchitectureDigest


class DossierSynthesizer:
    """Synthesizes human-readable and machine-readable architectural dossiers."""

    def __init__(self, digest: ArchitectureDigest) -> None:
        self.digest = digest

    def render_markdown(self) -> str:
        """Renders comprehensive Markdown dossier."""
        d = self.digest
        lines = [
            f"# Repository Dossier: {d.repo_name}",
            "",
            f"**Owner:** `{d.owner}`  ",
            f"**Primary Language:** `{d.primary_language}`  ",
            f"**Tagline:** {d.tagline}  ",
            f"**Extracted At:** `{d.extracted_at}`  ",
            "",
            "---",
            "",
            "## 1. Capabilities & Build Systems",
            "",
            f"- **Capabilities:** {', '.join(c.value for c in d.capabilities) if d.capabilities else 'None'}",
            f"- **Build Systems:** {', '.join(b.value for b in d.build_systems) if d.build_systems else 'None'}",
            "",
            "## 2. Languages Distribution",
            "",
        ]

        if d.languages:
            lines.append("| Language | Files Count |")
            lines.append("|---|---|")
            for lang, count in sorted(d.languages.items(), key=lambda x: x[1], reverse=True):
                lines.append(f"| {lang} | {count} |")
        else:
            lines.append("No recognized code files detected.")

        lines.extend([
            "",
            "## 3. Persistent Planning Artifacts",
            "",
            f"- Has `.planning/` directory: {'✅ Yes' if d.planning.has_planning_dir else '❌ No'}",
            f"- Has `PROJECT.md`: {'✅ Yes' if d.planning.has_project_md else '❌ No'}",
            f"- Has `ROADMAP.md`: {'✅ Yes' if d.planning.has_roadmap_md else '❌ No'}",
            f"- Has `STATE.md`: {'✅ Yes' if d.planning.has_state_md else '❌ No'}",
            f"- Has `INTENT.md`: {'✅ Yes' if d.planning.has_intent_md else '❌ No'}",
            f"- Has `README.md`: {'✅ Yes' if d.planning.has_readme else '❌ No'}",
            "",
            "## 4. Key Exported Symbols & Schemas",
            "",
        ])

        if d.schemas_or_models:
            lines.append(f"**Data Models / Schemas:** {', '.join(d.schemas_or_models[:20])}")
            lines.append("")

        if d.exported_symbols:
            lines.append("| Symbol | Type | File Path | Line |")
            lines.append("|---|---|---|---|")
            for sym in d.exported_symbols[:30]:
                lines.append(f"| `{sym.name}` | {sym.symbol_type} | `{sym.file_path}` | {sym.line_number or '-'} |")
        else:
            lines.append("No exported Python symbols detected.")

        lines.extend([
            "",
            "## 5. Dependencies",
            "",
        ])

        if d.dependencies:
            lines.append("| Package | Version | Ecosystem |")
            lines.append("|---|---|---|")
            for dep in d.dependencies[:30]:
                lines.append(f"| `{dep.name}` | {dep.version_spec or 'any'} | {dep.ecosystem} |")
        else:
            lines.append("No explicit dependencies extracted.")

        lines.append("")
        return "\n".join(lines)

    def render_json(self) -> str:
        """Renders formatted JSON representation of the digest."""
        return json.dumps(self.digest.to_dict(), indent=2)

    def write_dossier(self, output_dir: Path) -> Tuple[Path, Path]:
        """Writes markdown and JSON dossier files into the target directory."""
        output_dir = output_dir.resolve()
        output_dir.mkdir(parents=True, exist_ok=True)

        md_path = output_dir / f"{self.digest.repo_name}.md"
        json_path = output_dir / f"{self.digest.repo_name}.json"

        md_path.write_text(self.render_markdown(), encoding="utf-8")
        json_path.write_text(self.render_json(), encoding="utf-8")

        return md_path, json_path
