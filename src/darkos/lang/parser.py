"""Parser and frontend for DarkLang source files (.dark / .darklang / .json)."""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from .ir import (
    DarkIRModule,
    ExecutionState,
    IntentNode,
    Invariant,
    PhaseNode,
    StepNode,
    TemporalHorizon,
    WorkflowNode,
)


class DarkLangParser:
    """Parses DarkLang source or JSON manifests into DarkIRModule."""

    @classmethod
    def parse_file(cls, path: Union[str, Path]) -> DarkIRModule:
        """Parses a file from disk (.json, .dark, .darklang)."""
        file_path = Path(path).resolve()
        content = file_path.read_text(encoding="utf-8").strip()

        if file_path.suffix == ".json" or content.startswith("{"):
            return DarkIRModule.from_json(content)

        return cls.parse_text(content)

    @classmethod
    def parse_text(cls, text: str) -> DarkIRModule:
        """Parses a DarkLang text string into DarkIRModule."""
        # Strip comments
        clean_lines = []
        for line in text.splitlines():
            s_line = line.strip()
            if s_line.startswith("//") or s_line.startswith("#"):
                continue
            clean_lines.append(line)
        clean_text = "\n".join(clean_lines)

        module = DarkIRModule()

        # Parse Intent block
        intent_match = re.search(r'intent\s+"([^"]+)"\s*\{([^}]+(?:\{[^}]*\}[^}]*)*)\}', clean_text, re.DOTALL)
        if intent_match:
            intent_name = intent_match.group(1)
            body = intent_match.group(2)
            intent = cls._parse_intent_body(intent_name, body)
            module.intent = intent

        # Parse Workflow blocks
        workflow_matches = re.finditer(r'workflow\s+"([^"]+)"\s*\{([\s\S]*?)\}(?=\s*(?:workflow|$))', clean_text)
        for wf_m in workflow_matches:
            wf_name = wf_m.group(1)
            wf_body = wf_m.group(2)
            workflow = cls._parse_workflow_body(wf_name, wf_body)
            module.workflows.append(workflow)

        return module

    @classmethod
    def _parse_intent_body(cls, name: str, body: str) -> IntentNode:
        epoch = "2026-Q3"
        horizon = TemporalHorizon.MESO
        tier = 10
        author = "Dark Factory"
        invariants: List[Invariant] = []
        target: Dict[str, Any] = {}

        for line in body.splitlines():
            line = line.strip()
            if line.startswith("epoch:"):
                epoch = line.split(":", 1)[1].strip().strip('"').strip("'")
            elif line.startswith("horizon:"):
                h_val = line.split(":", 1)[1].strip().lower()
                try:
                    horizon = TemporalHorizon(h_val)
                except ValueError:
                    pass
            elif line.startswith("tier:"):
                try:
                    tier = int(line.split(":", 1)[1].strip())
                except ValueError:
                    pass
            elif line.startswith("author:"):
                author = line.split(":", 1)[1].strip().strip('"').strip("'")
            elif line.startswith("assert "):
                expr = line[7:].strip()
                invariants.append(Invariant(expression=expr))

        # Check for target block
        target_m = re.search(r'target\s*\{([^}]+)\}', body)
        if target_m:
            for t_line in target_m.group(1).splitlines():
                if ":" in t_line:
                    k, v = t_line.split(":", 1)
                    target[k.strip()] = v.strip().strip('"')

        return IntentNode(
            name=name,
            epoch=epoch,
            horizon=horizon,
            tier=tier,
            author=author,
            invariants=invariants,
            target=target,
        )

    @classmethod
    def _parse_workflow_body(cls, name: str, body: str) -> WorkflowNode:
        gear = 2
        timeout = 3600
        phases: List[PhaseNode] = []

        # Find phases
        phase_matches = re.finditer(r'phase\s+"([^"]+)"\s*\{([\s\S]*?)\}(?=\s*(?:phase|$))', body)
        for ph_m in phase_matches:
            ph_name = ph_m.group(1)
            ph_body = ph_m.group(2)
            steps: List[StepNode] = []

            step_matches = re.finditer(r'step\s+"([^"]+)"\s*\{([^}]+)\}', ph_body)
            for st_m in step_matches:
                st_name = st_m.group(1)
                st_body = st_m.group(2)
                op = "EXEC"
                cmd = ""
                verify = None
                horizon = TemporalHorizon.NANO

                for line in st_body.splitlines():
                    line = line.strip()
                    if line.startswith("exec "):
                        op = "EXEC"
                        cmd = line[5:].strip().strip('"')
                    elif line.startswith("run "):
                        op = "RUN"
                        cmd = line[4:].strip().strip('"')
                    elif line.startswith("git "):
                        op = "GIT"
                        cmd = f"git {line[4:].strip()}"
                    elif line.startswith("verify "):
                        verify = line[7:].strip().strip('"')
                    elif line.startswith("assert "):
                        verify = line[7:].strip()
                    elif line.startswith("horizon:"):
                        try:
                            horizon = TemporalHorizon(line.split(":", 1)[1].strip().lower())
                        except ValueError:
                            pass

                steps.append(
                    StepNode(
                        name=st_name,
                        op=op,
                        cmd=cmd,
                        horizon=horizon,
                        verify_expr=verify,
                    )
                )

            phases.append(PhaseNode(name=ph_name, steps=steps))

        return WorkflowNode(
            name=name,
            gear=gear,
            timeout_seconds=timeout,
            phases=phases,
        )
