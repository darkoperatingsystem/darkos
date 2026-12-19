"""Result type shared by the OWASP audit modules."""

from dataclasses import dataclass


@dataclass
class OWASPCheckResult:
    """Individual OWASP Top 10 check result."""
    category: str
    name: str
    status: str
    cvss_score: float
    evidence: str
    remediation: str

    @property
    def passed(self) -> bool:
        return self.status == "PASSED"
