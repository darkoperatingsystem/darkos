# Quarantine Lifecycle Maintenance Dossier: Storage Budgets, Retention & Cold Archiving

**Lifecycle Timestamp:** `2026-09-27T12:11:18.045100+00:00`  
**Milestone:** 62 (`CAP-QUARANTINE-LIFECYCLE`)  
**Status:** CERTIFIED & CONVERGED  
**Subsystem:** `darkos.quarantine`  

---

## 1. Executive Summary

Milestone 62 introduces the production-grade retention engine and disk quota subsystem (`CAP-QUARANTINE-LIFECYCLE`) for the Dark Software Factory Operating System. It establishes automated storage budgeting, candidate eviction, and verified cold archive compression across `~/.cache/darkos/quarantine/`.

- **Current Quarantine Usage:** `1.01 MB` across `160` entries and `1,879` files
- **Storage Quota Status:** `OK` (Usage: `0.01%` of 10.00 GB budget; `32.0%` of 500 entry limit)
- **Candidates Evaluated for Pruning:** `159` workspaces
- **Admitted Workspaces Protected:** `56` repositories across `7` taxonomy domains
- **Compression & Integrity Invariant:** Verified `.tar.gz` with member readability check and streaming SHA-256 calculation (`Inv-Archive-Integrity-62`) before source deletion
- **Restoration Invariant:** Tar Slip path traversal rejection (`Inv-Archive-Traversal-62`) protecting against escape attacks

---

## 2. Category Storage Breakdown

| Category | Size | Files | Entries | Status | Role |
|---|---|---|---|---|---|
| `admitted` | 676 KB | 1,218 | 103 | Protected | Quality-gated (Grade A/B) and taxonomy-partitioned repositories |
| `raw_crawls` | 353 KB | 660 | 56 | Scanned | Raw external ingest clones |
| `archives` | 0 B | 0 | 0 | Cold Storage | Verified `.tar.gz` compressed archives |
| `scratch` | 0 B | 0 | 0 | Transient | Temporary test and remediation worktrees |
| `other` | 2 B | 1 | 1 | Unclassified | Root metadata files |

---

## 3. Policy-Driven Retention & Maintenance Workflow

The unified lifecycle manager (`QuarantineLifecycleManager`) executes a 5-step maintenance cycle:
1. **Pre-Action Metrics:** Measure quarantine cache size and evaluate quota thresholds (`QuarantineStorageTracker`).
2. **Candidate Pruning:** Evict unadmitted Grade D/F workspaces, expired shallow clones, orphan worktrees, and remediation scratch directories with dry-run safety by default (`Inv-Prune-Safety-62`).
3. **Cold Archive Compression:** Compress admitted repositories into `.tar.gz` archives, verify archive member readability and SHA-256 hash, and safely remove source uncompressed directories (`Inv-Archive-Integrity-62`).
4. **Post-Action Metrics:** Re-measure quarantine cache to calculate net space reclaimed and post-action quota status.
5. **Dossier & Telemetry Synthesis:** Produce structured `LifecycleReport` with human and machine-readable output.

---

## 4. Architectural Invariants Verification

| Invariant ID | Target | Status | Verification Evidence |
|---|---|---|---|
| **Inv-Quota-Precision-62** | Storage calculation must traverse files without following external symlinks to prevent escaping containment. | `VERIFIED` | Unit test `test_storage_tracker_symlink_containment` passing. |
| **Inv-Prune-Safety-62** | Pruning operations must default to dry-run mode and shield admitted Grade A/B repositories. | `VERIFIED` | Unit tests `test_prune_grade_eviction`, `test_admitted_repo_protection` passing. |
| **Inv-Archive-Integrity-62** | Source directory deletion post-archiving is strictly forbidden unless member check and SHA-256 verify. | `VERIFIED` | Unit tests `test_archive_single_repo_success`, `test_archive_keep_source` passing. |
| **Inv-Archive-Traversal-62** | Unpack operations must reject archive members with absolute paths or parent traversal components (`..`). | `VERIFIED` | Unit test `test_unpack_tar_slip_rejection` passing with `ArchiveSecurityError`. |
| **Inv-LOC-62** | All source modules adhere to Standard 31/38 complexity budgets ($\le 250$ domain, $\le 300$ commands/models, $\le 350$ tests). | `VERIFIED` | Total LOC audit: 9 Python modules totaling 1,487 LOC (max 290 LOC). |

---

## 5. Architectural Standards Compliance

- **Standard 50 (Quarantined External Ingestion & Containment):** Fully compliant.
- **Standard 31 / 38 (Stratified Complexity Budgets):** 100% compliant across all 9 modules.
- **Standard 43 (Capability Manifest):** Registered `CAP-QUARANTINE-LIFECYCLE` in `docs/capabilities.json` and `docs/CAPABILITIES.md`.
- **Standard 44 (Pre-Commit Changelog):** Synchronized in `docs/CHANGELOG.md`.
- **Standard 49 (Universal Fast Python Toolchain):** Executed via `uv run`.
