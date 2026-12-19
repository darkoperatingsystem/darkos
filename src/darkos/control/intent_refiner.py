"""DarkOS Control Layer: Bounded Interactive/Headless INTENT.md Refiner & Sealer."""
from __future__ import annotations
from dataclasses import dataclass
import hashlib, json, os, re, tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
from .intent import extract_active_intent_entry
from .anchored_spec import FORBIDDEN_WORKFLOW_PREFIX, detect_intent_format, ingest_anchored_spec, validate_target_path
from .intent_anchor import IntentAnchor, save_anchor, seal_anchor
from .intent_compiler import IntentTranspiler
from .planner_dag import PlannerNode
from .spec_gate import AmbiguityFinding, SpecDocument, SpecGate

PromptFn = Callable[[str], str]
_UNRESOLVED_RE = re.compile(r"\b(?:TBD|TODO|FIXME)\b|\?\?\?", re.IGNORECASE)
_PATH_TOKEN_RE = re.compile(r"`?([A-Za-z0-9_./\\-]+/[A-Za-z0-9_.-]+)`?")
_MD_INJECT_RE = re.compile(r"(?:^|[\r\n])\s*#|##|(?:^|\s)#\s|###\s*`?INTENT-|---|\|", re.I)
_DISALLOWED_KEYS = frozenset({"commands", "command", "shell", "exec", "run", "remove_non_goals", "drop_non_goals"})
_AFFIRMATIVE = frozenset({"y", "yes", "ok", "true", "1", "confirm", "approve"})
_NUM_SECTIONS = (
    ("problem_statement", r"(##\s*(?:1\.\s*)?(?:Raw User Spark|User Request|Problem Statement|User Intent|User Spark)[^\n]*\n)(.*?)(?=\n##|\Z)", "## 1. Problem Statement", True),
    ("acceptance_criteria", r"(##\s*(?:5\.\s*)?(?:Quantitative Acceptance|Acceptance Criteria|Acceptance)[^\n]*\n)(.*?)(?=\n##|\Z)", "## 5. Quantitative Acceptance Criteria", True),
    ("target_paths", r"(##\s*(?:\d+\.\s*)?(?:Target Paths|Target Files)[^\n]*\n)(.*?)(?=\n##|\Z)", "## Target Paths", False),
    ("non_goals", r"(##\s*(?:\d+\.\s*)?(?:Non-Goals|Out of Scope)[^\n]*\n)(.*?)(?=\n##|\Z)", "## Non-Goals", False),
)

@dataclass(frozen=True)
class RefinementRound:
    round_index: int; ambiguity_before: float; ambiguity_after: float; findings_resolved: int; edits_applied: Tuple[str, ...]
@dataclass(frozen=True)
class RefinementResult:
    spec: SpecDocument; anchor: Optional[IntentAnchor]; rounds: Tuple[RefinementRound, ...]; converged: bool; sealed_path: Optional[Path]; errors: Tuple[str, ...] = ()
def _find_intent_path(repo_root: Path) -> Optional[Path]:
    return next((p for f in ("planning", ".planning") if (p := repo_root / f / "INTENT.md").is_file()), None)
def _atomic_write_bytes(path: Path, data: bytes) -> None:
    tmp_path: Optional[Path] = None
    try:
        with tempfile.NamedTemporaryFile("wb", dir=path.parent, prefix=".intent.", suffix=".tmp", delete=False) as tf:
            tmp_path = Path(tf.name); tf.write(data); tf.flush(); os.fsync(tf.fileno())
        os.replace(tmp_path, path)
    except OSError:
        if tmp_path is not None: tmp_path.unlink(missing_ok=True)
        raise
_validate_target_path = validate_target_path
def _parse_json_obj(raw: Any) -> Dict[str, Any]:
    if isinstance(raw, dict): return raw
    if not isinstance(raw, str) or (s := raw.find("{")) == -1 or (e := raw.rfind("}")) <= s: return {}
    try: parsed = json.loads(raw[s : e + 1])
    except json.JSONDecodeError: return {}
    return parsed if isinstance(parsed, dict) else {}
def _clean_text(val: Any, field: str, errors: List[str], *, check_unresolved: bool = True) -> Optional[str]:
    if not isinstance(val, str): return None
    if _MD_INJECT_RE.search(val): errors.append(f"Rejected markdown injection in {field}."); return None
    cleaned = re.sub(r"[\r\n]+", " ", val).strip()
    return None if (not cleaned or (check_unresolved and _UNRESOLVED_RE.search(cleaned))) else cleaned
def _non_goals_preserved(baseline: Sequence[str], current: Sequence[str]) -> bool:
    cur = {" ".join(g.split()).lower() for g in current}
    return all(" ".join(g.split()).lower() in cur for g in baseline)

def _apply_numbered_edits(text: str, edits: Dict[str, Any], existing_ngs: Sequence[str]) -> Tuple[str, List[str]]:
    out, applied = text, []
    bodies = {"problem_statement": edits.get("problem_statement") or "", "acceptance_criteria": "\n".join(f"- [ ] {c}" for c in edits.get("acceptance_criteria", [])), "target_paths": "\n".join(f"- `{p}`" for p in edits.get("target_paths", [])), "non_goals": "\n".join(f"- {ng}" for ng in edits.get("non_goals", []) if ng not in existing_ngs)}
    for key, pat_s, heading, repl in _NUM_SECTIONS:
        if not (body := bodies[key]): continue
        pat = re.compile(pat_s, re.DOTALL | re.IGNORECASE)
        out = pat.sub(lambda m, b=body, r=repl: f"{m.group(1)}{b}\n" if r else f"{m.group(1)}{m.group(2).rstrip()}\n{b}\n", out, count=1) if pat.search(out) else f"{out.rstrip()}\n\n{heading}\n{body}\n"
        applied.append(key)
    return out, applied

def _apply_register_edits(text: str, intent_id: str, edits: Dict[str, Any], existing_ngs: Sequence[str]) -> Tuple[str, List[str]]:
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if re.match(rf"^###\s+`?{re.escape(intent_id)}`?\s*:", ln)), None)
    if start is None: return text, []
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith(("### ", "## ")) or lines[i].strip() == "---" or re.match(r"^\|\s*`?INTENT-", lines[i])), len(lines))
    block, applied = list(lines[start:end]), []
    if prob := edits.get("problem_statement"):
        idx = next((i for i, ln in enumerate(block) if re.match(r"^\s*-\s*\*\*Problem Framing:?\*\*", ln, re.I)), None)
        if idx is not None: block[idx] = f"- **Problem Framing:** {prob}"
        else: block.insert(1, f"- **Problem Framing:** {prob}")
        applied.append("problem_statement")
    for key, label, items, fmt, repl in (("target_paths", "Target Paths", edits.get("target_paths", []), lambda v: f"  - `{v}`", False), ("non_goals", "Non-Goals", [ng for ng in edits.get("non_goals", []) if ng not in existing_ngs], lambda v: f"  - {v}", False), ("acceptance_criteria", "Acceptance Criteria", edits.get("acceptance_criteria", []), lambda v: f"  - [ ] {v}", True)):
        if not items: continue
        h_idx = next((i for i, ln in enumerate(block) if re.match(rf"^(?:\s*-\s*\*\*{re.escape(label)}:?\*\*|####\s+{re.escape(label)}\s*$)", ln, re.I)), None)
        if h_idx is None: block.extend([f"- **{label}:**", *(fmt(v) for v in items)])
        else:
            is_sub = block[h_idx].lstrip().startswith("####")
            if repl and not is_sub: block[h_idx] = f"- **{label}:**"
            ins = h_idx + 1
            while is_sub and ins < len(block) and not block[ins].strip(): ins += 1
            start_items = ins
            while ins < len(block) and re.match(r"^\s*-\s+(?!\*\*)", block[ins]): ins += 1
            block[start_items if repl else ins : ins] = [fmt(v) for v in items]
        applied.append(key)
    return "\n".join(lines[:start] + block + lines[end:]) + "\n", applied

class IntentRefiner:
    """Bounded interactive/headless INTENT.md refiner & IntentAnchor sealer."""
    MAX_ALLOWED_ROUNDS: int = 5
    def __init__(self, ambiguity_threshold: float = 0.25, max_rounds: int = 3, allow_mock_smt: bool = False, llm_client: Optional[Any] = None, prompt_fn: Optional[PromptFn] = None) -> None:
        if isinstance(max_rounds, bool) or not isinstance(max_rounds, int) or not (1 <= max_rounds <= self.MAX_ALLOWED_ROUNDS):
            raise ValueError(f"max_rounds must be an integer in 1..{self.MAX_ALLOWED_ROUNDS}, got {max_rounds!r}.")
        if not (0.0 <= ambiguity_threshold <= 1.0):
            raise ValueError(f"ambiguity_threshold must be in [0.0, 1.0], got {ambiguity_threshold!r}.")
        self.ambiguity_threshold, self.max_rounds, self.allow_mock_smt = ambiguity_threshold, max_rounds, allow_mock_smt
        self.llm_client, self.prompt_fn, self._transpiler = llm_client, prompt_fn, IntentTranspiler()
        self._gate = SpecGate(ambiguity_threshold=ambiguity_threshold, allow_mock_smt=allow_mock_smt, transpiler=self._transpiler)
    def detect_intent_format(self, text: str) -> str:
        return detect_intent_format(text)
    def _ingest_spec(self, repo_root: Path, text: str) -> Tuple[SpecDocument, str, str]:
        return ingest_anchored_spec(self._gate, repo_root, text)
    def _query_llm(self, spec: SpecDocument, instruction: str) -> Dict[str, Any]:
        c = self.llm_client
        for fn in [getattr(c, a) for a in ("suggest", "refine") if hasattr(c, a)] + ([c] if callable(c) else []):
            try: return _parse_json_obj(fn(spec, instruction))
            except TypeError: return _parse_json_obj(fn(spec))
        if hasattr(c, "complete"):
            u = json.dumps({"problem": spec.problem_statement, "criteria": spec.acceptance_criteria, "non_goals": spec.non_goals, "instruction": instruction})
            return _parse_json_obj(c.complete("Return JSON: problem_statement, acceptance_criteria, target_paths, non_goals.", u, json_output=True))
        return {}
    def _collect_raw(self, spec: SpecDocument, instruction: str, interactive: bool) -> Dict[str, Any]:
        self._generated = False
        if interactive and self.prompt_fn is not None:
            out, reasons = {}, " | ".join(f.reason.lower() for f in spec.findings)
            for needed, key, msg in ((not spec.problem_statement or bool(_UNRESOLVED_RE.search(spec.problem_statement)), "problem_statement", "Clarify problem_statement: "), (not spec.acceptance_criteria or "measurable" in reasons or bool(_UNRESOLVED_RE.search("\n".join(spec.acceptance_criteria))), "acceptance_criteria", "Provide measurable acceptance_criteria (semicolon-separated): "), (not spec.target_paths, "target_paths", "Provide repo-relative target_paths (comma-separated): "), (not spec.non_goals, "non_goals", "Provide non_goals (semicolon-separated): ")):
                if needed and (ans := str(self.prompt_fn(msg) or "").strip()):
                    if ans.startswith("{") and ans.endswith("}") and (parsed := _parse_json_obj(ans)): out.update(parsed)
                    else: out[key] = ans if key == "problem_statement" else [x.strip() for x in ans.split("," if key == "target_paths" else ";") if x.strip()]
            return out
        self._generated = True  # LLM/heuristic output below is not operator-authored
        if self.llm_client is not None: return self._query_llm(spec, instruction)
        out, instr = {}, instruction.strip()
        if instr and (not spec.problem_statement or _UNRESOLVED_RE.search(spec.problem_statement)) and not _UNRESOLVED_RE.search(instr): out["problem_statement"] = instr
        eff = out.get("problem_statement", spec.problem_statement)
        if not spec.target_paths and (found := [m for m in _PATH_TOKEN_RE.findall(f"{instr}\n{eff}") if "." in m.rsplit("/", 1)[-1] or m.startswith((".github", "src/", "docs/"))]): out["target_paths"] = found
        if eff and not _UNRESOLVED_RE.search(eff):
            if not spec.acceptance_criteria or any("measurable" in f.reason.lower() for f in spec.findings): out["acceptance_criteria"] = [f"Verify {eff[:80]} passes automated tests with exit code 0"]
            if not spec.non_goals: out["non_goals"] = ["Do not modify immutable gate files or CI workflows outside declared target paths"]
        return out
    def _sanitize(self, raw: Dict[str, Any], spec: SpecDocument, errors: List[str]) -> Dict[str, Any]:
        safe: Dict[str, Any] = {}
        errors.extend(f"Rejected disallowed suggestion field: {k}" for k in sorted(set(raw) & _DISALLOWED_KEYS))
        if prob := _clean_text(raw.get("problem_statement"), "problem_statement", errors): safe["problem_statement"] = prob
        if isinstance(crits := raw.get("acceptance_criteria"), list) and (clean := [c for x in crits if (c := _clean_text(x, "acceptance_criteria", errors))]): safe["acceptance_criteria"] = clean
        if isinstance(raw_paths := raw.get("target_paths"), list):
            valid_p: List[str] = []
            for p in raw_paths:
                if not isinstance(p, str): errors.append(f"Rejected non-string target path: {p!r}"); continue
                norm, err = _validate_target_path(p)
                if err: errors.append(err)
                elif norm and norm not in valid_p and norm not in spec.target_paths: valid_p.append(norm)
            if valid_p: safe["target_paths"] = valid_p
        if "non_goals" in raw and isinstance(raw["non_goals"], list):
            s_ng = [c for n in raw["non_goals"] if (c := _clean_text(n, "non_goals", errors, check_unresolved=False))]
            if spec.non_goals and not s_ng: errors.append("Rejected attempt to drop existing non_goals; non_goals are append-only.")
            safe["non_goals"] = list(dict.fromkeys([*spec.non_goals, *s_ng]))
        return safe
    def _confirm(self, interactive: bool, msg: str) -> bool:
        return (not interactive) or self.prompt_fn is None or str(self.prompt_fn(msg) or "").strip().lower() in _AFFIRMATIVE
    def refine(self, repo_root: Path, instruction: str = "", seal: bool = False, headless: bool = False, hmac_key: Optional[bytes] = None, accept_generated: bool = False) -> RefinementResult:
        root = Path(repo_root).resolve()
        if (intent_path := _find_intent_path(root)) is None: return RefinementResult(self._gate.ingest_and_score(root), None, (), False, None, ("planning/INTENT.md not found.",))
        interactive, errors, rounds = (not headless) and (self.prompt_fn is not None), [], []
        text, last_safe_bytes = intent_path.read_text(encoding="utf-8", errors="replace"), intent_path.read_bytes()
        if seal and self.detect_intent_format(text) == "register" and extract_active_intent_entry(text, approved_only=True) is None:
            return RefinementResult(self._gate.ingest_and_score(root), None, (), False, None, ("Refusing to seal: selected INTENT register entry is not APPROVED_GO_AHEAD.",))
        spec, fmt, intent_id = self._ingest_spec(root, text); baseline_non_goals = tuple(spec.non_goals)
        def _rollback(b: bytes, msg: str) -> RefinementResult:
            _atomic_write_bytes(intent_path, b); s, _, _ = self._ingest_spec(root, b.decode("utf-8", errors="replace"))
            return RefinementResult(s, None, tuple(rounds), False, None, tuple([*errors, msg]))
        for r_idx in range(1, self.max_rounds + 1):
            if spec.ambiguity_score <= self.ambiguity_threshold: break
            b_score, b_find, prev_bytes = spec.ambiguity_score, len(spec.findings), intent_path.read_bytes()
            raw = self._collect_raw(spec, instruction, interactive)
            if self._generated and not interactive and not accept_generated and {"acceptance_criteria", "non_goals", "target_paths"} & set(raw):
                return RefinementResult(spec, None, tuple(rounds), False, None, tuple([*errors, "Refusing to write generated acceptance_criteria/non_goals/target_paths without operator acceptance; review and rerun with --accept-generated."]))
            safe = self._sanitize(raw, spec, errors)
            new_text, applied = _apply_register_edits(text, intent_id, safe, spec.non_goals) if fmt == "register" else _apply_numbered_edits(text, safe, spec.non_goals)
            if applied and not self._confirm(interactive, "Confirm applying edits to planning/INTENT.md? [y/N]: "): return RefinementResult(spec, None, tuple(rounds), False, None, tuple([*errors, "User declined writing edits to planning/INTENT.md."]))
            if applied and new_text != text: _atomic_write_bytes(intent_path, new_text.encode("utf-8")); text = new_text
            spec, fmt, intent_id = self._ingest_spec(root, text)
            if not _non_goals_preserved(baseline_non_goals, spec.non_goals): return _rollback(prev_bytes, "Security error: baseline non_goals missing after edit; rolled back INTENT.md.")
            rounds.append(RefinementRound(r_idx, b_score, spec.ambiguity_score, max(0, b_find - len(spec.findings)), tuple(applied)))
            if spec.ambiguity_score >= b_score:
                msg = f"Non-monotonic ambiguity convergence in round {r_idx} ({b_score} -> {rounds[-1].ambiguity_after}); halting."
                return _rollback(prev_bytes, msg) if applied else RefinementResult(spec, None, tuple(rounds), False, None, tuple([*errors, msg]))
            last_safe_bytes = intent_path.read_bytes()
        if spec.ambiguity_score > self.ambiguity_threshold: return RefinementResult(spec, None, tuple(rounds), False, None, tuple([*errors, f"Ambiguity {spec.ambiguity_score} exceeds threshold {self.ambiguity_threshold}."]))
        is_valid, darkir, report = self._transpiler.compile_and_verify(requirement=spec.problem_statement or "; ".join(spec.acceptance_criteria) or spec.intent_name, domain=spec.domain, spec=spec)
        spec.darkir_manifest = darkir
        if not (is_valid or (self.allow_mock_smt and not self._transpiler.bridge.is_available())):
            reason = str(report.get("error") or report.get("stderr") or "SMT invariant verification failed.")
            spec.smt_verified = False; spec.findings.append(AmbiguityFinding("constraints", reason, "blocker"))
            return RefinementResult(spec, None, tuple(rounds), False, None, tuple([*errors, f"SMT pre-flight failed: {reason}"]))
        spec.smt_verified, anchor, sealed_path = True, None, None
        if not _non_goals_preserved(baseline_non_goals, spec.non_goals): return _rollback(last_safe_bytes, "Security error: baseline non_goals missing before seal; rolled back INTENT.md.")
        if seal:
            if not self._confirm(interactive, "Confirm sealing planning/intent_anchor.json? [y/N]: "): return RefinementResult(spec, None, tuple(rounds), True, None, tuple([*errors, "User declined sealing IntentAnchor."]))
            cur_bytes = intent_path.read_bytes()
            if not _non_goals_preserved(baseline_non_goals, self._ingest_spec(root, cur_bytes.decode("utf-8", errors="replace"))[0].non_goals): return _rollback(last_safe_bytes, "Security error: baseline non_goals missing before seal; rolled back INTENT.md.")
            anchor = seal_anchor(spec, source_intent_sha=hashlib.sha256(cur_bytes).hexdigest(), spec_hash=PlannerNode.compute_spec_hash(spec), hmac_key=hmac_key, intent_id=intent_id)
            sealed_path = save_anchor(root, anchor)
        return RefinementResult(spec, anchor, tuple(rounds), True, sealed_path, tuple(errors))
