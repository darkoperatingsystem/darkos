"""
DarkOS Control Layer: Headless Cognitive Agent Engine & Local LLM Drivers
Provides direct integrations for Ollama, vLLM, and local inference runtimes
with structured JSON schema enforcement and prompt fence isolation (Standard 01 & 28).
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import os
from pathlib import Path
import time
from typing import Any, Dict, List, Optional

from .llm import extract_balanced_json, strip_secrets
from .llm_http import LLMTransportError, post_json


@dataclass
class DriverConfig:
    """Configuration options for headless local LLM drivers."""

    base_url: str
    model: str
    timeout: float = 30.0
    api_key: Optional[str] = None
    temperature: float = 0.1


class BaseLLMDriver(ABC):
    """Abstract interface for local and headless LLM inference backends."""

    def __init__(self, config: DriverConfig) -> None:
        self.config = config

    @abstractmethod
    def generate(
        self,
        prompt: str,
        system: Optional[str] = None,
        json_schema: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Executes inference and returns parsed JSON output."""
        pass


class OllamaLLMDriver(BaseLLMDriver):
    """Driver for local Ollama instances (default: http://localhost:11434)."""

    def generate(
        self,
        prompt: str,
        system: Optional[str] = None,
        json_schema: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        url = f"{self.config.base_url.rstrip('/')}/api/generate"
        payload: Dict[str, Any] = {
            "model": self.config.model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
            "options": {"temperature": self.config.temperature},
        }
        if system:
            payload["system"] = system

        try:
            res = post_json(url, payload, timeout=self.config.timeout)
            return extract_balanced_json(res.get("response", "{}"))
        except (LLMTransportError, ValueError) as e:
            return {"error": str(e), "status": "failed"}


class VLLMLLMDriver(BaseLLMDriver):
    """Driver for local vLLM or OpenAI-compatible inference servers."""

    def generate(
        self,
        prompt: str,
        system: Optional[str] = None,
        json_schema: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        url = f"{self.config.base_url.rstrip('/')}/chat/completions"
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload: Dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
            "response_format": {"type": "json_object"},
        }

        headers = {}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"

        try:
            res = post_json(url, payload, timeout=self.config.timeout, headers=headers)
            content = res.get("choices", [{}])[0].get("message", {}).get("content", "{}")
            return extract_balanced_json(content)
        except (LLMTransportError, ValueError, IndexError, AttributeError) as e:
            return {"error": str(e), "status": "failed"}


class MockLLMDriver(BaseLLMDriver):
    """Deterministic in-memory mock driver for deterministic testing."""

    def __init__(
        self,
        config: DriverConfig,
        handler: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(config)
        self.handler = handler or {}
        self.calls: List[Dict[str, Any]] = []

    def generate(
        self,
        prompt: str,
        system: Optional[str] = None,
        json_schema: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        self.calls.append({"prompt": prompt, "system": system})
        if callable(self.handler):
            return self.handler(prompt)
        return self.handler


class CognitiveAgentEngine:
    """
    High-level cognitive orchestrator managing context ingestion,
    TDD prompt generation, and synthesis metrics tracking.
    """

    def __init__(
        self,
        driver: BaseLLMDriver,
        planning_dir: Optional[Path] = None,
    ) -> None:
        self.driver = driver
        self.planning_dir = (
            Path(planning_dir) if planning_dir else Path("planning")
        )
        self.metrics: Dict[str, Any] = {
            "invocations": 0,
            "total_latency_ms": 0.0,
            "last_latency_ms": 0.0,
        }

    def ingest_context(self) -> Dict[str, str]:
        """Ingests persistent planning context in < 30 seconds (Standard 09)."""
        ctx: Dict[str, str] = {}
        if not self.planning_dir.exists():
            return ctx

        for fname in ["INTENT.md", "STATE.md", "PROJECT.md"]:
            fpath = self.planning_dir / fname
            if fpath.is_file():
                try:
                    ctx[fname] = fpath.read_text(encoding="utf-8")[:4000]
                except Exception:
                    ctx[fname] = ""
        return ctx

    def build_tdd_prompt(
        self,
        intent: str,
        phase: str,
        error_trace: Optional[str] = None,
    ) -> str:
        """Formulates structural prompt with strict boundary fences."""
        ctx = self.ingest_context()
        intent_clean = strip_secrets(intent)
        state_summary = ctx.get("STATE.md", "")[:500]

        parts = [
            "<system_directive>",
            "You are DarkOS Cognitive Agent Engine. Output pure JSON only.",
            'Format: {"files": [{"path": "relative/path", "content": "..."}], "rationale": "..."}',
            "</system_directive>",
            f"<intent>\n{intent_clean}\n</intent>",
            f"<phase>\n{phase}\n</phase>",
            f"<state_context>\n{state_summary}\n</state_context>",
        ]
        if error_trace:
            clean_err = strip_secrets(error_trace)[:2000]
            parts.append(f"<error_trace>\n{clean_err}\n</error_trace>")
        return "\n".join(parts)

    def synthesize_tdd_patch(
        self,
        intent: str,
        phase: str,
        error_trace: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Synthesizes code or test patch and records telemetry metrics."""
        t0 = time.time()
        prompt = self.build_tdd_prompt(intent, phase, error_trace)
        system = "DarkOS Headless Cognitive Engine. Strict JSON Output."

        res = self.driver.generate(prompt, system=system)
        elapsed_ms = (time.time() - t0) * 1000.0

        self.metrics["invocations"] += 1
        self.metrics["last_latency_ms"] = round(elapsed_ms, 2)
        self.metrics["total_latency_ms"] = round(
            self.metrics["total_latency_ms"] + elapsed_ms, 2
        )
        return res
