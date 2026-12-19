"""
DarkOS Control Layer: In-Memory SPARQL 1.1 Query Engine.
Evaluates Basic Graph Patterns (BGPs), joins, projections, and read-only guards (Inv-Graph-01).
"""

from collections import defaultdict
import re
from typing import Any, Dict, Iterator, List, Optional, Set, Tuple
from .ontology_graph import Node, RDF, Triple, TypedRDFGraph, URIRef
from .ontology_graph_io import _resolve_term, _strip_comments_and_tokenize


class SPARQLError(Exception):
    """Base exception for SPARQL query errors."""


class SPARQLSecurityError(SPARQLError):
    """Raised when mutation query is attempted (Inv-Graph-01)."""


class SPARQLSyntaxError(SPARQLError):
    """Raised when query syntax is invalid."""


class SPARQLResult:
    """Tabular and JSON result set for SPARQL query evaluation."""

    def __init__(self, variables: List[str], bindings: List[Dict[str, Node]]) -> None:
        self.variables = variables
        self.bindings = bindings

    def __len__(self) -> int: return len(self.bindings)
    def __iter__(self) -> Iterator[Dict[str, Node]]: return iter(self.bindings)
    def __getitem__(self, index: int) -> Dict[str, Node]: return self.bindings[index]

    def to_table(self) -> str:
        """Renders results as ASCII table."""
        if not self.variables:
            return "(empty result)"
        cols = self.variables
        widths = {c: len(c) for c in cols}
        rows_str: List[List[str]] = []
        for b in self.bindings:
            row = [str(b.get(c).value if b.get(c) else "") for c in cols]
            for c, val in zip(cols, row):
                widths[c] = max(widths[c], len(val))
            rows_str.append(row)
        header = " | ".join(c.ljust(widths[c]) for c in cols)
        sep = "-+-".join("-" * widths[c] for c in cols)
        data = [" | ".join(val.ljust(widths[c]) for c, val in zip(cols, r)) for r in rows_str]
        return "\n".join([header, sep] + data)

    def to_json(self) -> List[Dict[str, Any]]:
        """Serializes result set to JSON records."""
        return [
            {c: (b[c].value if b.get(c) is not None else None) for c in self.variables}
            for b in self.bindings
        ]


class SPARQLEngine:
    """Pure Python in-memory SPARQL 1.1 query engine evaluating BGPs."""

    _MUTATION_KW = {"INSERT", "DELETE", "DROP", "CLEAR", "LOAD", "CREATE", "ALTER"}

    @classmethod
    def execute_query(
        cls, graph: TypedRDFGraph, query: str, use_fastpath: bool = False
    ) -> SPARQLResult:
        """Executes read-only SPARQL query against TypedRDFGraph (with optional pyoxigraph fast-path)."""
        cls._verify_read_only(query)
        if use_fastpath or len(graph) > 100_000:
            fast_res = cls._execute_oxigraph(graph, query)
            if fast_res is not None:
                return fast_res
        prefixes, distinct, select_vars, where_tokens = cls._parse_query_structure(query, graph.prefixes)
        patterns, filters = cls._parse_where_clause(where_tokens, prefixes)

        solutions: List[Dict[str, Node]] = [{}]
        for pat in patterns:
            s_pat, p_pat, o_pat = pat
            next_solutions: List[Dict[str, Node]] = []
            for sol in solutions:
                s_b, p_b, o_b = (sol.get(x[1:]) if x.startswith("?") else None for x in (s_pat, p_pat, o_pat))
                s_term = s_b or (_resolve_term(s_pat, prefixes) if not s_pat.startswith("?") else None)
                p_term = p_b or (_resolve_term(p_pat, prefixes) if not p_pat.startswith("?") else None)
                o_term = o_b or (_resolve_term(o_pat, prefixes) if not o_pat.startswith("?") else None)
                p_uri = p_term if isinstance(p_term, URIRef) else None

                for t in graph.triples((s_term, p_uri, o_term)):
                    ns = dict(sol)
                    if s_pat.startswith("?"): ns[s_pat[1:]] = t.s
                    if p_pat.startswith("?"): ns[p_pat[1:]] = t.p
                    if o_pat.startswith("?"): ns[o_pat[1:]] = t.o
                    next_solutions.append(ns)
            solutions = next_solutions

        for f in filters:
            solutions = [s for s in solutions if cls._eval_filter(f, s, prefixes)]

        all_vars = sorted({k for s in solutions for k in s.keys()})
        proj_vars = all_vars if "*" in select_vars else [v.lstrip("?") for v in select_vars]
        projected: List[Dict[str, Node]] = []
        seen_keys: Set[Tuple[Any, ...]] = set()

        for s in solutions:
            row = {v: s.get(v) for v in proj_vars if s.get(v) is not None}
            row_key = tuple(str(row.get(v).value if row.get(v) else "") for v in proj_vars)
            if distinct:
                if row_key in seen_keys: continue
                seen_keys.add(row_key)
            projected.append(row)
        return SPARQLResult(proj_vars, projected)

    @classmethod
    def _verify_read_only(cls, query: str) -> None:
        """Enforces Inv-Graph-01 read-only guard."""
        tokens = re.findall(r'[a-zA-Z]+', re.sub(r'"[^"]*"', '', query))
        for t in tokens:
            if t.upper() in cls._MUTATION_KW:
                raise SPARQLSecurityError(f"SPARQL mutation keyword '{t.upper()}' prohibited by Inv-Graph-01")

    @classmethod
    def _parse_query_structure(
        cls, query: str, base_prefixes: Dict[str, str]
    ) -> Tuple[Dict[str, str], bool, List[str], List[str]]:
        tokens = _strip_comments_and_tokenize(query)
        prefixes, i, n = dict(base_prefixes), 0, len(tokens)
        while i < n and tokens[i].lower() == "prefix":
            pfx = tokens[i + 1].rstrip(":")
            prefixes[pfx] = tokens[i + 2].strip("<>")
            i += 3
        if i >= n or tokens[i].lower() != "select":
            raise SPARQLSyntaxError("Expected SELECT keyword in query")
        i += 1
        distinct = False
        if i < n and tokens[i].lower() == "distinct":
            distinct, i = True, i + 1
        select_vars: List[str] = []
        while i < n and tokens[i].lower() != "where":
            if tokens[i] in ("{", "*"):
                if tokens[i] == "*": select_vars.append("*"); i += 1
                break
            select_vars.append(tokens[i]); i += 1
        if i < n and tokens[i].lower() == "where": i += 1
        if i < n and tokens[i] == "{": i += 1
        where_tokens, depth = [], 1
        while i < n and depth > 0:
            if tokens[i] == "{": depth += 1
            elif tokens[i] == "}":
                depth -= 1
                if depth == 0: break
            where_tokens.append(tokens[i]); i += 1
        return prefixes, distinct, select_vars, where_tokens

    @classmethod
    def _parse_where_clause(
        cls, tokens: List[str], prefixes: Dict[str, str]
    ) -> Tuple[List[Tuple[str, str, str]], List[str]]:
        patterns, filters, i, n = [], [], 0, len(tokens)
        curr_subj, curr_pred = None, None
        while i < n:
            tok = tokens[i]
            if tok.lower().startswith("filter"):
                filt_tokens = [tok]
                pdepth = tok.count("(") - tok.count(")")
                i += 1
                while i < n:
                    filt_tokens.append(tokens[i])
                    pdepth += tokens[i].count("(") - tokens[i].count(")")
                    i += 1
                    if pdepth <= 0: break
                filters.append(" ".join(filt_tokens))
                continue
            if curr_subj is None: curr_subj, i = tok, i + 1; continue
            if curr_pred is None: curr_pred, i = tok, i + 1; continue
            patterns.append((curr_subj, curr_pred, tok))
            i += 1
            if i < n:
                sep = tokens[i]
                if sep == ",": i += 1
                elif sep == ";": curr_pred, i = None, i + 1
                elif sep == ".": curr_subj, curr_pred, i = None, None, i + 1
        return patterns, filters

    @classmethod
    def _eval_filter(cls, filter_expr: str, sol: Dict[str, Node], prefixes: Dict[str, str]) -> bool:
        m = re.search(r'filter\s*\(\s*\?([a-zA-Z0-9_]+)\s*(=|!=)\s*(.+?)\s*\)', filter_expr, re.I)
        if not m: return True
        vname, op, raw_tgt = m.groups()
        tgt = _resolve_term(raw_tgt, prefixes)
        bound = sol.get(vname)
        if bound is None: return False
        eq = (str(bound.value) == str(tgt.value))
        return eq if op == "=" else not eq

    @classmethod
    def _execute_oxigraph(cls, graph: TypedRDFGraph, query: str) -> Optional[SPARQLResult]:
        """Delegates query evaluation to pyoxigraph.Store if available."""
        try:
            import pyoxigraph as oxi  # type: ignore
        except ImportError:
            return None
        try:
            store = graph.to_oxigraph()
            if store is None: return None
            results = store.query(query)
            vars_list = [v.value for v in results.variables]
            bindings: List[Dict[str, Node]] = []
            for sol in results:
                b: Dict[str, Node] = {}
                for v in vars_list:
                    term = sol[v]
                    if term is not None:
                        if isinstance(term, oxi.NamedNode):
                            b[v] = URIRef(term.value)
                        elif isinstance(term, oxi.BlankNode):
                            from .ontology_graph import BNode
                            b[v] = BNode(term.value)
                        elif isinstance(term, oxi.Literal):
                            from .ontology_graph import Literal
                            dt = URIRef(term.datatype.value) if getattr(term, "datatype", None) else None
                            b[v] = Literal(term.value, datatype=dt, language=getattr(term, "language", None))
                bindings.append(b)
            return SPARQLResult(vars_list, bindings)
        except Exception:
            return None

