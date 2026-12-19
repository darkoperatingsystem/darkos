"""
DarkOS Control Layer: Ontological Cognitive Router (`dsfo:CognitiveRouterRole`)
& Semantic Context Provider (`dsfo:SemanticContextProviderRole`) Bridge.
Implements Standard 21 & Inv-Onto-Bind-01 (pluggable, removable ontological role resolution).
"""

from dataclasses import dataclass, field
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .provider_status import provider_list
from .substrate_registry import SubstrateProvider, SubstrateRegistry, SubstrateRole, default_registry
from ..substrates.build import locate_binary
from ..substrates.errors import SubstrateUnavailable
from ..substrates.router import ChildChunker, NativeRouter

log = logging.getLogger(__name__)


def _router_provider(registry: Optional[SubstrateRegistry] = None) -> Optional[SubstrateProvider]:
    return (registry or default_registry()).resolve_primary(SubstrateRole.COGNITIVE_ROUTER)


def _context_providers(registry: Optional[SubstrateRegistry] = None) -> List[SubstrateProvider]:
    return (registry or default_registry()).resolve_all(SubstrateRole.SEMANTIC_CONTEXT_PROVIDER)


@dataclass
class MadRouteDecision:
    """Deterministic multi-agent routing decision across Claude Code and Antigravity (agy)."""

    task: str
    agent_runtime: str
    model_tier: str
    fallback_runtime: str
    handoff_triggered: bool = False
    reason: str = ""
    context_sources: List[str] = field(default_factory=list)
    native_model: Optional[str] = None
    router_provider: Optional[str] = None
    mode: str = "stub"

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "task": self.task, "agent_runtime": self.agent_runtime,
            "model_tier": self.model_tier, "fallback_runtime": self.fallback_runtime,
            "handoff_triggered": self.handoff_triggered, "reason": self.reason,
            "context_sources": self.context_sources, "mode": self.mode,
        }
        if self.native_model:
            data["native_model"] = self.native_model
        if self.router_provider:
            data["router_provider"] = self.router_provider
        return data


class MadRouterBridge:
    """Ontological bridge binding to `dsfo:CognitiveRouterRole` and `dsfo:SemanticContextProviderRole`."""

    HIGH_COMPLEXITY_KEYWORDS = (
        "architect", "security", "threat", "cryptograph", "consensus", "raft",
        "milestone", "refactor", "compiler", "ontology", "design", "audit",
    )
    LOW_COMPLEXITY_KEYWORDS = (
        "grep", "list", "format", "lint", "typo", "status", "check", "rename",
    )

    @classmethod
    def get_mad_binary(cls, registry: Optional[SubstrateRegistry] = None) -> Optional[Path]:
        provider = _router_provider(registry)
        return provider.entrypoint_bin if provider else None

    @classmethod
    def classify_complexity(cls, task: str, explicit_complexity: Optional[str] = None) -> str:
        if explicit_complexity in ("low", "medium", "high"):
            return explicit_complexity
        lowered = task.lower()
        if any(k in lowered for k in cls.HIGH_COMPLEXITY_KEYWORDS):
            return "high"
        if any(k in lowered for k in cls.LOW_COMPLEXITY_KEYWORDS):
            return "low"
        return "medium"

    @classmethod
    def invoke_native_route(cls, task: str, registry: Optional[SubstrateRegistry] = None) -> Optional[Dict[str, Any]]:
        """Invokes the active `dsfo:CognitiveRouterRole` adapter or CLI (strictly read-only under CRMA)."""
        provider = _router_provider(registry)
        if not provider:
            return None
        if provider.adapter is not None:
            return provider.adapter(task)
        binary = locate_binary(provider)
        if binary is None:
            return None
        try:
            return NativeRouter(binary).route(task)
        except SubstrateUnavailable as exc:
            log.warning("mad router unavailable, using deterministic routing: %s", exc)
            return None

    @classmethod
    def route_task(
        cls,
        task: str,
        rate_limited_runtimes: Optional[List[str]] = None,
        complexity: Optional[str] = None,
        registry: Optional[SubstrateRegistry] = None,
    ) -> MadRouteDecision:
        """Computes a routing plan via `dsfo:CognitiveRouterRole` with zero-loss rate-limit handoffs."""
        limited = {r.lower() for r in (rate_limited_runtimes or [])}
        density = cls.classify_complexity(task, complexity)
        provider = _router_provider(registry)
        native = cls.invoke_native_route(task, registry) if complexity is None else None
        native_model = native.get("model") if isinstance(native, dict) else None

        if density == "low":
            primary_runtime, fallback_runtime, tier = "agy", "claude-code", "flash_lite"
            reason = "High-volume/low-density lookup routed to fast flash_lite tier"
        elif density == "medium":
            primary_runtime, fallback_runtime, tier = "agy", "claude-code", "flash"
            reason = "Standard synthesis/research routed to balanced flash tier"
        else:
            primary_runtime, fallback_runtime, tier = "claude-code", "agy", "pro"
            reason = "High-density architecture/security task routed to frontier reasoning tier"

        if isinstance(native, dict):
            if native.get("agent_runtime"):
                primary_runtime = str(native["agent_runtime"])
            if native.get("model_tier"):
                tier = str(native["model_tier"])
            if native.get("reasons"):
                reason = f"{reason} (provider reasons: {','.join(native['reasons'])})"

        handoff = False
        selected_runtime = primary_runtime
        if primary_runtime.lower() in limited or (primary_runtime == "claude-code" and "claude" in limited):
            selected_runtime = fallback_runtime
            handoff = True
            reason = f"Rate-limit handoff triggered from {primary_runtime} to {fallback_runtime}"

        sources = [p.provider_id for p in _context_providers(registry) if p.is_available]
        return MadRouteDecision(
            task=task,
            agent_runtime=selected_runtime,
            model_tier=tier,
            fallback_runtime=fallback_runtime if not handoff else primary_runtime,
            handoff_triggered=handoff,
            reason=reason,
            context_sources=sources,
            native_model=native_model,
            router_provider=provider.provider_id if provider and provider.is_available else None,
            mode="live" if isinstance(native, dict) else "stub",
        )

    @classmethod
    def _chunk_markdown(cls, text: str, registry: Optional[SubstrateRegistry] = None) -> List[Tuple[str, str]]:
        """Chunks markdown via any `dsfo:SemanticContextProviderRole` exposing a semantic chunker."""
        for provider in _context_providers(registry):
            if provider.python_src_dir and provider.python_src_dir.is_dir():
                try:
                    sections = ChildChunker(provider.python_src_dir).split(text)
                except SubstrateUnavailable as exc:
                    log.warning("semantic chunker unavailable from %s: %s", provider.provider_id, exc)
                    continue
                if sections:
                    return sections
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        return [("Overview", " ".join(lines[:4])[:240])] if lines else []

    @classmethod
    def assemble_okf_context(cls, query: str, max_items: int = 5, registry: Optional[SubstrateRegistry] = None) -> Dict[str, Any]:
        """Assembles an OKF Markdown context slice across all active `dsfo:SemanticContextProviderRole` nodes."""
        terms = [t.lower() for t in query.split() if len(t) >= 2]
        snippets: List[Dict[str, str]] = []
        providers = _context_providers(registry)
        router = _router_provider(registry)
        if router:
            providers = [*providers, router]

        for prov in providers:
            if not prov.root_path.is_dir():
                continue
            candidates: List[Path] = []
            for sub in ("output", "input", "docs", "config"):
                sub_dir = prov.root_path / sub
                if sub_dir.is_dir():
                    candidates.extend(sorted(sub_dir.rglob("*.md"))[:15])
            readme = prov.root_path / "README.md"
            if readme.is_file():
                candidates.insert(0, readme)

            for md_file in candidates:
                if len(snippets) >= max_items:
                    break
                try:
                    text = md_file.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                if not terms or any(t in text.lower() for t in terms):
                    chunks = cls._chunk_markdown(text, registry)
                    heading, body = chunks[0] if chunks else ("Overview", "")
                    snippets.append({
                        "source": prov.provider_id,
                        "role": prov.role_iri,
                        "file": str(md_file.relative_to(prov.root_path)),
                        "section": heading,
                        "excerpt": body[:240],
                    })

        md_lines = [f"# OKF Semantic Context Slice: `{query}`", ""]
        for item in snippets:
            md_lines.append(f"- **[{item['source']}]** `{item['file']}` ({item['section']}): {item['excerpt']}")
        if not snippets:
            md_lines.append("- *No matching context entries found in active ontological substrates.*")
        return {
            "query": query,
            "role_iri": SubstrateRole.SEMANTIC_CONTEXT_PROVIDER,
            "item_count": len(snippets),
            "items": snippets,
            "okf_markdown": "\n".join(md_lines),
            "mode": "live" if any(p.root_path.is_dir() for p in providers) else "stub",
        }

    @classmethod
    def get_status(cls, registry: Optional[SubstrateRegistry] = None) -> Dict[str, Any]:
        """Returns operational status of `dsfo:CognitiveRouterRole` and `dsfo:SemanticContextProviderRole`."""
        router = _router_provider(registry)
        ctx_map = {p.provider_id: p for p in _context_providers(registry)}
        rl, fb = ctx_map.get("reading-list"), ctx_map.get("feed-brain-gh")
        router_live = bool(router and (router.adapter is not None or locate_binary(router) is not None))
        return {
            "role_iri": SubstrateRole.COGNITIVE_ROUTER,
            "context_role_iri": SubstrateRole.SEMANTIC_CONTEXT_PROVIDER,
            "mode": "live" if router_live else "stub",
            "active_router_provider": router.provider_id if router and router.is_available else None,
            "active_context_providers": [p.provider_id for p in ctx_map.values() if p.is_available],
            "providers": provider_list([(SubstrateRole.COGNITIVE_ROUTER, router), (SubstrateRole.SEMANTIC_CONTEXT_PROVIDER, rl), (SubstrateRole.SEMANTIC_CONTEXT_PROVIDER, fb)]),
            # Deprecated legacy keys (use `providers`); removal planned in release N+1.
            "mad_checkout_present": bool(router and router.is_available),
            "mad_path": str(router.root_path) if router else "",
            "mad_binary": str(router.entrypoint_bin) if router and router.entrypoint_bin else None,
            "reading_list_present": bool(rl and rl.is_available),
            "reading_list_path": str(rl.root_path) if rl else "",
            "feed_brain_present": bool(fb and fb.is_available),
            "feed_brain_path": str(fb.root_path) if fb else "",
        }
