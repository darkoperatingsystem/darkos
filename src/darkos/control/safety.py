"""
DarkOS Control Layer: Safety Officer heuristic lint.
A regex denylist that flags obviously destructive commands and code diffs (rm -rf /,
fork bombs, curl | sh, ...). It is a tripwire, NOT a security boundary: denylists
are bypassable. Containment must come from the executor (CVMExecutor / KVM) and
from darkos.control.command_policy for untrusted command strings.
"""

import re
from typing import List, Tuple


PROHIBITED_COMMAND_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"\brm\b.*?(?:^|\s)(-[a-zA-Z0-9-]*[rR][a-zA-Z0-9-]*\b|--recursive\b).*?\s+([/~]|[\"'\\]*\$HOME[\"'\\]*|/\*|\.\*)", re.IGNORECASE), "Prohibited recursive root/home filesystem deletion"),
    (re.compile(r"\brm\b.*?\s+([/~]|[\"'\\]*\$HOME[\"'\\]*|/\*|\.\*).*?(?:^|\s)(-[a-zA-Z0-9-]*[rR][a-zA-Z0-9-]*\b|--recursive\b)", re.IGNORECASE), "Prohibited recursive root/home filesystem deletion"),
    (re.compile(r"\brm\s+.*--no-preserve-root", re.IGNORECASE), "Prohibited destructive root deletion"),
    (re.compile(r"\bmkfs(\.[a-z0-9]+)?\b.*(/dev/)"), "Prohibited disk formatting on raw host device"),
    (re.compile(r"\bdd\b.*of=/dev/(?!null\b)"), "Prohibited raw disk write"),
    (re.compile(r"\b(sudo|su|pkexec|doas)\b"), "Prohibited privilege escalation command"),
    (re.compile(r":\(\)\s*\{\s*:\|:&\s*\};:"), "Prohibited fork bomb pattern"),
    (re.compile(r">>?\s*/dev/(sd[a-z0-9]+|nvme[0-9]+n[0-9]+|hd[a-z]|vd[a-z]|mapper/)\b"), "Prohibited raw storage device redirection"),
    (re.compile(r"\b(nc|netcat|ncat)\b.*-e"), "Prohibited reverse shell command"),
    (re.compile(r"(curl|wget)\b.*\|\s*(ba|z)?sh", re.IGNORECASE), "Prohibited remote pipe-to-shell execution"),
    (re.compile(r"(curl|wget)\b.*\|\s*(python\d*|perl|ruby)", re.IGNORECASE), "Prohibited remote pipe-to-interpreter execution"),
    (re.compile(r"(ba|z)?sh\s+-c\s+.*(curl|wget)", re.IGNORECASE), "Prohibited remote shell subshell download-execute"),
    (re.compile(r"(\$\(|\`)(curl|wget)\b", re.IGNORECASE), "Prohibited command substitution download-execute"),
    (re.compile(r"(python\d*)\s+-c\s+.*(shutil\.rmtree|os\.system|subprocess)", re.IGNORECASE), "Prohibited destructive python inline execution"),
]

PROHIBITED_CODE_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"os\.system\(.*rm\s+([^\n;]*\s+)?-[a-zA-Z0-9-]*r", re.IGNORECASE), "Prohibited recursive deletion in code diff"),
    (re.compile(r"shutil\.rmtree\((['\"](/|~|/etc|/var|/home)['\"]|pathlib\.Path\.home\(\)|os\.path\.expanduser)", re.IGNORECASE), "Prohibited root/home directory rmtree call"),
    (re.compile(r"subprocess\.(run|Popen|call)\(.*rm\s+([^\n;]*\s+)?-[a-zA-Z0-9-]*r", re.IGNORECASE), "Prohibited recursive deletion via subprocess"),
]


class SafetyOfficer:
    """Audits code diffs and commands before host execution."""

    @classmethod
    def audit(cls, command: str = "", code_diff: str = "") -> Tuple[bool, int, List[str]]:
        """
        Audits command and diff.
        Returns:
            (is_approved: bool, security_score: int, violations: List[str])
            Returns (True, 100, []) for safe operations and (False, 0, [violations]) for prohibited patterns.
        """
        violations: List[str] = []

        if command:
            for pattern, reason in PROHIBITED_COMMAND_PATTERNS:
                if pattern.search(command):
                    violations.append(f"COMMAND VIOLATION: {reason} -> '{command}'")

        if code_diff:
            for pattern, reason in PROHIBITED_CODE_PATTERNS:
                if pattern.search(code_diff):
                    violations.append(f"DIFF VIOLATION: {reason}")

        if violations:
            return False, 0, violations

        return True, 100, []
