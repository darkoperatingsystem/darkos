"""DarkOS Control Layer: Natural Language Intent -> DarkLang Transpiler (Standard 01, 28, 30)."""

from pathlib import Path
import re
import tempfile
from typing import Any, Dict, List, Optional, Tuple, Union

from ..lang.bridge import MISSING_BINARY_HINT, RustDarkLangBridge
from .llm import strip_secrets

TAXONOMY_DOMAINS = [
    "foundational", "control-plane", "reasoning-cognitive", "data-knowledge",
    "devops-infrastructure", "execution-runtimes", "integration-mesh",
    "human-interface", "security-compliance",
]

DOMAIN_KEYWORDS: Dict[str, Tuple[str, ...]] = {
    "security-compliance": ("auth", "oauth", "jwt", "token", "secret", "audit", "owasp", "cve", "cipher", "crypto", "sec", "login"),
    "devops-infrastructure": ("k8s", "kubernetes", "cluster", "docker", "podman", "deploy", "ci", "infra"),
    "reasoning-cognitive": ("llm", "agent", "reasoning", "cognitive", "prompt", "synthesis", "brain"),
    "data-knowledge": ("ontology", "rdf", "sparql", "bfo", "cco", "schema", "database", "store", "graph"),
    "integration-mesh": ("mesh", "broker", "transport", "socket", "network", "http", "api", "rest", "wire"),
    "human-interface": ("ui", "cli", "cockpit", "terminal", "human", "frontend", "dashboard"),
    "execution-runtimes": ("cvm", "kvm", "sandbox", "runtime", "isolated", "qemu", "container"),
    "control-plane": ("kernel", "control", "poset", "scheduler", "dispatch", "drift", "waves", "reconcile"),
}

_SPEC_PATH_RE = re.compile(r"(?<![A-Za-z0-9_:/])(`?)((?:\.?[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]*)\1")
_CLAUSE_ID_RE = re.compile(r"^(?:\[?((?:REQ|NG)-\d+)\]?[:\s-]+)(.+)$")


def _sanitize_note(text: str) -> str:
    return re.sub(r"\s+", " ", strip_secrets(text)).strip()[:96]


def _safe_ident(raw: str, fallback: str) -> str:
    ident = re.sub(r"[^A-Za-z0-9_]", "_", raw.upper()).strip("_")
    return ident if ident and (ident[0].isalpha() or ident[0] == "_") else fallback


def _extract_forbidden_paths(text: str) -> List[str]:
    paths: List[str] = []
    for tick, raw in _SPEC_PATH_RE.findall(text):
        path = raw.strip().rstrip(".,;:")
        if not path or ".." in path or path.startswith(("http/", "https/")):
            continue
        if (tick or path.endswith("/") or path.count("/") >= 2 or "." in path.rsplit("/", 1)[-1]) and path not in paths:
            paths.append(path)
    return paths


def _resolve_clause(item: Any, attr: str, prefix: str, idx: int) -> Tuple[str, str]:
    fallback = f"{prefix}-{idx:03d}"
    raw = item.strip() if isinstance(item, str) else str(getattr(item, "text", ""))
    if not isinstance(item, str) and (cid := getattr(item, attr, None)):
        return str(cid), raw
    if (m := _CLAUSE_ID_RE.match(raw.strip())) and m.group(1).startswith(prefix):
        return m.group(1), m.group(2).strip()
    return fallback, raw


def _render_spec_invariants(spec: Any) -> List[str]:
    """Emit deterministic DarkIR requirement and non-goal assertions from a duck-typed SpecDocument."""
    lines: List[str] = []
    req_items = getattr(spec, "requirements", None) or getattr(spec, "acceptance_criteria", None) or ()
    for idx, item in enumerate(req_items, start=1):
        req_id, text = _resolve_clause(item, "req_id", "REQ", idx)
        ident = _safe_ident(req_id, f"REQ_{idx:03d}")
        note = _sanitize_note(text)
        lines.append(f"        assert req.{ident} == satisfied" + (f" // {note}" if note else ""))

    for idx, item in enumerate(getattr(spec, "non_goals", None) or (), start=1):
        ng_id, text = _resolve_clause(item, "ng_id", "NG", idx)
        ident = _safe_ident(ng_id, f"NG_{idx:03d}")
        note = _sanitize_note(text)
        lines.append(f"        assert non_goal.{ident} == forbidden" + (f" // {note}" if note else ""))
        declared = [str(p).strip() for p in (getattr(item, "forbidden_paths", ()) if not isinstance(item, str) else ()) if str(p).strip()]
        seen_paths: List[str] = []
        for p in [*declared, *_extract_forbidden_paths(text)]:
            safe_p = strip_secrets(p).replace("\\", "/").replace('"', "").replace("\n", "").replace("\r", "")
            if safe_p and safe_p not in seen_paths:
                seen_paths.append(safe_p)
                lines.append(f'        assert forbidden_path.{ident} != "{safe_p}"')
    return lines


class IntentTranspiler:
    """Transpiles natural language requirements into 8-strata DarkIR specifications with SMT proving."""

    def __init__(self, bridge: Optional[RustDarkLangBridge] = None) -> None:
        self.bridge = bridge or RustDarkLangBridge()

    def infer_domain(self, requirement: str) -> str:
        """Infers the appropriate DarkOS taxonomy domain from requirement keywords."""
        lower = requirement.lower()
        for domain, keywords in DOMAIN_KEYWORDS.items():
            if any(kw in lower for kw in keywords):
                return domain
        return "foundational"

    def derive_intent_name(self, requirement: str) -> str:
        """Constructs a deterministic PascalCase intent identifier from requirement words."""
        cleaned = re.sub(r"[^A-Za-z0-9\s]", " ", requirement).strip()
        words = [w.capitalize() for w in cleaned.split() if w]
        if not words:
            return "AutonomousFeature"
        name = "".join(words[:4])
        return name if name[0].isalpha() else f"Intent{name}"

    def transpile_to_darkir(
        self,
        requirement: str,
        domain: Optional[str] = None,
        target_repo: Optional[str] = None,
        gear: int = 2,
        timeout: int = 3600,
        spec: Optional[Any] = None,
    ) -> str:
        """Constructs standard 8-strata DarkIR manifest syntax, optionally bound to SpecDocument clauses."""
        clean_req = strip_secrets(requirement).strip()
        spec_domain = getattr(spec, "domain", None) if spec is not None else None
        target_domain = (
            domain if domain in TAXONOMY_DOMAINS
            else (spec_domain if spec_domain in TAXONOMY_DOMAINS else self.infer_domain(clean_req))
        )
        intent_name = self.derive_intent_name(clean_req)
        repo_coord = target_repo or f"darkos://ecosystem/{target_domain}/target"
        invariant_lines = [
            "        assert no_absolute_paths",
            "        assert zero_destructive_mv",
            "        assert test_coverage >= 0.90",
            "        assert lateral_writes == blocked",
        ]
        if spec is not None:
            invariant_lines.extend(_render_spec_invariants(spec))
        invariants_block = "\n".join(invariant_lines)

        return f"""// ==============================================================================
// DarkLang Manifest: Transpiled from Natural Language Intent
// Auto-generated by DarkOS IntentTranspiler (Standard 30 / Standard 41)
// ==============================================================================

intent "{intent_name}" {{
    epoch: "2026-Q3"
    horizon: meso
    tier: 10
    author: "DarkOS IntentTranspiler Swarm"

    invariants {{
{invariants_block}
    }}

    target {{
        repo: "{repo_coord}"
        branch: "main"
    }}
}}

workflow "BuildAndVerify" {{
    gear: {gear}
    timeout: {timeout}

    phase "Preparation" {{
        horizon: micro
        step "CheckCleanTree" {{
            horizon: nano
            git status --porcelain
            verify "git.status == clean"
        }}
    }}

    phase "Implementation" {{
        horizon: micro
        step "ExecuteSynthesis" {{
            horizon: nano
            exec "uv run pytest test/ -q"
            verify "build.exit_code == 0"
        }}
    }}

    phase "Verification" {{
        horizon: micro
        step "RunTests" {{
            horizon: nano
            run "cargo test --quiet"
            assert "tests.failed == 0"
        }}
        step "AuditCompliance" {{
            horizon: nano
            run "./scripts/verify_factory_compliance.sh ."
            assert "compliance.grade == A"
        }}
    }}
}}
"""

    def compile_and_verify(
        self,
        requirement: str,
        output_path: Optional[Union[str, Path]] = None,
        domain: Optional[str] = None,
        target_repo: Optional[str] = None,
        gear: int = 2,
        timeout: int = 3600,
        spec: Optional[Any] = None,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Transpiles intent and proves mathematical invariants via the Rust SMT solver."""
        darkir_code = self.transpile_to_darkir(
            requirement=requirement, domain=domain, target_repo=target_repo,
            gear=gear, timeout=timeout, spec=spec,
        )
        with tempfile.NamedTemporaryFile(suffix=".dark", mode="w", delete=False) as tf:
            # flowscope: ignore[CWE-079] - writing generated DarkIR to local tempfile for SMT verification
            tf.write(darkir_code)
            tf_path = Path(tf.name)
        try:
            if self.bridge.is_available():
                is_valid, report = self.bridge.check(tf_path, json_mode=True)
            else:
                is_valid = False
                report = {"is_valid": False, "errors_count": 1, "error": MISSING_BINARY_HINT, "stderr": MISSING_BINARY_HINT}
            if is_valid and output_path:
                out = Path(output_path).resolve()
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(darkir_code, encoding="utf-8")
            return is_valid, darkir_code, report if isinstance(report, dict) else {"raw": report}
        finally:
            if tf_path.exists():
                tf_path.unlink()
