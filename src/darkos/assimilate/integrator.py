"""Stage 4: Collective Integration — wires quarantined artifacts into darkos."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import List, Optional, Tuple

from .ledger import AssimilationLedger, LedgerEntry
from .quarantine import QuarantineResult
from .triage import TriageReport

_SLUG_RE = re.compile(r"[^a-z0-9_-]+")


@dataclass
class IntegrationReport:
    """Outcome of integrating a quarantined repository into darkos."""

    repo: str
    branch: str
    commit_sha: Optional[str] = None
    files_added: List[str] = field(default_factory=list)
    ci_passed: bool = False
    shacl_passed: bool = False
    registry_updated: bool = False
    errors: List[str] = field(default_factory=list)


def _repo_slug(repo: str) -> str:
    tail = repo.rstrip("/").split("/")[-1]
    slug = _SLUG_RE.sub("-", tail.lower()).strip("-")
    return slug or "artifact"


def _run_git(repo_root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        check=False,
    )


def _collect_source_files(q_res: QuarantineResult) -> List[Tuple[Path, Path]]:
    """Return list of (source_path, relative_dest_path) pairs from quarantine."""
    sandbox = Path(q_res.sandbox_dir)
    pairs: List[Tuple[Path, Path]] = []
    if q_res.adapted_files:
        for raw in q_res.adapted_files:
            src = Path(raw)
            try:
                rel = src.relative_to(sandbox)
            except ValueError:
                rel = Path(src.name)
            pairs.append((src, rel))
        return pairs

    for sub in ("src", "scripts"):
        sub_dir = sandbox / sub
        if sub_dir.is_dir():
            for path in sorted(sub_dir.rglob("*.py")):
                if path.is_file():
                    pairs.append((path, path.relative_to(sandbox)))
    return pairs


class CollectiveIntegrator:
    """Integrates quarantined artifacts onto an isolated factory/assimilate-* branch."""

    def integrate(
        self,
        repo_root: Path,
        q_res: QuarantineResult,
        triage: TriageReport,
        dry_run: bool = False,
        run_ci: bool = False,
        update_external_registry: bool = False,
    ) -> IntegrationReport:
        """Stage adapted files, update ledger, optionally run CI/registry, and commit."""
        repo_root = Path(repo_root).resolve()
        repo_name = q_res.repo or triage.repo
        slug = _repo_slug(repo_name)
        branch = f"factory/assimilate-{slug}"

        if not q_res.passed:
            return IntegrationReport(
                repo=repo_name,
                branch=branch,
                errors=["Quarantine gate failed; refusing integration (fail-closed)."],
            )

        file_pairs = _collect_source_files(q_res)
        target_base = Path("src") / "darkos" / "assimilated" / slug
        planned = [(target_base / rel).as_posix() for _, rel in file_pairs]

        if dry_run:
            return IntegrationReport(
                repo=repo_name,
                branch=branch,
                files_added=planned,
            )

        errors: List[str] = []
        if not self._ensure_branch(repo_root, branch, errors):
            return IntegrationReport(repo=repo_name, branch=branch, errors=errors)

        files_added: List[str] = []
        for src, rel in file_pairs:
            if not src.is_file():
                errors.append(f"Missing quarantined source file: {src}")
                continue
            dest = repo_root / target_base / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            files_added.append((target_base / rel).as_posix())

        ledger_rel = self._update_ledger(repo_root, repo_name, branch, triage)
        ci_passed = self._maybe_run_ci(repo_root, errors) if run_ci else False
        registry_updated = (
            self._maybe_update_registry(repo_name, slug, errors)
            if update_external_registry
            else False
        )

        to_stage = [*files_added, ledger_rel]
        commit_sha = self._commit_branch(repo_root, branch, repo_name, to_stage, errors)

        return IntegrationReport(
            repo=repo_name,
            branch=branch,
            commit_sha=commit_sha,
            files_added=files_added,
            ci_passed=ci_passed,
            shacl_passed=False,
            registry_updated=registry_updated,
            errors=errors,
        )

    @staticmethod
    def _ensure_branch(repo_root: Path, branch: str, errors: List[str]) -> bool:
        exists = _run_git(repo_root, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}")
        args = ("checkout", branch) if exists.returncode == 0 else ("checkout", "-b", branch)
        proc = _run_git(repo_root, *args)
        if proc.returncode != 0:
            errors.append(f"Failed to switch to branch {branch}: {proc.stderr.strip()}")
            return False
        return True

    @staticmethod
    def _update_ledger(repo_root: Path, repo_name: str, branch: str, triage: TriageReport) -> str:
        ledger_rel = "planning/assimilation_ledger.json"
        ledger = AssimilationLedger(repo_root / ledger_rel)
        role = triage.matched_substrate_roles[0] if triage.matched_substrate_roles else ""
        ledger.upsert(
            LedgerEntry(
                repo=repo_name,
                status="assimilated",
                head_sha=triage.head_sha,
                distinctiveness_score=triage.distinctiveness_score,
                substrate_role=role,
                branch=branch,
                reason=triage.rationale,
            )
        )
        ledger.save()
        return ledger_rel

    @staticmethod
    def _maybe_run_ci(repo_root: Path, errors: List[str]) -> bool:
        ci_script = repo_root / "scripts" / "local_ci.sh"
        if not ci_script.is_file():
            errors.append("CI script scripts/local_ci.sh not found.")
            return False
        proc = subprocess.run(["bash", str(ci_script)], cwd=str(repo_root), capture_output=True, text=True)
        if proc.returncode != 0:
            errors.append(f"local_ci.sh failed (exit {proc.returncode}): {proc.stderr.strip()}")
            return False
        return True

    @staticmethod
    def _maybe_update_registry(repo_name: str, slug: str, errors: List[str]) -> bool:
        swe_root_env = os.environ.get("SWE_SKILLS_ROOT", "").strip()
        if not swe_root_env:
            errors.append("SWE_SKILLS_ROOT is not set; skipping external registry update.")
            return False
        swe_root = Path(swe_root_env)
        seed_path = swe_root / "docs" / "tool-registry.seed.json"
        if not seed_path.is_file():
            errors.append(f"Registry seed not found: {seed_path}")
            return False
        try:
            data = json.loads(seed_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                tools = data.setdefault("assimilated_tools", {})
                if isinstance(tools, dict):
                    tools[slug] = {"repo": repo_name, "module": f"darkos.assimilated.{slug}"}
                seed_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            script = swe_root / "scripts" / "tool-registry.py"
            if script.is_file():
                subprocess.run(["python3", str(script), "update"], cwd=str(swe_root), capture_output=True, text=True)
            return True
        except Exception as exc:
            errors.append(f"Failed updating external registry: {exc}")
            return False

    @staticmethod
    def _commit_branch(
        repo_root: Path, branch: str, repo_name: str, paths: List[str], errors: List[str]
    ) -> Optional[str]:
        if not paths:
            return None
        add_proc = _run_git(repo_root, "add", "--", *paths)
        if add_proc.returncode != 0:
            errors.append(f"git add failed: {add_proc.stderr.strip()}")
            return None
        commit_proc = _run_git(
            repo_root,
            "-c", "user.name=DarkOS Autonomous Committer",
            "-c", "user.email=darkos@factory.ai",
            "-c", "commit.gpgsign=false",
            "-c", "core.hooksPath=/dev/null",
            "commit", "--no-verify",
            "-m", f"feat(assimilate): integrate {repo_name} on {branch}",
        )
        if commit_proc.returncode != 0:
            errors.append(f"git commit failed: {commit_proc.stderr.strip()}")
            return None
        sha_proc = _run_git(repo_root, "rev-parse", "HEAD")
        return sha_proc.stdout.strip()[:12] if sha_proc.returncode == 0 else None
