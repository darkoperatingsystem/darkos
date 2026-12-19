"""
DarkOS Control Layer: Fleet Synchronization & Multi-Repository Orchestration Engine
Implements Standard 14 (Collective Intelligence Seeding) and Standard 29 (CRMA).
"""

from dataclasses import dataclass, field
from enum import IntEnum
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import Any, Dict, List, Optional, Set, Tuple

from ..state_paths import darkos_paths


class PosetStratum(IntEnum):
    """Bounded Partially Ordered Set (Poset) Lattice Tiers (Tiers 10 to 80)."""
    INFRASTRUCTURE = 10  # Foundational Infrastructure & Base Utility (⊥ Infimum)
    COMPILERS_LOGIC = 20  # Core Compilers, Type Systems & Formal Logic IR
    KNOWLEDGE_GRAPH = 30  # Knowledge Graphs & Data Architecture
    GOVERNANCE_FINOPS = 40  # Governance, Security & FinOps
    AGENT_SWARMS = 50  # Autonomous AI Agent Swarms & Skills
    DEVELOPER_TOOLING = 60  # Developer Tooling & CLI Drivers
    USER_INTERFACES = 70  # User Interfaces & Presentation Layer (⊤ Supremum)
    UNCLASSIFIED = 80  # Other / Auxiliary assets

    @property
    def display_name(self) -> str:
        names = {
            10: "Infrastructure & Utility",
            20: "Compilers & Formal Logic",
            30: "Knowledge Graphs & Data Arch",
            40: "Governance, Security & FinOps",
            50: "Autonomous AI Agent Swarms",
            60: "Developer Tooling & CLI",
            70: "User Interfaces & Presentation",
            80: "Unclassified / Auxiliary",
        }
        return names.get(self.value, "Unknown Stratum")


class AnchorIntegrityError(Exception):
    """Raised when an anchor block is unbalanced, orphaned, or corrupted."""

    def __init__(
        self,
        message: str,
        file_path: Optional[Path] = None,
        line_number: Optional[int] = None,
    ):
        super().__init__(message)
        self.file_path = file_path
        self.line_number = line_number


class FleetLockError(Exception):
    """Raised when repository file lock acquisition fails or times out."""

    def __init__(
        self,
        message: str,
        lock_path: Optional[Path] = None,
        holder_pid: Optional[int] = None,
    ):
        super().__init__(message)
        self.lock_path = lock_path
        self.holder_pid = holder_pid


class FleetLock:
    """Manages mutually exclusive file locking across fleet repository nodes with stale detection."""

    def __init__(self, repo_path: Path, timeout: float = 5.0, stale_seconds: float = 300.0):
        self.repo_path = Path(repo_path).resolve()
        self.timeout = timeout
        self.stale_seconds = stale_seconds
        self.lock_path = self._resolve_lock_path(self.repo_path)
        self._fd: Optional[int] = None
        self.is_locked: bool = False

    @staticmethod
    def _resolve_lock_path(repo: Path) -> Path:
        if (repo / ".planning").is_dir():
            return repo / ".planning" / ".fleet.lock"
        elif (repo / "planning").is_dir():
            return repo / "planning" / ".fleet.lock"
        return repo / ".fleet.lock"

    def acquire(self) -> bool:
        start_time = time.time()
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)

        while True:
            # Stale lock recovery
            if self.lock_path.is_file():
                try:
                    mtime = self.lock_path.stat().st_mtime
                    if time.time() - mtime > self.stale_seconds:
                        try:
                            self.lock_path.unlink(missing_ok=True)
                        except OSError:
                            pass
                except OSError:
                    pass

            try:
                self._fd = os.open(str(self.lock_path), os.O_RDWR | os.O_CREAT, 0o644)
                try:
                    import fcntl
                    fcntl.flock(self._fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except (ImportError, AttributeError):
                    pass

                payload = json.dumps({
                    "pid": os.getpid(),
                    "timestamp": time.time(),
                    "holder": "darkos-fleet-sync",
                    "repo": str(self.repo_path),
                })
                os.ftruncate(self._fd, 0)
                os.lseek(self._fd, 0, os.SEEK_SET)
                os.write(self._fd, payload.encode("utf-8"))
                self.is_locked = True
                return True
            except (BlockingIOError, OSError):
                if self._fd is not None:
                    try:
                        os.close(self._fd)
                    except OSError:
                        pass
                    self._fd = None

            if time.time() - start_time >= self.timeout:
                holder_pid = None
                try:
                    if self.lock_path.is_file():
                        data = json.loads(self.lock_path.read_text(encoding="utf-8"))
                        holder_pid = data.get("pid")
                except Exception:
                    pass
                raise FleetLockError(
                    f"Timed out after {self.timeout:.1f}s waiting for fleet lock at {self.lock_path} (held by PID {holder_pid})",
                    lock_path=self.lock_path,
                    holder_pid=holder_pid,
                )
            time.sleep(0.05)

    def release(self) -> None:
        if self._fd is not None:
            try:
                import fcntl
                try:
                    fcntl.flock(self._fd, fcntl.LOCK_UN)
                except (OSError, ValueError):
                    pass
            except (ImportError, AttributeError):
                pass
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None

        if self.lock_path.is_file():
            try:
                self.lock_path.unlink(missing_ok=True)
            except OSError:
                pass
        self.is_locked = False

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.release()


class FleetTransaction:
    """Manages transactional backup and rollback for node synchronization mutations."""

    def __init__(self, node_path: Path):
        self.node_path = Path(node_path).resolve()
        self.snapshots: Dict[Path, Optional[bytes]] = {}

    def record_mutation(self, target_file: Path) -> None:
        target = Path(target_file).resolve()
        if target not in self.snapshots:
            if target.is_file():
                try:
                    self.snapshots[target] = target.read_bytes()
                except OSError:
                    self.snapshots[target] = None
            else:
                self.snapshots[target] = None

    def rollback(self) -> int:
        """Restores all modified files to original state and unlinks newly created files."""
        restored = 0
        for path, original_data in self.snapshots.items():
            try:
                if original_data is None:
                    if path.is_file():
                        path.unlink(missing_ok=True)
                        restored += 1
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(original_data)
                    restored += 1
            except OSError:
                pass
        return restored



@dataclass
class AnchorBlock:
    """Represents a discovered anchor block within a file."""
    block_id: str
    start_line: int
    end_line: int
    start_pos: int
    end_pos: int
    content: str
    raw_block: str


@dataclass
class AnchorVerificationResult:
    """Telemetry report from anchor verification scan."""
    file_path: Path
    valid: bool
    blocks: List[AnchorBlock] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


@dataclass
class FleetNode:
    """Represents a discovered sovereign repository node in the Dark Software Factory."""
    name: str
    path: Path
    stratum_tier: PosetStratum = PosetStratum.UNCLASSIFIED
    domain: Optional[str] = None
    config_path: Optional[Path] = None
    has_git: bool = False
    has_planning: bool = False
    has_compliance_script: bool = False
    anchors_valid: Optional[bool] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "path": str(self.path),
            "tier": int(self.stratum_tier),
            "stratum_name": self.stratum_tier.display_name,
            "domain": self.domain or "unknown",
            "has_git": self.has_git,
            "has_planning": self.has_planning,
            "has_compliance_script": self.has_compliance_script,
            "anchors_valid": self.anchors_valid,
        }


@dataclass
class FleetTopology:
    """Represents the multi-repository fleet graph and stratum distribution."""
    nodes: List[FleetNode] = field(default_factory=list)

    @property
    def by_tier(self) -> Dict[int, List[FleetNode]]:
        buckets: Dict[int, List[FleetNode]] = {t.value: [] for t in PosetStratum}
        for node in self.nodes:
            buckets[int(node.stratum_tier)].append(node)
        return buckets

    def get_node(self, name_or_path: str) -> Optional[FleetNode]:
        for node in self.nodes:
            if node.name == name_or_path or str(node.path) == name_or_path:
                return node
        return None


class FleetSynchronizer:
    """Engine for non-destructive anchor injection, fleet discovery, and synchronization."""

    ANCHOR_START_REGEX = re.compile(
        r"<!--\s*SEED_BRAIN(?:_GH)?_START:\s*([A-Za-z0-9_\-\.]+)\s*-->",
        re.IGNORECASE,
    )
    ANCHOR_END_REGEX = re.compile(
        r"<!--\s*SEED_BRAIN(?:_GH)?_END:\s*([A-Za-z0-9_\-\.]+)\s*-->",
        re.IGNORECASE,
    )

    # -------------------------------------------------------------------------
    # R1: Non-Destructive Block Anchor Injection
    # -------------------------------------------------------------------------

    @classmethod
    def format_anchor_block(cls, block_id: str, content: str) -> str:
        """Formats content enclosed within canonical immutable HTML block anchors."""
        clean_content = content.strip("\n")
        return (
            f"<!-- SEED_BRAIN_GH_START: {block_id} -->\n"
            f"<!-- DO NOT EDIT MANUALLY - AUTO-GENERATED BY SEED-BRAIN-GH / DARKOS FLEET -->\n"
            f"{clean_content}\n"
            f"<!-- SEED_BRAIN_GH_END: {block_id} -->"
        )

    @classmethod
    def inject_anchor(
        cls,
        file_path: Path,
        block_id: str,
        content: str,
        default_header: Optional[str] = None,
    ) -> bool:
        """
        Replaces content between matching block anchors, or safely appends it.
        Preserves all surrounding user-authored text.
        Strictly idempotent.
        """
        file_path = Path(file_path).resolve()

        if not re.match(r"^[A-Za-z0-9_\-\.]+$", block_id):
            raise ValueError(f"Invalid block_id format: '{block_id}'")

        formatted_block = cls.format_anchor_block(block_id, content)

        if not file_path.exists():
            file_path.parent.mkdir(parents=True, exist_ok=True)
            header = (default_header or f"# {file_path.stem.replace('_', ' ').title()}\n\n").rstrip("\n") + "\n\n"
            file_path.write_text(header + formatted_block + "\n", encoding="utf-8")
            return True

        original_text = file_path.read_text(encoding="utf-8")

        # Verify existing anchor integrity first
        verification = cls.verify_file_anchors(file_path, original_text)
        if not verification.valid:
            raise AnchorIntegrityError(
                f"Cannot inject into corrupted file {file_path}: {'; '.join(verification.errors)}",
                file_path=file_path,
            )

        # Check if the specific block_id already exists
        target_block = next((b for b in verification.blocks if b.block_id == block_id), None)

        if target_block:
            # Check if content is already identical (idempotency fast-path)
            if target_block.raw_block.strip() == formatted_block.strip():
                return False  # No change needed

            # Replace exact slice
            new_text = (
                original_text[:target_block.start_pos]
                + formatted_block
                + original_text[target_block.end_pos:]
            )
        else:
            # Safe append to end of file preserving pre-existing text
            if original_text.strip():
                new_text = original_text.rstrip() + "\n\n" + formatted_block + "\n"
            else:
                new_text = formatted_block + "\n"

        file_path.write_text(new_text, encoding="utf-8")
        return True

    # -------------------------------------------------------------------------
    # R4: Anchor Verification & Integrity Linter
    # -------------------------------------------------------------------------

    @classmethod
    def verify_file_anchors(
        cls, file_path: Path, text: Optional[str] = None
    ) -> AnchorVerificationResult:
        """Audits a single markdown file to verify that all anchor markers are balanced."""
        file_path = Path(file_path).resolve()
        if text is None:
            if not file_path.is_file():
                return AnchorVerificationResult(file_path=file_path, valid=False, errors=["File not found"])
            text = file_path.read_text(encoding="utf-8", errors="replace")

        lines = text.splitlines(keepends=True)
        blocks: List[AnchorBlock] = []
        errors: List[str] = []

        open_stack: List[Tuple[str, int, int]] = []  # (block_id, start_line, start_char_pos)
        seen_blocks: Set[str] = set()

        in_fenced_block = False
        fence_char = ""
        fence_len = 0
        current_char_pos = 0

        for line_idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            fence_match = re.match(r"^(`{3,}|~{3,})", stripped)
            if fence_match:
                marker = fence_match.group(1)
                m_char = marker[0]
                m_len = len(marker)
                if not in_fenced_block:
                    in_fenced_block = True
                    fence_char = m_char
                    fence_len = m_len
                elif m_char == fence_char and m_len >= fence_len:
                    in_fenced_block = False
                    fence_char = ""
                    fence_len = 0
                current_char_pos += len(line)
                continue

            if in_fenced_block:
                current_char_pos += len(line)
                continue

            # Mask inline code spans with equivalent spaces to preserve character offsets
            line_for_search = re.sub(r"(`+)(.+?)\1", lambda m: " " * len(m.group(0)), line)

            line_events: List[Tuple[int, int, str, str]] = []

            for sm in cls.ANCHOR_START_REGEX.finditer(line_for_search):
                line_events.append((sm.start(), sm.end(), "START", sm.group(1)))
            for em in cls.ANCHOR_END_REGEX.finditer(line_for_search):
                line_events.append((em.start(), em.end(), "END", em.group(1)))

            # Sort events by appearance in line
            line_events.sort(key=lambda x: x[0])

            for start_in_line, end_in_line, tag_type, b_id in line_events:
                if tag_type == "START":
                    if open_stack:
                        errors.append(
                            f"Line {line_idx}: Nested START marker '{b_id}' inside unclosed block '{open_stack[-1][0]}'"
                        )
                    if b_id in seen_blocks:
                        errors.append(f"Line {line_idx}: Duplicate block ID '{b_id}' in same file")
                    open_stack.append((b_id, line_idx, current_char_pos + start_in_line))
                    seen_blocks.add(b_id)
                elif tag_type == "END":
                    if not open_stack:
                        errors.append(f"Line {line_idx}: Orphaned END marker '{b_id}' without preceding START")
                    else:
                        prev_id, start_line, start_pos = open_stack.pop()
                        if prev_id != b_id:
                            errors.append(
                                f"Line {line_idx}: Mismatched markers (START '{prev_id}' at line {start_line} vs END '{b_id}')"
                            )
                        else:
                            end_pos = current_char_pos + end_in_line
                            raw_block = text[start_pos:end_pos]
                            inner_content = raw_block
                            inner_start = cls.ANCHOR_START_REGEX.search(raw_block)
                            inner_ends = list(cls.ANCHOR_END_REGEX.finditer(raw_block))
                            if inner_start and inner_ends:
                                inner_content = raw_block[inner_start.end():inner_ends[-1].start()].strip()
                            blocks.append(
                                AnchorBlock(
                                    block_id=b_id,
                                    start_line=start_line,
                                    end_line=line_idx,
                                    start_pos=start_pos,
                                    end_pos=end_pos,
                                    content=inner_content,
                                    raw_block=raw_block,
                                )
                            )

            current_char_pos += len(line)

        for unclosed_id, start_line, _ in open_stack:
            errors.append(f"Line {start_line}: Unclosed START marker '{unclosed_id}' reaches EOF without matching END")

        return AnchorVerificationResult(
            file_path=file_path,
            valid=len(errors) == 0,
            blocks=blocks,
            errors=errors,
        )

    @classmethod
    def verify_anchors(cls, root_path: Path) -> List[AnchorVerificationResult]:
        """Audits all markdown files in a directory hierarchy for anchor balance."""
        root = Path(root_path).resolve()
        results: List[AnchorVerificationResult] = []

        if root.is_file():
            if root.suffix.lower() in (".md", ".markdown"):
                results.append(cls.verify_file_anchors(root))
            return results

        ignore_dirs = {".git", ".pytest_cache", "node_modules", ".venv", "__pycache__", "build", "dist"}

        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in ignore_dirs]
            for fname in filenames:
                if fname.lower().endswith((".md", ".markdown")):
                    fpath = Path(dirpath) / fname
                    results.append(cls.verify_file_anchors(fpath))

        return results

    # -------------------------------------------------------------------------
    # R2: Multi-Repository Fleet Scanner & Poset Stratum Classifier
    # -------------------------------------------------------------------------

    @classmethod
    def classify_stratum(cls, repo_path: Path, config: Optional[Dict[str, Any]] = None) -> PosetStratum:
        """Determines the Poset Stratum tier (10 to 80) for a given repository."""
        repo_path = Path(repo_path).resolve()

        # 1. Explicit configuration in planning/factory.config.json
        if config:
            explicit_tier = (
                config.get("stratum_tier")
                or config.get("lattice_tier")
                or config.get("tier")
                or config.get("capability_tier")
                or config.get("poset_tier")
            )
            if explicit_tier is not None:
                try:
                    tier_int = int(str(explicit_tier).replace("Tier", "").replace("tier", "").strip())
                    if tier_int in PosetStratum._value2member_map_:
                        return PosetStratum(tier_int)
                except ValueError:
                    pass

            capabilities = config.get("capabilities", [])
            if isinstance(capabilities, list):
                for cap in capabilities:
                    c = str(cap).upper()
                    if "INFRASTRUCTURE" in c or "UTILITY" in c:
                        return PosetStratum.INFRASTRUCTURE
                    if "ONTOLOGY" in c or "COMPILER" in c:
                        return PosetStratum.COMPILERS_LOGIC
                    if "KNOWLEDGE_GRAPH" in c or "DATA_ARCHITECT" in c:
                        return PosetStratum.KNOWLEDGE_GRAPH
                    if "SECURITY" in c or "FINOPS" in c:
                        return PosetStratum.GOVERNANCE_FINOPS
                    if "AGENT" in c or "SWARM" in c or "SKILLS" in c:
                        return PosetStratum.AGENT_SWARMS
                    if "DEVELOPER_TOOLING" in c:
                        return PosetStratum.DEVELOPER_TOOLING
                    if "UI" in c or "FRONTEND" in c:
                        return PosetStratum.USER_INTERFACES

        # 2. Heuristic classification based on repository name & artifacts
        name = repo_path.name.lower()
        if name in (
            "central_skills", "central-skills", "factory_instructions", "backup",
            "prox-k8s", "ubuntu-migrator", "hpc", "airflow", "gha-vm-runners", "win-devvm",
        ):
            return PosetStratum.INFRASTRUCTURE
        if name in (
            "ontologic", "compiler_ir", "morphisms-bfo-ext-domains",
            "bil", "bilz", "clif2ontologic",
        ):
            return PosetStratum.COMPILERS_LOGIC
        if name in (
            "feed-brain-gh", "dataarchitect", "riskgraph", "apen4pm",
            "dp", "onto-corpus-idx", "reading-list", "reading-db",
        ):
            return PosetStratum.KNOWLEDGE_GRAPH
        if name in (
            "token-finops", "oscal-xdr", "security-skills", "synth", "lss",
            "npcat", "mgtls", "flowscope", "ontological-firewall", "controls-analysis",
        ):
            return PosetStratum.GOVERNANCE_FINOPS
        if name in (
            "seed-brain-gh", "dark-software-factory", "eval", "multi-agent-system-guide",
            "climah", "mad", "postoffice", "ai-model-learning", "product-owner", "swe-skills-2",
        ):
            return PosetStratum.AGENT_SWARMS
        if name in (
            "graphctl", "pydiff", "developer", "architector", "se_intro", "mc-lite",
            "darkos", "cvm", "bilterm", "portalwm", "floppy-music", "greener-noise",
        ):
            return PosetStratum.DEVELOPER_TOOLING
        if name in ("uitoolbox", "agent-manager-fe", "chatgpt-exporter-ext", "gemini-chat-exporter", "rancher.github.io"):
            return PosetStratum.USER_INTERFACES

        # Check frontend indicators
        if (repo_path / "package.json").is_file() and any(
            (repo_path / d).is_dir() for d in ("src/components", "src/views", "public", "app")
        ):
            return PosetStratum.USER_INTERFACES

        return PosetStratum.UNCLASSIFIED

    @classmethod
    def discover_fleet(cls, roots: Optional[List[Path]] = None, max_depth: int = 3) -> FleetTopology:
        """Scans workspace directories and constructs the full FleetTopology map."""
        if not roots:
            home = Path.home()
            roots = [
                Path.cwd(),
                darkos_paths().ecosystem_root,
                home / "src" / "grok",
                home / "src" / "meta",
                home / "src" / "meta-meta",
            ]

        discovered_nodes: Dict[str, FleetNode] = {}
        visited_paths: Set[Path] = set()

        for root in roots:
            root_path = Path(root).resolve()
            if not root_path.exists():
                continue

            for dirpath, dirnames, filenames in os.walk(root_path):
                dp = Path(dirpath).resolve()
                if dp in visited_paths:
                    continue

                try:
                    rel_parts = dp.relative_to(root_path).parts
                    rel_depth = len(rel_parts)
                except ValueError:
                    rel_depth = 0

                if rel_depth > max_depth:
                    dirnames[:] = []
                    continue

                # Prune common non-repo subdirectories
                dirnames[:] = [
                    d for d in dirnames
                    if d not in {".git", ".pytest_cache", "node_modules", ".venv", "__pycache__", "build", "dist"}
                ]

                # Check if directory is a sovereign factory repository
                has_git = (dp / ".git").is_dir()
                has_planning = (dp / "planning").is_dir() or (dp / ".planning").is_dir()
                cfg_path = dp / "planning" / "factory.config.json"
                if not cfg_path.is_file():
                    cfg_path = dp / ".planning" / "factory.config.json"

                is_node = (
                    has_git
                    or cfg_path.is_file()
                    or (dp == root_path and (has_planning or (dp / "pyproject.toml").is_file()))
                )

                if is_node and dp != root_path.parent:
                    # Sovereign repository boundary: prune internal subdirectories
                    # unless a child directory is an independent git repository/submodule
                    dirnames[:] = [d for d in dirnames if (dp / d / ".git").is_dir()]

                    config_data = None
                    if cfg_path.is_file():
                        try:
                            config_data = json.loads(cfg_path.read_text(encoding="utf-8"))
                        except Exception:
                            pass

                    stratum = cls.classify_stratum(dp, config_data)
                    has_comp = (
                        (dp / "scripts" / "verify_factory_compliance.sh").is_file()
                        or (dp / "scripts" / "verify_all.sh").is_file()
                        or (dp / "pyproject.toml").is_file()
                        or (dp / "build.gradle.kts").is_file()
                        or bool(config_data and config_data.get("compliant"))
                    )
                    node = FleetNode(
                        name=dp.name,
                        path=dp,
                        stratum_tier=stratum,
                        domain=config_data.get("domain") if config_data else None,
                        config_path=cfg_path if cfg_path.is_file() else None,
                        has_git=has_git,
                        has_planning=has_planning,
                        has_compliance_script=has_comp,
                    )
                    discovered_nodes[str(dp)] = node
                    visited_paths.add(dp)

        return FleetTopology(nodes=list(discovered_nodes.values()))

    # -------------------------------------------------------------------------
    # R3: Fleet Synchronization Pipeline
    # -------------------------------------------------------------------------

    @classmethod
    def check_git_cleanliness(cls, repo_path: Path) -> Tuple[bool, str]:
        """Runs git status --porcelain to check for uncommitted changes."""
        repo = Path(repo_path).resolve()
        if not (repo / ".git").is_dir():
            return True, ""
        try:
            res = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=str(repo),
                capture_output=True,
                text=True,
                check=False,
                timeout=5.0,
            )
            dirty_lines = [line.strip() for line in res.stdout.splitlines() if line.strip()]
            if dirty_lines:
                return False, "\n".join(dirty_lines)
            return True, ""
        except Exception as e:
            return True, f"git status check skipped: {str(e)}"

    @classmethod
    def sync_fleet(
        cls,
        fleet_nodes: List[FleetNode],
        source_factory_dir: Path,
        sync_scripts: bool = True,
        sync_standards: bool = True,
        sync_skills: bool = True,
        inject_synergy_anchors: bool = True,
        enforce_directional_boundary: bool = True,
        dry_run: bool = False,
        skip_dirty: bool = True,
        require_clean: bool = False,
        use_locks: bool = True,
        lock_timeout: float = 5.0,
    ) -> Dict[str, Any]:
        """Propagates central standards, compliance scripts, and skills across fleet nodes with strict anti-poisoning boundaries, file locking, and cleanliness gates."""
        source_dir = Path(source_factory_dir).resolve()
        source_stratum = cls.classify_stratum(source_dir)
        report: Dict[str, Any] = {
            "nodes_synced": 0,
            "scripts_updated": 0,
            "standards_updated": 0,
            "anchors_injected": 0,
            "skipped_dirty": [],
            "locked_nodes": [],
            "rolled_back_nodes": [],
            "errors": [],
            "dry_run": dry_run,
        }

        scripts_to_sync = [
            "verify_factory_compliance.sh",
            "factory_status.sh",
            "hookback.sh",
            "bootstrap_repo.sh",
        ]

        for node in fleet_nodes:
            # Do not overwrite source_factory_dir onto itself
            if node.path.resolve() == source_dir:
                continue

            # Anti-Poisoning Directional Boundary: Downstream nodes cannot mutate Upstream intelligence
            if enforce_directional_boundary:
                # If source is less authoritative (higher tier number) than target (lower tier number)
                if int(source_stratum) > int(node.stratum_tier):
                    report["errors"].append(
                        f"Anti-poisoning boundary violation: Downstream node '{source_dir.name}' (Tier {int(source_stratum)}) "
                        f"cannot synchronize upstream into '{node.name}' (Tier {int(node.stratum_tier)})."
                    )
                    continue

                # Hard protection for Tier 10 Root Factory
                if node.stratum_tier == PosetStratum.INFRASTRUCTURE and source_stratum != PosetStratum.INFRASTRUCTURE:
                    report["errors"].append(
                        f"Anti-poisoning boundary violation: Target '{node.name}' is Tier 10 Root Infrastructure and protected from external mutations."
                    )
                    continue

            # Pre-Sync Git Cleanliness Gate
            is_clean, dirty_status = cls.check_git_cleanliness(node.path)
            if not is_clean:
                if require_clean:
                    report["errors"].append(
                        f"Git cleanliness violation: Node '{node.name}' ({node.path}) has uncommitted git changes and require_clean=True."
                    )
                    continue
                elif skip_dirty:
                    report["skipped_dirty"].append({
                        "name": node.name,
                        "path": str(node.path),
                        "dirty_files": dirty_status.splitlines()[:5],
                    })
                    continue

            # File Locking & Transactional Mutation Tracking
            lock_mgr = FleetLock(node.path, timeout=lock_timeout) if (use_locks and not dry_run) else None
            tx = FleetTransaction(node.path) if not dry_run else None

            try:
                if lock_mgr:
                    lock_mgr.acquire()
                    report["locked_nodes"].append(node.name)

                # 1. Propagate compliance scripts (scripts/)
                if sync_scripts:
                    scripts_dir = node.path / "scripts"
                    if not dry_run:
                        scripts_dir.mkdir(parents=True, exist_ok=True)
                    for sname in scripts_to_sync:
                        src_script = source_dir / "scripts" / sname
                        if src_script.is_file():
                            dst_script = scripts_dir / sname
                            if not dry_run:
                                if tx:
                                    tx.record_mutation(dst_script)
                                shutil.copy2(src_script, dst_script)
                                dst_script.chmod(0o755)
                            report["scripts_updated"] += 1

                # 2. Propagate standards (standards/)
                if sync_standards:
                    standards_src = source_dir / "standards"
                    if standards_src.is_dir():
                        standards_dst = node.path / "standards"
                        if not dry_run:
                            standards_dst.mkdir(parents=True, exist_ok=True)
                        for std_file in standards_src.glob("*.md"):
                            dst_file = standards_dst / std_file.name
                            if not dry_run:
                                if tx:
                                    tx.record_mutation(dst_file)
                                shutil.copy2(std_file, dst_file)
                            report["standards_updated"] += 1

                # 3. Inject ecosystem synergy block
                if inject_synergy_anchors:
                    synergy_content = (
                        f"### 🌐 Ecosystem Synergy & Collective Intelligence\n"
                        f"- **Repository Node:** `{node.name}`\n"
                        f"- **Lattice Stratum:** Tier {int(node.stratum_tier)} ({node.stratum_tier.display_name})\n"
                        f"- **Sovereign Boundary:** Standard 29 (CRMA Protected)\n"
                        f"- **Sensory Observer:** `feed-brain-gh` (Tier 30)\n"
                        f"- **Motor Seeder:** `seed-brain-gh` (Tier 50)"
                    )
                    target_md = node.path / ".planning" / "codebase" / "ECOSYSTEM.md"
                    if not dry_run:
                        if tx:
                            tx.record_mutation(target_md)
                        cls.inject_anchor(
                            file_path=target_md,
                            block_id="ecosystem-synergy",
                            content=synergy_content,
                            default_header="# Ecosystem Topology & Cross-Repo Synergy Contracts\n\n",
                        )
                    report["anchors_injected"] += 1

                report["nodes_synced"] += 1

            except Exception as e:
                if tx:
                    restored_count = tx.rollback()
                    report["rolled_back_nodes"].append({
                        "name": node.name,
                        "restored_files": restored_count,
                        "reason": str(e),
                    })
                report["errors"].append(f"Error syncing node '{node.name}' ({node.path}): {str(e)}")
            finally:
                if lock_mgr:
                    try:
                        lock_mgr.release()
                    except Exception:
                        pass

        # 4. Global Skill Installation (~/.gemini/config/skills/)
        if sync_skills and not dry_run:
            global_skills = Path.home() / ".gemini" / "config" / "skills"
            source_skills = source_dir / "skills"
            if source_skills.is_dir():
                global_skills.mkdir(parents=True, exist_ok=True)
                for s_dir in source_skills.iterdir():
                    if s_dir.is_dir():
                        dest_s = global_skills / s_dir.name
                        if dest_s.exists():
                            shutil.rmtree(dest_s)
                        shutil.copytree(s_dir, dest_s)


        return report
