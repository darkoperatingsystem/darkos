"""Repair Prompt Synthesizer for generating localized LLM repair payloads (Standard 50)."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional

from .diagnostics import ASTDeficitDiagnoser
from .models import RepairDeficit, RepairPlan, RepairPromptPayload


class RepairPromptSynthesizer:
    """Transforms discovered code deficits into structured, token-bounded repair prompt payloads."""

    SYSTEM_PROMPT = (
        "You are an expert autonomous Python compiler and cognitive repair engine.\n"
        "Your task is to repair syntactic, semantic, and typing deficits in the provided Python file.\n"
        "Rules:\n"
        "1. Strictly preserve all existing runtime behavior and API signatures.\n"
        "2. Fix syntax errors so the code successfully parses with Python ast.parse().\n"
        "3. Provide complete, valid replacement code or unified diff blocks.\n"
        "4. Do NOT output conversational text, pleasantries, or explanations.\n"
        "5. Do NOT import non-standard packages not already present in the source."
    )

    def __init__(self, repo_path: Path | str) -> None:
        self.repo_path = Path(repo_path).resolve()
        self.diagnoser = ASTDeficitDiagnoser(self.repo_path)

    def synthesize_plan(self, deficits: Optional[List[RepairDeficit]] = None) -> RepairPlan:
        """Diagnoses repository deficits and generates structured repair prompt payloads."""
        discovered = deficits if deficits is not None else self.diagnoser.diagnose_all()
        by_type: Dict[str, int] = defaultdict(int)
        by_file: Dict[str, List[RepairDeficit]] = defaultdict(list)

        for d in discovered:
            by_type[d.deficit_type.value] += 1
            by_file[d.file_path].append(d)

        payloads: List[RepairPromptPayload] = []
        for file_path, file_deficits in sorted(by_file.items()):
            payload = self._build_payload_for_file(file_path, file_deficits)
            if payload:
                payloads.append(payload)

        return RepairPlan(
            repo_name=self.repo_path.name,
            repo_path=str(self.repo_path),
            total_deficits=len(discovered),
            deficits_by_type=dict(by_type),
            deficits=discovered,
            payloads=payloads,
        )

    def _build_payload_for_file(
        self,
        rel_file_path: str,
        deficits: List[RepairDeficit],
    ) -> Optional[RepairPromptPayload]:
        """Constructs a targeted prompt payload for a single source file."""
        abs_path = self.repo_path / rel_file_path
        if not abs_path.exists() or not abs_path.is_file():
            return None

        try:
            content = abs_path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return None

        user_prompt_lines = [
            f"### Target File: `{rel_file_path}`",
            "Please repair the following detected code deficits:",
            "",
        ]
        for idx, d in enumerate(deficits, 1):
            user_prompt_lines.append(
                f"{idx}. [{d.deficit_type.value}] Line {d.line_number}:{d.col_offset} - {d.message}"
            )
            if d.snippet:
                user_prompt_lines.append("```python")
                user_prompt_lines.append(d.snippet)
                user_prompt_lines.append("```")

        user_prompt_lines.extend([
            "",
            "### Current File Content:",
            "```python",
            content,
            "```",
            "",
            "Provide the complete, corrected Python source code for this file enclosed in a single ```python code block.",
        ])

        return RepairPromptPayload(
            repo_name=self.repo_path.name,
            target_file=rel_file_path,
            deficits=deficits,
            system_prompt=self.SYSTEM_PROMPT,
            user_prompt="\n".join(user_prompt_lines),
            file_content=content,
        )
