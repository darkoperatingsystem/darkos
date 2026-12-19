"""DarkOS Control Layer: Automated Intent & State Ingestion Engine."""

from dataclasses import asdict, dataclass, field
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Union

_TABLE_ROW_RE = re.compile(r"^\|\s*`?(INTENT-[A-Za-z0-9_-]+)`?\s*\|(.*)$")
_ENTRY_HEADING_RE = re.compile(r"^###\s+`?(INTENT-[A-Za-z0-9_-]+)`?\s*:\s*(.+?)\s*$")
_SUBHEADING_RE = re.compile(r"^####\s+(.+?)\s*$")
_BOLD_FIELD_RE = re.compile(r"^-\s*\*\*([^*:]+?):?\*\*:?\s*(.*)$")
_LIST_ITEM_RE = re.compile(r"^\s*-\s*(?:\[[ xX]?\]\s*)?(.+)$")
_LIST_LABELS: Dict[str, str] = {
    "non goals": "non_goals", "out of scope": "non_goals",
    "target paths": "target_paths", "target files": "target_paths",
    "acceptance criteria": "acceptance_criteria", "quantitative acceptance criteria": "acceptance_criteria",
}


@dataclass
class IntentContext:
    """Structured operational context extracted from planning documents."""
    milestone: str = "M1"
    active_phase: str = "Phase 1"
    instruction: str = "Execute autonomous verification loop"
    problem_statement: str = ""
    acceptance_criteria: List[str] = field(default_factory=list)
    immediate_actions: List[str] = field(default_factory=list)
    status: str = "running"
    active_plan: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Serialize context to plain dictionary."""
        return asdict(self)


@dataclass
class IntentRegisterEntry:
    """Single intent entry parsed from register-format planning/INTENT.md."""
    intent_id: str
    title: str = ""
    status: str = ""
    sponsor: str = ""
    go_ahead_signed: str = ""
    target_plan: str = ""
    raw_user_spark: str = ""
    problem_framing: str = ""
    go_ahead_authorization: str = ""
    assigned_swarm: str = ""
    acceptance_criteria: List[str] = field(default_factory=list)
    non_goals: List[str] = field(default_factory=list)
    target_paths: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize register entry to plain dictionary."""
        return asdict(self)


def _norm_key(label: str) -> str:
    return re.sub(r"[\s_-]+", " ", label.lower()).strip()


def _split_inline_items(value: str, *, paths: bool = False) -> List[str]:
    parts = re.split(r"[,;]", value) if paths else value.split(";")
    return [item.strip().strip("`").strip() for item in parts if item.strip().strip("`").strip()]


def parse_intent_register(text: str) -> List[IntentRegisterEntry]:
    """Parse register-format planning/INTENT.md (table rows + ### `INTENT-...`: detail blocks)."""
    entries: Dict[str, IntentRegisterEntry] = {}
    current: Optional[IntentRegisterEntry] = None
    active_list: Optional[str] = None
    table_cols = ("title", "sponsor", "status", "go_ahead_signed", "target_plan")

    for line in text.splitlines():
        if row_m := _TABLE_ROW_RE.match(line):
            current, active_list = None, None
            iid = row_m.group(1).strip()
            cells = [c.strip().strip("`").strip() for c in row_m.group(2).rstrip().rstrip("|").split("|")]
            entry = entries.setdefault(iid, IntentRegisterEntry(intent_id=iid))
            for attr, val in zip(table_cols, cells):
                if val and (attr != "title" or not entry.title):
                    setattr(entry, attr, val)
            continue

        if head_m := _ENTRY_HEADING_RE.match(line):
            iid, title = head_m.group(1).strip(), head_m.group(2).strip()
            current = entries.setdefault(iid, IntentRegisterEntry(intent_id=iid))
            current.title = title or current.title
            active_list = None
            continue

        if line.startswith(("## ", "### ")) or line.strip() == "---":
            current, active_list = None, None
            continue
        if current is None or not line.strip():
            continue

        if sub_m := _SUBHEADING_RE.match(line):
            active_list = _LIST_LABELS.get(_norm_key(sub_m.group(1)))
            continue

        if bold_m := _BOLD_FIELD_RE.match(line):
            key, val = _norm_key(bold_m.group(1)), bold_m.group(2).strip()
            if list_field := _LIST_LABELS.get(key):
                active_list = list_field
                if val:
                    getattr(current, list_field).extend(_split_inline_items(val, paths=(list_field == "target_paths")))
                continue
            active_list = None
            if key == "raw user spark":
                current.raw_user_spark = val
            elif key in ("problem framing", "problem statement"):
                current.problem_framing = val
            elif key == "go ahead authorization":
                current.go_ahead_authorization = val
                if not current.status:
                    up = val.upper()
                    current.status = "PENDING_OPERATOR_REVIEW" if "PENDING" in up else ("APPROVED_GO_AHEAD" if _approval_token(val) else "")
            elif key == "status":
                current.status = val.strip("`[] ")
            elif key == "assigned swarm":
                current.assigned_swarm = val
            continue

        if active_list and (item_m := _LIST_ITEM_RE.match(line)):
            item = item_m.group(1).strip()
            if active_list == "target_paths":
                item = item.strip("`").strip()
            if item:
                getattr(current, active_list).append(item)

    return list(entries.values())


_APPROVAL_TOKENS = frozenset({"APPROVED_GO_AHEAD", "APPROVED_FOR_AUTONOMOUS_EXECUTION"})


def _approval_token(value: str) -> bool:
    """Exact approval token (ignoring wrapping `[ ]`/backticks/case); UNAPPROVED / NOT APPROVED never match."""
    return value.strip().strip("`[] ").strip("`").strip().upper() in _APPROVAL_TOKENS


def _is_approved_entry(entry: IntentRegisterEntry) -> bool:
    return "PENDING" not in (entry.status + entry.go_ahead_authorization).upper() and (_approval_token(entry.status) or _approval_token(entry.go_ahead_authorization))


def extract_active_intent_entry(text: str, approved_only: bool = False) -> Optional[IntentRegisterEntry]:
    """Latest approved detailed entry, else latest detailed/any (``approved_only``: no unapproved fallback)."""
    entries = parse_intent_register(text)
    if not entries or (approved_only and not any(map(_is_approved_entry, entries))):
        return None
    detailed = [e for e in entries if e.problem_framing or e.raw_user_spark or e.acceptance_criteria or e.non_goals or e.target_paths]
    if approved_detailed := [e for e in detailed if _is_approved_entry(e)]:
        return approved_detailed[-1]
    if approved := [e for e in entries if _is_approved_entry(e)]:
        return approved[-1]
    return detailed[-1] if detailed else entries[-1]


def _read_planning_file(repo_path: Path, filename: str) -> Optional[str]:
    for folder in ("planning", ".planning"):
        candidate = repo_path / folder / filename
        if candidate.is_file():
            try:
                return candidate.read_text(encoding="utf-8", errors="replace")
            except OSError:
                return None
    return None


class IntentIngestor:
    """Ingests intent and operational state from planning/INTENT.md and planning/STATE.md."""

    @classmethod
    def extract_active_intent(cls, repo_path: Union[Path, str]) -> IntentContext:
        """Parses planning/INTENT.md and planning/STATE.md to build the active IntentContext."""
        repo_path = Path(repo_path).resolve()
        milestone, active_phase, status = "M1", "Phase 1", "running"
        problem_statement, active_plan = "", None
        acceptance_criteria: List[str] = []
        immediate_actions: List[str] = []

        if state_text := _read_planning_file(repo_path, "STATE.md"):
            if m := re.search(r"\*\*Active Milestone:\*\*\s*(.+)", state_text):
                milestone = m.group(1).strip()
            if p := re.search(r"\*\*Active Phase:\*\*\s*(.+)", state_text):
                active_phase = p.group(1).strip()
            if s := re.search(r"\*\*Current Status:\*\*\s*\[?([A-Za-z0-9_\-]+)\]?", state_text):
                status = s.group(1).lower().strip()
            if pl := re.search(r"\*\*Active Plan:\*\*\s*`?([^`\n]+)`?", state_text):
                active_plan = pl.group(1).strip()
            immediate_actions.extend(a.strip() for a in re.findall(r"^\s*\d+\.\s*\[[ xX]\]\s*(.+)$", state_text, re.MULTILINE))

        if intent_text := _read_planning_file(repo_path, "INTENT.md"):
            sec1 = re.search(r"##\s*1\.\s*(?:Raw User Spark|User Request|Problem Statement)[^\n]*\n(.*?)(?=\n##|\Z)", intent_text, re.DOTALL | re.IGNORECASE)
            sec1 = sec1 or re.search(r"##\s*(?:Problem Statement|User Intent|User Spark)[^\n]*\n(.*?)(?=\n##|\Z)", intent_text, re.DOTALL | re.IGNORECASE)
            if sec1:
                problem_statement = sec1.group(1).strip()
            sec5 = re.search(r"##\s*5\.\s*Quantitative Acceptance[^\n]*\n(.*?)(?=\n##|\Z)", intent_text, re.DOTALL | re.IGNORECASE)
            sec5 = sec5 or re.search(r"##\s*(?:Quantitative Acceptance|Acceptance Criteria|Acceptance)[^\n]*\n(.*?)(?=\n##|\Z)", intent_text, re.DOTALL | re.IGNORECASE)
            if sec5:
                acceptance_criteria.extend(c.strip() for c in re.findall(r"^\s*-\s*\[[ xX]?\]\s*(.+)$", sec5.group(1), re.MULTILINE))
            if (not problem_statement or not acceptance_criteria) and (entry := extract_active_intent_entry(intent_text)):
                if not problem_statement:
                    problem_statement = entry.problem_framing or entry.raw_user_spark or entry.title
                if not acceptance_criteria and entry.acceptance_criteria:
                    acceptance_criteria.extend(entry.acceptance_criteria)

        if milestone == "M1" and (rd_text := _read_planning_file(repo_path, "ROADMAP.md")):
            if rd := re.search(r"###\s*Milestone\s*(\d+[^:\n]*)(?::\s*([^\n]+))?", rd_text, re.IGNORECASE):
                m_num, m_title = rd.group(1).strip(), (rd.group(2) or "").strip()
                milestone = f"Milestone {m_num}" + (f": {m_title}" if m_title else "")

        instruction_parts: List[str] = []
        if problem_statement:
            clean_lines = [ln.strip() for ln in problem_statement.splitlines() if not ln.strip().startswith("**") and ln.strip()]
            if clean_lines:
                instruction_parts.append("\n".join(clean_lines))
        if immediate_actions:
            pending = [a for a in immediate_actions if not (a.lower().startswith("[x]") or a.startswith("Task 1:") and "Initialize" in a)]
            if pending:
                instruction_parts.append("Immediate Actions: " + "; ".join(pending[:3]))
        synthesized = " | ".join(instruction_parts) if instruction_parts else "Execute autonomous verification and self-repair loop"
        return IntentContext(
            milestone=milestone, active_phase=active_phase, instruction=synthesized,
            problem_statement=problem_statement, acceptance_criteria=acceptance_criteria,
            immediate_actions=immediate_actions, status=status, active_plan=active_plan,
        )
