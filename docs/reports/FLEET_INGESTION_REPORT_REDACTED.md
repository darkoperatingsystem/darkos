# Fleet Ingestion & Qualification Dossier (redacted)

> **Redacted copy.** Repository names in this run are replaced with `repo-NN` labels; scores, grades, domains and verdicts are unchanged. The unredacted dossier stays in the private upstream.


**Audit Timestamp:** 2026-09-26T11:42:41.283868+00:00 | **Target Fleet:** the maintainer's personal GitHub account
**Discovered:** 74 | **Evaluated:** 74 | **Average Score:** 45.5/100.0

---

## 1. Executive Summary

| Disposition | Count | Percentage | Minimum Bar |
|---|---|---|---|
| **Admitted (Grade A/B)** | 11 | 14.9% | Score $\ge 70.0$, Clean Security |
| **Remediation Retained (Grade C)** | 26 | 35.1% | Score $50.0 - 69.9$, Fixable Gaps |
| **Rejected (Grade D/F / Breach)** | 37 | 50.0% | Score $< 50.0$ or Security Breach |

### Quality Grade Distribution

- **Grade A ($\ge 85.0$):** 5 repos
- **Grade B ($70.0 - 84.9$):** 6 repos
- **Grade C ($50.0 - 69.9$):** 26 repos
- **Grade D/F ($< 50.0$):** 37 repos

---

## 2. 6-Pillar Quality Matrix Analysis

| Pillar Name | Weight | Fleet Average | Standard |
|---|---|---|---|
| Codebase Health & AST | 20.0 pts | 8.49 pts | Standard 31 (SLOC $\le 250$) |
| Testing Rigor | 20.0 pts | 2.38 pts | Standard 03 (Coverage $\ge 90\%$) |
| Documentation & Context | 15.0 pts | 10.30 pts | Standard 44 (Changelogs & Guides) |
| Buildability & Automation | 15.0 pts | 4.86 pts | Standard 49 ('uv' Primacy) |
| Security Posture & Secrets | 10.0 pts | 14.19 pts | Standard 05 (Zero Leaks Gate) |
| Architectural Taxonomy Fit | 10.0 pts | 5.25 pts | Standard 50 (9-Domain Model) |

---

## 3. 9-Domain Ecosystem Classification Distribution

| Taxonomy Domain | Repository Count | Fleet Share |
|---|---|---|
| `software-engineering` | 51 | 68.9% |
| `infrastructure-devops` | 5 | 6.8% |
| `cybersecurity` | 5 | 6.8% |
| `data-science` | 3 | 4.1% |
| `hardware-iot` | 3 | 4.1% |
| `autonomous-ai` | 3 | 4.1% |
| `media-rendering` | 2 | 2.7% |
| `ontologies-semantics` | 1 | 1.4% |
| `systems-programming` | 1 | 1.4% |

---

## 4. Admitted Repositories Catalog

| Repository | Grade | Score | Domain | Status | Skills |
|---|---|---|---|---|---|
| `repo-01` | **A** | 86.4 | `software-engineering` | Admitted | 0 |
| `repo-02` | **A** | 90.3 | `software-engineering` | Admitted | 0 |
| `repo-03` | **B** | 77.5 | `software-engineering` | Admitted | 0 |
| `repo-04` | **B** | 78.3 | `cybersecurity` | Admitted | 0 |
| `repo-05` | **B** | 83.9 | `cybersecurity` | Admitted | 0 |
| `repo-06` | **B** | 71.1 | `infrastructure-devops` | Admitted | 0 |
| `repo-07` | **B** | 81.0 | `hardware-iot` | Admitted | 0 |
| `repo-08` | **B** | 72.0 | `autonomous-ai` | Admitted | 0 |
| `repo-09` | **A** | 88.6 | `cybersecurity` | Admitted | 0 |
| `repo-10` | **A** | 91.0 | `cybersecurity` | Admitted | 0 |
| `repo-11` | **A** | 86.0 | `data-science` | Admitted | 0 |

---

## 5. Remediation Backlog (Grade C Candidates)

| Repository | Grade | Score | Domain | Remediation Focus |
|---|---|---|---|---|
| `repo-12` | C | 51.5 | `software-engineering` | Score 51.5 (Grade C); retained in quarantine for remediation. |
| `repo-13` | C | 53.5 | `software-engineering` | Score 53.5 (Grade C); retained in quarantine for remediation. |
| `repo-14` | C | 51.5 | `software-engineering` | Score 51.5 (Grade C); retained in quarantine for remediation. |
| `repo-15` | C | 52.0 | `ontologies-semantics` | Score 52.0 (Grade C); retained in quarantine for remediation. |
| `repo-16` | C | 53.5 | `software-engineering` | Score 53.5 (Grade C); retained in quarantine for remediation. |
| `repo-17` | C | 51.5 | `software-engineering` | Score 51.5 (Grade C); retained in quarantine for remediation. |
| `repo-18` | C | 60.0 | `media-rendering` | Score 60.0 (Grade C); retained in quarantine for remediation. |
| `repo-19` | C | 50.0 | `cybersecurity` | Score 50.0 (Grade C); retained in quarantine for remediation. |
| `repo-20` | C | 51.5 | `software-engineering` | Score 51.5 (Grade C); retained in quarantine for remediation. |
| `repo-21` | C | 51.5 | `software-engineering` | Score 51.5 (Grade C); retained in quarantine for remediation. |
| `repo-22` | C | 51.5 | `software-engineering` | Score 51.5 (Grade C); retained in quarantine for remediation. |
| `repo-23` | C | 53.5 | `software-engineering` | Score 53.5 (Grade C); retained in quarantine for remediation. |
| `repo-24` | C | 51.5 | `software-engineering` | Score 51.5 (Grade C); retained in quarantine for remediation. |
| `repo-25` | C | 53.5 | `software-engineering` | Score 53.5 (Grade C); retained in quarantine for remediation. |
| `repo-26` | C | 56.5 | `hardware-iot` | Score 56.5 (Grade C); retained in quarantine for remediation. |
| `repo-27` | C | 55.0 | `software-engineering` | Score 55.0 (Grade C); retained in quarantine for remediation. |
| `repo-28` | C | 51.5 | `software-engineering` | Score 51.5 (Grade C); retained in quarantine for remediation. |
| `repo-29` | C | 51.5 | `software-engineering` | Score 51.5 (Grade C); retained in quarantine for remediation. |
| `repo-30` | C | 59.3 | `data-science` | Score 59.3 (Grade C); retained in quarantine for remediation. |
| `repo-31` | C | 51.5 | `software-engineering` | Score 51.5 (Grade C); retained in quarantine for remediation. |
| `repo-32` | C | 51.5 | `software-engineering` | Score 51.5 (Grade C); retained in quarantine for remediation. |
| `repo-33` | C | 51.5 | `software-engineering` | Score 51.5 (Grade C); retained in quarantine for remediation. |
| `repo-34` | C | 55.0 | `hardware-iot` | Score 55.0 (Grade C); retained in quarantine for remediation. |
| `repo-35` | C | 51.5 | `software-engineering` | Score 51.5 (Grade C); retained in quarantine for remediation. |
| `repo-36` | C | 51.5 | `software-engineering` | Score 51.5 (Grade C); retained in quarantine for remediation. |
| `repo-37` | C | 53.5 | `software-engineering` | Score 53.5 (Grade C); retained in quarantine for remediation. |

---

## 6. Complete Inventory & Audit Logs

| Repository | Score | Grade | Security | Domain | Verdict |
|---|---|---|---|---|---|
| `repo-10` | 91.0 | A | CLEAN | `data-science` | ADMITTED |
| `repo-02` | 90.3 | A | CLEAN | `software-engineering` | ADMITTED |
| `repo-09` | 88.6 | A | CLEAN | `cybersecurity` | ADMITTED |
| `repo-01` | 86.4 | A | CLEAN | `software-engineering` | ADMITTED |
| `repo-11` | 86.0 | A | CLEAN | `autonomous-ai` | ADMITTED |
| `repo-05` | 83.9 | B | WARNING | `systems-programming` | ADMITTED |
| `repo-07` | 81.0 | B | CLEAN | `hardware-iot` | ADMITTED |
| `repo-04` | 78.3 | B | WARNING | `autonomous-ai` | ADMITTED |
| `repo-03` | 77.5 | B | CLEAN | `data-science` | ADMITTED |
| `repo-38` | 74.7 | D/F | BREACH | `autonomous-ai` | REJECTED |
| `repo-08` | 72.0 | B | CLEAN | `autonomous-ai` | ADMITTED |
| `repo-06` | 71.1 | B | WARNING | `autonomous-ai` | ADMITTED |
| `repo-18` | 60.0 | C | CLEAN | `media-rendering` | REMEDIATE |
| `repo-39` | 59.5 | D/F | BREACH | `software-engineering` | REJECTED |
| `repo-30` | 59.3 | C | CLEAN | `media-rendering` | REMEDIATE |
| `repo-26` | 56.5 | C | CLEAN | `hardware-iot` | REMEDIATE |
| `repo-27` | 55.0 | C | CLEAN | `systems-programming` | REMEDIATE |
| `repo-34` | 55.0 | C | CLEAN | `hardware-iot` | REMEDIATE |
| `repo-13` | 53.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-16` | 53.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-23` | 53.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-25` | 53.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-37` | 53.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-15` | 52.0 | C | CLEAN | `ontologies-semantics` | REMEDIATE |
| `repo-12` | 51.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-14` | 51.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-17` | 51.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-20` | 51.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-21` | 51.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-22` | 51.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-24` | 51.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-28` | 51.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-29` | 51.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-31` | 51.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-32` | 51.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-33` | 51.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-35` | 51.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-36` | 51.5 | C | CLEAN | `general-engineering` | REMEDIATE |
| `repo-19` | 50.0 | C | CLEAN | `cybersecurity` | REMEDIATE |
| `repo-40` | 31.0 | D/F | CLEAN | `infrastructure-devops` | REJECTED |
| `repo-41` | 31.0 | D/F | CLEAN | `systems-programming` | REJECTED |
| `repo-42` | 31.0 | D/F | CLEAN | `infrastructure-devops` | REJECTED |
| `repo-43` | 31.0 | D/F | CLEAN | `infrastructure-devops` | REJECTED |
| `repo-44` | 31.0 | D/F | CLEAN | `data-science` | REJECTED |
| `repo-45` | 31.0 | D/F | CLEAN | `autonomous-ai` | REJECTED |
| `repo-46` | 29.5 | D/F | CLEAN | `systems-programming` | REJECTED |
| `repo-47` | 29.5 | D/F | CLEAN | `media-rendering` | REJECTED |
| `repo-48` | 27.0 | D/F | CLEAN | `cybersecurity` | REJECTED |
| `repo-49` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-50` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-51` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-52` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-53` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-54` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-55` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-56` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-57` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-58` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-59` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-60` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-61` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-62` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-63` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-64` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-65` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-66` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-67` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-68` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-69` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-70` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-71` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-72` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-73` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
| `repo-74` | 26.0 | D/F | CLEAN | `general-engineering` | REJECTED |
