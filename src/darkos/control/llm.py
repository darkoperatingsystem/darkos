"""
DarkOS Control Layer: Generic OpenAI-Compatible LLM Worker
Implements multi-tier provider cascade, 3-state circuit breaker, balanced JSON parsing,
exponential jitter backoff, and proactive secret masking (Standard 19 & Standard 37).
"""

from dataclasses import dataclass
import http.client
import json
import logging
import os
import random
import re
import time
from typing import Any, Dict, List, Optional
import urllib.error
import urllib.request

from .budget import BudgetTracker
from .llm_providers import (
    ANTHROPIC,
    ANTHROPIC_DEFAULT_BASE,
    ANTHROPIC_DEFAULT_MODEL,
    DEFAULT_MAX_TOKENS,
    OPENAI,
    build_request,
    normalize_provider,
    parse_response,
)

from .llm_support import (  # noqa: F401  (re-exported for compatibility)
    SECRET_PATTERNS,
    CircuitBreaker,
    CircuitBreakerOpenError,
    extract_balanced_json,
    strip_secrets,
)

logger = logging.getLogger(__name__)


LOCAL_ENDPOINTS: List[str] = [
    "http://localhost:11434/v1",  # Ollama
    "http://localhost:8000/v1",   # vLLM
    "http://localhost:8080/v1",   # llama.cpp
]


class GenericLLMClient:
    """
    Zero-vendor-lockin multi-tier LLM API client with circuit breaker,
    exponential jitter backoff, local inference probe, and offline deterministic fallback.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        max_retries: int = 3,
        circuit_breaker: Optional[CircuitBreaker] = None,
        provider: Optional[str] = None,
        budget: Optional[BudgetTracker] = None,
        max_tokens: int = DEFAULT_MAX_TOKENS,
    ):
        self.provider = normalize_provider(provider or os.getenv("DARKOS_LLM_PROVIDER"))
        # Key isolation: each provider reads only its own vendor key, never another vendor's.
        vendor_key = "ANTHROPIC_API_KEY" if self.provider == ANTHROPIC else "OPENAI_API_KEY"
        raw_key = api_key or os.getenv("DARKOS_LLM_API_KEY") or os.getenv(vendor_key)
        self.explicit_key_provided = api_key is not None
        self.has_real_key = bool(raw_key and raw_key != "mock-key")
        self.api_key = raw_key or "mock-key"
        if self.provider == ANTHROPIC:
            default_base, default_model = ANTHROPIC_DEFAULT_BASE, ANTHROPIC_DEFAULT_MODEL
            env_base = os.getenv("DARKOS_LLM_BASE_URL") or os.getenv("ANTHROPIC_BASE_URL")
            env_model = os.getenv("DARKOS_LLM_MODEL")
        else:
            default_base, default_model = "https://api.openai.com/v1", "gpt-4o"
            env_base = os.getenv("DARKOS_LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL")
            env_model = os.getenv("DARKOS_LLM_MODEL") or os.getenv("OPENAI_MODEL")
        self.base_url = (base_url or env_base or default_base).rstrip("/")
        self.model = model or env_model or default_model
        self.max_tokens = max_tokens
        self.budget = budget
        self.max_retries = max(1, max_retries)
        self.circuit_breaker = circuit_breaker or CircuitBreaker()

    @classmethod
    def probe_local_server(cls, timeout: float = 0.5) -> Optional[str]:
        """
        Probes standard local inference server endpoints (Ollama, vLLM, llama.cpp).
        Returns the first responsive base URL, or None if offline.
        """
        env_local = os.getenv("DARKOS_LOCAL_LLM_URL")
        candidates = [env_local] if env_local else LOCAL_ENDPOINTS
        for base in candidates:
            if not base:
                continue
            url = f"{base.rstrip('/')}/models"
            if not url.startswith(("http://", "https://")):
                continue
            try:
                req = urllib.request.Request(
                    url, headers={"User-Agent": "DarkOS-LocalProbe"}, method="GET"
                )
                with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310
                    if resp.status == 200:
                        return base.rstrip("/")
            except (OSError, ValueError, http.client.HTTPException):
                continue  # server not listening here; probe the next endpoint
    @classmethod
    def detect_local_model(cls, base_url: str, timeout: float = 1.0) -> Optional[str]:
        """Queries local /models endpoint to retrieve an available model name."""
        env_model = os.getenv("DARKOS_LOCAL_MODEL")
        if env_model:
            return env_model
        url = f"{base_url.rstrip('/')}/models"
        if not url.startswith(("http://", "https://")):
            return None
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "DarkOS-ModelProbe"}, method="GET"
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310
                if resp.status == 200:
                    payload = json.loads(resp.read().decode("utf-8"))
                    models = payload.get("data", [])
                    if models and isinstance(models, list):
                        return models[0].get("id")
        except (OSError, ValueError, AttributeError, http.client.HTTPException) as exc:
            logger.debug("Local model probe at %s failed: %s", url, exc)
        return None

    def _deterministic_fallback(
        self, system_prompt: str, user_prompt: str, json_output: bool
    ) -> Dict[str, Any]:
        """Synthesizes a deterministic offline fallback response."""
        if json_output:
            return {
                "thought": "Offline deterministic fallback (no remote cloud key or local inference daemon available).",
                "files": [],
                "test_command": "pytest -v",
                "provider": "deterministic-offline",
            }
        return {
            "text": "Offline deterministic fallback (no remote cloud key or local inference daemon available).",
            "provider": "deterministic-offline",
        }

    def _execute_remote_call(
        self,
        base_url: str,
        api_key: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        json_output: bool,
        provider: Optional[str] = None,
    ) -> Dict[str, Any]:
        provider = provider or self.provider
        url, headers, payload = build_request(
            provider, base_url, api_key, model,
            strip_secrets(system_prompt), strip_secrets(user_prompt),
            temperature, json_output, self.max_tokens,
        )
        if not url.startswith(("http://", "https://")):
            raise ValueError(f"Insecure or invalid URL scheme for LLM endpoint: {url}")

        req_data = json.dumps(payload).encode("utf-8")

        last_err: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 1):
            try:
                req = urllib.request.Request(url, data=req_data, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=45) as resp:  # nosec B310
                    resp_data = json.loads(resp.read().decode("utf-8"))
                    raw_content, used = parse_response(provider, resp_data)
                    self.circuit_breaker.record_success()
                    if self.budget is not None:
                        if used is None:
                            used = (len(system_prompt) + len(user_prompt) + len(raw_content)) // 4
                        self.budget.record_tokens(used)

                    if json_output:
                        return self._extract_json(raw_content)
                    return {"text": strip_secrets(raw_content)}

            except Exception as err:
                last_err = err
                self.circuit_breaker.record_failure()
                if attempt == self.max_retries:
                    err_msg = strip_secrets(str(err))
                    raise RuntimeError(
                        f"LLM API failure after {self.max_retries} attempts: {err_msg}"
                    ) from err

                backoff = (2 ** (attempt - 1)) * 0.2 + random.uniform(0.05, 0.15)
                time.sleep(backoff)

        raise RuntimeError(f"LLM completion unreachable: {strip_secrets(str(last_err))}")

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        json_output: bool = True,
        fallback: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """
        Calls OpenAI-compatible completion endpoint with exponential retry backoff,
        circuit breaker protection, and automatic multi-tier provider cascade.
        """
        if self.budget is not None:
            self.budget.before_call()
        can_try_cloud = self.circuit_breaker.can_execute()
        has_usable_cloud = self.has_real_key or self.explicit_key_provided

        if has_usable_cloud and can_try_cloud:
            try:
                return self._execute_remote_call(
                    base_url=self.base_url,
                    api_key=self.api_key,
                    model=self.model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temperature,
                    json_output=json_output,
                )
            except Exception:
                if fallback is True or (fallback is None and not self.explicit_key_provided):
                    pass
                else:
                    raise

        # Tier 2: Local Inference Server Probe (Ollama / vLLM / llama.cpp)
        local_base = self.probe_local_server()
        if local_base:
            try:
                local_model = self.detect_local_model(local_base) or "local"
                return self._execute_remote_call(
                    base_url=local_base,
                    api_key="ollama",
                    provider=OPENAI,
                    model=local_model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temperature,
                    json_output=json_output,
                )
            except Exception as exc:
                logger.warning("Local LLM tier failed; using offline fallback: %s", strip_secrets(str(exc)))

        # Tier 3: Deterministic Offline Fallback
        if fallback is True or not has_usable_cloud or not can_try_cloud:
            return self._deterministic_fallback(system_prompt, user_prompt, json_output)

        raise RuntimeError("No LLM provider available and fallback not permitted.")

    def _extract_json(self, text: str) -> Dict[str, Any]:
        """Extracts and parses JSON object using balanced brace parsing."""
        return extract_balanced_json(text)
