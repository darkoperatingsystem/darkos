"""LLM Driver abstractions and inference clients for cognitive repair (Standard 50)."""

from __future__ import annotations

from abc import ABC, abstractmethod
import re
from typing import Any, Dict, Optional

from ..control.llm_http import LLMTransportError, post_json
from .models import DeficitType, RepairPromptPayload


def extract_code_block(response_text: str) -> str:
    """Extracts python code from markdown code fences or returns trimmed response."""
    pattern = r"```(?:python)?\s*\n(.*?)\n```"
    match = re.search(pattern, response_text, re.DOTALL)
    if match:
        return match.group(1)
    # If no fences, strip leading/trailing whitespace
    return response_text.strip()


class LLMDriver(ABC):
    """Abstract interface for generative repair inference providers."""

    @abstractmethod
    def generate_repair(self, payload: RepairPromptPayload) -> str:
        """Generates a candidate repair code string given a prompt payload."""
        raise NotImplementedError


class OllamaDriver(LLMDriver):
    """Local inference driver connecting to an Ollama daemon."""

    def __init__(
        self,
        endpoint: str = "http://localhost:11434",
        model: str = "qwen2.5-coder:7b",
        timeout: float = 60.0,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.timeout = timeout

    def generate_repair(self, payload: RepairPromptPayload) -> str:
        url = f"{self.endpoint}/api/generate"
        req_body = {
            "model": self.model,
            "system": payload.system_prompt,
            "prompt": payload.user_prompt,
            "stream": False,
        }
        try:
            resp_json = post_json(url, req_body, timeout=self.timeout)
        except LLMTransportError as e:
            raise RuntimeError(f"Ollama inference failed: {e}") from e
        return extract_code_block(str(resp_json.get("response", "")))


class MockRepairDriver(LLMDriver):
    """Deterministic mock driver synthesizing targeted code repairs for tests and CI."""

    def __init__(self, custom_replacements: Optional[Dict[str, str]] = None) -> None:
        self.custom_replacements = custom_replacements or {}

    def generate_repair(self, payload: RepairPromptPayload) -> str:
        content = payload.file_content
        # Check custom replacements
        for pattern, repl in self.custom_replacements.items():
            if pattern in content:
                content = content.replace(pattern, repl)

        # Automated heuristics for standard mock deficits
        for deficit in payload.deficits:
            if deficit.deficit_type == DeficitType.SYNTAX_ERROR:
                # Fix unclosed parens or broken syntax lines
                lines = content.splitlines()
                fixed_lines = []
                for idx, line in enumerate(lines, 1):
                    if idx == deficit.line_number:
                        # Fix common test syntax patterns like "def broken_func(\n" or "def bad(:\n"
                        if "(:" in line:
                            line = line.replace("(:", "():")
                        elif "(" in line and ")" not in line and line.strip().endswith("("):
                            line = line.rstrip() + "):"
                        elif line.strip().endswith("("):
                            line = line.rstrip() + ")"
                    fixed_lines.append(line)

                content = "\n".join(fixed_lines) + "\n"

            elif deficit.deficit_type == DeficitType.TYPE_DEFICIT:
                # Add type annotations to unannotated functions
                lines = content.splitlines()
                fixed_lines = []
                for idx, line in enumerate(lines, 1):
                    if idx == deficit.line_number and "def compute(a, b):" in line:
                        line = "def compute(a: int, b: int) -> int:"
                    fixed_lines.append(line)
                content = "\n".join(fixed_lines) + "\n"

            elif deficit.deficit_type == DeficitType.SECURITY_HYGIENE:
                # Replace eval() with safe math
                content = content.replace("eval('a + b')", "a + b")

        return content
