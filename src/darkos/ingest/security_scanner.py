"""Automated security scanning and secrets detection for quarantine evaluation (Standard 50)."""

from __future__ import annotations

import os
from pathlib import Path
import re
from typing import List, Tuple


class SecurityScanner:
    """Scans repository files for hardcoded secrets, private keys, and insecure shell patterns."""

    MAX_SCORE = 15.0
    MAX_FILE_SIZE = 1024 * 1024  # 1 MB clamp

    # Critical patterns that trigger an immediate fatal BREACH (0 pts, Grade D/F)
    CRITICAL_PATTERNS = [
        (r"\bAKIA[0-9A-Z]{16}\b", "AWS Access Key ID"),
        (r"\bgh[pousr]_[A-Za-z0-9_]{36,255}\b", "GitHub Personal Access Token"),
        (r"-----BEGIN (?:RSA|OPENSSH|EC|PGP|DSA)?\s*PRIVATE KEY-----", "Hardcoded Private Key"),
        (r"\bxox[baprs]-[0-9]{10,13}-[0-9]{10,13}-[a-zA-Z0-9]{24,34}\b", "Slack API Token"),
    ]

    # Warning patterns that deduct points without fatal breach
    WARNING_PATTERNS = [
        (r"(?i)(?:api_key|secret_key|auth_token)\s*[:=]\s*['\"][A-Za-z0-9_\-]{20,}['\"]", "Generic High-Entropy API Key"),
        (r"(?:curl|wget)\s+[^|\n]+(?:\|\s*(?:ba)?sh)", "Insecure Pipe-to-Shell Pattern (Standard 05)"),
    ]

    @classmethod
    def is_binary(cls, path: Path) -> bool:
        """Determines if a file is binary by inspecting initial chunk."""
        try:
            with open(path, "rb") as f:
                chunk = f.read(1024)
                return b"\x00" in chunk
        except OSError:
            return True

    @classmethod
    def scan_file(cls, path: Path) -> Tuple[bool, List[str], List[str]]:
        """Scans a single file. Returns (is_critical, breaches, warnings)."""
        breaches: List[str] = []
        warnings: List[str] = []

        try:
            content = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return False, breaches, warnings

        for pattern, desc in cls.CRITICAL_PATTERNS:
            if re.search(pattern, content):
                breaches.append(f"{desc} detected in {path.name}")

        for pattern, desc in cls.WARNING_PATTERNS:
            if re.search(pattern, content):
                warnings.append(f"{desc} detected in {path.name}")

        return len(breaches) > 0, breaches, warnings

    @classmethod
    def scan_repository(cls, repo_path: Path) -> Tuple[float, str, List[str]]:
        """Scans a repository tree. Returns (score, verdict, findings)."""
        all_breaches: List[str] = []
        all_warnings: List[str] = []

        for root, dirs, files in os.walk(repo_path):
            # Prune .git and hidden control directories
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
            for file_name in files:
                file_path = Path(root) / file_name
                try:
                    if file_path.stat().st_size > cls.MAX_FILE_SIZE or cls.is_binary(file_path):
                        continue
                except OSError:
                    continue

                is_crit, breaches, warns = cls.scan_file(file_path)
                rel_path = file_path.relative_to(repo_path)
                for b in breaches:
                    all_breaches.append(f"[{rel_path}] {b}")
                for w in warns:
                    all_warnings.append(f"[{rel_path}] {w}")

        if all_breaches:
            # Fatal breach -> 0.0 pts, BREACH verdict (Inv-Sec-59.2)
            return 0.0, "BREACH", all_breaches + all_warnings

        if all_warnings:
            # Minor warnings -> 8.0 pts deduction
            score = max(5.0, cls.MAX_SCORE - (len(all_warnings) * 4.0))
            return score, "WARNING", all_warnings

        return cls.MAX_SCORE, "CLEAN", ["No credential leakage or insecure patterns detected."]
