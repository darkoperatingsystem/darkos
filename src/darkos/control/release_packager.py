"""
DarkOS Control Layer: Post-Build Ontology, Compliance & Release Packaging (Phase 5).
Transforms a verified build into a signed, ontologically consistent release candidate
on a ``factory/<milestone>-<phase>`` branch ready for ``darkos approve``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import subprocess
from typing import Any, Dict, List, Optional, Union

from ..crypto.identity import ComponentPKIEngine
from ..crypto.models import KeyType
from ..ontology.product_ontology import (
    propose_product_ontology,
    run_post_build_ontology_hook,
)
from ..supplychain.sbom_extractors import extract_all_components
from ..supplychain.sbom_generators import CycloneDXGenerator
from .capabilities import CapabilityRegistry
from .changelog import ChangelogManager
from .git import GitCommitter


@dataclass
class PackagingReport:
    """Structured telemetry report emitted by ReleasePackager."""

    branch: str
    commit_sha: Optional[str]
    ontology_lint_ok: bool
    compliance_ok: bool
    capabilities_ok: bool
    changelog_ok: bool
    sbom_path: Optional[Path]
    signature_path: Optional[Path]
    errors: List[str] = field(default_factory=list)


class ReleasePackager:
    """Packages a verified repository into a signed, compliant factory ship branch."""

    def package(
        self,
        repo_path: Union[Path, str],
        milestone: str,
        phase: str,
        test_results: Dict[str, Any],
        sign: bool = True,
        run_compliance: bool = True,
        alignment: Optional[Dict[str, Any]] = None,
    ) -> PackagingReport:
        """Executes ontology hook, compliance/manifest checks, SBOM+signing, and ship commit."""
        root = Path(repo_path).resolve()
        errors: List[str] = []

        # 1. Post-build ontology hook & product ontology proposal
        ontology_lint_ok = self._run_ontology_step(root, errors)

        # 2. Capabilities & changelog status checks (non-blocking when absent)
        capabilities_ok = self._check_capabilities(root)
        changelog_ok = self._check_changelog(root)

        # 3. Factory compliance gate (when script present & enabled)
        compliance_ok = self._run_compliance_gate(root, run_compliance, errors)

        # 4. Emit CycloneDX 1.5 SBOM and optional Ed25519/SHA-256 signature manifest
        sbom_path = self._emit_sbom(root, milestone, phase, errors)
        signature_path = (
            self._sign_release(root, milestone, phase, sbom_path, errors)
            if sign and sbom_path is not None
            else None
        )

        # 5. Atomic commit onto factory/<milestone>-<phase>
        branch = GitCommitter.factory_branch_name(milestone, phase)
        commit_sha: Optional[str] = None
        commit_res = GitCommitter.commit_on_pass(
            target_dir=root,
            milestone=milestone,
            phase=phase,
            test_results=test_results,
            summary=f"ReleasePackager Phase 5 package for {milestone}/{phase}",
            ship_branch=True,
            alignment=alignment,
        )
        if commit_res.branch:
            branch = commit_res.branch
        commit_sha = commit_res.commit_sha
        if not commit_res.success and commit_res.error:
            errors.append(commit_res.error)

        return PackagingReport(
            branch=branch,
            commit_sha=commit_sha,
            ontology_lint_ok=ontology_lint_ok,
            compliance_ok=compliance_ok,
            capabilities_ok=capabilities_ok,
            changelog_ok=changelog_ok,
            sbom_path=sbom_path,
            signature_path=signature_path,
            errors=errors,
        )

    @staticmethod
    def _run_ontology_step(root: Path, errors: List[str]) -> bool:
        ok = True
        try:
            hook_res = run_post_build_ontology_hook(root, dry_run=False, lint=True)
            if not hook_res.get("lint_ok", False):
                ok = False
                errors.extend(hook_res.get("errors") or ["Post-build ontology hook lint failed"])
        except Exception as exc:
            ok = False
            errors.append(f"Ontology hook error: {exc}")

        try:
            prop_res = propose_product_ontology(root, write=True)
            consistency = prop_res.get("consistency") or {}
            if not consistency.get("is_consistent", False):
                ok = False
                errors.extend(consistency.get("violations") or ["Product ontology inconsistent"])
            onto_lint = prop_res.get("ontologic_lint")
            if isinstance(onto_lint, dict) and not onto_lint.get("success", True):
                ok = False
                errors.append(f"OntoLogic lint failed: {onto_lint.get('error') or 'unknown'}")
        except Exception as exc:
            ok = False
            errors.append(f"Product ontology proposal error: {exc}")
        return ok

    @staticmethod
    def _check_capabilities(root: Path) -> bool:
        manifest = root / "docs" / "capabilities.json"
        if not manifest.is_file():
            return False
        ok, _ = CapabilityRegistry.verify_manifest(root, run_commands=False)
        return ok

    @staticmethod
    def _check_changelog(root: Path) -> bool:
        cl_path = ChangelogManager.resolve_changelog(root)
        if not cl_path.is_file():
            return False
        status = ChangelogManager.verify_pre_commit(root)
        return status.exists and not status.drift_detected

    @staticmethod
    def _run_compliance_gate(root: Path, run_compliance: bool, errors: List[str]) -> bool:
        script = root / "scripts" / "verify_factory_compliance.sh"
        if not run_compliance or not script.is_file():
            return True
        try:
            proc = subprocess.run(
                ["bash", str(script), str(root)],
                cwd=str(root),
                capture_output=True,
                text=True,
                timeout=120,
            )
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
                errors.append(f"Compliance check failed: {detail[:240]}")
                return False
            return True
        except Exception as exc:
            errors.append(f"Compliance check error: {exc}")
            return False

    @staticmethod
    def _emit_sbom(
        root: Path, milestone: str, phase: str, errors: List[str]
    ) -> Optional[Path]:
        try:
            components = extract_all_components(root)
            doc = CycloneDXGenerator.generate(
                components,
                metadata={"name": root.name, "version": f"{milestone}-{phase}"},
            )
            out_path = root / "artifacts" / "sbom.json"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
            return out_path
        except Exception as exc:
            errors.append(f"SBOM emission failed: {exc}")
            return None

    @staticmethod
    def _sign_release(
        root: Path,
        milestone: str,
        phase: str,
        sbom_path: Path,
        errors: List[str],
    ) -> Optional[Path]:
        try:
            sbom_bytes = sbom_path.read_bytes()
            sbom_sha256 = hashlib.sha256(sbom_bytes).hexdigest()
            manifest = {
                "schema": "darkos.release.sig/v1",
                "repository": root.name,
                "milestone": milestone,
                "phase": phase,
                "sbom_path": "artifacts/sbom.json",
                "sbom_sha256": sbom_sha256,
            }
            payload_bytes = json.dumps(manifest, sort_keys=True).encode("utf-8")
            kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
            sig_bytes = ComponentPKIEngine.sign(kp.private_bytes, payload_bytes)
            sig_doc = {
                "algorithm": "Ed25519",
                "sha256": hashlib.sha256(payload_bytes).hexdigest(),
                "public_key": kp.public_bytes.hex(),
                "signature": sig_bytes.hex(),
                "manifest": manifest,
            }
            sig_path = root / "artifacts" / "release.sig"
            sig_path.parent.mkdir(parents=True, exist_ok=True)
            sig_path.write_text(json.dumps(sig_doc, indent=2), encoding="utf-8")
            return sig_path
        except Exception as exc:
            errors.append(f"Release signing failed: {exc}")
            return None


__all__ = ["PackagingReport", "ReleasePackager"]
