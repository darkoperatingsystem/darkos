# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| `main` | Yes (fixes land here first) |
| Latest release | Yes |
| Older releases | No. Upgrade to the latest release. |

## Reporting a vulnerability

**Do not open a public GitHub issue, pull request, or discussion for a security
report.** Public reports expose users before a fix exists.

Report privately using GitHub private vulnerability reporting:

1. Go to <https://github.com/darkoperatingsystem/darkos/security/advisories/new>
   (or the repository's **Security** tab, then **Report a vulnerability**).
2. Include the affected version or commit, the steps to reproduce, and the
   impact as you understand it. A proof of concept is welcome.

If GitHub reporting is unavailable to you, use the fallback contact:
<bil@bilism.org>

We aim to acknowledge a report within 5 business days. We will confirm whether the report is in scope,
work with you on a fix and a disclosure timeline, and credit you in the advisory
if you want credit. Please allow a reasonable window before any public
disclosure.

## Scope

In scope: the code in this repository, including the `darkos`, `dark-os`, and
`darkosd` entry points, the Kubernetes operator entry point, the sandbox and
appliance images under `docker/`, and the bundled native `darklang` runtime.

Out of scope:

- Vulnerabilities in third-party coding agents, LLM providers, or other tools
  that DarkOS invokes. Report those to their maintainers.
- Output quality of AI-generated code that does not create a security issue in
  DarkOS itself.
- Findings that require an attacker who already has the operator's local account
  or credentials, unless DarkOS widens that access beyond what its documentation
  states.

## Safe harbor

We will not pursue action against researchers who make a good-faith effort to
follow this policy: they test only against systems they own or are authorized to
test, avoid privacy violations and service disruption, and report privately.
