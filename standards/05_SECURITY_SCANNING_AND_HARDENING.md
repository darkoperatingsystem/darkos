# Standard 05: Security Scanning, Hardening & Vulnerability Remediation

## Overview
Security is an enforced compile-time and runtime invariant. All codebases must maintain a **Grade A ($\ge$ 95/100)** security posture evaluated against OWASP Top 10, CWE, and CVSS 3.1 standards.

---

## 1. Zero-Tolerance Insecure Patterns & Rules

### Rule 1: No Pipe-to-Shell (`curl | bash`)
* **Insecure:** `curl -sSL https://example.com/install.sh | bash`
* **Secure:**
  ```bash
  TMP_DIR="$(mktemp -d -t tool-install-XXXXXX)"
  trap 'rm -rf "$TMP_DIR"' EXIT
  INSTALL_SCRIPT="$TMP_DIR/install.sh"
  curl -fsSL "https://example.com/install.sh" -o "$INSTALL_SCRIPT"
  # Inspect / verify checksum
  bash "$INSTALL_SCRIPT"
  ```

### Rule 2: No Shell Command Injection
* **Insecure:** `callCommand ("mmdc -i " ++ src ++ " -o " ++ out)` or `os.system(...)`
* **Secure:** Always invoke processes directly with discrete argument vectors:
  - Haskell: `System.Process.callProcess "mmdc" ["-i", src, "-o", svg]`
  - Python: `subprocess.run(["mmdc", "-i", src, "-o", svg], check=True)`
  - Go: `exec.Command("mmdc", "-i", src, "-o", svg).Run()`

### Rule 3: No Hardcoded Secrets or Default Passwords
* **Insecure:** `URI = "bolt://localhost:7687"; AUTH = ("neo4j", "password")`
* **Secure:** Read strictly from environment variables with parameter substitution:
  - Python: `os.getenv("NEO4J_PASSWORD", "default")`
  - Docker Compose: `${NEO4J_AUTH:-neo4j/password}`

### Rule 4: Deterministic Resource Lifecycle (Context Managers)
* **Insecure:** `f = open("data.cypher"); query = f.read()` (leaks file descriptor on exception)
* **Secure:**
  - Python: `with open("data.cypher", "r", encoding="utf-8") as f: ...`
  - Java: `try (BufferedReader br = new BufferedReader(...)) { ... }`

### Rule 5: Target Output Sanitization & Injection Prevention
* When generating database queries (Cypher, SQL, SPARQL):
  - Escape single quotes (`\'`) and backslashes (`\\\\`).
  - Sanitize identifiers so untrusted model names cannot inject syntax keywords.

---

## 2. Security Audit & Remediation Lifecycle

```mermaid
flowchart LR
    A["1. Automated Security Scan"] --> B["2. CVSS 3.1 & OWASP Classification"]
    B --> C["3. Document in .security-reports/"]
    C --> D["4. Auto-Patch / Remediate Vulnerabilities"]
    D --> E["5. Verify Grade A (Score >= 95)"]
```

### Report Format (`.security-reports/scan-YYYY-MM-DD.md`)
Every audit must record:
1. Executive Summary & Security Grade (A/B/C/D/F)
2. Negative Findings (Insecure Patterns & CVSS scores)
3. Positive Patterns (Secure Coding Practices detected)
4. Specific Remediation Actions taken with before/after diffs.
