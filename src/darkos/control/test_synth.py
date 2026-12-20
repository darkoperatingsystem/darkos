"""
DarkOS Control Layer: Spec-Driven Test Synthesizer & SHA-256 Hash Lock (Phase 3).

Synthesizes acceptance tests under ``test/`` from a spec before implementation
workers run, verifies a genuine Red baseline (failing assertions, not syntax or
collection errors), and locks test file SHA-256 hashes against tampering.
"""

from dataclasses import dataclass, field
import hashlib
import re
from pathlib import Path
import shlex
import subprocess
from typing import Any, Dict, List, Optional, Tuple, Union

from .synthesizer import is_protected_test_path
from ..langs.registry import get_default_profile

# Default limit for one red-baseline run (host or container) when no test timeout is configured.
RED_BASELINE_TIMEOUT_S = 60.0

# docker/podman wording when `--pull=never` meets a missing image (exit 125).
_MISSING_IMAGE_RE = re.compile(r"image not known|no such image|unable to find image|pull access denied|requested access to the resource is denied", re.I)


def commit_locked_tests(repo_path: Union[Path, str], lock: "TestLockManifest") -> bool:
    """Stage and commit locked acceptance tests so wave merges see a clean tree.

    Returns True when a commit was created. No-op when hashes are empty or already committed.
    """
    repo_root = Path(repo_path).resolve()
    paths = sorted({str(p) for p in (lock.hashes or {}) if p})
    if not paths:
        return False
    existing = [p for p in paths if (repo_root / p).is_file()]
    if not existing:
        return False
    subprocess.run(["git", "add", "--", *existing], cwd=str(repo_root), capture_output=True, check=False)
    cached = subprocess.run(
        ["git", "diff", "--cached", "--quiet", "--", *existing],
        cwd=str(repo_root), capture_output=True,
    )
    if cached.returncode == 0:
        return False
    proc = subprocess.run(
        [
            "git", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
            "commit", "-q", "-m", "Lock acceptance tests (Phase 3 red baseline)", "--", *existing,
        ],
        cwd=str(repo_root), capture_output=True, text=True,
    )
    return proc.returncode == 0


class TestLockViolationError(Exception):
    """Raised when a locked acceptance test file is modified or missing."""

    __test__ = False


@dataclass(frozen=True)
class TestLockManifest:
    """Immutable SHA-256 manifest of locked acceptance tests and Red baseline."""

    __test__ = False

    hashes: Dict[str, str]
    red_failed_count: int
    red_command: str
    req_coverage: Dict[str, Tuple[str, ...]] = field(default_factory=dict)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _build_req_coverage(repo_root: Path, rel_paths: List[Path], spec: Any, profile: Any = None) -> Dict[str, Tuple[str, ...]]:
    return (profile or get_default_profile()).req_coverage(repo_root, rel_paths, spec)


def _validate_test_rel_path(repo_root: Path, rel_str: str, profile: Any = None) -> Path:
    rel = Path(rel_str)
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError(f"Unsafe test path outside repo: {rel_str!r}")
    resolved = (repo_root / rel).resolve()
    resolved.relative_to(repo_root)
    prof = profile or get_default_profile()
    test_roots = {d.lower() for d in prof.test_dirs} or {"test"}
    top = (rel.parts[0] if rel.parts else "").lower()
    if not is_protected_test_path(rel, profile=prof) or top not in test_roots:
        allowed = ", ".join(sorted(test_roots))
        raise ValueError(f"Synthesized test path must live under {allowed}/: {rel_str!r}")
    return resolved


class SpecTestSynthesizer:
    """Synthesizes acceptance tests, verifies Red baseline, and enforces hash locks."""

    def __init__(self, profile: Any = None, allow_simulated_red: bool = False) -> None:
        self._profile = profile or get_default_profile()
        # Only mock/offline runs may fabricate a red baseline when the toolchain is absent.
        self._allow_simulated_red = bool(allow_simulated_red)

    @property
    def SYSTEM_PROMPT(self) -> str:
        return self._profile.test_prompt()

    def synthesize_tests(
        self,
        repo_path: Union[Path, str],
        spec: Any,
        dag: Any = None,
        llm_client: Any = None,
    ) -> List[Path]:
        """Generate acceptance test file(s) under ``test/`` and verify syntax."""
        repo_root = Path(repo_path).resolve()
        prof = self._profile
        use_deterministic = llm_client is None or getattr(llm_client, "provider", None) == "mock"

        proposed: List[tuple[Path, str]] = []
        if use_deterministic:
            rel_str, content = prof.deterministic_tests(spec)
            target = repo_root / rel_str
            proposed.append((target, content))
        else:
            from .context_collector import collect_target_snippets

            entries = prof.extract_req_entries(spec) if hasattr(prof, "extract_req_entries") else None
            if entries:
                criteria_block = "".join(f"\n- {rid}: {text}" for rid, text in entries)
            else:
                criteria_block = f" {prof.extract_criteria(spec)!r}"
            dag_info = repr(dag) if dag is not None else "none"
            target_paths = spec.get("target_paths", []) if isinstance(spec, dict) else getattr(spec, "target_paths", [])
            snippets = collect_target_snippets(repo_root, target_paths or [])
            snippet_block = f"\nExisting source snippets:\n{snippets}" if snippets else ""
            test_root = next(iter(sorted(prof.test_dirs)), "test")
            user_prompt = (
                f"Acceptance criteria:{criteria_block}\nTask DAG: {dag_info}{snippet_block}\n"
                f"Generate acceptance test files under {test_root}/ "
                f"(language={prof.id}; fence={prof.fence_lang})."
            )
            resp = llm_client.complete(system_prompt=prof.test_prompt(), user_prompt=user_prompt, json_output=True)
            files = resp.get("files", []) if isinstance(resp, dict) else []
            if not files:
                raise ValueError("LLM client returned no test files.")
            for entry in files:
                rel_str = str(entry.get("path", "")).strip()
                content = str(entry.get("content", ""))
                target = _validate_test_rel_path(repo_root, rel_str, profile=prof)
                proposed.append((target, content))

        written: List[Path] = []
        for target, content in proposed:
            err = prof.validate_tests(str(target.relative_to(repo_root)), content)
            if err:
                raise SyntaxError(err)
        for target, content in proposed:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            written.append(target)
        rels = [p.relative_to(repo_root) for p in written]
        self.__dict__.setdefault("_req_cache", {})[(repo_root, frozenset(r.as_posix() for r in rels))] = \
            prof.req_coverage(repo_root, rels, spec)
        return written

    def verify_red_baseline(
        self,
        repo_path: Union[Path, str],
        test_paths: List[Union[Path, str]],
        executor: Any = None,
        timeout_seconds: Optional[float] = None,
        spec: Any = None,
    ) -> TestLockManifest:
        """Run the profile's red-baseline command; require >=1 failure; lock hashes."""
        if not test_paths:
            raise ValueError("test_paths must not be empty.")
        repo_root = Path(repo_path).resolve()
        prof = self._profile
        rel_paths: List[Path] = []
        for p in test_paths:
            abs_p = Path(p) if Path(p).is_absolute() else (repo_root / p)
            abs_p = abs_p.resolve()
            if not abs_p.is_file():
                raise FileNotFoundError(f"Synthesized test file not found: {abs_p}")
            content = abs_p.read_text(encoding="utf-8")
            err = prof.validate_tests(abs_p.relative_to(repo_root).as_posix(), content)
            if err:
                raise SyntaxError(err)
            rel_paths.append(abs_p.relative_to(repo_root))

        rel_args = [p.as_posix() for p in rel_paths]
        red_command = prof.red_baseline_cmd(rel_args)
        timeout = RED_BASELINE_TIMEOUT_S if timeout_seconds is None else timeout_seconds
        # Always pass it on: an executor's own default (CVMExecutor: 30 s) is shorter than this.
        kw = {"timeout_seconds": timeout}

        def _run(cmd: str) -> tuple[int, str, str]:
            if executor is not None:
                res = executor.run_command(cmd, cwd=repo_root, **kw)
                code = res.returncode if hasattr(res, "returncode") else int(res.get("exit_code", -1))
                out = res.stdout if hasattr(res, "stdout") else str(res.get("stdout", ""))
                err = res.stderr if hasattr(res, "stderr") else str(res.get("stderr", ""))
                return code, out, err
            proc = subprocess.run(
                shlex.split(cmd), cwd=str(repo_root), capture_output=True, text=True, timeout=timeout,
            )
            return proc.returncode, proc.stdout, proc.stderr

        # Compile pre-gate (e.g. cargo check --tests) before the red baseline.
        pre_fn = getattr(prof, "pre_baseline_check_cmd", None)
        pre_cmd = pre_fn() if callable(pre_fn) else None
        simulated = False
        if pre_cmd:
            pre_code, pre_out, pre_err = _run(pre_cmd)
            if pre_code == 127 and self._allow_simulated_red:
                simulated = True  # toolchain absent; skip to simulated red below
            elif pre_code != 0:
                raise RuntimeError(
                    f"Pre-baseline check failed ({pre_cmd!r}, exit_code={pre_code}):\n"
                    f"{(pre_out + chr(10) + pre_err).strip()}"
                )

        if simulated:
            exit_code, stdout, stderr = 127, "", ""
        else:
            exit_code, stdout, stderr = _run(red_command)

        # Mock-only: fabricate red when the toolchain is missing. Real runs fail closed.
        if exit_code == 127 and self._allow_simulated_red:
            sim = prof.simulate_red_baseline(repo_root, rel_paths)
            if sim is not None:
                exit_code, stdout, stderr = sim

        combined = f"{stdout}\n{stderr}"
        red_result = prof.parse_red(exit_code, stdout, stderr)
        if red_result.kind == "green":
            raise RuntimeError(
                f"Red baseline failed: tests passed with exit_code=0 (expected >=1 failure) "
                f"[{prof.id}]."
            )
        if red_result.kind == "invalid":
            if exit_code == 0:
                raise RuntimeError(
                    f"Red baseline failed: tests passed with exit_code=0 (expected >=1 failure) "
                    f"[{prof.id}]."
                )
            hint = ""
            if exit_code == 125 and _MISSING_IMAGE_RE.search(combined):
                hint = ("\nThe sandbox image is not built. Run `darkos image build` "
                        "(or `darkos image build --lang rust`) from the darkos checkout, then re-run.")
            raise RuntimeError(f"Red baseline invalid (exit_code={exit_code}):\n{combined.strip()}{hint}")

        failed_count = red_result.failed_count
        if failed_count < 1:
            raise RuntimeError(f"Red baseline invalid: could not confirm >=1 test failure.\n{combined.strip()}")

        hashes = {rel.as_posix(): _sha256_file(repo_root / rel) for rel in rel_paths}
        req_cov = prof.req_coverage(repo_root, rel_paths, spec) if spec is not None else dict(
            self.__dict__.get("_req_cache", {}).get((repo_root, frozenset(rel_args)), {})
        )
        return TestLockManifest(hashes=hashes, red_failed_count=failed_count, red_command=red_command, req_coverage=req_cov)

    @staticmethod
    def verify_lock_intact(repo_path: Union[Path, str], lock: TestLockManifest) -> List[str]:
        """Return sorted list of locked test relative paths that are missing or modified."""
        repo_root = Path(repo_path).resolve()
        mismatches: List[str] = []
        for rel_str, expected_hash in sorted(lock.hashes.items()):
            target = repo_root / rel_str
            if not target.is_file() or _sha256_file(target) != expected_hash:
                mismatches.append(rel_str)
        return mismatches

    @staticmethod
    def assert_lock_intact(repo_path: Union[Path, str], lock: TestLockManifest) -> None:
        """Raise TestLockViolationError if any locked test file is missing or modified."""
        mismatches = SpecTestSynthesizer.verify_lock_intact(repo_path, lock)
        if mismatches:
            raise TestLockViolationError(f"Test lock violation: modified or missing files: {', '.join(mismatches)}")
