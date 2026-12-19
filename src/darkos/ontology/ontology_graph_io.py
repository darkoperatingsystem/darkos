"""
DarkOS Control Layer: RDF Serialization and Parsing Engine (Turtle, N-Triples, JSON-LD).
"""

from collections import defaultdict
import re
from typing import Any, Dict, List, Optional, Tuple, TYPE_CHECKING
from .ontology_graph import BNode, Literal, Node, RDF, Triple, URIRef

if TYPE_CHECKING:
    from .ontology_graph import TypedRDFGraph


def _compact_uri(uri: str, prefixes: Dict[str, str]) -> str:
    """Abbreviates full URI to prefixed name if matching namespace is found."""
    for pfx, base in sorted(prefixes.items(), key=lambda x: -len(x[1])):
        if uri.startswith(base):
            suffix = uri[len(base):]
            if not suffix and not pfx:
                return f"<{uri}>"
            if not any(c in suffix for c in " /#?"):
                return f"{pfx}:{suffix}" if pfx else f":{suffix}"
    return f"<{uri}>"


def _format_term(node: Node, prefixes: Dict[str, str]) -> str:
    """Formats an RDF node using available prefix abbreviations."""
    if isinstance(node, URIRef):
        return _compact_uri(node.value, prefixes)
    elif isinstance(node, BNode):
        return f"_:{node.value}"
    elif isinstance(node, Literal):
        esc = str(node.value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
        if node.language:
            return f'"{esc}"@{node.language}'
        if node.datatype:
            dt = _compact_uri(node.datatype.value, prefixes)
            return f'"{esc}"^^{dt}'
        return f'"{esc}"'
    return node.n3()


def serialize_ntriples(graph: "TypedRDFGraph") -> str:
    """Serializes graph to deterministic N-Triples sorted output."""
    lines = [f"{t.s.n3()} {t.p.n3()} {t.o.n3()} ." for t in graph]
    lines.sort()
    return "\n".join(lines) + ("\n" if lines else "")


def serialize_turtle(graph: "TypedRDFGraph") -> str:
    """Serializes graph to deterministic, formatted Turtle output."""
    prefixes = graph.prefixes
    header_lines = [f"@prefix {p}: <{u}> ." for p, u in sorted(prefixes.items()) if p]
    if "" in prefixes:
        header_lines.append(f"@prefix : <{prefixes['']}> .")
    header = "\n".join(header_lines) + ("\n\n" if header_lines else "")

    by_subject: Dict[Node, Dict[URIRef, List[Node]]] = defaultdict(lambda: defaultdict(list))
    for t in graph:
        by_subject[t.s][t.p].append(t.o)

    blocks: List[str] = []
    # Sort subjects deterministically
    sorted_subjects = sorted(by_subject.keys(), key=lambda n: str(n.value))
    for subj in sorted_subjects:
        preds = by_subject[subj]
        subj_str = _format_term(subj, prefixes)
        pred_blocks: List[str] = []

        # Sort predicates: rdf:type first, then lexicographically
        sorted_preds = sorted(
            preds.keys(),
            key=lambda p: (0 if p == RDF.type else 1, str(p.value)),
        )
        for pred in sorted_preds:
            p_str = "a" if pred == RDF.type else _format_term(pred, prefixes)
            objs = sorted(preds[pred], key=lambda o: str(o.value))
            obj_strs = " , ".join(_format_term(o, prefixes) for o in objs)
            pred_blocks.append(f"{p_str} {obj_strs}")

        if pred_blocks:
            first_p = pred_blocks[0]
            rest = pred_blocks[1:]
            if rest:
                body = " ;\n    ".join([first_p] + rest)
                blocks.append(f"{subj_str} {body} .")
            else:
                blocks.append(f"{subj_str} {first_p} .")

    return header + "\n\n".join(blocks) + ("\n" if blocks else "")


def serialize_jsonld(graph: "TypedRDFGraph") -> List[Dict[str, Any]]:
    """Serializes graph to JSON-LD node objects."""
    by_subject: Dict[str, Dict[str, Any]] = defaultdict(dict)
    for t in graph:
        sid = str(t.s.value)
        pid = str(t.p.value)
        subj_dict = by_subject[sid]
        subj_dict["@id"] = sid
        if t.p == RDF.type:
            types = subj_dict.setdefault("@type", [])
            types.append(str(t.o.value))
        else:
            prop_vals = subj_dict.setdefault(pid, [])
            if isinstance(t.o, Literal):
                lit_dict: Dict[str, Any] = {"@value": t.o.value}
                if t.o.datatype:
                    lit_dict["@type"] = t.o.datatype.value
                if t.o.language:
                    lit_dict["@language"] = t.o.language
                prop_vals.append(lit_dict)
            else:
                prop_vals.append({"@id": str(t.o.value)})

    return [by_subject[sid] for sid in sorted(by_subject.keys())]


def _strip_comments_and_tokenize(content: str) -> List[str]:
    """Tokenizes Turtle syntax handling prefixes, quotes, and punctuation."""
    lines: List[str] = []
    for line in content.splitlines():
        in_quote = False
        in_iri = False
        buf = []
        for c in line:
            if c == '"':
                in_quote = not in_quote
            elif c == '<' and not in_quote:
                in_iri = True
            elif c == '>' and not in_quote:
                in_iri = False
            elif c == '#' and not in_quote and not in_iri:
                break
            buf.append(c)
        cleaned = "".join(buf).strip()
        if cleaned:
            lines.append(cleaned)
    text = " ".join(lines)

    # Token patterns
    pattern = re.compile(
        r'("(?:\\.|[^"\\])*"(?:\^\^<[^>]+>|\^\^[a-zA-Z0-9_-]+:[a-zA-Z0-9_.-]+|@[a-zA-Z0-9-]+)?)'
        r'|(<[^>]+>)'
        r'|([a-zA-Z0-9_-]*:[a-zA-Z0-9_.-]*)'
        r'|([;,\.\[\]\(\)])'
        r'|([^\s;,\.\[\]\(\)]+)'
    )
    tokens = []
    for match in pattern.finditer(text):
        token = match.group(0).strip()
        if token:
            tokens.append(token)
    return tokens


def _resolve_term(token: str, prefixes: Dict[str, str]) -> Node:
    """Resolves a token into a typed Node (URIRef, BNode, or Literal)."""
    if token.startswith("<") and token.endswith(">"):
        return URIRef(token[1:-1])
    if token.startswith("_:"):
        return BNode(token[2:])
    if token.startswith('"'):
        # Parse literal with optional ^^ or @
        match = re.match(r'^"((?:\\.|[^"\\])*)"(?:\^\^<?([^>]+)>?|@([a-zA-Z0-9-]+))?$', token)
        if match:
            raw_val, dt, lang = match.groups()
            val = raw_val.replace('\\"', '"').replace("\\\\", "\\").replace("\\n", "\n")
            datatype = URIRef(dt) if dt else None
            return Literal(val, datatype=datatype, language=lang)
        return Literal(token.strip('"'))
    if token == "a":
        return RDF.type
    if ":" in token:
        prefix, local = token.split(":", 1)
        if prefix in prefixes:
            return URIRef(f"{prefixes[prefix]}{local}")
    return URIRef(token)


def parse_turtle_content(graph: "TypedRDFGraph", content: str) -> None:
    """Parses Turtle string and populates the graph."""
    tokens = _strip_comments_and_tokenize(content)
    prefixes = graph.prefixes
    i = 0
    n = len(tokens)

    current_subject: Optional[Node] = None
    current_predicate: Optional[URIRef] = None

    while i < n:
        tok = tokens[i]
        # Check prefix directive
        if tok.lower() in ("@prefix", "prefix"):
            pfx = tokens[i + 1].rstrip(":")
            uri_tok = tokens[i + 2]
            uri = uri_tok[1:-1] if uri_tok.startswith("<") and uri_tok.endswith(">") else uri_tok
            graph.bind(pfx, uri)
            prefixes[pfx] = uri
            i += 3
            if i < n and tokens[i] == ".":
                i += 1
            continue

        if current_subject is None:
            current_subject = _resolve_term(tok, prefixes)
            i += 1
            continue

        if current_predicate is None:
            term = _resolve_term(tok, prefixes)
            current_predicate = term if isinstance(term, URIRef) else URIRef(str(term.value))
            i += 1
            continue

        # Next token is object
        obj_term = _resolve_term(tok, prefixes)
        graph.add(current_subject, current_predicate, obj_term)
        i += 1

        if i < n:
            sep = tokens[i]
            if sep == ",":
                # Keep same subject and predicate
                i += 1
            elif sep == ";":
                # Keep same subject, new predicate
                current_predicate = None
                i += 1
            elif sep == ".":
                # End of triple group
                current_subject = None
                current_predicate = None
                i += 1
