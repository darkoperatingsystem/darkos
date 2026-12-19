"""Stage 5: Persistent Assimilation Ledger & RDF Turtle Provenance Emitter."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile
from typing import Any, Dict, List, Optional

from ..ontology.ontology_graph import DSFO, Literal, RDF, TypedRDFGraph, URIRef

VALID_STATUSES = ("assimilated", "deferred", "rejected", "redundant")
_SKIP_STATUSES = frozenset(("rejected", "redundant"))
_SAFE_LOCAL_RE = re.compile(r"[^A-Za-z0-9_-]+")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sanitize_local(value: str, fallback: str = "artifact") -> str:
    cleaned = _SAFE_LOCAL_RE.sub("_", value.strip()).strip("_")
    return cleaned or fallback


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(tmp_name, path)
    except BaseException:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


@dataclass
class LedgerEntry:
    """Disposition record for a scanned or assimilated candidate repository."""

    repo: str
    status: str
    head_sha: str = ""
    pushed_at: str = ""
    distinctiveness_score: float = 0.0
    substrate_role: str = ""
    branch: str = ""
    commit_sha: str = ""
    updated_at: str = ""
    reason: str = ""

    def __post_init__(self) -> None:
        if self.status not in VALID_STATUSES:
            raise ValueError(f"Invalid status {self.status!r}; expected one of {VALID_STATUSES}")
        self.distinctiveness_score = float(self.distinctiveness_score)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "head_sha": self.head_sha,
            "pushed_at": self.pushed_at,
            "distinctiveness_score": self.distinctiveness_score,
            "substrate_role": self.substrate_role,
            "branch": self.branch,
            "commit_sha": self.commit_sha,
            "updated_at": self.updated_at,
            "reason": self.reason,
        }

    @classmethod
    def from_dict(cls, repo: str, data: Dict[str, Any]) -> "LedgerEntry":
        return cls(
            repo=repo,
            status=str(data["status"]),
            head_sha=str(data.get("head_sha") or ""),
            pushed_at=str(data.get("pushed_at") or ""),
            distinctiveness_score=float(data.get("distinctiveness_score", 0.0)),
            substrate_role=str(data.get("substrate_role") or ""),
            branch=str(data.get("branch") or ""),
            commit_sha=str(data.get("commit_sha") or ""),
            updated_at=str(data.get("updated_at") or ""),
            reason=str(data.get("reason") or ""),
        )


class AssimilationLedger:
    """Persistent store for assimilation dispositions and RDF provenance."""

    SCHEMA_VERSION = "1.0"

    def __init__(self, ledger_path: Path = Path("planning/assimilation_ledger.json")) -> None:
        self.ledger_path = Path(ledger_path)
        self._entries: Dict[str, LedgerEntry] = {}
        if self.ledger_path.is_file():
            self.load()

    def load(self) -> Dict[str, LedgerEntry]:
        if not self.ledger_path.is_file():
            self._entries = {}
            return {}
        payload = json.loads(self.ledger_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError(f"Expected JSON object in {self.ledger_path}")
        raw_entries = payload.get("entries", {})
        if not isinstance(raw_entries, dict):
            raise ValueError(f"Expected 'entries' object in {self.ledger_path}")
        loaded: Dict[str, LedgerEntry] = {}
        for repo, raw in raw_entries.items():
            if not isinstance(raw, dict):
                raise ValueError(f"Expected entry object for {repo!r}")
            loaded[repo] = LedgerEntry.from_dict(repo, raw)
        self._entries = loaded
        return dict(self._entries)

    def save(self) -> Path:
        payload = {
            "version": self.SCHEMA_VERSION,
            "entries": {repo: self._entries[repo].to_dict() for repo in sorted(self._entries)},
        }
        _atomic_write_text(self.ledger_path, json.dumps(payload, indent=2) + "\n")
        return self.ledger_path

    def get(self, repo: str) -> Optional[LedgerEntry]:
        return self._entries.get(repo)

    def upsert(self, entry: LedgerEntry) -> LedgerEntry:
        if entry.status not in VALID_STATUSES:
            raise ValueError(f"Invalid status {entry.status!r}; expected one of {VALID_STATUSES}")
        if not entry.updated_at:
            entry.updated_at = _utc_now_iso()
        self._entries[entry.repo] = entry
        return entry

    def should_skip(self, repo: str, pushed_at: str, head_sha: str = "") -> bool:
        entry = self.get(repo)
        if entry is None or entry.status not in _SKIP_STATUSES:
            return False
        if pushed_at and entry.pushed_at and pushed_at != entry.pushed_at:
            return False
        if head_sha and entry.head_sha and head_sha != entry.head_sha:
            return False
        pushed_match = bool(pushed_at and entry.pushed_at and pushed_at == entry.pushed_at)
        sha_match = bool(head_sha and entry.head_sha and head_sha == entry.head_sha)
        return pushed_match or sha_match

    def filter_by_status(self, status: Optional[str] = None) -> List[LedgerEntry]:
        if status is not None and status not in VALID_STATUSES:
            raise ValueError(f"Invalid status {status!r}; expected one of {VALID_STATUSES}")
        return [
            self._entries[repo]
            for repo in sorted(self._entries)
            if status is None or self._entries[repo].status == status
        ]

    @staticmethod
    def _resolve_role_uri(substrate_role: str) -> URIRef:
        if substrate_role.startswith("dsfo:"):
            return DSFO[_sanitize_local(substrate_role.split(":", 1)[1], "SubstrateRole")]
        if substrate_role.startswith(("http://", "https://")):
            return URIRef(substrate_role)
        return DSFO[_sanitize_local(substrate_role, "SubstrateRole")]

    def emit_turtle(self, output_path: Path = Path("ontology/assimilated.ttl")) -> Path:
        out_path = Path(output_path)
        graph = TypedRDFGraph()
        for repo in sorted(self._entries):
            entry = self._entries[repo]
            subject = DSFO[f"artifact_{_sanitize_local(repo)}"]
            graph.add(subject, RDF.type, DSFO.AssimilatedArtifact)
            graph.add(subject, DSFO.originatesFromRepo, Literal(entry.repo))
            graph.add(subject, DSFO.hasDisposition, Literal(entry.status))
            if entry.substrate_role:
                graph.add(subject, DSFO.realizesRole, self._resolve_role_uri(entry.substrate_role))
            commit_val = entry.commit_sha or entry.head_sha
            if commit_val:
                graph.add(subject, DSFO.verifiedAtCommit, Literal(commit_val))
        _atomic_write_text(out_path, graph.to_turtle())
        return out_path
