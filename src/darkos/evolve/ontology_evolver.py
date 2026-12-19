"""Shared Ontology Evolution engine (Phase 68.3a): monotonic, DL-verified Tier 3 DSF-O evolution."""

from __future__ import annotations

from dataclasses import replace
import json, logging, os, re, tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union

from darkos.evolve.models import EvolutionProposal
from darkos.ontology.ontology_reasoner import OntologicalReasoningError, OntologyReasoner

logger = logging.getLogger(__name__)
EVOLUTION_PROPOSALS_DIR = Path("planning/evolution_proposals")
DEFAULT_FALLBACK_PARENT = "cco:InformationContentEntity"
_CANDIDATE_FILES = (Path("ontology/product_domain.ttl"), Path("ontology/component_schema.ttl"))
_TERM_RE = re.compile(r"^([A-Za-z_][\w-]*:[A-Za-z0-9_][\w-]*)\s+(?:a|rdf:type)\s+owl:(Class|ObjectProperty)\b")
_PREFIX_RE = re.compile(r"^@prefix\s+[A-Za-z_][\w-]*:\s+<[^>]+>$")
_OBJ_PAT = r'(?:[A-Za-z_][\w-]*:[A-Za-z0-9_.-]+|<[^>]+>|(?:"""(?:\\.|"(?!"")|[^"\\])*"""|"(?:\\.|[^"\\])*")(?:@[A-Za-z-]+|\^\^[A-Za-z_][\w-]*:[A-Za-z0-9_.-]+)?)'
_CLAUSE_PAT = rf"[A-Za-z_][\w-]*:[A-Za-z0-9_][\w-]*\s+{_OBJ_PAT}(?:\s*,\s*{_OBJ_PAT})*"
_ADDITIVE_DECL_RE = re.compile(rf"^(dsfo:[A-Za-z0-9_][\w-]*)\s+a\s+owl:(Class|ObjectProperty)(?:\s*;\s*{_CLAUSE_PAT})*\s*;?$")
_TTL_TOKEN_RE = re.compile(r'(#[^\n]*)|("""(?:\\.|"(?!"")|[^"\\])*""")|("(?:\\.|[^"\\])*")|(<[^>\n]*>)|(\.(?=\s|#|$))|(["<])')
_SUBCLASS_RE = re.compile(r"rdfs:subClassOf\s+([A-Za-z_][\w-]*:[A-Za-z0-9_.-]+)")
_LABEL_RE = re.compile(r'rdfs:label\s+"((?:\\.|[^"\\])*)"')
_COMMENT_RE = re.compile(r'rdfs:comment\s+"((?:\\.|[^"\\])*)"')
_INVERSE_RE = re.compile(r"owl:inverseOf\s+([A-Za-z_][\w-]*:[A-Za-z0-9_][\w-]*)")
_PREVIEW_HEADER = (
    "# Staged additive DSF-O evolution proposals (preview only)\n"
    "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
    "@prefix bfo: <http://purl.obolibrary.org/obo/BFO_> .\n@prefix cco: <http://www.ontologyrepository.com/CommonCoreOntologies/> .\n"
    "@prefix dsfo: <https://darkos.org/ontology/dsfo#> .\n"
)


def _parse_statements(ttl_text: str) -> Tuple[List[str], List[str]]:
    """Splits Turtle text into period-delimited statements with escape & triple-quote tracking."""
    stmts, errors, buf, pos = [], [], [], 0
    for m in _TTL_TOKEN_RE.finditer(ttl_text):
        buf.append(ttl_text[pos : m.start()])
        pos = m.end()
        if m.group(1):
            buf.append(" ")
        elif m.group(5):
            stmt = " ".join("".join(buf).split())
            if stmt:
                stmts.append(stmt)
            buf = []
        else:
            if m.group(6):
                errors.append("Unterminated Turtle string literal or IRI.")
            buf.append(m.group(0))
    buf.append(ttl_text[pos:])
    tail = " ".join("".join(buf).split())
    if tail:
        errors.append(f"Unterminated Turtle statement (missing '.'): {tail[:80]}")
        stmts.append(tail)
    return stmts, errors


def _split_statements(ttl_text: str) -> List[str]:
    return _parse_statements(ttl_text)[0]


def _sanitize_literal(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace('"', '\\"').replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
    return escaped.replace("#", "").replace(" .", ".")


def _unescape_literal(raw: str) -> str:
    return re.sub(r'\\(["\\nrt])', lambda m: {"n": "\n", "r": "\r", "t": "\t"}.get(m.group(1), m.group(1)), raw)


def _extract_property_inverses(ttl_text: str) -> Dict[str, Optional[str]]:
    inverses: Dict[str, Optional[str]] = {}
    for stmt in _split_statements(ttl_text):
        m = _TERM_RE.match(stmt)
        if m and m.group(2) == "ObjectProperty":
            inv = _INVERSE_RE.search(stmt)
            inverses[m.group(1)] = inv.group(1) if inv else None
    return inverses


class OntologyEvolver:
    """Drives monotonic, DL-verified evolution of Tier 3 DSF-O."""

    @staticmethod
    def extract_defined_terms(ttl_text: str) -> Tuple[Set[str], Set[str]]:
        """Extracts (classes, object_properties) declared in Turtle text."""
        classes, props = set(), set()
        for stmt in _split_statements(ttl_text):
            m = _TERM_RE.match(stmt)
            if m:
                (classes if m.group(2) == "Class" else props).add(m.group(1))
        return classes, props

    def extract_product_lessons(
        self, repo_paths: List[Union[Path, str]], dsfo_path: Union[Path, str], min_occurrences: int = 1
    ) -> List[EvolutionProposal]:
        """Mines candidate classes from product/component ontologies for DSF-O promotion."""
        dsfo_file = Path(dsfo_path)
        dsfo_text = dsfo_file.read_text(encoding="utf-8")
        existing_locals = {c.split(":", 1)[1] for c in self.extract_defined_terms(dsfo_text)[0]}
        reasoner = OntologyReasoner()
        reasoner.load_normative_corpus()
        reasoner.parse_turtle(dsfo_text)
        safe_parents = {i for i in reasoner.classes if i.startswith(("bfo:", "cco:", "dsfo:"))}

        candidates: Dict[str, Dict[str, Any]] = {}
        for repo_root in sorted((Path(p) for p in repo_paths), key=str):
            repo_key = str(repo_root.resolve())
            for rel_path in _CANDIDATE_FILES:
                ttl_file = repo_root / rel_path
                if not ttl_file.is_file():
                    continue
                try:
                    ttl_text = ttl_file.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError) as exc:
                    logger.warning("Skipping unreadable ontology file %s: %s", ttl_file, exc)
                    continue
                for stmt in _split_statements(ttl_text):
                    m = _TERM_RE.match(stmt)
                    if not m or m.group(2) != "Class":
                        continue
                    local = m.group(1).split(":", 1)[1]
                    if local in existing_locals:
                        continue
                    parents = sorted(p for p in _SUBCLASS_RE.findall(stmt) if p in safe_parents)
                    entry = candidates.setdefault(local, {"repos": set(), "prov": set(), "parents": set(), "lbl": "", "cmt": ""})
                    entry["repos"].add(repo_key)
                    entry["prov"].add(str(ttl_file))
                    entry["parents"].add(parents[0] if parents else DEFAULT_FALLBACK_PARENT)
                    lbl_m, cmt_m = _LABEL_RE.search(stmt), _COMMENT_RE.search(stmt)
                    entry["lbl"] = entry["lbl"] or (_sanitize_literal(_unescape_literal(lbl_m.group(1))) if lbl_m else "")
                    entry["cmt"] = entry["cmt"] or (_sanitize_literal(_unescape_literal(cmt_m.group(1))) if cmt_m else "")

        threshold, proposals = max(1, int(min_occurrences)), []
        for local, entry in sorted(candidates.items()):
            if len(entry["repos"]) < threshold:
                continue
            non_def = sorted(p for p in entry["parents"] if p != DEFAULT_FALLBACK_PARENT)
            chosen = non_def[0] if non_def else DEFAULT_FALLBACK_PARENT
            label, comment = entry["lbl"] or local, entry["cmt"] or f"Promoted domain concept {local}."
            snippet = f'dsfo:{local} a owl:Class ;\n    rdfs:subClassOf {chosen} ;\n    rdfs:label "{label}" ;\n    rdfs:comment "{comment}" .'
            proposals.append(EvolutionProposal(
                proposal_id=f"onto-class-{local}", kind="ontology_class",
                title=f"Promote dsfo:{local} to Tier 3 DSF-O", target_path=str(dsfo_file), content=snippet,
                rationale=f"Observed in {len(entry['repos'])} repo(s); grounded under {chosen}.",
                provenance=sorted(entry["prov"]), status="proposed",
                metadata={"class_name": f"dsfo:{local}", "parent": chosen, "occurrences": len(entry["repos"])},
            ))
        return proposals

    def validate_proposal(self, proposal: EvolutionProposal, dsfo_path: Union[Path, str]) -> Tuple[bool, List[str]]:
        """Validates fail-closed additive Turtle, Standard 23 monotonicity, inverses, and DL consistency."""
        dsfo_file = Path(dsfo_path)
        if not dsfo_file.is_file():
            return False, [f"Target DSF-O file not found: {dsfo_file}"]
        if not proposal.content.strip():
            return False, ["Proposal content is empty."]

        stmts, syntax_errors = _parse_statements(proposal.content)
        errors: List[str] = list(syntax_errors)
        new_cls, new_props = set(), set()
        for stmt in (s for s in stmts if not _PREFIX_RE.match(s)):
            m = _ADDITIVE_DECL_RE.match(stmt)
            if not m:
                errors.append(f"Rejected non-additive or malformed Turtle statement: {stmt[:80]}")
            else:
                (new_cls if m.group(2) == "Class" else new_props).add(m.group(1))
        if len(new_cls) + len(new_props) < 1:
            errors.append("Proposal must declare at least one additive dsfo:Class or dsfo:ObjectProperty.")

        dsfo_text = dsfo_file.read_text(encoding="utf-8")
        ex_cls, ex_props = self.extract_defined_terms(dsfo_text)
        merged = dsfo_text.rstrip() + "\n\n" + proposal.content.strip() + "\n"
        m_cls, m_props = self.extract_defined_terms(merged)
        errors.extend([
            *[f"Standard 23 monotonicity violation: redefines class {c}" for c in sorted(new_cls & ex_cls)],
            *[f"Standard 23 monotonicity violation: redefines property {p}" for p in sorted(new_props & ex_props)],
            *[f"Standard 23 monotonicity violation: removed class {c}" for c in sorted(ex_cls - m_cls)],
            *[f"Standard 23 monotonicity violation: removed property {p}" for p in sorted(ex_props - m_props)],
        ])

        merged_inverses, prop_inverses = _extract_property_inverses(merged), _extract_property_inverses(proposal.content)
        for prop in sorted(new_props):
            inv = prop_inverses.get(prop)
            if not inv:
                errors.append(f"ObjectProperty {prop} missing explicit owl:inverseOf partner")
            elif inv not in merged_inverses:
                errors.append(f"ObjectProperty {prop} inverse partner {inv} is not declared")
            elif merged_inverses.get(inv) != prop:
                errors.append(f"ObjectProperty {prop} inverse {inv} lacks reciprocal owl:inverseOf {prop}")

        try:
            reasoner = OntologyReasoner()
            reasoner.load_normative_corpus()
            reasoner.parse_turtle(merged)
            res = reasoner.check_consistency()
            if not res.is_consistent:
                errors.extend(res.violations or ["Ontology reasoner reported inconsistency"])
            if res.unsatisfiable_classes:
                errors.append("Unsatisfiable classes: " + ", ".join(sorted(res.unsatisfiable_classes)))
        except (OntologicalReasoningError, OSError, ValueError) as exc:
            errors.append(f"Ontology reasoning failed: {exc}")
        return len(errors) == 0, errors

    def stage_proposals(self, repo_path: Union[Path, str], proposals: List[EvolutionProposal]) -> Path:
        """Stages deterministic proposal manifest and preview Turtle without mutating DSF-O."""
        out_dir = Path(repo_path) / EVOLUTION_PROPOSALS_DIR
        out_dir.mkdir(parents=True, exist_ok=True)
        ordered = sorted(proposals, key=lambda p: p.proposal_id)
        manifest_path = out_dir / "ontology_proposals.json"
        payload = {"version": "1.0", "count": len(ordered), "proposals": [p.to_dict() for p in ordered]}
        manifest_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        blocks = [p.content.strip() for p in ordered if p.content.strip()]
        preview = _PREVIEW_HEADER + ("\n" + "\n\n".join(blocks) + "\n" if blocks else "")
        (out_dir / "proposed_dsfo_additions.ttl").write_text(preview, encoding="utf-8")
        return manifest_path

    def apply_proposal(self, dsfo_path: Union[Path, str], proposal: EvolutionProposal) -> EvolutionProposal:
        """Validates and atomically appends an additive proposal to DSF-O (preserving file mode)."""
        target = Path(dsfo_path)
        is_valid, errors = self.validate_proposal(proposal, target)
        if not is_valid:
            raise ValueError("Invalid ontology evolution proposal: " + "; ".join(errors))
        orig_mode, original = target.stat().st_mode & 0o777, target.read_text(encoding="utf-8")
        updated = original.rstrip() + "\n\n" + proposal.content.strip() + "\n"
        tmp_path: Optional[Path] = None
        try:
            fd, raw_tmp = tempfile.mkstemp(dir=str(target.parent), prefix=".dsfo_", suffix=".tmp")
            tmp_path = Path(raw_tmp)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(updated); handle.flush(); os.fsync(handle.fileno())
            os.chmod(tmp_path, orig_mode)
            os.replace(tmp_path, target)
            tmp_path = None
        except OSError:
            if tmp_path is not None and tmp_path.exists(): tmp_path.unlink()
            if target.exists() and target.read_text(encoding="utf-8") != original:
                target.write_text(original, encoding="utf-8")
            raise
        return replace(proposal, status="applied", validation_errors=[])
