"""DarkOS Control Layer: Sealed IntentAnchor ADT, Canonical Hashing & Atomic Persistence."""
from __future__ import annotations
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
import hashlib, hmac, json, math, os, posixpath, re, tempfile
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ANCHOR_SCHEMA_VERSION = "1.0"
ANCHOR_REL_PATH = Path("planning") / "intent_anchor.json"
_EXCLUDED_HASH_KEYS = frozenset({"anchor_sha256", "anchor_id", "hmac_sha256"})
_DOMAIN_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
_PATH_RE = re.compile(r"(?<![A-Za-z0-9_:/@.\\-])`?((?:\./)?(?:(?:\.?[A-Za-z0-9_-][A-Za-z0-9_.-]*)(?:/[A-Za-z0-9_.-]+)+\.(?:py|rs|ts|tsx|js|md|sh|toml|yaml|yml|json)|(?:(?:\.?[A-Za-z0-9_-][A-Za-z0-9_.-]*)(?:/(?:\.?[A-Za-z0-9_-][A-Za-z0-9_.-]*))+|\.?[A-Za-z_][A-Za-z0-9_.-]+)/))(?![A-Za-z0-9_/-]|\.[A-Za-z0-9_./-])`?")
_PRED_RE = re.compile(r"(?:\d+|==|!=|<=|>=|<|>|\b(?:pass|fail|return|create|reject|verify|raise|block|emit|exit|must|halt)\w*\b)", re.I)
_ID_RE = re.compile(r"^(?:\[?((?:REQ|NG)-\d+)\]?[:\s-]+)(.+)$")

def _norm_posix_rel(raw: str) -> str:
    if not isinstance(raw, str) or "\x00" in raw:
        raise ValueError(f"Invalid repo-relative path: {raw!r}")
    s = re.sub(r"^(?:\./)+", "", raw.strip().replace("\\", "/"))
    norm = posixpath.normpath(s) if s else ""
    if not s or s.startswith("/") or (len(s) >= 2 and s[1] == ":") or ".." in s.split("/") or norm in ("", ".", "..") or norm.startswith(("/", "../")):
        raise ValueError(f"Unsafe repo-relative path: {raw!r}")
    return norm
def _norm_paths(items: Any, name: str) -> Tuple[str, ...]:
    if not isinstance(items, (list, tuple)):
        raise ValueError(f"{name} must be a list or tuple of paths.")
    return tuple(dict.fromkeys(_norm_posix_rel(item) for item in items))
def _check_str(data: Dict[str, Any], key: str, opt: bool = False, allow_empty: bool = False) -> Any:
    val = data.get(key)
    if not (val is None and opt) and (not isinstance(val, str) or (not opt and not allow_empty and not val.strip())):
        raise ValueError(f"Invalid string field {key!r}.")
    return val

@dataclass(frozen=True)
class RequirementClause:
    req_id: str
    text: str
    target_paths: Tuple[str, ...]
    measurable: bool
    smt_predicate: Optional[str] = None
    @classmethod
    def from_dict(cls, d: Any) -> "RequirementClause":
        if not isinstance(d, dict) or not isinstance(d.get("measurable"), bool):
            raise ValueError("Invalid RequirementClause schema.")
        return cls(_check_str(d, "req_id"), _check_str(d, "text"), _norm_paths(d.get("target_paths"), "target_paths"), d["measurable"], _check_str(d, "smt_predicate", opt=True))

@dataclass(frozen=True)
class NonGoalClause:
    ng_id: str
    text: str
    forbidden_paths: Tuple[str, ...]
    forbidden_patterns: Tuple[str, ...]
    @classmethod
    def from_dict(cls, d: Any) -> "NonGoalClause":
        if not isinstance(d, dict) or not isinstance(d.get("forbidden_patterns"), (list, tuple)) or not all(isinstance(p, str) for p in d["forbidden_patterns"]):
            raise ValueError("Invalid NonGoalClause schema.")
        return cls(_check_str(d, "ng_id"), _check_str(d, "text"), _norm_paths(d.get("forbidden_paths"), "forbidden_paths"), tuple(d["forbidden_patterns"]))

@dataclass(frozen=True)
class IntentAnchor:
    version: str
    anchor_id: str
    milestone: str
    phase: str
    domain: str
    source_intent_sha: str
    spec_hash: str
    anchor_sha256: str
    requirements: Tuple[RequirementClause, ...]
    non_goals: Tuple[NonGoalClause, ...]
    target_paths: Tuple[str, ...]
    darkir_sha256: Optional[str]
    smt_verified: bool
    ambiguity_score: float
    created_at: str
    intent_id: Optional[str] = None
    hmac_sha256: Optional[str] = None
    def to_dict(self) -> Dict[str, Any]:
        return asdict(self, dict_factory=lambda pairs: {k: list(v) if isinstance(v, tuple) else v for k, v in pairs})
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "IntentAnchor":
        if not isinstance(data, dict):
            raise ValueError("IntentAnchor JSON root must be an object.")
        ver, dom, smt, amb = _check_str(data, "version"), _check_str(data, "domain"), data.get("smt_verified"), data.get("ambiguity_score")
        reqs, ngs = data.get("requirements"), data.get("non_goals")
        if ver != ANCHOR_SCHEMA_VERSION or not _DOMAIN_RE.match(dom) or not isinstance(smt, bool) or isinstance(amb, bool) or not isinstance(amb, (int, float)) or not math.isfinite(amb) or not isinstance(reqs, (list, tuple)) or not isinstance(ngs, (list, tuple)):
            raise ValueError("Malformed IntentAnchor schema.")
        return cls(
            version=ver, anchor_id=_check_str(data, "anchor_id"), milestone=_check_str(data, "milestone", allow_empty=True), phase=_check_str(data, "phase", allow_empty=True), domain=dom,
            source_intent_sha=_check_str(data, "source_intent_sha"), spec_hash=_check_str(data, "spec_hash"), anchor_sha256=_check_str(data, "anchor_sha256"),
            requirements=tuple(RequirementClause.from_dict(r) for r in reqs), non_goals=tuple(NonGoalClause.from_dict(n) for n in ngs), target_paths=_norm_paths(data.get("target_paths"), "target_paths"),
            darkir_sha256=_check_str(data, "darkir_sha256", opt=True), smt_verified=smt, ambiguity_score=float(amb), created_at=_check_str(data, "created_at"), intent_id=_check_str(data, "intent_id", opt=True), hmac_sha256=_check_str(data, "hmac_sha256", opt=True),
        )

def canonical_json_bytes(payload: Dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
def _filtered_canonical(payload: Dict[str, Any]) -> bytes:
    return canonical_json_bytes({k: v for k, v in payload.items() if k not in _EXCLUDED_HASH_KEYS})
def compute_anchor_hash(payload: Dict[str, Any]) -> str:
    return hashlib.sha256(_filtered_canonical(payload)).hexdigest()
def resolve_hmac_key(explicit_key: Optional[bytes] = None) -> Optional[bytes]:
    if explicit_key is not None:
        if not isinstance(explicit_key, (bytes, bytearray)) or not explicit_key:
            raise ValueError("explicit_key must be non-empty bytes.")
        return bytes(explicit_key)
    raw = os.environ.get("DARKOS_ANCHOR_HMAC_KEY") or os.environ.get("DARKOS_GATE_LOCK_KEY") or ""
    return raw.encode("utf-8") if raw else None

def _build_clauses(items: Iterable[Any], prefix: str) -> Tuple[Any, ...]:
    out: List[Any] = []
    for idx, item in enumerate(items, start=1):
        if prefix == "REQ" and isinstance(item, RequirementClause):
            out.append(replace(item, target_paths=_norm_paths(item.target_paths, "target_paths")))
        elif prefix == "NG" and isinstance(item, NonGoalClause):
            out.append(replace(item, forbidden_paths=_norm_paths(item.forbidden_paths, "forbidden_paths")))
        elif raw := str(item).strip():
            m = _ID_RE.match(raw)
            cid, body = (m.group(1), m.group(2).strip()) if m and m.group(1).startswith(prefix) else (f"{prefix}-{idx:03d}", raw)
            paths = tuple(dict.fromkeys(_norm_posix_rel(p) for p in _PATH_RE.findall(body) if ".." not in p.split("/")))
            out.append(RequirementClause(cid, body, paths, len(body.split()) >= 3 and bool(_PRED_RE.search(body) or paths)) if prefix == "REQ" else NonGoalClause(cid, body, paths, ()))
    return tuple(out)

def seal_anchor(spec: Any, *, source_intent_sha: str, spec_hash: str, hmac_key: Optional[bytes] = None, intent_id: Optional[str] = None, darkir_sha256: Optional[str] = None) -> IntentAnchor:
    if not isinstance(source_intent_sha, str) or not source_intent_sha.strip() or not isinstance(spec_hash, str) or not spec_hash.strip():
        raise ValueError("source_intent_sha and spec_hash must be non-empty strings.")
    domain = str(getattr(spec, "domain", "foundational") or "foundational").strip().lower().replace("_", "-")
    amb = float(getattr(spec, "ambiguity_score", 0.0))
    if not _DOMAIN_RE.match(domain) or not math.isfinite(amb):
        raise ValueError(f"Invalid domain={domain!r} or ambiguity_score={amb!r}.")
    manifest = getattr(spec, "darkir_manifest", None)
    darkir = darkir_sha256 or (hashlib.sha256(manifest.encode("utf-8")).hexdigest() if isinstance(manifest, str) and manifest else None)
    draft = IntentAnchor(
        version=ANCHOR_SCHEMA_VERSION, anchor_id="", milestone=str(getattr(spec, "milestone", "")), phase=str(getattr(spec, "phase", "")), domain=domain, source_intent_sha=source_intent_sha, spec_hash=spec_hash, anchor_sha256="",
        requirements=_build_clauses(getattr(spec, "acceptance_criteria", None) or getattr(spec, "requirements", None) or (), "REQ"), non_goals=_build_clauses(getattr(spec, "non_goals", ()) or (), "NG"), target_paths=_norm_paths(list(getattr(spec, "target_paths", ()) or ()), "target_paths"),
        darkir_sha256=darkir, smt_verified=bool(getattr(spec, "smt_verified", False)), ambiguity_score=amb, created_at=datetime.now(timezone.utc).isoformat(), intent_id=intent_id if intent_id is not None else getattr(spec, "intent_id", None),
    )
    canon = _filtered_canonical(draft.to_dict())
    sha, key = hashlib.sha256(canon).hexdigest(), resolve_hmac_key(hmac_key)
    return replace(draft, anchor_id=f"anc-{sha[:16]}", anchor_sha256=sha, hmac_sha256=hmac.new(key, canon, hashlib.sha256).hexdigest() if key else None)

def verify_anchor(anchor: IntentAnchor, hmac_key: Optional[bytes] = None, current_intent_bytes: Optional[bytes] = None) -> Tuple[bool, List[str]]:
    bad = [n for n in ("anchor_sha256", "anchor_id", "spec_hash", "source_intent_sha") if not (isinstance(v := getattr(anchor, n), str) and v.isascii())]
    if bad or not (anchor.hmac_sha256 is None or (isinstance(anchor.hmac_sha256, str) and anchor.hmac_sha256.isascii())):
        return (False, [f"invalid_hash_field: {n}" for n in bad] + ([] if not (anchor.hmac_sha256 is not None and not (isinstance(anchor.hmac_sha256, str) and anchor.hmac_sha256.isascii())) else ["invalid_hash_field: hmac_sha256"]))
    if not math.isfinite(anchor.ambiguity_score):
        return (False, ["non_finite_ambiguity_score"])
    canon = _filtered_canonical(anchor.to_dict())
    sha = hashlib.sha256(canon).hexdigest()
    checks = [
        (anchor.version == ANCHOR_SCHEMA_VERSION, f"schema_version_mismatch: {anchor.version!r}"),
        (isinstance(anchor.domain, str) and bool(_DOMAIN_RE.match(anchor.domain)), f"invalid_domain: {anchor.domain!r}"),
        (isinstance(anchor.anchor_sha256, str) and hmac.compare_digest(anchor.anchor_sha256, sha), "anchor_sha256_mismatch"),
        (isinstance(anchor.anchor_id, str) and hmac.compare_digest(anchor.anchor_id, f"anc-{sha[:16]}"), "anchor_id_mismatch"),
        (isinstance(anchor.spec_hash, str) and bool(anchor.spec_hash) and not hmac.compare_digest(anchor.spec_hash, sha) and not (isinstance(anchor.anchor_sha256, str) and hmac.compare_digest(anchor.spec_hash, anchor.anchor_sha256)), "spec_hash_invalid_or_collides"),
        (current_intent_bytes is None or (isinstance(anchor.source_intent_sha, str) and hmac.compare_digest(anchor.source_intent_sha, hashlib.sha256(current_intent_bytes).hexdigest())), "source_intent_sha_mismatch"),
    ]
    errors, key = [msg for ok, msg in checks if not ok], resolve_hmac_key(hmac_key)
    if key is not None:
        exp_hmac = hmac.new(key, canon, hashlib.sha256).hexdigest()
        if not isinstance(anchor.hmac_sha256, str) or not hmac.compare_digest(anchor.hmac_sha256, exp_hmac):
            errors.append("missing_hmac_sha256" if anchor.hmac_sha256 is None else "hmac_sha256_mismatch")
    elif anchor.hmac_sha256 is not None:
        errors.append("hmac_key_required")
    return (not errors, errors)

def save_anchor(repo_root: Path, anchor: IntentAnchor) -> Path:
    target = Path(repo_root) / ANCHOR_REL_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(anchor.to_dict(), indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
    tmp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=target.parent, prefix=".intent_anchor.", suffix=".tmp", delete=False) as tmp:
            tmp_path = Path(tmp.name)
            tmp.write(data)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp_path, target)
    except OSError:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        raise
    return target

def load_anchor(repo_root: Path) -> Optional[IntentAnchor]:
    target = Path(repo_root) / ANCHOR_REL_PATH
    if not target.exists():
        return None
    try:
        return IntentAnchor.from_dict(json.loads(target.read_text(encoding="utf-8")))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed intent anchor JSON in {target}: {exc}") from exc
