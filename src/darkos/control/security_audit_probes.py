"""Config/behaviour-inspecting OWASP probes (A04, A05, A06, A08) for EnterpriseSecurityAuditor."""

import re
from pathlib import Path
from typing import List

from .security_audit_types import OWASPCheckResult


class ConfigProbesMixin:
    root: Path

    def probe_insecure_design(self) -> OWASPCheckResult:
        """A04: Insecure Design - behaviourally exercises the LLM circuit breaker."""
        from .llm import CircuitBreaker
        cb = CircuitBreaker(failure_threshold=3, recovery_timeout=3600.0)
        closed_ok = cb.state == "CLOSED" and cb.can_execute()
        for _ in range(3):
            cb.record_failure()
        opens = cb.state == "OPEN" and not cb.can_execute()
        ok = closed_ok and opens
        return OWASPCheckResult(
            "A04:2021", "Insecure Design (LLM Circuit Breaker)",
            "PASSED" if ok else "FAILED", 0.0 if ok else 5.0,
            "CircuitBreaker opened and rejected requests after 3 consecutive failures (exercised at runtime). "
            "Retry clamps and dual-gate introspection are NOT verified by this probe."
            if ok else "CircuitBreaker did not open/reject after repeated failures.",
            "Add executable checks for retry clamps and dual-gate introspection."
        )

    def probe_misconfiguration(self) -> OWASPCheckResult:
        """A05: Security Misconfiguration - inspects real CVM network default and scans for private keys."""
        from ..isolation.cvm import CVMExecutor
        offline_default = bool(CVMExecutor().offline)
        key_re = re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----[ \t]*(?:\\n|\r?\n)")
        leaks: List[str] = []
        src = self.root / "src"
        if src.is_dir():
            for f in sorted(src.rglob("*.py")):
                try:
                    if key_re.search(f.read_text(encoding="utf-8", errors="ignore")):
                        leaks.append(str(f.relative_to(self.root)))
                except OSError:
                    continue
        name = "Security Misconfiguration (CVM Network Default & Hardcoded Keys)"
        if leaks:
            return OWASPCheckResult(
                "A05:2021", name, "FAILED", 9.0,
                f"Hardcoded private key material in: {', '.join(leaks)}.",
                "Remove embedded keys; generate ephemeral keys at runtime."
            )
        if not offline_default:
            return OWASPCheckResult(
                "A05:2021", name, "FAILED", 5.3,
                "CVMExecutor defaults to bridge networking (offline=False); containers are NOT offline by default. "
                "No hardcoded private keys found in src/.",
                "Default CVMExecutor/runtime config to offline=True (--network none) or opt in to network explicitly."
            )
        return OWASPCheckResult(
            "A05:2021", name, "PASSED", 0.0,
            "CVMExecutor defaults to offline (--network none); no hardcoded private keys found in src/.",
            "Maintain ephemeral in-memory key generation."
        )

    def probe_vulnerable_components(self) -> OWASPCheckResult:
        """A06: Vulnerable Components - checks a dependency lockfile exists (no CVE scan is performed)."""
        name = "Vulnerable Components (Dependency Lockfile Presence)"
        if not (self.root / "pyproject.toml").is_file():
            return OWASPCheckResult(
                "A06:2021", name, "NOT_VERIFIED", 0.0,
                f"No pyproject.toml under {self.root}; dependency manifest cannot be assessed.",
                "Run against a repo root containing pyproject.toml."
            )
        locks = [n for n in ("uv.lock", "poetry.lock", "requirements.lock") if (self.root / n).is_file()]
        ok = bool(locks)
        return OWASPCheckResult(
            "A06:2021", name,
            "PASSED" if ok else "FAILED", 0.0 if ok else 5.0,
            f"Lockfile present ({locks[0]}). No CVE scan performed by this probe; run pip-audit separately."
            if ok else "pyproject.toml present but no lockfile (uv.lock/poetry.lock/requirements.lock).",
            "Commit a lockfile and run continuous pip-audit scans."
        )

    def probe_integrity_failures(self) -> OWASPCheckResult:
        """A08: Data Integrity - recomputes SHA-256 of every module listed in the normative manifest."""
        import hashlib
        import json
        name = "Software & Data Integrity (Normative Ontology SHA-256 Manifest)"
        mdir = self.root / "ontology" / "normative"
        manifest = mdir / "manifest.json"
        if not manifest.is_file():
            return OWASPCheckResult(
                "A08:2021", name, "NOT_VERIFIED", 0.0,
                f"No ontology/normative/manifest.json under {self.root}; integrity cannot be assessed.",
                "Run against a repo root with a normative ontology manifest."
            )
        try:
            modules = json.loads(manifest.read_text(encoding="utf-8")).get("modules", [])
        except (OSError, ValueError, AttributeError) as exc:
            return OWASPCheckResult("A08:2021", name, "FAILED", 7.5, f"Manifest unreadable: {exc}",
                                    "Regenerate and commit the manifest.")
        bad: List[str] = []
        for m in modules:
            f = mdir / str(m.get("file", ""))
            if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != m.get("sha256"):
                bad.append(str(m.get("file")))
        ok = bool(modules) and not bad
        return OWASPCheckResult(
            "A08:2021", name,
            "PASSED" if ok else "FAILED", 0.0 if ok else 7.5,
            f"{len(modules)} ontology modules match their SHA-256 manifest. "
            "Cosign/SLSA attestations are NOT verified by this probe."
            if ok else f"Manifest hash mismatch/missing for: {', '.join(bad) or 'empty manifest'}.",
            "Verify signatures and manifests prior to loading."
        )
